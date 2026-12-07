## MODIFIED Requirements

### Requirement: Data files without acquisition metadata ignored
A data file without its own sidecar that belongs to no series of the protocol schema SHALL NOT be reported.

#### Scenario: Manually documented data
- **WHEN** a session contains a data file described only by a dataset-level sidecar and the protocol has no schema for its series
- **THEN** no error is reported for that data file

#### Scenario: Unsupported datatype ignored
- **WHEN** a session contains `nirs` data and NIRS is not a supported modality
- **THEN** the NIRS data files are not reported as unexpected, and a warning names the unsupported datatype
