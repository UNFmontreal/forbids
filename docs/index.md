# forBIDS

forBIDS is a protocol compliance check for [BIDS](https://bids.neuroimaging.io) datasets: it **forbids**
deviation from an established acquisition protocol.

It is meant to run continuously on sessions newly converted to BIDS, as a validation before they are merged
into a dataset. It checks that:

- all planned series were acquired (some can be declared optional);
- a configured set of sequence parameters (e.g. `RepetitionTime`, `EchoTime`, `FlipAngle`) match the expected values.

It is designed for multi-centric and multi-vendor studies: constraints are conditional on the instrument
(`Manufacturer`, `ManufacturersModelName`, ... and optionally scanner serial number and software version).

Only the sidecar of each acquisition is checked, as written by the converter; BIDS inheritance is not applied.

```{toctree}
:maxdepth: 2
:caption: Contents

usage
schema
optional-rules
tags
developer
api/index
```

## Indices

- {ref}`genindex`
- {ref}`modindex`
- {ref}`search`
