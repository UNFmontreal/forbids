# Proposal

## Why

forBIDS only ships a tag configuration for MRI, so EEG, MEG, iEEG and PET datasets are skipped with an "unsupported datatype" warning. These modalities have instrument-specific sidecar metadata (amplifier and cap, MEG dewar, electrodes, scanner and reconstruction) that protocols should constrain just like MRI acquisition parameters.

## What Changes

- Add tag configurations `eeg_tags.json`, `meg_tags.json`, `ieeg_tags.json` and `pet_tags.json`, each with the same structure as `mri_tags.json` (`instrument` block and `properties` presets).
- Instrument tags per modality come from the BIDS schema sidecar rules: manufacturer and model (plus cap, resp. electrode, manufacturer and model for EEG, resp. iEEG), device serial number and software versions where the schema defines them.
- `properties` cover hardware and acquisition-configuration fields (references, grounds, sampling and filter settings, channel counts, dewar position, head localization, PET reconstruction, corrections and blood-recording hardware) and, for PET, the tracer identity and mode of administration. Initial presets are drafted from the MRI conventions and are to be tuned later with real data.
- Add a test that every tag in every shipped configuration is a metadata field defined by the installed BIDS schema.
- `eeg` can no longer serve as the example of an unsupported modality: existing tests and spec scenarios switch to a modality still without configuration (e.g. `nirs`).
- Out of scope: tabular hardware metadata (`electrodes.tsv`, `channels.tsv`), and the remaining modalities (`emg`, `nirs`, `motion`, `micr`, `mrs`, `beh`).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `sidecar-constraints`: per-modality configurations now exist for EEG, MEG, iEEG and PET, shipped configurations must only reference BIDS-schema-defined fields, and the unsupported-datatype scenario no longer uses `eeg`.
- `session-validation`: the unsupported-datatype-ignored scenario no longer uses `eeg`.

## Impact

- New files `src/forbids/config/{eeg,meg,ieeg,pet}_tags.json`; no change expected in `tagconfig.py`, which resolves `config/<modality>_tags.json` generically (to be confirmed with a test).
- Tests: `tests/test_tagconfig.py`, `tests/spec/test_sidecar_constraints.py` and `tests/spec/test_session_validation.py` use `eeg` as unsupported example; new schema-consistency test.
- Docs: supported modalities mentioned in README/docs.
- Datasets with EEG/MEG/iEEG/PET data are now processed by `init` and `validate` instead of being skipped.
