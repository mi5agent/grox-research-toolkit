# Packet and review format

Use UTF-8 JSON. Times are ISO 8601 UTC strings such as `2025-01-18T09:00:00Z`. Use stable, unique source and claim IDs.

## Packet

| Field | Meaning |
| --- | --- |
| `edition_id` | Local identifier, not a publication URL. |
| `cutoff_utc` | Latest eligible time for evidence. |
| `prepared_at_utc` | When the packet was prepared, at or after the cutoff. |
| `sources[]` | Each source has `id`, `url`, `published_at_utc`, and `observed_at_utc`. Set the observation to `null` when not known. |
| `claims[]` | Each claim has `id`, `kind`, `text`, `source_ids`, and `observation_time_utc`. The kinds are `observed`, `attributed`, and `scenario`. An exact observation time is optional for an observed claim; it must match a cited observation when supplied. |

Dates, prices, reporting periods, units and the strength of the causal explanation still need human review. A publication time and an observation time are never interchangeable. A source may be carried forward only if the copy clearly labels it as historical; this format does not make stale data fresh.

## Review

Use `python -m grox_review prepare PACKET` to generate the keys. The output starts pending.

- `edition_id` and `packet_sha256` bind the review to that edition and its evidence.
- `decision`: `pending`, `approve` or `hold`. Only `approve` passes.
- `reviewer`, `reviewed_at_utc` and `independent_review` are recorded by the reviewer after checking the exact packet.
- `checks` covers facts and numbers, source timing, uncertainty, and attribution.
- `source_use` maps each source ID to `allowed`, `unknown` or `not_allowed` for the proposed use. Unknown or denied use is held.

A hash binds content, not authorship. If the edition changes, prepare a new review and ask a reviewer to assess the revised copy. Do not carry over the old approval. Keep confidential evidence and records in an appropriate private workspace.
