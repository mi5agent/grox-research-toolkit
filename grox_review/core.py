"""Validate a bounded evidence packet and bind review declarations to its content."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

CHECKS = ("facts_and_numbers", "source_timing", "counterevidence_and_uncertainty", "links_and_attribution")
KINDS = {"observed", "attributed", "scenario"}
UTC_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z", re.ASCII)
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", re.ASCII)


def content_hash(value: object) -> str:
    """Hash portable JSON values, independent of whitespace and key order."""
    # Extracted from Grox Orchestrator's edition_quality helper.
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def utc(value: object) -> datetime:
    if not isinstance(value, str) or not UTC_STAMP.fullmatch(value):
        raise ValueError("expected an ISO 8601 UTC timestamp ending in Z")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def stable_id(value: object) -> bool:
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def clean_url(value: object) -> bool:
    """Accept credential-free, public-style HTTPS citation syntax; never fetch."""
    if not isinstance(value, str) or len(value) > 1200 or any(
        not char.isprintable() or char.isspace() or char == "\\" for char in value
    ):
        return False
    try:
        u = urlsplit(value)
        host = u.hostname or ""
        if (u.scheme != "https" or u.username is not None or u.password is not None
                or u.query or u.port not in (None, 443)
                or "." not in host or host.endswith((".local", ".localhost"))):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return all(re.fullmatch(r"(?!-)[a-z0-9-]{1,63}(?<!-)", label)
                       for label in host.split("."))
    except ValueError:
        return False


def _stamp(owner: dict, key: str, context: str, errors: list[str]) -> datetime | None:
    try:
        return utc(owner.get(key))
    except ValueError:
        errors.append(f"{context}: {key} must be a valid UTC timestamp.")
        return None


def _items(packet: dict, name: str, errors: list[str]) -> list:
    value = packet.get(name)
    if not isinstance(value, list) or not value:
        errors.append(f"Packet: {name} must be a non-empty array.")
        return []
    return value


def packet_errors(packet: object) -> list[str]:
    """Return actionable validation failures. No files or URLs are opened."""
    if not isinstance(packet, dict):
        return ["Packet must be a JSON object."]
    errors: list[str] = []
    try:
        content_hash(packet)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        return ["Packet must contain finite UTF-8 JSON values."]
    if not stable_id(packet.get("edition_id")):
        errors.append("Packet: edition_id is missing or invalid.")
    cutoff = _stamp(packet, "cutoff_utc", "Packet", errors)
    prepared = _stamp(packet, "prepared_at_utc", "Packet", errors)
    if cutoff and prepared and prepared < cutoff:
        errors.append("Packet preparation cannot precede the evidence cutoff.")

    observations: dict[str, datetime | None] = {}
    for row in _items(packet, "sources", errors):
        if not isinstance(row, dict) or not stable_id(row.get("id")):
            errors.append("Every source needs a valid id.")
            continue
        source_id = row["id"]
        if source_id in observations:
            errors.append(f"Duplicate source id: {source_id}.")
            continue
        label = f"Source {source_id}"
        if not clean_url(row.get("url")):
            errors.append(f"{label}: use a public-style HTTPS URL without credentials or a query string.")
        release = _stamp(row, "published_at_utc", label, errors)
        if "observed_at_utc" not in row:
            errors.append(f"{label}: observed_at_utc is required; use null if unknown.")
        observed = (None if row.get("observed_at_utc") is None
                    else _stamp(row, "observed_at_utc", label, errors))
        if release and cutoff and release > cutoff:
            errors.append(f"{label}: published after cutoff.")
        if observed and cutoff and observed > cutoff:
            errors.append(f"{label}: observed after cutoff.")
        if observed and release and observed > release:
            errors.append(f"{label}: observation follows the source publication.")
        observations[source_id] = observed

    claim_ids = set()
    for row in _items(packet, "claims", errors):
        if not isinstance(row, dict) or not stable_id(row.get("id")):
            errors.append("Every claim needs a valid id.")
            continue
        claim_id = row["id"]
        label = f"Claim {claim_id}"
        if claim_id in claim_ids:
            errors.append(f"Duplicate claim id: {claim_id}.")
        claim_ids.add(claim_id)
        if not isinstance(row.get("text"), str) or not row["text"].strip():
            errors.append(f"{label}: text is required.")
        kind = row.get("kind")
        if not isinstance(kind, str) or kind not in KINDS:
            errors.append(f"{label}: kind must be observed, attributed, or scenario.")
        refs = row.get("source_ids")
        if (not isinstance(refs, list) or not refs or any(not stable_id(ref) for ref in refs)
                or len(refs) != len(set(refs)) or any(ref not in observations for ref in refs)):
            errors.append(f"{label}: source_ids must identify existing sources without duplicates.")
            refs = []
        if "observation_time_utc" not in row:
            errors.append(f"{label}: observation_time_utc is required; use null if unknown or not applicable.")
        stamp = row.get("observation_time_utc")
        when = None if stamp is None else _stamp(row, "observation_time_utc", label, errors)
        if when and kind != "observed":
            errors.append(f"{label}: exact observation timing belongs only on an observed claim.")
        if when and not any(observations[ref] == when for ref in refs):
            errors.append(f"{label}: exact observation time is not supported by a cited source.")
    return errors


def prepare_review(packet: dict) -> dict:
    """Return a pending review bound to the complete packet."""
    errors = packet_errors(packet)
    if errors:
        raise ValueError(" ".join(errors))
    return {"edition_id": packet["edition_id"], "packet_sha256": content_hash(packet),
            "reviewer": "", "reviewed_at_utc": None, "decision": "pending", "independent_review": False,
            "checks": {key: False for key in CHECKS},
            "source_use": {source["id"]: "unknown" for source in packet["sources"]}}


def assess_review(packet: object, review: object, *, now: datetime | None = None) -> dict:
    """Validate the whole packet and review record without changing either."""
    blockers = packet_errors(packet)
    if blockers:
        return {"status": "held", "blockers": blockers}
    if not isinstance(review, dict):
        return {"status": "held", "blockers": ["Review must be a JSON object."]}
    try:
        content_hash(review)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        return {"status": "held", "blockers": ["Review must contain finite UTF-8 JSON values."]}
    packet_sha = content_hash(packet)
    if review.get("edition_id") != packet["edition_id"] or review.get("packet_sha256") != packet_sha:
        blockers.append("Review does not match this exact research packet.")
    if review.get("decision") != "approve":
        blockers.append("An explicit approval is required.")
    if review.get("independent_review") is not True or not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip():
        blockers.append("A named reviewer and declaration of independence are required.")
    reviewed = _stamp(review, "reviewed_at_utc", "Review", blockers)
    current = now if now is not None else datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("Review clock must have a timezone.")
    if reviewed and not (utc(packet["prepared_at_utc"]) <= reviewed <= current):
        blockers.append("Review must follow preparation and must not be in the future.")
    checks = review.get("checks")
    if not isinstance(checks, dict) or set(checks) != set(CHECKS):
        blockers.append("Review checklist does not contain exactly the required checks.")
    else:
        blockers.extend(f"Editorial check incomplete: {key}." for key in CHECKS if checks[key] is not True)
    uses = review.get("source_use")
    if not isinstance(uses, dict) or set(uses) != {source["id"] for source in packet["sources"]}:
        blockers.append("A source-use decision is required for every exact citation.")
    else:
        blockers.extend(f"Source use is not documented as allowed: {key}."
                        for key, decision in sorted(uses.items()) if decision != "allowed")
    return {"status": "held" if blockers else "review_record_checks_pass",
            "packet_sha256": packet_sha, "blockers": blockers}
