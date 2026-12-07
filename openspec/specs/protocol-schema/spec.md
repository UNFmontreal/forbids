# protocol-schema Specification

## Purpose

Defines the on-disk protocol schema stored in a dataset's `.forbids/` folder: its layout, the per-series schema file format, and the rule language used to express conditional series presence. It is the contract between `init`, `validate` and users who edit it by hand.

## Requirements

### Requirement: Schema folder layout
The protocol schema SHALL be stored in a `.forbids/` folder at the BIDS dataset root, mirroring BIDS paths with subject label `ref`: one series schema file per series, at the path BIDS would give that series' sidecar (without `run` entity, and without `session` entity unless the schema is session-specific).

#### Scenario: Session-factored series
- **WHEN** a dataset contains `sub-01/ses-1/anat/sub-01_ses-1_T1w.nii.gz` and the schema factors sessions
- **THEN** its series schema is stored at `.forbids/sub-ref/anat/sub-ref_T1w.json`

#### Scenario: Session-specific series
- **WHEN** the schema is session-specific
- **THEN** the series schema is stored at `.forbids/sub-ref/ses-1/anat/sub-ref_ses-1_T1w.json`

### Requirement: Series schema is a JSON Schema
Each series schema file SHALL be a valid plain JSON Schema (draft 2020-12, no vendor-specific keywords) constraining the metadata (own sidecars) of the series' data files, allowing metadata fields not constrained by the schema.

#### Scenario: Standard tooling
- **WHEN** a series schema file is checked by any draft 2020-12 compliant JSON Schema validator
- **THEN** it is accepted as a valid schema

#### Scenario: Unconstrained field
- **WHEN** a data file's metadata contains a field not mentioned in the series schema
- **THEN** that field does not cause a validation error

#### Scenario: Invalid schema file
- **WHEN** a series schema file is not a valid JSON Schema
- **THEN** loading the protocol schema fails with an error naming the file, before any session is validated

### Requirement: Instrument variants
A series schema SHALL key per-instrument variants on a synthetic `__instrument__` property holding the instrument key (the series' instrument tag values joined with `-`, in `bids` block order): an enumeration of known keys, plus one variant schema conditionally applied when `__instrument__` equals its key.

#### Scenario: Multi-vendor series
- **WHEN** a series was acquired on Siemens and GE scanners and grouped by `Manufacturer`
- **THEN** the series schema enumerates `Siemens` and `GE` for `__instrument__` and contains one conditional variant for each

#### Scenario: No variant for instrument
- **WHEN** a data file's instrument key is not among the enumerated keys
- **THEN** validation reports a single error on `__instrument__` stating the key is not one of the known instruments

### Requirement: Per-field error reporting
Validating a data file against a series schema SHALL apply only the variant matching its instrument key, and SHALL yield one error per violated constraint, located at the deviating metadata field path, without errors from other instruments' variants.

#### Scenario: Single deviation in multi-vendor series
- **WHEN** a Siemens data file has `EchoTime` 0.031 while the Siemens variant requires 0.03, and a GE variant also exists
- **THEN** exactly one error is reported, located at `EchoTime`, stating 0.03 was expected

#### Scenario: Nested deviation
- **WHEN** a data file's `global.const.Rows` deviates from its variant
- **THEN** the error is located at `global.const.Rows`

### Requirement: Field names preserved
Metadata field names SHALL appear in series schemas exactly as in BIDS sidecars, without renaming.

#### Scenario: Field named like a programming keyword
- **WHEN** a sidecar contains a field `global`
- **THEN** the series schema constrains it under the name `global`

### Requirement: BIDS block
Each series schema SHALL contain a top-level `bids` object holding series-level constraints: `instrument_tags` (ordered list of tags composing the instrument key), `optional` (presence rule), `min_runs` and `max_runs` (integers).

#### Scenario: Complete BIDS block
- **WHEN** a series schema is generated
- **THEN** its `bids` object contains `instrument_tags`, `optional`, `min_runs` and `max_runs`

#### Scenario: Hand-edited constraints
- **WHEN** a user edits `optional`, `min_runs` or `max_runs` in a series schema file
- **THEN** subsequent validations apply the edited values

### Requirement: Optional rule values
The `optional` field SHALL be `true` (series may always be absent), `false` (series must always be present) or a rule expression string evaluated against the session context; the series may be absent from a session if and only if the rule evaluates to true.

#### Scenario: Always optional
- **WHEN** `optional` is `true`
- **THEN** the series may be absent from any session

#### Scenario: Always required
- **WHEN** `optional` is `false`
- **THEN** the series must be present in every validated session

#### Scenario: Conditional optional
- **WHEN** `optional` is `"Manufacturer == 'GE'"` and the session context has `Manufacturer` = `Siemens`
- **THEN** the series must be present in that session

### Requirement: Rule expression grammar
A rule expression SHALL support: comparisons of a metadata field with a string or number literal using `==`, `!=`, `<`, `<=`, `>`, `>=`; membership `Tag in [literal, ...]`; boolean `and`, `or`, `not`; parentheses; and literals `true`/`false`. Identifiers SHALL name metadata fields, resolved from the session context.

#### Scenario: Compound rule
- **WHEN** the rule is `Manufacturer in ['GE', 'Philips'] and MagneticFieldStrength < 3` and the context has `Manufacturer` = `GE`, `MagneticFieldStrength` = 1.5
- **THEN** the rule evaluates to true

#### Scenario: Grouped alternatives
- **WHEN** the rule is `(Manufacturer == 'GE') or (Manufacturer == 'Philips' and ManufacturersModelName == 'Ingenia')` and the context is Philips Achieva
- **THEN** the rule evaluates to false

### Requirement: Rule expressions are sandboxed
Rule evaluation SHALL NOT allow function calls, attribute access, indexing beyond membership lists, assignment, or access to any name other than metadata fields resolved from the session context.

#### Scenario: Function call rejected
- **WHEN** a rule contains `__import__('os').system('ls')`
- **THEN** the rule is rejected as invalid and nothing is executed

### Requirement: Rules validated at load time
All rule expressions SHALL be parsed and checked against the grammar when the protocol schema is loaded; an invalid rule SHALL be reported as a schema error naming the series schema file, and no session SHALL be validated.

#### Scenario: Syntax error in rule
- **WHEN** a series schema has `"optional": "Manufacturer = 'GE'"`
- **THEN** loading fails with a schema error naming that file and the invalid rule, before validation starts

### Requirement: Missing tag in rule evaluation
When a rule references a tag absent from the session context, evaluation SHALL fail and produce a validation error naming the series and the missing tag, instead of defaulting to true or false.

#### Scenario: Tag missing from context
- **WHEN** the rule is `StationName == 'MRC35049'` and no data file in the session has `StationName`
- **THEN** a validation error reports that the optional rule for the series cannot be evaluated because `StationName` is missing
