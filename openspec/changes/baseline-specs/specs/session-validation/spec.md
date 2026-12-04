# Spec Delta

## Purpose

Defines how forBIDS checks a subject/session against the protocol schema: that required series are present with an allowed number of runs, that each data file's metadata complies with its series schema, and that no unplanned data files exist.

## ADDED Requirements

### Requirement: Data files are the unit of validation
Validation SHALL check data files using their effective metadata, obtained by applying the BIDS inheritance principle across all applicable sidecars.

#### Scenario: Inherited value violates protocol
- **WHEN** a dataset-level sidecar sets `RepetitionTime` to 2.5 while the protocol requires 2.0, and the session-level data file has no override
- **THEN** a metadata error on `RepetitionTime` is reported for that data file

#### Scenario: Session-level override
- **WHEN** a dataset-level sidecar sets `RepetitionTime` to 2.5 but the data file's own sidecar sets it to 2.0 as required
- **THEN** no error is reported on `RepetitionTime`

### Requirement: Applicable series schemas
For a validated session, validation SHALL apply every session-factored series schema and, if the schema is session-specific, the series schemas of that session label.

#### Scenario: Session-specific protocol
- **WHEN** the protocol is session-specific and session `2` is validated
- **THEN** only series schemas for `ses-2` are applied

### Requirement: Series presence
A series absent from a session SHALL be reported as a missing-series error unless its `optional` rule evaluates to true against the session context.

#### Scenario: Required series missing
- **WHEN** a series with `optional: false` has no data file in the session
- **THEN** an error reports the expected path of the missing series

#### Scenario: Conditionally optional series missing
- **WHEN** a series with `optional: "Manufacturer == 'GE'"` is missing from a session whose context has `Manufacturer` = `GE`
- **THEN** no error is reported and the absence is logged at info level

#### Scenario: Optional rule cannot be evaluated
- **WHEN** the series is missing and its rule references a tag absent from the session context
- **THEN** an error reports that the rule cannot be evaluated, naming the series and the tag

### Requirement: Run counts
When a series is present in a session, validation SHALL report an error if its number of data files is below `min_runs` or above `max_runs`.

#### Scenario: Too many runs
- **WHEN** `max_runs` is 2 and the session has 3 runs of the series
- **THEN** an error reports that at most 2 runs were expected and 3 were found

#### Scenario: Absent series not counted
- **WHEN** `min_runs` is 1 and the series is absent but optional for the session
- **THEN** no run-count error is reported

### Requirement: Metadata compliance
Each data file of a series SHALL be validated against the series schema alternative matching its instrument key, and every constraint violation SHALL be reported with the file path and the metadata field path.

#### Scenario: Parameter deviation
- **WHEN** a T1w data file has `FlipAngle` 9 while the protocol requires 8 for its instrument
- **THEN** an error is reported on `FlipAngle` for that file

#### Scenario: Unknown instrument
- **WHEN** a data file's instrument key has no alternative in its series schema
- **THEN** an error reports that no schema exists for that instrument

#### Scenario: Required field missing
- **WHEN** a constrained field is absent from a data file's effective metadata
- **THEN** an error reports the missing field for that file

### Requirement: Unexpected data files
Every data file of a supported datatype in the validated session SHALL belong to a series of the protocol schema; any other data file SHALL be reported as unexpected.

#### Scenario: Unplanned acquisition
- **WHEN** a session contains `acq-test_T2w.nii.gz` and the protocol has no such series
- **THEN** an error reports the unexpected data file

#### Scenario: Unsupported datatype ignored
- **WHEN** a session contains `eeg` data and EEG is not a supported modality
- **THEN** the EEG data files are not reported as unexpected, and a warning names the unsupported datatype

### Requirement: Companion files not checked
Validation SHALL NOT check presence or content of non-JSON companion files (e.g. `events.tsv`, `bval`, `bvec`, `channels.tsv`, physiological recordings).

#### Scenario: Missing events file
- **WHEN** a task bold run has no `events.tsv`
- **THEN** forBIDS reports no error about it

### Requirement: Complete error reporting
Validation SHALL report all errors found in the selected subjects/sessions rather than stopping at the first, and SHALL declare the dataset compliant only if no error was found.

#### Scenario: Multiple errors
- **WHEN** a session has one missing series and two metadata deviations
- **THEN** all three errors are reported and the session is declared non-compliant
