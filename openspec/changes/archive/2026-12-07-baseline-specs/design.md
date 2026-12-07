# Design

## Context

See proposal.md (Why, Known Deviations) for motivation; the specs in this change define the target behavior.

Current implementation, relevant to the approach:

- `schema.py` builds Python dataclasses from exemplar sidecars (`make_dataclass` + apischema type annotations) and serializes them to an OpenAPI 3.1 `oneOf` + `discriminator` schema. The validator ignores the discriminator (deviation #10).
- `init.py` and `validation.py` query `.json` sidecar files with pybids and read each file's own content (`get_dict()`); acquisitions (data files) are never enumerated (#7).
- `validation.py` is a single generator mixing presence, run-count, metadata and unexpected-file checks; instrument resolution and `optional` logic are inlined (#4-#6, #8).
- `tests/test_init.py` and `tests/test_validation.py` are empty; only two `schema.py` helpers are unit-tested.
- Installed and usable without new dependencies: `jsonschema` 4.x, `pybids` 0.22, `bidsschematools` 2.x (a pybids dependency, BIDS 1.11 schema).
- `data-multi-subject/` (spine-generic, multi-site/vendor, single-session, git-annex placeholders for images) exists locally, git-ignored.

This change is implemented as a single long-lived change in phases (0, A-F, Z), one PR per phase, archived when all spec scenarios pass.

## Goals / Non-Goals

**Goals:**

- Make every scenario of the specs an automated test, and use it as the definition of done for each phase.
- Remove the dataclass/OpenAPI detour; generate and validate plain JSON Schema directly.
- Make the data file + its own sidecar the single unit used by init, validation and session context.
- Add no new runtime dependency; drop `apischema` and `openapi-schema-validator`.

**Non-Goals:**

- Backward compatibility with existing `.forbids/` folders (regeneration is the migration).
- Performance optimization of pybids indexing for large datasets.
- New modality tag configurations (EEG, MEG, ...): the mechanism is built, configs are separate work.
- Smarter `init` merging (future work, see proposal).

## Decisions

### D1. Phase 0: spec scenarios as tests, known gaps as `xfail`

Each capability gets a test module under `tests/spec/` with one test per scenario, named after it. Tests call forbids only through a thin adapter (`tests/spec/adapter.py`: run init, run validate returning normalized issues, write/read protocol schemas, run the CLI), so later phases update the adapter rather than the tests. Validation scenarios write hand-built protocol schemas in the *target* format instead of depending on `init`; init scenarios run `init` end to end. Scenarios the current code fails are marked `xfail(strict=True, reason="deviation #N")`; strict mode makes an unexpectedly passing test fail, forcing removal of the marker in the phase that fixes it.

- *Alternative*: write tests within each phase. Rejected: the gap would remain an estimate until the end, and fixtures would be built piecemeal.

### D2. Synthetic BIDS builder for spec tests; spine-generic as opt-in integration

A `make_bids(tmp_path, root_sidecars=..., sessions=...)` fixture writes `dataset_description.json`, sidecars at any inheritance level, and empty data files (pybids indexes files without reading image content). Instrument metadata presets (e.g. `SIEMENS_PRISMA`, `GE_PREMIER`) are shared constants.

An `integration`-marked test runs `init` then `validate` on `data-multi-subject/` and is skipped when absent; the existing pytest config already excludes `integration` by default. CI runs synthetic tests only.

- *Alternative*: fetch a spine-generic slice in CI. Rejected for now: network dependency and slower CI for little extra coverage over synthetic edge cases.

### D3. Plain JSON Schema generated directly as dicts

Constraint presets map directly to JSON Schema fragments (`=` → `const`, `*` → `type`, `~=tol` → `minimum`/`maximum`, `r<re>` → `pattern`), recursively for nested config. A series schema is `{"properties": {"__instrument__": {"enum": [...]}}, "allOf": [{"if": {__instrument__ const K}, "then": variant_K}, ...]}`. Validation uses the draft 2020-12 validator from `jsonschema`.

- `if`/`then` instead of `oneOf` so only the matching variant is evaluated and each error lands on its own field path (verified by prototype during exploration).
- Field names are kept verbatim (no `__` keyword renaming), since no Python identifiers are generated.
- The `bids` block stays a top-level sibling key; JSON Schema ignores unknown keywords, and it is stripped before validation as today.
- *Alternative*: keep apischema/OpenAPI and post-process errors. Rejected: the error structure is fundamentally aggregated, and it keeps two dependencies and the keyword renaming.

### D4. Data files and their own sidecar

Data files are enumerated per datatype by excluding companion and sidecar extensions (`.json`, `.tsv`, `.tsv.gz`, `.bval`, `.bvec`, ...) — i.e. files that carry the acquisition. An acquisition's metadata is **only its own sidecar** (same folder, same name with `.json`), read directly; BIDS inheritance is deliberately not applied. A small module (`forbids/bidsio.py`) owns: listing data files, finding the own sidecar, series key (entities minus `subject`/`run`[/`session`]), and instrument key. Both init and validation use it, replacing ad-hoc `.json` queries.

- *Why not BIDS inheritance (pybids `get_metadata()`)*: forbids checks that a newly converted session followed the protocol, so the evidence must be what conversion produced for that acquisition. Higher-level sidecars are aggregated (heudiconv writes `task-*_bold.json`) or hand-written; merging them would let dataset-level values fill in fields missing from the acquisition and mask deviations.
- Consequences: init skips series without own sidecars (no schema); validation reports a missing own sidecar for a schematized series, reports unexpected acquisitions only when they have their own sidecar, and ignores other data files without schema.
- *Alternative*: classify data files with the BIDS schema's raw file rules (`rules.files.raw`). More exact but substantially more code; can replace the extension list later without changing behavior covered by the specs.

### D5. Session context resolved lazily, per rule

Acquisitions are validated per series against their own sidecar; no cross-acquisition consistency check exists. The session context is only needed to evaluate the `optional` rule of a series absent from a session, since no sidecar of that series exists. `forbids/instrument.py` provides the instrument key (tolerating numeric values, #16; explicit error on a missing tag instead of an `"unknown"` placeholder, #8) and `resolve(fields, acquisitions) -> (values, missing, ambiguous)`, collecting each referenced field's distinct values across the session's own sidecars. The rule evaluator (D6) calls it with the fields the rule names: one value → used; none → missing-tag error; several → ambiguous-value error naming files.

- *Alternative*: a session-wide context requiring all instrument tags to agree. Rejected: acquisition-level tags legitimately differ within a session (e.g. `ReceiveCoilName` differs in 86/267 spine-generic sessions, head vs spine coil), which would produce false errors; only the fields a rule actually needs are compared.

### D6. Rule language: hand-written AST whitelist, no `eval`

Rules are parsed with `ast.parse(mode="eval")`, then walked against a whitelist matching the spec grammar (BoolOp and/or, `not`, single-operator Compare of a Name with a literal, `in` with a list of literals, names `true`/`false`). Evaluation is a tree walk over the same nodes; a Name absent from the context raises a missing-tag error carrying the tag name. Rules are compiled once when the protocol schema is loaded, so invalid rules fail before validation.

- *Alternative*: `simpleeval`. Rejected: a superset of the grammar (arithmetic, methods, conditionals) requiring a whitelist pass anyway, plus a new dependency.
- Python's `True`/`False` are rejected; only the spec's lowercase literals are accepted.

### D7. `optional` derivation in init

After the grouping for a series is selected (unchanged coarse-to-fine algorithm), init counts presence per instrument group over sessions whose session context falls in that group, then emits `false`, `true`, or an `or` of per-group conjunctions (`(Tag1 == 'v1' and Tag2 == 'v2') or ...`) for non-required groups; partial presence logs a warning with the ratio. `min_runs`/`max_runs` are computed over sessions where the series is present.

- Derived rules only use grouping tags with a single literal value in every session; a tag that varies within a session (e.g. `ReceiveCoilName`, head and spine coils) is omitted from the rule (logged), though it may still separate schema variants. A session whose instrument cannot be determined is ignored for the rule, with a warning.
- `required_for_instruments` is no longer written nor read; the `optional` rule replaces it.

### D8. Datatypes from `bidsschematools`

`datatype → modality` is read from `schema.rules.modalities`; the tag config is `config/<modality>_tags.json`. Supported = config file exists. This replaces the hard-coded list and the non-existent `meeg` config; `swi` disappears (not a BIDS datatype) and `perf` becomes supported under MRI.

### D9. CLI

Argparse subcommands (`init`, `validate`) replace the positional `command` string, giving usage-on-error for unknown commands for free. `--session-specific` is propagated to series identification and schema paths.

### D10. Delivery: one change, phased PRs

Phases and their deviations: 0 tests; A plain JSON Schema and grouping (#10, #8 renaming, #11, #13, #14); B data files + own sidecars (#7, #12; also #2, #3 via the init restructuring); C session context + instrument errors (#6, #8 placeholder, #16); D optional rules + run counts + load-time schema checks (#4, #5, #15); E datatypes (#1); F CLI (#9, #17, #18, #19); Z verification and archive. Order: 0 → A → B → C → D; E and F are independent. Each phase removes its `xfail` markers.

## Risks / Trade-offs

- [Existing `.forbids/` folders become invalid] → Documented as BREAKING in the proposal; release notes instruct re-running `init` on a branch and reviewing the diff.
- [`bidsschematools` version differs from the dataset's `BIDSVersion`] → Only used for datatype→modality mapping, which is additive across versions; log the schema version at debug level.
- [Extension-based data-file detection misclassifies an unusual file] → Covered by spec tests for unexpected files; can be swapped for schema-based rules (D4 alternative).
- [pybids `get_metadata()` performance on large datasets] → Acceptable for per-session validation; init on very large datasets may be slow — out of scope, measure on spine-generic in the integration test.
- [Long-lived change drifts from `dev`] → One PR per phase merged promptly; specs edited in place if implementation reveals an error, noted in the PR.
- [Strict `xfail` makes phases fail when fixing a neighbor's gap] → Intended: remove the marker in whichever phase fixes it.

## Migration Plan

1. Merge phases sequentially; each leaves the tool working (tests green with remaining `xfail`s).
2. After phase A, schema files produced by older versions are rejected; users re-run `forbids init` on a dedicated dataset branch and review the generated `.forbids/` diff in a PR.
3. Rollback: revert the phase PR; regenerate `.forbids/` with the previous version if needed.
4. Phase Z: all `xfail` markers removed, integration test passes locally on spine-generic, `openspec validate --strict`, then archive (which creates the main specs).

## Open Questions

- Exact companion-extension list for D4 per modality (MRI is clear; refine when non-MRI configs are added).
