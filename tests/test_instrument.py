from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from forbids.instrument import MissingTagError, instrument_key, resolve


@dataclass
class Acq:
    relpath: str
    metadata: dict[str, Any] | None


T1W = Acq("sub-01/anat/sub-01_T1w.nii.gz", {"Manufacturer": "Siemens", "ReceiveCoilName": "HeadNeck_64", "B0": 3})
SPINE = Acq("sub-01/anat/sub-01_T2w.nii.gz", {"Manufacturer": "Siemens", "ReceiveCoilName": "Spine_32", "B0": 3})
NO_SIDECAR = Acq("sub-01/func/sub-01_task-rest_bold.nii.gz", None)


def test_instrument_key_numeric_values():
    assert (
        instrument_key(
            {"Manufacturer": "Siemens", "MagneticFieldStrength": 3}, ["Manufacturer", "MagneticFieldStrength"]
        )
        == "Siemens-3"
    )
    assert instrument_key({"MagneticFieldStrength": 1.5}, ["MagneticFieldStrength"]) == "1.5"


def test_instrument_key_missing_tag():
    with pytest.raises(MissingTagError) as excinfo:
        instrument_key({"Manufacturer": "Siemens"}, ["Manufacturer", "ManufacturersModelName"])
    assert excinfo.value.tags == ["ManufacturersModelName"]
    assert "ManufacturersModelName" in str(excinfo.value)


def test_resolve_single_value():
    resolution = resolve(["Manufacturer", "B0"], [T1W, SPINE, NO_SIDECAR])
    assert resolution.values == {"Manufacturer": "Siemens", "B0": 3}
    assert resolution.complete


def test_resolve_absent_field():
    resolution = resolve(["StationName"], [T1W, SPINE])
    assert resolution.missing == ["StationName"]
    assert not resolution.complete


def test_resolve_ambiguous_field():
    resolution = resolve(["ReceiveCoilName"], [T1W, SPINE])
    assert resolution.ambiguous == {"ReceiveCoilName": {"HeadNeck_64": [T1W.relpath], "Spine_32": [SPINE.relpath]}}


def test_unreferenced_fields_not_compared():
    resolution = resolve(["Manufacturer"], [T1W, SPINE])  # coils differ but are not referenced
    assert resolution.complete and resolution.values == {"Manufacturer": "Siemens"}
