# cli Specification

## Purpose

Provides the command-line entry point to forBIDS: initializing a protocol schema from exemplar data and validating subjects/sessions against it, with exit codes suitable for unattended (CI) use.

## Requirements

### Requirement: Init command
The CLI SHALL provide an `init <bids_path>` command that generates the protocol schema for the BIDS dataset at `bids_path` into its `.forbids/` folder.

#### Scenario: Successful init
- **WHEN** the user runs `forbids init <bids_path>` on a dataset for which every series can be modeled
- **THEN** the protocol schema is written to `<bids_path>/.forbids/` and the command exits with status 0

#### Scenario: Init with unmodeled series
- **WHEN** at least one series cannot be modeled by any instrument grouping
- **THEN** the command reports each failing series and exits with a non-zero status

### Requirement: Init options
The `init` command SHALL accept `--session-specific` (one schema per session instead of factoring sessions), `--scanner-specific` (allow grouping down to individual scanner instances) and `--version-specific` (allow grouping by instrument software version).

#### Scenario: Session-specific init
- **WHEN** the user runs `forbids init <bids_path> --session-specific` on a multi-session dataset
- **THEN** the generated protocol schema contains distinct series schemas per session label

#### Scenario: Default init factors sessions
- **WHEN** the user runs `forbids init <bids_path>` without `--session-specific`
- **THEN** the generated series schemas are shared across all sessions

### Requirement: Validate command
The CLI SHALL provide a `validate <bids_path>` command accepting `--participant-label <label...>` and optional `--session-label <label...>`, which validates the selected subjects/sessions against the protocol schema in `<bids_path>/.forbids/`.

#### Scenario: Compliant session
- **WHEN** the user runs `forbids validate <bids_path> --participant-label 01 --session-label 1` and the session complies with the protocol
- **THEN** a success message is reported and the command exits with status 0

#### Scenario: Non-compliant session
- **WHEN** validation finds at least one error
- **THEN** every error is reported, a failure summary is printed, and the command exits with a non-zero status

#### Scenario: No session label
- **WHEN** `--session-label` is omitted
- **THEN** all sessions of the selected participants (or the session-less data for single-session datasets) are validated

### Requirement: Error reporting
Each reported validation error SHALL identify the error kind (missing/unexpected file, run count, metadata, rule evaluation), the affected file or expected path, the metadata field path when applicable, and a concise human-readable message.

#### Scenario: Metadata error report
- **WHEN** a data file's `RepetitionTime` does not match the protocol
- **THEN** the report line contains the error kind, the data file's relative path, `RepetitionTime`, and the mismatch message

### Requirement: Unknown command
The CLI SHALL reject an unknown command by printing usage information and exiting with a non-zero status.

#### Scenario: Typo in command
- **WHEN** the user runs `forbids valdiate <bids_path>`
- **THEN** usage information including the valid commands is printed and the exit status is non-zero

### Requirement: Debug logging
The CLI SHALL emit verbose diagnostic logging when the `DEBUG` environment variable is set, and concise logging otherwise.

#### Scenario: Debug enabled
- **WHEN** `DEBUG=1 forbids validate ...` is run
- **THEN** debug-level messages including source locations are logged
