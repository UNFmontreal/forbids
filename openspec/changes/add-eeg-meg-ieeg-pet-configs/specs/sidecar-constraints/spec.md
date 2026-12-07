## MODIFIED Requirements

### Requirement: Per-modality tag configuration
forBIDS SHALL ship one tag configuration per supported modality, listing the metadata fields to constrain with a constraint preset for each, and the modality's instrument tags (grouping, unique-instance, and version tags). The supported modalities SHALL include MRI, EEG, MEG, iEEG and PET.

#### Scenario: MRI configuration
- **WHEN** an MRI series is processed
- **THEN** the MRI tag configuration determines which metadata fields are constrained and which tags identify the instrument

#### Scenario: EEG, MEG, iEEG and PET configurations
- **WHEN** a dataset contains `eeg`, `meg`, `ieeg` and `pet` data with sidecars
- **THEN** each datatype is processed with the tag configuration of its own modality, and none is reported as unsupported

#### Scenario: Cap and electrode identify the instrument
- **WHEN** EEG data is grouped by instrument
- **THEN** the grouping tags include the amplifier manufacturer and model, followed by the cap manufacturer and model; for iEEG the electrode manufacturer and model take the place of the cap's

### Requirement: Unsupported datatype
A datatype that is not supported SHALL be skipped with a warning naming the datatype; it SHALL NOT abort processing of other datatypes.

#### Scenario: Modality without configuration
- **WHEN** a dataset contains `nirs` data and no NIRS tag configuration exists
- **THEN** a warning names `nirs` as unsupported, and the remaining datatypes are processed

## ADDED Requirements

### Requirement: Configured fields defined by BIDS
Every metadata field listed in the EEG, MEG, iEEG and PET tag configurations, including their instrument tags, SHALL be a sidecar metadata field defined by the BIDS specification.

#### Scenario: Field unknown to BIDS
- **WHEN** one of these configurations lists a field that the BIDS specification does not define
- **THEN** the consistency check fails, naming the modality and the field

### Requirement: PET tracer constrained
The PET tag configuration SHALL constrain the tracer identity and mode of administration, in addition to scanner and reconstruction fields.

#### Scenario: Different tracer
- **WHEN** a PET series schema was derived from a `[11C]PIB` exemplar and a data file has `TracerName` `FDG`
- **THEN** validation reports an error on `TracerName`

#### Scenario: Injected dose not constrained
- **WHEN** two PET data files of the same series differ in `InjectedRadioactivity`
- **THEN** no error is reported for `InjectedRadioactivity`
