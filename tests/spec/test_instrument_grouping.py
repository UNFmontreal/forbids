"""Conformance tests for openspec capability `instrument-grouping`."""

from __future__ import annotations

import pytest
from adapter import read_series_schema, run_init, run_validate, schema_files
from bids_builder import (BOLD_PARAMS, DWI_PARAMS, GE_PREMIER, SIEMENS_PRISMA,
                          SIEMENS_SKYRA, T1W_PARAMS, make_bids, series_data)
from helpers import BOLD_SCHEMA, DWI_SCHEMA, T1W_SCHEMA, write_protocol

# --- Requirement: Coarse-to-fine grouping ------------------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash; #13 multi-instrument grouping")
def test_single_vendor_protocol(bids_builder):
    root = bids_builder(
        series_data(
            {("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_SKYRA, ("03", None): GE_PREMIER},
            {("anat", "T1w"): T1W_PARAMS},
        )
    )
    assert run_init(root).success
    assert read_series_schema(root, T1W_SCHEMA)["bids"]["instrument_tags"] == ["Manufacturer"]


@pytest.mark.xfail(strict=True, reason="#11 init crash; #13 multi-instrument grouping")
def test_model_specific_parameters(bids_builder):
    data = series_data({("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("03", None): SIEMENS_SKYRA}, {("anat", "T1w"): dict(T1W_PARAMS, EchoTime=0.0025)}))
    root = bids_builder(data)
    assert run_init(root).success
    tags = read_series_schema(root, T1W_SCHEMA)["bids"]["instrument_tags"]
    assert tags == ["Manufacturer", "ManufacturersModelName"]


@pytest.mark.xfail(strict=True, reason="#11 init crash")
def test_no_grouping_works(bids_builder):
    data = series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("02", None): SIEMENS_PRISMA}, {("anat", "T1w"): dict(T1W_PARAMS, FlipAngle=8)}))
    root = bids_builder(data)
    result = run_init(root)
    assert not result.success
    assert schema_files(root) == []
    errors = " ".join(result.messages())
    assert "T1w" in errors
    assert "FlipAngle" in errors


# --- Requirement: Optional finer grouping levels -----------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash")
def test_default_grouping_excludes_serial_number(bids_builder):
    other_unit = dict(SIEMENS_PRISMA, DeviceSerialNumber="99999")
    data = series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("02", None): other_unit}, {("anat", "T1w"): dict(T1W_PARAMS, EchoTime=0.0025)}))
    root = bids_builder(data)
    assert not run_init(root).success  # would need the serial number to group
    for relpath in schema_files(root):
        assert "DeviceSerialNumber" not in read_series_schema(root, relpath)["bids"]["instrument_tags"]


@pytest.mark.xfail(strict=True, reason="#11 init crash; #13 multi-instrument grouping")
def test_version_specific_grouping(bids_builder):
    upgraded = dict(SIEMENS_PRISMA, SoftwareVersions="XA50")
    data = series_data({("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("03", None): upgraded}, {("anat", "T1w"): dict(T1W_PARAMS, EchoTime=0.0025)}))
    root = bids_builder(data)
    assert run_init(root, version_specific=True).success
    assert "SoftwareVersions" in read_series_schema(root, T1W_SCHEMA)["bids"]["instrument_tags"]


# --- Requirement: Instrument key ---------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash; #13 multi-instrument grouping; #10 schema format")
def test_key_composition(bids_builder):
    data = series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("02", None): SIEMENS_SKYRA}, {("anat", "T1w"): dict(T1W_PARAMS, EchoTime=0.0025)}))
    root = bids_builder(data)
    assert run_init(root).success
    keys = read_series_schema(root, T1W_SCHEMA)["properties"]["__instrument__"]["enum"]
    assert sorted(keys) == ["Siemens-Prisma", "Siemens-Skyra"]


# --- Requirement: Missing instrument tag -------------------------------------------


