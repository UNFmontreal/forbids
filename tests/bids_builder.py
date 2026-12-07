"""Synthetic BIDS dataset builder and metadata presets for tests."""

# pylint: disable=too-many-locals
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Instrument metadata presets
SIEMENS_PRISMA = {
    "Manufacturer": "Siemens",
    "ManufacturersModelName": "Prisma",
    "ReceiveCoilName": "HeadNeck_64",
    "MagneticFieldStrength": 3,
    "DeviceSerialNumber": "11111",
    "SoftwareVersions": "XA30",
}
SIEMENS_SKYRA = {
    "Manufacturer": "Siemens",
    "ManufacturersModelName": "Skyra",
    "ReceiveCoilName": "HeadNeck_64",
    "MagneticFieldStrength": 3,
    "DeviceSerialNumber": "22222",
    "SoftwareVersions": "VE11C",
}
GE_PREMIER = {
    "Manufacturer": "GE",
    "ManufacturersModelName": "Premier",
    "ReceiveCoilName": "48HAP",
    "MagneticFieldStrength": 3,
    "DeviceSerialNumber": "33333",
    "SoftwareVersions": "MR30",
}
PHILIPS_INGENIA = {
    "Manufacturer": "Philips",
    "ManufacturersModelName": "Ingenia",
    "ReceiveCoilName": "dS_Head",
    "MagneticFieldStrength": 3,
    "DeviceSerialNumber": "44444",
    "SoftwareVersions": "5.7",
}
PHILIPS_ACHIEVA = dict(PHILIPS_INGENIA, ManufacturersModelName="Achieva", DeviceSerialNumber="55555")

# Acquisition parameter presets (constrained by the MRI tag configuration)
T1W_PARAMS = {
    "EchoTime": 0.00298,
    "RepetitionTime": 2.3,
    "InversionTime": 0.9,
    "FlipAngle": 9,
    "ImageType": ["ORIGINAL", "PRIMARY", "M", "NORM"],
    "ImagingFrequency": 123.25,
    "SeriesDescription": "T1w_mprage",
    "ProtocolName": "T1w_mprage",
}
BOLD_PARAMS = {
    "EchoTime": 0.03,
    "RepetitionTime": 2.0,
    "FlipAngle": 70,
    "ImageType": ["ORIGINAL", "PRIMARY", "M", "NORM", "MOSAIC"],
    "ImagingFrequency": 123.25,
    "SeriesDescription": "rest_bold",
    "ProtocolName": "rest_bold",
}
DWI_PARAMS = {
    "EchoTime": 0.089,
    "RepetitionTime": 3.2,
    "FlipAngle": 90,
    "ImageType": ["ORIGINAL", "PRIMARY", "DIFFUSION", "NONE"],
    "ImagingFrequency": 123.25,
    "SeriesDescription": "dwi",
    "ProtocolName": "dwi",
}

DATATYPE_EXTENSIONS = {"eeg": ".edf", "meg": ".fif", "ieeg": ".edf", "pet": ".nii.gz", "nirs": ".snirf"}


def bids_path(
    subject: str,
    session: str | None,
    datatype: str,
    suffix: str,
    extension: str | None = None,
    **entities: str,
) -> str:
    """Relative BIDS path of a file; entities are emitted in the given order (keep BIDS order)."""
    extension = extension or DATATYPE_EXTENSIONS.get(datatype, ".nii.gz")
    parts = [f"sub-{subject}"] + ([f"ses-{session}"] if session else [])
    parts += [f"{k}-{v}" for k, v in entities.items()]
    name = "_".join(parts + [suffix]) + extension
    folder = [f"sub-{subject}"] + ([f"ses-{session}"] if session else []) + [datatype]
    return "/".join(folder + [name])


def make_bids(
    root: Path,
    data: dict[str, dict[str, Any] | None],
    sidecars: dict[str, dict[str, Any]] | None = None,
    extra_files: dict[str, str] | None = None,
) -> Path:
    """Write a minimal BIDS dataset.

    data: relative data file path -> metadata of its own sidecar (None: no own sidecar).
          Data files are written empty; pybids indexes them without reading content.
    sidecars: relative path -> content of additional sidecars at any level (inheritance).
    extra_files: relative path -> raw text content (companion files, etc).
    """
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "dataset_description.json").write_text(
        json.dumps({"Name": "forbids synthetic", "BIDSVersion": "1.9.0", "DatasetType": "raw"})
    )
    for rel, metadata in data.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        if metadata is not None:
            stem = path.name.split(".")[0]
            (path.parent / f"{stem}.json").write_text(json.dumps(metadata))
    for rel, metadata in (sidecars or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(metadata))
    for rel, content in (extra_files or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return root


def series_data(
    subjects_instruments: dict[tuple[str, str | None], dict[str, Any]],
    series: dict[tuple[str, str], dict[str, Any]],
    runs: dict[tuple[str, str | None, str], int] | None = None,
    skip: set[tuple[str, str | None, str]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Expand (subject, session) -> instrument and (datatype, suffix[_entities]) -> params into `data`.

    series keys are (datatype, name) where name is e.g. "T1w" or "task-rest_bold".
    runs: (subject, session, name) -> number of runs (adds run entity when > 1).
    skip: (subject, session, name) combinations to omit.
    """
    data = {}
    runs = runs or {}
    skip = skip or set()
    for (sub, ses), instrument in subjects_instruments.items():
        for (datatype, name), params in series.items():
            if (sub, ses, name) in skip:
                continue
            *ents, suffix = name.split("_")
            entities = dict(e.split("-", 1) for e in ents)
            n_runs = runs.get((sub, ses, name), 1)
            for run in range(1, n_runs + 1):
                run_ent = {"run": str(run)} if n_runs > 1 else {}
                data[bids_path(sub, ses, datatype, suffix, **entities, **run_ent)] = dict(params, **instrument)
    return data


EEG_PARAMS = {
    "SamplingFrequency": 512,
    "PowerLineFrequency": 60,
    "EEGReference": "CMS",
    "SoftwareFilters": "n/a",
    "EEGChannelCount": 64,
    "TaskName": "rest",
}
BIOSEMI = {
    "Manufacturer": "Biosemi",
    "ManufacturersModelName": "ActiveTwo",
    "CapManufacturer": "EasyCap",
    "CapManufacturersModelName": "M10",
}
PET_PARAMS = {
    "Units": "Bq/mL",
    "AcquisitionMode": "list-mode",
    "ReconMethodName": "OSEM",
    "TracerName": "PIB",
    "TracerRadionuclide": "C11",
    "ModeOfAdministration": "bolus",
    "InjectedRadioactivity": 300,
}
SIEMENS_PET = {"Manufacturer": "Siemens", "ManufacturersModelName": "HRRT"}
