# Tasks

## 1. Phase 0 — Conformance tests and fixtures

- [x] 1.1 Add the `make_bids` synthetic dataset builder and instrument metadata presets to `tests/conftest.py`; verify with a test that a built dataset with root-level and file-level sidecars is indexed by pybids with the expected subjects, sessions and inherited metadata
- [x] 1.2 Write `tests/spec/test_sidecar_constraints.py` with one test per `sidecar-constraints` scenario, marking failing ones `xfail(strict=True, reason="deviation #N")`; verify `pytest tests/spec` passes with only xfails
- [x] 1.3 Write `tests/spec/test_protocol_schema.py` covering every `protocol-schema` scenario with strict xfails for known gaps; verify `pytest tests/spec` passes
- [x] 1.4 Write `tests/spec/test_instrument_grouping.py` covering every `instrument-grouping` scenario with strict xfails; verify `pytest tests/spec` passes
- [x] 1.5 Write `tests/spec/test_protocol_init.py` covering every `protocol-init` scenario with strict xfails; verify `pytest tests/spec` passes
- [x] 1.6 Write `tests/spec/test_session_validation.py` covering every `session-validation` scenario with strict xfails; verify `pytest tests/spec` passes
- [x] 1.7 Write `tests/spec/test_cli.py` covering every `cli` scenario (invoking the entry point, checking exit codes and output) with strict xfails; verify `pytest tests/spec` passes
- [x] 1.8 Add `tests/integration/test_spine_generic.py` (marker `integration`, skipped when `data-multi-subject/` is absent) running `init` then `validate` of one subject; verify it is skipped by default and runs with `pytest -m integration`
- [x] 1.9 Record the measured gap: list every xfail with its deviation number in the phase-0 PR description, and update proposal.md Known Deviations if tests reveal unlisted or non-existent deviations; verify each xfail reason maps to a listed deviation

## 2. Phase A — Plain JSON Schema and grouping (#10, #8, #11, #13, #14)

