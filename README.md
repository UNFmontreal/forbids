# ![forBIDS logo](docs/static/forbids_logo.png) forBIDS: a protocol compliance check

forBIDS aims to be a tool for BIDS that forbids deviation from a established acquisition protocol.

It is meant to be ran continuously on session newly converted to BIDS, as a validation before being merged into a dataset.

It aims to check that all planned sequences have been acquired (allowing optional ones), and check that a configured set of sequence parameters match expected values.
It is designed for multi-centric/multi-vendor studies: the sequence parameters constraint can be set conditional to Manufacturer/Model/Instrument/SoftwareVersion.

## installation

```
pip install forbids
```

## usage

<!-- README usage: validated by tests/test_readme.py -->
```
forbids init [-h] [--session-specific] [--scanner-specific] [--version-specific] bids_path
forbids validate [-h] [--participant-label LABEL [LABEL ...]] [--session-label LABEL [LABEL ...]] bids_path
```

- `forbids init <bids_path>`: generate the protocol schema in `<bids_path>/.forbids/` from exemplar data, e.g. pilot sessions from each scanner. It overwrites existing schemas: run it on a dedicated dataset branch and review the diff.
- `forbids validate <bids_path> --participant-label <sub> [--session-label <ses>]`: validate the subject(s)/session(s) against the schema in `.forbids/`, reporting metadata deviations and missing or unexpected series. It exits with a non-zero status if any error is found.

Each error is reported on one line, e.g.:

```
ERROR    metadata sub-01/ses-2/anat/sub-01_ses-2_T1w.nii.gz RepetitionTime: 2.3 was expected (found 2.5)
```

## documentation

Full documentation is at https://unfmontreal.github.io/forbids/: command options and error kinds, the series schema format, `optional` series rules, tag configuration, and the developer guide.
