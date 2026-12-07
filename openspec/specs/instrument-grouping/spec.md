# instrument-grouping Specification

## Purpose

Defines how forBIDS identifies the instrument a data file or session was acquired on, groups series by instrument from coarse to fine granularity for multi-site/multi-vendor studies, and builds the session context used to evaluate presence rules.

## Requirements

### Requirement: Coarse-to-fine grouping
For each series, init SHALL try instrument groupings from coarsest to finest by cumulatively adding the modality's grouping tags in configured order, and SHALL select the first grouping under which one schema per group validates all of that group's exemplar data files.

#### Scenario: Single-vendor protocol
- **WHEN** all exemplar data files of a series share the constrained metadata across vendors
- **THEN** the series is grouped by the first grouping tag only (e.g. `Manufacturer`)

#### Scenario: Model-specific parameters
- **WHEN** grouping by `Manufacturer` fails because two Siemens models use different `EchoTime`, but grouping by `Manufacturer` and `ManufacturersModelName` succeeds
- **THEN** the series is grouped by `[Manufacturer, ManufacturersModelName]`

#### Scenario: No grouping works
- **WHEN** no grouping, including the finest allowed, yields consistent schemas
- **THEN** init reports the series as failed, with the last validation mismatch encountered

### Requirement: Optional finer grouping levels
Unique-instance tags (e.g. `DeviceSerialNumber`) SHALL only be appended to the grouping tags when scanner-specific grouping is requested, and version tags (e.g. `SoftwareVersions`) only when version-specific grouping is requested.

#### Scenario: Default grouping excludes serial number
- **WHEN** init runs without `--scanner-specific`
- **THEN** no series is grouped by `DeviceSerialNumber`

#### Scenario: Version-specific grouping
- **WHEN** init runs with `--version-specific` and a series differs between software versions only
- **THEN** that series may be grouped by tags including `SoftwareVersions`

### Requirement: Instrument key
The instrument key of a data file SHALL be the values of the series' instrument tags taken from its own sidecar, joined with `-` in tag order.

#### Scenario: Key composition
- **WHEN** instrument tags are `[Manufacturer, ManufacturersModelName]` and metadata has `Siemens` and `Prisma`
- **THEN** the instrument key is `Siemens-Prisma`

### Requirement: Missing instrument tag
A data file lacking one of its series' instrument tags SHALL produce an explicit error (validation) or warning excluding the file from exemplars (init), naming the file and the missing tag; it SHALL NOT be silently assigned a placeholder value.

#### Scenario: Validation of file lacking tag
- **WHEN** a validated data file's metadata has no `Manufacturer` and the series is grouped by `Manufacturer`
- **THEN** a validation error names the file and the missing `Manufacturer` tag

### Requirement: Session context
Metadata of acquisitions SHALL be checked per series only; the session context SHALL be used only to evaluate the `optional` rule of a series absent from the session. A field referenced by such a rule SHALL take the value found in the own sidecars of the session's acquisitions; fields not referenced by the rule SHALL NOT be compared across acquisitions.

#### Scenario: Context from multiple files
- **WHEN** a session's T1w and bold data files both have `Manufacturer` = `Siemens` and `ManufacturersModelName` = `Prisma`, and an absent series' rule references both fields
- **THEN** the rule is evaluated with `Manufacturer` = `Siemens` and `ManufacturersModelName` = `Prisma`

#### Scenario: Tag absent from all files
- **WHEN** no data file in the session has `StationName` and an absent series' rule references `StationName`
- **THEN** the rule cannot be evaluated because `StationName` is missing from the session context

#### Scenario: Unreferenced fields may differ
- **WHEN** a session's T1w has `ReceiveCoilName` = `HeadNeck_64` and its spine acquisition has `ReceiveCoilName` = `Spine_32`, and no absent series' rule references `ReceiveCoilName`
- **THEN** no error is reported about `ReceiveCoilName`

### Requirement: Ambiguous rule value
If a field referenced by the `optional` rule of an absent series has several distinct values in the own sidecars of the session's acquisitions, validation SHALL report an error naming the series, the field, and the conflicting values with their files.

#### Scenario: Two scanners in one session
- **WHEN** a session's T1w has `ManufacturersModelName` = `Prisma`, its bold has `ManufacturersModelName` = `Skyra`, and the rule of an absent series references `ManufacturersModelName`
- **THEN** a validation error reports the ambiguous `ManufacturersModelName` listing both values and files
