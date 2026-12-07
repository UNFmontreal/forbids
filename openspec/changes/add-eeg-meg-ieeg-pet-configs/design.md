# Design

## Context

`tagconfig.py` resolves `config/<modality>_tags.json` for any modality in the installed BIDS schema, so adding a file is enough to make a modality supported. `mri_tags.json` has an `instrument` block (`uid_tags`, `grouping_tags`, `version_tags`, `other_tags`) and a `properties` map of field to preset (`=`, `*`, `~=<tol>`, `r<regex>`). Field lists come from the BIDS schema sidecar rules (`rules/sidecars/{eeg,meg,ieeg,pet}.yaml`). See proposal.md for motivation.

## Goals / Non-Goals

**Goals:**
- Initial, reviewable configurations for the four modalities, to be tuned later with real data.
- Guard against drift from the BIDS schema.

**Non-Goals:**
- Parsing TSV companions (`electrodes.tsv`, `channels.tsv`): future scope.
- Code changes in grouping or validation logic.

## Decisions

**D1. Hand-curated JSON, not generated.** Which fields are instrument-level rather than subject-, session- or run-specific is a judgment call the schema does not encode. Alternative: generate from the schema's `recommended`/`required` levels; rejected because it would constrain subject-specific fields (`HeadCircumference`, `RecordingDuration`, PET timing and dose).

**D2. Instrument tags.**

| Modality | grouping_tags | uid_tags | version_tags | other_tags |
|---|---|---|---|---|
| eeg | Manufacturer, ManufacturersModelName, CapManufacturer, CapManufacturersModelName | DeviceSerialNumber | SoftwareVersions | none |
| meg | Manufacturer, ManufacturersModelName | DeviceSerialNumber | SoftwareVersions | none |
| ieeg | Manufacturer, ManufacturersModelName, ElectrodeManufacturer, ElectrodeManufacturersModelName | DeviceSerialNumber | SoftwareVersions | none |
| pet | Manufacturer, ManufacturersModelName | none | none | none |

Cap and electrode make/model play the role `ReceiveCoilName` plays for MRI (finest default grouping level). `StationName` is not defined for these modalities. PET has no serial or software version fields; `ReconMethodImplementationVersion` is a property instead.

**D3. Initial presets** (follow MRI: `=` for acquisition settings, `*` for identity or free-text fields):
- eeg: `=` EEGReference, EEGGround, SamplingFrequency, PowerLineFrequency, SoftwareFilters, HardwareFilters, EEGPlacementScheme, RecordingType, EpochLength, and the channel counts; `*` Manufacturer*, Cap*, DeviceSerialNumber, SoftwareVersions.
- meg: `=` SamplingFrequency, PowerLineFrequency, DewarPosition, SoftwareFilters, HardwareFilters, ContinuousHeadLocalization, RecordingType, EpochLength, channel counts, co-recorded EEG fields (EEGReference, EEGPlacementScheme); `~=` HeadCoilFrequency (tolerance chosen with real data, initial value to be set at implementation).
- ieeg: as eeg, with iEEGReference, iEEGGround, iEEGPlacementScheme, iEEGElectrodeGroups instead of the EEG ones.
- pet: `=` Units, AcquisitionMode, ReconMethodName, ReconMethodParameterLabels/Units/Values, ReconFilterType, ReconFilterSize, AttenuationCorrection, ImageDecayCorrected, tracer fields (TracerName, TracerRadionuclide, ModeOfAdministration), blood-recording hardware (TubingType, TubingLength, WithdrawalRate, DispersionConstant); `*` Manufacturer*, ReconMethodImplementationVersion, AttenuationCorrectionMethodReference.
- Excluded everywhere: subject-, session- and run-dependent fields (TaskName, Instructions, RecordingDuration, SubjectArtefactDescription, MaxMovement, AssociatedEmptyRoom, digitized points, PET timing, injected dose/mass, rates and factors, blood measurements, institution fields).

Channel counts are `=` initially; they may be relaxed to `*` if real data shows protocol-level variation.

**D4. Schema-consistency test.** For each shipped config, assert every key in `properties` (recursively, excluding nested structures) and every instrument tag is a field of `objects.metadata` in the installed BIDS schema. Applied to the four new configs only; MRI keeps non-BIDS fields (`dcmmeta_shape`, `global`, DICOM-derived names).

**D5. Test fixtures.** Existing tests that use `eeg` as the unsupported example switch to `nirs`.

## Risks / Trade-offs

- [Presets untested on real data] -> Treat as an initial version; iterate with real datasets.
- [BIDS schema renames a field] -> The consistency test fails on schema upgrade, prompting an update.
- [Over-constraining identical hardware that varies by protocol (channel counts)] -> Documented in D3, easy to relax.
