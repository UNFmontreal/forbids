# ![forBIDS logo](docs/static/forbids_logo.png) forBIDS: a protocol compliance check

forBIDS aims to be a tool for BIDS that forbids deviation from a established acquisition protocol.

It is meant to be ran continuously on session newly converted to BIDS, as a validation before being merged into a dataset.

It aims to check that all planned sequences have been acquired (allowing optional ones), and check that a configured set of sequence parameters match expected values.
It is designed for multi-centric/multi-vendor studies: the sequence parameters constraint can be set conditional to Manufacturer/Model/Instrument/SoftwareVersion.


## usage

<!-- README usage: validated by tests/test_readme.py -->
```
forbids init [-h] [--session-specific] [--scanner-specific] [--version-specific] bids_path
forbids validate [-h] [--participant-label LABEL [LABEL ...]] [--session-label LABEL [LABEL ...]] bids_path
```

- `forbids init <bids_path>`: generate the protocol schema in `<bids_path>/.forbids/` (a BIDS-like structure with one series schema per series) from exemplar data, e.g. pilot sessions from each scanner.
  - `--session-specific`: one schema per session, when sessions follow different protocols (default: schemas shared across sessions);
  - `--scanner-specific`: allow schemas specific to a scanner instance (the modality's `uid_tags`, e.g. `DeviceSerialNumber` for MRI);
  - `--version-specific`: allow schemas specific to the scanner software version (`version_tags`, e.g. `SoftwareVersions`).

  Each series that cannot be modeled is reported; the command exits with a non-zero status if any series failed.
- `forbids validate <bids_path> --participant-label <sub> [--session-label <ses>]`: validate the subject(s)/session(s) against the schema in `.forbids/`, checking the metadata of each acquisition and missing or unexpected series. Without `--session-label`, all sessions are validated. The command exits with a non-zero status if any error is found.

Each error is reported on one line with its kind (`metadata`, `instrument`, `missing`, `unexpected`, `runs`, `sidecar`, `rule`), the file or expected path, the metadata field when applicable, and a message, e.g.:

```
ERROR    metadata sub-01/ses-2/anat/sub-01_ses-2_T1w.nii.gz RepetitionTime: 2.3 was expected (found 2.5)
```

Set the `DEBUG` environment variable for verbose logging with source locations.

## series schema format

`.forbids/` mirrors BIDS paths with subject label `ref`, one file per series (runs and, by default, sessions factored), e.g. `.forbids/sub-ref/anat/sub-ref_T1w.json`.

Each file is a plain [JSON Schema](https://json-schema.org/draft/2020-12) (draft 2020-12) applied to the metadata of the series' files, with:

- a synthetic `__instrument__` property: the values of the series' instrument tags joined with `-` (e.g. `Siemens-Prisma`), restricted to the known instruments;
- one variant per instrument, applied only when `__instrument__` matches (`allOf` of `if`/`then`), so each deviation is reported on its own field;
- a top-level `bids` block with series-level constraints (ignored by JSON Schema validators).

<!-- README example: validated by tests/test_readme.py -->
```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "properties": {"__instrument__": {"enum": ["GE", "Siemens"]}},
  "required": ["__instrument__"],
  "allOf": [
    {
      "if": {"properties": {"__instrument__": {"const": "Siemens"}}, "required": ["__instrument__"]},
      "then": {
        "type": "object",
        "properties": {
          "EchoTime": {"const": 0.00298},
          "ImagingFrequency": {"type": "number", "minimum": 122.75, "maximum": 123.75},
          "SeriesDescription": {"type": "string"}
        },
        "required": ["EchoTime", "ImagingFrequency", "SeriesDescription"]
      }
    },
    {
      "if": {"properties": {"__instrument__": {"const": "GE"}}, "required": ["__instrument__"]},
      "then": {
        "type": "object",
        "properties": {"EchoTime": {"const": 0.0025}},
        "required": ["EchoTime"]
      }
    }
  ],
  "bids": {
    "instrument_tags": ["Manufacturer"],
    "optional": "Manufacturer == 'GE'",
    "min_runs": 1,
    "max_runs": 1
  }
}
```

Constraints are derived from exemplar data using the per-modality tag configuration (`src/forbids/config/<modality>_tags.json`): `=` exact value, `*` same type, `~=<tol>` numeric tolerance, `r<regex>` pattern.

`forbids init` fixes the exemplar values (e.g. `RepetitionTime`, `EchoTime`, `CoilString` are expected not to vary once set on a scanner). A constraint can be relaxed by hand in the schema when variation is legitimate, e.g. replacing `{"const": 0.00475}` with `{"type": "number", "minimum": 0.0047, "maximum": 0.0048}`, or with `{"type": "string"}` for a coil string set by automated coil selection.

The `bids` block holds `instrument_tags` (tags composing `__instrument__`), `optional` (see below), and `min_runs`/`max_runs` (number of runs when the series is present). It can be edited by hand. `forbids init` overwrites existing schemas: run it on a dedicated dataset branch and review the diff.

Schemas generated by forbids versions using the previous OpenAPI `oneOf`/`discriminator` format are not supported: regenerate them with `forbids init`.

## optional series rules

Each series is required unless its `optional` rule says it may be absent from a session:

- `true`: the series may always be absent; `false`: it must always be present;
- an expression evaluated, when the series is absent, against the metadata of the session's other acquisitions (their own sidecars). Only the fields named in the rule are looked up.

<!-- README rules: validated by tests/test_readme.py -->
| rule | GE 1.5T session | Siemens 3T session |
|---|---|---|
| `Manufacturer == 'GE'` | may be absent | required |
| `Manufacturer in ['GE', 'Philips'] and MagneticFieldStrength < 3` | may be absent | required |
| `not (Manufacturer == 'Siemens')` | may be absent | required |
| `(Manufacturer == 'Siemens' and MagneticFieldStrength >= 3) or Manufacturer == 'Philips'` | required | may be absent |

Grammar: comparisons of a metadata field with a string or number (`==`, `!=`, `<`, `<=`, `>`, `>=`), membership in a list (`Field in ['a', 'b']`), `and`, `or`, `not`, parentheses, and `true`/`false`. Nothing else is accepted (no function calls, attributes, arithmetic); rules are checked when the protocol is loaded, before any session is validated.

A rule cannot be evaluated, and validation reports an error, when a named field is absent from all the session's acquisitions, or has different values among them (e.g. two scanners in one session).

`forbids init` derives each series' rule from the exemplar data: the rule is true exactly for the instrument groups where some session lacks the series (a warning reports series present in only some sessions of a group, for review).