- [x] 2.0 Load tag configurations without using a path as a context manager (#11); verify init-dependent spec tests no longer fail with the Python 3.13 `TypeError`
- [x] 2.1 Implement preset-to-JSON-Schema and recursive metadata-to-schema generation as plain dicts (design D3); verify the `sidecar-constraints` preset and nested-field tests pass without xfail
- [x] 2.2 Implement series schema assembly with `__instrument__` enum plus `if`/`then` variants and the `bids` block; verify `protocol-schema` instrument-variant and folder-layout tests pass
- [x] 2.3 Switch validation to the draft 2020-12 `jsonschema` validator and remove the `Unset`/root-error reformatting in `process_validation`; verify per-field error reporting and unknown-instrument tests pass
- [x] 2.4 Remove keyword renaming (`__` suffix) from schema generation and metadata preparation; verify the field-names-preserved test passes
- [x] 2.5 Remove `apischema` and `openapi-schema-validator` from `pyproject.toml` and delete dead code (`compare_schema`, unused `factor_entities` plumbing in schema generation); verify `pip install -e .` and the full test suite pass
- [x] 2.6 Document the series schema format in README (structure, `bids` block, regeneration note); verify the documented example validates with `jsonschema`
- [x] 2.7 Make coarse-to-fine grouping select the first grouping whose per-group schemas validate all exemplars, dropping the subject-coverage check (#13); verify the multi-vendor and model-specific grouping tests pass
- [x] 2.8 Name the field and the offending preset in unsupported-preset errors (#14); verify the unknown-preset test passes

## 3. Phase B — Data files and own sidecars (#7, #12, #2, #3)

- [x] 3.1 Create `forbids/bidsio.py` listing data files per datatype, finding each one's own sidecar (no inheritance), and computing series keys (design D4); verify unit tests on builder datasets mixing own and dataset-level sidecars
- [x] 3.2 Port init to learn only from data files with their own sidecar and to skip series without any (also fixing the session-specific crash #12); verify `protocol-init` own-sidecar, no-schema, series-identification and session-specific tests pass
- [x] 3.3 Port validation to check each data file's own sidecar, report missing own sidecars for schematized series, report unexpected acquisitions by data file, and ignore unschematized data files without own sidecar; verify the corresponding `session-validation` tests pass
- [x] 3.4 Ensure companion files are never reported; verify the companion-files-not-checked test passes

## 4. Phase C — Session context and instrument errors (#6, #8, #16)

- [x] 4.1 Create `forbids/instrument.py` with the instrument key (numeric values, #16) and `resolve(fields, acquisitions)` returning single values, missing fields and ambiguous fields with their files (design D5); verify unit tests for single, absent, ambiguous and unreferenced fields
- [x] 4.2 Use `forbids.instrument` for instrument keys in init and validation, removing the first-value session lookup's crash on numeric tags; verify the compound-rule test no longer fails on #16 and existing passing tests still pass
- [x] 4.3 Replace the `"unknown"` placeholder: error on missing instrument tag in validation, warning and exemplar exclusion in init; verify missing-instrument-tag tests pass

## 5. Phase D — Optional rules, run counts and schema loading (#4, #5, #15)

- [x] 5.1 Implement the rule parser/whitelist and evaluator (design D6) with errors for invalid syntax, disallowed nodes and missing tags; verify `protocol-schema` grammar, sandboxing and missing-tag tests pass
- [x] 5.2 Compile all rules when loading the protocol schema and fail before validation on an invalid rule; verify the rules-validated-at-load-time test passes
- [x] 5.3 Replace `optional` + `required_for_instruments` presence logic in validation with rule evaluation against the session context; verify `session-validation` presence tests pass
- [x] 5.4 Derive the `optional` rule in init from per-group presence with partial-presence warnings (design D7); verify `protocol-init` derived-optional and partial-presence tests pass
- [x] 5.5 Compute `min_runs`/`max_runs` over sessions where the series is present and skip run-count checks for absent series; verify run-count tests in `protocol-init` and `session-validation` pass
- [x] 5.6 Document the `optional` rule language with examples in README; verify each documented example parses and evaluates as described via a doc-example test

## 6. Phase E — Datatypes from the BIDS schema (#1)

- [x] 6.1 Resolve datatype→modality from `bidsschematools` `rules.modalities` and load `config/<modality>_tags.json` (design D8); verify supported/new-datatype tests pass and `perf` is processed with the MRI config
- [x] 6.2 Warn and skip unsupported datatypes in init and validation; verify unsupported-datatype tests in `sidecar-constraints` and `session-validation` pass
- [x] 6.3 Raise an error naming the field for unsupported presets; verify the invalid-preset test passes

## 7. Phase F — CLI (#9, #17, #18, #19)

- [x] 7.1 Move the CLI to argparse subcommands with usage on unknown command (design D9); verify the unknown-command test passes
- [x] 7.2 Propagate `--session-specific` to series identification and schema paths; verify session-specific init tests in `cli`, `protocol-init` and `protocol-schema` pass
- [x] 7.3 Make error report lines include kind, path, field path and message, and init report failing series with continue-on-failure; verify `cli` error-reporting and init-outcome tests pass
- [x] 7.5 Load session-specific series schemas when session labels are passed as a list, and check them only for their session; verify the session-specific protocol test in `session-validation` passes (#17)
- [x] 7.6 Configure logging once in the CLI so `DEBUG` emits debug-level messages with source locations; verify the debug-enabled `cli` test passes (#19)
- [x] 7.4 Update README usage section for the subcommands and options; verify `forbids --help` output matches the documented usage

## 8. Phase Z — Integration verification

- [ ] 8.1 Confirm no `xfail` markers remain under `tests/spec`; verify with `grep -r xfail tests/spec` returning nothing and `pytest` passing
- [ ] 8.2 Run the spine-generic integration test locally; verify `pytest -m integration` passes
- [ ] 8.3 Reconcile specs with any corrections made during implementation; verify `openspec validate baseline-specs --strict` passes

## Workflow follow-up

- Archive `baseline-specs` once all tasks are complete and reviewed; archiving creates the main specs under `openspec/specs/`.
- Verify the archived result with `openspec list --specs` and `openspec validate --specs`.
