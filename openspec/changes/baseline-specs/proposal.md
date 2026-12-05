# Proposal

## Why

forBIDS has no specification: its behavior is only defined by the code, which contains several unintended behaviors (see Known Deviations). Establishing prescriptive baseline specs now gives a reference for what forBIDS *should* do, so that subsequent fixes and features can be driven, reviewed and tested against an explicit contract.

## What Changes

- Introduce baseline specs describing the **intended** behavior of forBIDS. Specs are prescriptive: where the current code diverges, the spec wins and the divergence is fixed in follow-up changes. No code changes in this change.
- Formalize key design decisions taken during exploration:
  - The unit of protocol checking is the **data file** (acquisition), and its evidence is **its own sidecar** as produced by conversion (e.g. heudiconv). Higher-level sidecars (often aggregated or written by hand) never contribute: `init` generates no schema for series without own sidecars, and validation never lets a higher-level value satisfy or override a constraint. A data file of a schematized series without its own sidecar is an error; an unplanned acquisition with its own sidecar is an unexpected-acquisition error; a data file without own sidecar and without schema is ignored.
  - Series presence is governed by a single `optional` rule in the protocol schema: `true`, `false`, or an expression evaluated against the **session context** (instrument tags shared by the session's data files). This replaces the `optional` boolean + `required_for_instruments` list combination.
  - `init` derives each series' `optional` rule from the instrument grouping it found for that series.
  - Run-count constraints (`min_runs`/`max_runs`) apply only to sessions where the series is present.
  - Modality support is driven by the BIDS specification's datatypes plus a forBIDS tag configuration per modality; specs are modality-agnostic.
  - Series schemas are plain JSON Schema (draft 2020-12): per-instrument variants are selected by an `__instrument__` enumeration and conditional schemas, so each metadata deviation is reported at its own field.
  - `init` always overwrites existing schemas; it is intended to run on a separate dataset branch, with changes reviewed by a human through a pull request diff.

### Non-goals / Future work

- forBIDS validates JSON metadata only. Companion files (e.g. `bval`/`bvec`, `channels.tsv`, `events.tsv`, physio) are not checked for presence or content.
- **Future work**: presence and content checks for *instrument-relevant* non-JSON files (e.g. `bval`/`bvec` gradient tables, `channels.tsv` electrode setups).
- **Future work**: smarter `init` that merges newly learned schemas with existing (possibly hand-edited) ones instead of overwriting.
- Out of scope: study-specific files such as `events.tsv`; their content is the responsibility of the BIDS validator (based on their sidecars) or dedicated tools.

### Known Deviations (to be fixed in follow-up changes)

1. Datatype-to-modality mapping is hard-coded; EEG/MEG reference a missing config; unknown datatypes abort `init`.
2. `--session-specific` is not propagated to schema generation.
3. Operator-precedence bug in the `factor_entities` expression (and the parameter is unused).
4. `optional` is always written as `false`; `min_runs` counts sessions lacking the series.
5. Missing series on instruments not listed in `required_for_instruments` pass silently.
6. Session instrument is taken from the first value returned across the session; missing tags raise `IndexError`.
7. Init and validation enumerate `.json` sidecars instead of acquisitions (data files): a data file of a planned series lacking its own sidecar is not reported, and unexpected acquisitions are reported by their sidecar rather than their data file.
8. Missing instrument tags are silently coerced to the string `"unknown"`.
9. Unknown CLI commands exit non-zero without a message.
10. Series schemas use an OpenAPI `oneOf` + `discriminator` that the validator does not apply: any metadata deviation surfaces as a single root error aggregating all instrument branches, which is then misreported as "non-existing schema for instrument"; the deviating field is never reported. Metadata keys colliding with Python keywords are also renamed with a `__` suffix.
11. `init` crashes on Python 3.13 (the devcontainer's version; the project allows >=3.11): the tag configuration is opened by using a `Path` as a context manager.
12. `init` without session factoring crashes on multi-session data (`session` passed twice to the layout query).
13. Multi-instrument grouping never succeeds: subject coverage is checked against only the last instrument group's tags, so `init` fails even on consistent multi-vendor data.
14. An unsupported constraint preset raises an error naming an internal schema name (e.g. `Variant_EchoTime`) but not the offending preset.
15. Series schemas are loaded lazily during validation, and an invalid schema file raises an error that does not name the file.
16. An instrument tag with a numeric value (e.g. `MagneticFieldStrength`) crashes validation when composing the instrument key.
17. Validating a session given as a list of labels (as the CLI always passes them) does not find that session's session-specific schemas, so its files are reported as unexpected.
18. Reported validation errors show the internal exception class (`ValidationError`, `BIDSFileError`) instead of the error kind.
19. With `DEBUG` set, log lines show source locations but debug-level messages are still filtered out.

## Capabilities

### New Capabilities

- `cli`: command-line interface — `init` and `validate` commands, options, exit codes and error reporting.
- `protocol-init`: learning a protocol schema from exemplar BIDS data, including derivation of `optional` rules and run-count constraints.
- `instrument-grouping`: grouping data by instrument tags from coarse to fine, and resolving session values (session context) used to evaluate the `optional` rule of absent series.
- `sidecar-constraints`: metadata constraint presets (`=`, `*`, `~=tol`, `r<regex>`), per-modality tag configuration, and datatype support resolved from the BIDS specification.
- `protocol-schema`: the `.forbids/` folder layout and per-series schema file format, including the instrument discriminator, the `bids` block and the `optional` rule language.
- `session-validation`: checking a subject/session against the protocol schema — series presence, run counts, metadata compliance and unexpected data files.

### Modified Capabilities

(none — no existing specs)

## Impact

- New files under `openspec/specs/` once archived; no source code changes in this change.
- Follow-up changes will touch `src/forbids/init.py`, `src/forbids/schema.py`, `src/forbids/validation.py`, `src/forbids/cli/run.py` and `src/forbids/config/`.
- Anticipated dependencies for follow-up work: a safe expression evaluator for `optional` rules (e.g. `simpleeval`) and access to the machine-readable BIDS schema (e.g. `bidsschematools`). `apischema` and `openapi-schema-validator` are expected to be dropped in favor of `jsonschema` alone.
- **BREAKING** for existing `.forbids/` folders: the schema structure changes (plain JSON Schema variants instead of `oneOf`/`discriminator`, no `__`-renamed keys) and the `bids` block changes shape (`required_for_instruments` removed, `optional` becomes a rule). Existing schemas must be regenerated with `init`.
