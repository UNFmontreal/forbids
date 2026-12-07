## 1. Configurations

- [x] 1.1 Write `src/forbids/config/eeg_tags.json` per design D2/D3
- [x] 1.2 Write `src/forbids/config/meg_tags.json`
- [x] 1.3 Write `src/forbids/config/ieeg_tags.json`
- [x] 1.4 Write `src/forbids/config/pet_tags.json` including tracer fields
- [x] 1.5 Confirm the configs are included in the package data (pyproject)

## 2. Tests

- [x] 2.1 Add schema-consistency test for the four configs (every property and instrument tag exists in the BIDS schema)
- [x] 2.2 Update `tests/test_tagconfig.py`: `eeg`, `meg`, `ieeg`, `pet` supported; use `nirs` as unsupported example
- [x] 2.3 Switch `eeg` to `nirs` in `tests/spec/test_sidecar_constraints.py` and `tests/spec/test_session_validation.py`
- [x] 2.4 Add spec tests: EEG/MEG/iEEG/PET processed without unsupported warning; cap/electrode grouping; PET tracer constrained and injected dose not constrained
- [x] 2.5 Run the full test suite and pylint

## 3. Docs

- [x] 3.1 Update README/docs supported-modalities mentions
