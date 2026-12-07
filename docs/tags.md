# Tag configuration

`forbids init` derives constraints from exemplar data using a per-modality tag configuration shipped in
`src/forbids/config/<modality>_tags.json` (currently `mri_tags.json`, `eeg_tags.json`, `meg_tags.json`, `ieeg_tags.json` and `pet_tags.json`; the EEG, MEG, iEEG and PET configurations are initial drafts to be tuned with real data). A BIDS datatype is supported when the BIDS
schema maps it to a modality that has such a configuration.

## Instrument tags

The `instrument` block of the configuration says which metadata fields identify the scanner:

| key | role | MRI examples |
|---|---|---|
| `grouping_tags` | added cumulatively, in order, from coarsest to finest: `init` selects the first grouping for which one schema per group validates all its exemplars | `Manufacturer`, `ManufacturersModelName`, `ReceiveCoilName` |
| `uid_tags` | identify a scanner instance, used with `--scanner-specific` | `DeviceSerialNumber` |
| `version_tags` | identify the software version, used with `--version-specific` | `SoftwareVersions` |
| `other_tags` | informative fields | `StationName` |

The values of the tags composing the instrument are joined with `-` into the `__instrument__` property
(e.g. `Siemens-Prisma`) of each series schema.

## Constrained properties

The `properties` block lists the sidecar fields that are constrained, and how each constraint is derived from the
exemplar values:

| operator | constraint |
|---|---|
| `=` | exact value |
| `*` | same type only |
| `~=<tol>` | numeric, within the tolerance (e.g. `~=.5` for `ImagingFrequency`) |
| `r<regex>` | value matches the pattern |

Fields absent from the exemplars are not constrained.

## Relaxing a constraint

`forbids init` fixes exemplar values: `RepetitionTime`, `EchoTime` or `CoilString` are expected not to vary
once set on a scanner. When variation is legitimate, edit the generated schema by hand, e.g. replace
`{"const": 0.00475}` with `{"type": "number", "minimum": 0.0047, "maximum": 0.0048}`, or with
`{"type": "string"}` for a coil string set by automated coil selection.
