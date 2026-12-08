"""Run the offline research-review toolkit."""

import argparse
import json
import sys
from pathlib import Path

from .core import assess_review, prepare_review, utc


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _bad_number(name):
    raise ValueError(f"Invalid JSON number: {name}")


def read_json(path: Path) -> object:
    with path.open("rb") as handle:
        raw = handle.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Input exceeds 2 MB.")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_bad_number)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare", help="Print a pending review for a valid packet.")
    prepare.add_argument("packet", type=Path)
    check = commands.add_parser("check", help="Verify an editorial review against a packet.")
    check.add_argument("packet", type=Path)
    check.add_argument("review", type=Path)
    check.add_argument("--as-of", type=utc, help="Optional ISO 8601 UTC clock for historical tests.")
    args = parser.parse_args()
    try:
        packet = read_json(args.packet)
        review = read_json(args.review) if args.command == "check" else None
    except (OSError, ValueError, RecursionError) as error:
        print(f"Could not read research input: {error}", file=sys.stderr)
        return 2
    if args.command == "check":
        result = assess_review(packet, review, now=args.as_of)
    else:
        try:
            result = prepare_review(packet)
        except ValueError as error:
            result = {"status": "held", "blockers": [str(error)]}
    print(json.dumps(result, indent=2))
    return int(result.get("status") == "held")


if __name__ == "__main__":
    raise SystemExit(main())