@pytest.mark.xfail(strict=True, reason="#8 missing tag replaced by 'unknown'; #6 session instrument lookup")
def test_validation_of_file_lacking_tag(bids_builder):
    no_manufacturer = {k: v for k, v in SIEMENS_PRISMA.items() if k != "Manufacturer"}
    root = bids_builder(series_data({("01", None): no_manufacturer}, {("anat", "T1w"): T1W_PARAMS}))
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert result.load_error is None
    assert len(result.issues) == 1
    issue = result.issues[0]
    assert "sub-01_T1w" in (issue.file or "")
    assert "Manufacturer" in issue.message


# --- Requirement: Session context --------------------------------------------------


def _session_with_missing_dwi(root, instruments_by_series, rule, tags=("Manufacturer", "ManufacturersModelName")):
    """Session with T1w and bold (instruments given per series) and no dwi, whose `optional` is `rule`."""
    data = {}
    for (datatype, name), (params, instrument) in instruments_by_series.items():
        data.update(series_data({("01", None): instrument}, {(datatype, name): params}))
    make_bids(root, data)
    t1w_inst = instruments_by_series[("anat", "T1w")][1]
    bold_inst = instruments_by_series[("func", "task-rest_bold")][1]
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [t1w_inst], instrument_tags=tags)
    write_protocol(
        root,
        BOLD_SCHEMA,
        BOLD_PARAMS,
        [bold_inst] if bold_inst == t1w_inst else [t1w_inst, bold_inst],
        instrument_tags=tags,
    )
    write_protocol(root, DWI_SCHEMA, DWI_PARAMS, [SIEMENS_PRISMA], instrument_tags=tags, optional=rule)
    return run_validate(root, "01")


@pytest.mark.xfail(
    strict=True, reason="#5 optional rules not evaluated; #6 session context; #4 run counts on absent series"
)
def test_context_from_multiple_files(tmp_path):
    series = {("anat", "T1w"): (T1W_PARAMS, SIEMENS_PRISMA), ("func", "task-rest_bold"): (BOLD_PARAMS, SIEMENS_PRISMA)}
    matching = "Manufacturer == 'Siemens' and ManufacturersModelName == 'Prisma'"
    assert _session_with_missing_dwi(tmp_path / "a", series, matching).compliant
    other = "Manufacturer == 'Siemens' and ManufacturersModelName == 'Skyra'"
    assert [i.kind for i in _session_with_missing_dwi(tmp_path / "b", series, other).issues] == ["missing"]


@pytest.mark.xfail(
    strict=True, reason="#5 optional rules not evaluated; #6 session context; #4 run counts on absent series"
)
def test_tag_absent_from_all_files(tmp_path):
    no_coil = {k: v for k, v in SIEMENS_PRISMA.items() if k != "ReceiveCoilName"}
    series = {("anat", "T1w"): (T1W_PARAMS, no_coil), ("func", "task-rest_bold"): (BOLD_PARAMS, no_coil)}
    result = _session_with_missing_dwi(tmp_path / "ds", series, "ReceiveCoilName == 'HeadNeck_64'")
    assert [i.kind for i in result.issues] == ["rule"]
    assert "ReceiveCoilName" in result.issues[0].message


# --- Requirement: Inconsistent session instrument -----------------------------------


@pytest.mark.xfail(strict=True, reason="#6 session instrument taken from first value, conflicts not reported")
def test_two_scanners_in_one_session(tmp_path):
    series = {("anat", "T1w"): (T1W_PARAMS, SIEMENS_PRISMA), ("func", "task-rest_bold"): (BOLD_PARAMS, SIEMENS_SKYRA)}
    result = _session_with_missing_dwi(tmp_path / "ds", series, True)
    conflicts = result.of_kind("conflict")
    assert len(conflicts) == 1
    assert "ManufacturersModelName" in conflicts[0].message
    assert "sub-01_T1w" in conflicts[0].message and "sub-01_task-rest_bold" in conflicts[0].message
