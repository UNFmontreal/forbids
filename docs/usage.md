# Usage

## Installation

forBIDS requires Python 3.12 or later.

```console
pip install forbids
```

## Workflow

1. Convert pilot sessions from each scanner (and each protocol variant) to BIDS in a dataset.
2. Run `forbids init` to derive the protocol schema from these exemplars. The schema is written in the
   `.forbids/` folder of the dataset. Review it, relax constraints where variation is legitimate, and commit it.
3. Run `forbids validate` on every newly converted session before merging it into the dataset.

## Commands

```console
forbids init [-h] [--session-specific] [--scanner-specific] [--version-specific] bids_path
forbids validate [-h] [--participant-label LABEL [LABEL ...]] [--session-label LABEL [LABEL ...]] bids_path
```

### `forbids init`

Generates the protocol schema in `<bids_path>/.forbids/` (a BIDS-like structure with one series schema per
series) from exemplar data, e.g. pilot sessions from each scanner.

| option | effect |
|---|---|
| `--session-specific` | one schema per session, when sessions follow different protocols (default: schemas shared across sessions) |
| `--scanner-specific` | allow schemas specific to a scanner instance (the modality's `uid_tags`, e.g. `DeviceSerialNumber` for MRI) |
| `--version-specific` | allow schemas specific to the scanner software version (`version_tags`, e.g. `SoftwareVersions`) |

Each series that cannot be modeled is reported, and the command exits with a non-zero status if any series failed.

```{warning}
`forbids init` overwrites existing schemas. Run it on a dedicated dataset branch and review the diff.
```

### `forbids validate`

Validates subjects and sessions against the schema in `.forbids/`, checking the metadata of each acquisition
and looking for missing or unexpected series.

| option | effect |
|---|---|
| `--participant-label LABEL ...` | participant(s) to validate (default: all) |
| `--session-label LABEL ...` | session(s) to validate (default: all sessions, or the session-less data) |

The command exits with a non-zero status if any error is found, so it can gate a merge in CI.

## Reading the report

Each error is reported on one line: its kind, the file or expected path, the metadata field when applicable,
and a message.

```text
ERROR    metadata sub-01/ses-2/anat/sub-01_ses-2_T1w.nii.gz RepetitionTime: 2.3 was expected (found 2.5)
```

| kind | meaning |
|---|---|
| `metadata` | a sidecar value violates the series schema |
| `instrument` | the acquisition's instrument is not one the series schema knows |
| `missing` | a required series is absent from the session |
| `unexpected` | an acquisition with its own sidecar matches no series of the protocol |
| `runs` | the number of runs is outside `min_runs`/`max_runs` |
| `sidecar` | a data file of a planned series has no sidecar of its own |
| `rule` | an `optional` rule could not be evaluated (see {doc}`optional-rules`) |

Set the `DEBUG` environment variable for verbose logging with source locations.
