# sidecar-constraints Specification

## Purpose

Defines how forBIDS decides which metadata fields to constrain and how strictly, through per-modality tag configurations of constraint presets, and which BIDS datatypes are supported.

## Requirements

### Requirement: Per-modality tag configuration
forBIDS SHALL ship one tag configuration per supported modality, listing the metadata fields to constrain with a constraint preset for each, and the modality's instrument tags (grouping, unique-instance, and version tags).

#### Scenario: MRI configuration
- **WHEN** an MRI series is processed
- **THEN** the MRI tag configuration determines which metadata fields are constrained and which tags identify the instrument

### Requirement: Constrained fields only
Only metadata fields listed in the modality configuration SHALL be constrained; fields absent from the exemplar metadata SHALL NOT be added to the schema.

#### Scenario: Unlisted field
- **WHEN** exemplar metadata contains `AcquisitionTime`, which is not in the configuration
- **THEN** the generated schema does not constrain `AcquisitionTime`

#### Scenario: Listed field absent from exemplar
- **WHEN** the configuration lists `InversionTime` but the exemplar metadata has no `InversionTime`
- **THEN** the generated schema does not constrain `InversionTime`

### Requirement: Exact-value preset
The `=` preset SHALL constrain a field to equal the exemplar value exactly; for list values, every element and the list length SHALL match.

#### Scenario: Exact match
- **WHEN** `EchoTime` uses `=` with exemplar value `0.03` and a data file has `0.031`
- **THEN** validation reports an error on `EchoTime`

#### Scenario: List value
- **WHEN** `ImageType` uses `=` with exemplar `["ORIGINAL", "PRIMARY"]` and a data file has `["DERIVED", "PRIMARY"]`
- **THEN** validation reports an error on `ImageType`

### Requirement: Type-only preset
The `*` preset SHALL constrain a field only to the type of the exemplar value.

#### Scenario: Different value same type
- **WHEN** `SeriesDescription` uses `*` with exemplar `"T1w_mprage"` and a data file has `"T1w_mprage_repeat"`
- **THEN** no error is reported for `SeriesDescription`

### Requirement: Tolerance preset
The `~=<tol>` preset SHALL constrain a numeric field to the closed interval `[exemplar - tol, exemplar + tol]`.

#### Scenario: Within tolerance
- **WHEN** `ImagingFrequency` uses `~=.5` with exemplar `123.25` and a data file has `123.5`
- **THEN** no error is reported for `ImagingFrequency`

#### Scenario: Outside tolerance
- **WHEN** a data file has `ImagingFrequency` `124.0` with the same constraint
- **THEN** validation reports an error on `ImagingFrequency`

### Requirement: Regular-expression preset
The `r<regex>` preset SHALL constrain a string field to match the given regular expression.

#### Scenario: Pattern mismatch
- **WHEN** `ProtocolName` uses `r^T1w` and a data file has `"localizer"`
- **THEN** validation reports an error on `ProtocolName`

### Requirement: Nested field constraints
When the configuration value for a field is an object (or list), forBIDS SHALL apply the nested configuration recursively to the corresponding nested metadata.

#### Scenario: Nested constant
- **WHEN** the configuration has `global: {const: {Rows: "="}}` and a data file's `global.const.Rows` differs from the exemplar
- **THEN** validation reports an error at path `global.const.Rows`

### Requirement: Invalid preset
A configuration value that is not a supported preset SHALL cause an error naming the field and the unsupported preset.

#### Scenario: Unknown preset
- **WHEN** a configuration lists `EchoTime: ">"`
- **THEN** init fails with an error naming `EchoTime` and the preset `>`

### Requirement: Datatypes from the BIDS specification
The set of datatypes and their modality SHALL be resolved from the BIDS specification rather than hard-coded. A datatype is supported when the BIDS specification defines it and forBIDS has a tag configuration for its modality.

#### Scenario: Supported datatype
- **WHEN** the dataset contains `anat`, `func`, `dwi` and `fmap` data and an MRI configuration exists
- **THEN** all four datatypes are processed with the MRI configuration

#### Scenario: New BIDS datatype
- **WHEN** a BIDS specification version adds a new MRI datatype
- **THEN** forBIDS processes it with the MRI configuration without code changes

### Requirement: Unsupported datatype
A datatype that is not supported SHALL be skipped with a warning naming the datatype; it SHALL NOT abort processing of other datatypes.

#### Scenario: Modality without configuration
- **WHEN** a dataset contains `eeg` data and no EEG tag configuration exists
- **THEN** a warning names `eeg` as unsupported, and the remaining datatypes are processed
