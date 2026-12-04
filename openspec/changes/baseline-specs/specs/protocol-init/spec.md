# Spec Delta

## Purpose

Defines how `init` learns a protocol schema from exemplar BIDS data: identifying series, deriving per-instrument metadata constraints, presence rules and run-count constraints, and writing them to the `.forbids/` folder.

## ADDED Requirements

### Requirement: Data files are the unit of learning
Init SHALL learn from data files and their effective metadata, obtained by applying the BIDS inheritance principle across all applicable sidecars (dataset, subject, session and file level).

#### Scenario: Inherited metadata
- **WHEN** `RepetitionTime` is defined only in a dataset-level `task-rest_bold.json` and the bold data files have no field-level override
- **THEN** the generated bold series schema constrains `RepetitionTime` with the inherited value

#### Scenario: Data file without own sidecar
- **WHEN** a bold data file has no sidecar at its own level but inherits one from the dataset level
- **THEN** it is included as an exemplar of its series

### Requirement: Series identification
Init SHALL define a series as a unique combination of BIDS entities of data files excluding `subject` and `run`, and also excluding `session` unless session-specific mode is requested. Absence of `acquisition` or `reconstruction` SHALL be treated as a distinct value.

#### Scenario: Runs factored
- **WHEN** a subject has `task-rest_run-1_bold` and `task-rest_run-2_bold`
- **THEN** both belong to the single series `task-rest_bold`

#### Scenario: Reconstruction variants
- **WHEN** data contains `T1w` and `rec-norm_T1w`
- **THEN** they are distinct series

#### Scenario: Session-specific series
- **WHEN** init runs in session-specific mode on data with `ses-1` and `ses-2`
- **THEN** each session's acquisitions form distinct series

### Requirement: Per-instrument exemplar schema
For each instrument group of a series, init SHALL derive the schema from one exemplar data file's metadata using the modality's constraint presets, and SHALL verify that all other data files of the group satisfy it; failure SHALL trigger the next finer grouping.

#### Scenario: Consistent group
- **WHEN** all Siemens T1w data files have identical constrained metadata
- **THEN** a single Siemens alternative is generated for the T1w series

#### Scenario: Inconsistent group
- **WHEN** one Siemens T1w data file has a different `FlipAngle`
- **THEN** init logs the mismatch and tries the next finer grouping

### Requirement: Derived optional rule
Init SHALL derive each series' `optional` rule from presence per instrument group, using the grouping selected for that series: a group is required if every session acquired on it contains the series; otherwise the series may be absent for that group. The rule SHALL be `false` if all groups are required, `true` if none is, else an expression matching exactly the non-required groups.

#### Scenario: Required everywhere
- **WHEN** the series is present in every session of every instrument group
- **THEN** `optional` is `false`

#### Scenario: Never acquired on one vendor
- **WHEN** grouping is `[Manufacturer]`, the series is present in all 20 Siemens sessions and in none of the 15 GE sessions
- **THEN** `optional` is an expression true exactly for `Manufacturer == 'GE'`

#### Scenario: Optional everywhere
- **WHEN** every instrument group has at least one session lacking the series
- **THEN** `optional` is `true`

### Requirement: Partial presence warning
When a series is present in some but not all sessions of an instrument group, init SHALL mark the series optional for that group and log a warning naming the series, the group and the presence ratio, for human review.

#### Scenario: Missing in some sessions
- **WHEN** the series is present in 8 of 12 Philips Ingenia sessions
- **THEN** the series is optional for that group and a warning reports `8/12` for the series and group

### Requirement: Derived run counts
Init SHALL set `min_runs` and `max_runs` to the minimum and maximum number of runs of the series observed across sessions in which the series is present.

#### Scenario: Run counts ignore absent sessions
- **WHEN** the series has 2 runs in some sessions, 3 in others, and is absent in one session
- **THEN** `min_runs` is 2 and `max_runs` is 3

### Requirement: Schema output
Init SHALL write each successfully modeled series schema to its path in the `.forbids/` folder, creating folders as needed and overwriting a previous schema at the same path.

#### Scenario: Re-running init
- **WHEN** init is run again on the same dataset
- **THEN** existing series schema files are replaced with newly generated ones

### Requirement: Init outcome
Init SHALL continue processing remaining series when one fails, and SHALL report overall failure if any series could not be modeled.

#### Scenario: One failing series
- **WHEN** one series out of ten cannot be modeled
- **THEN** schemas for the other nine are written and init reports failure naming the failing series
