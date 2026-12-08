# Grox Research Toolkit

Grox Research Toolkit is a small, offline Python tool for reviewing source-backed research before it goes into a publication. It is a separately maintained public extraction of reusable validation and review-binding ideas from Grox Orchestrator. It is not the production publishing system.

The problem it addresses: a draft can look well sourced while accidentally using information published after its cutoff, treating an article’s publication time as a market observation time, or reusing approval after the copy changes.

## Run the synthetic example

Requires Python 3.10 or later. No installation, API key, database, account, or network access is needed.

From the repository root:

```sh
python -m grox_review prepare examples/synthetic-edition.json
python -m grox_review check examples/synthetic-edition.json examples/synthetic-review.json --as-of 2025-01-18T10:00:00Z
python -m unittest discover -s tests -v
```

The first command prints an unapproved review template. The second checks a **fictional approval** with a fixed historical clock so the example is reproducible. Remove `--as-of` for an ordinary review using the current UTC time. Exit code 0 means the record passes these checks; 1 means it is held or invalid; 2 means the JSON or command inputs could not be read. These commands do not write to the archive, publish, send email, connect to suppliers, or trade.

## What it checks

1. A source must have a unique ID, a public-style HTTPS citation with no credentials or query string, and a publication time at or before the edition cutoff. This is a syntax check, not a network lookup.
2. When a claim uses an exact observation time, its sources must include a matching observation timestamp. A report's publication time cannot substitute for a missing quote timestamp. Situations with an unknown observation time can be recorded explicitly.
3. Every claim is labelled as an observation, attributed interpretation, or scenario, with supporting source IDs.
4. The review binds a SHA-256 digest to the full canonical JSON packet. Changing the claim, evidence, timing, or any other packet content invalidates the existing review. Formatting and JSON key order alone do not.
5. The review must declare independence, have a valid completion time, complete the checklist, and record a source-use decision for each source.

See [the packet and review format](FORMAT.md) and the [synthetic examples](examples/). A passing result checks the recorded declarations and their binding. It does not prove the claims, certify the reviewer's identity or independence, or establish legal rights to reuse a source. That judgement remains with the editor.

## Scope

The examples are invented and use reserved example domains. This repository contains no production connectors, credentials, unpublished research, subscriber data, or trading functionality. The MIT licence covers the original code and materials in this repository, not third-party research or data referenced by users.
