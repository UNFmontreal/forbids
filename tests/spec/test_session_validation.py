"""Conformance tests for openspec capability `session-validation`."""

from __future__ import annotations

import logging

import pytest
from adapter import run_validate
from bids_builder import (BOLD_PARAMS, DWI_PARAMS, GE_PREMIER, SIEMENS_PRISMA,
                          T1W_PARAMS, bids_path, make_bids, series_data)
from helpers import BOLD_SCHEMA, DWI_SCHEMA, T1W_SCHEMA, write_protocol

BOLD_FILE = bids_path("01", None, "func", "bold", task="rest")

# --- Requirement: Data files are the unit of validation ------------------------------


def _inherited_bold(root, own_sidecar):
    inherited = dict(BOLD_PARAMS, RepetitionTime=2.5, **SIEMENS_PRISMA)
    make_bids(root, {BOLD_FILE: own_sidecar}, sidecars={"task-rest_bold.json": inherited})
    write_protocol(root, BOLD_SCHEMA, dict(BOLD_PARAMS, RepetitionTime=2.0), [SIEMENS_PRISMA])
    return run_validate(root, "01")


@pytest.mark.xfail(strict=True, reason="#7 inherited metadata ignored")
def test_inherited_value_violates_protocol(tmp_path):
    result = _inherited_bold(tmp_path / "ds", {"EchoTime": BOLD_PARAMS["EchoTime"]})
    assert [(i.kind, i.field) for i in result.issues] == [("metadata", "RepetitionTime")]
    assert "sub-01_task-rest_bold" in result.issues[0].file


@pytest.mark.xfail(strict=True, reason="#7 inherited metadata ignored")
def test_session_level_override(tmp_path):
    assert _inherited_bold(tmp_path / "ds", {"RepetitionTime": 2.0}).compliant


# --- Requirement: Applicable series schemas -----------------------------------------


@pytest.mark.xfail(strict=True, reason="#17 session labels passed as a list miss session-specific schemas")
def test_session_specific_protocol(bids_builder):
    data = series_data({("01", "1"): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("01", "2"): SIEMENS_PRISMA}, {("func", "task-rest_bold"): BOLD_PARAMS}))
    root = bids_builder(data)
    write_protocol(root, "sub-ref/ses-1/anat/sub-ref_ses-1_T1w.json", T1W_PARAMS, [SIEMENS_PRISMA])
    write_protocol(root, "sub-ref/ses-2/func/sub-ref_ses-2_task-rest_bold.json", BOLD_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01", "2")
    assert result.compliant, result.issues


# --- Requirement: Series presence ----------------------------------------------------


def _missing_dwi(root, instrument, optional, tags=("Manufacturer",)):
    series = {("anat", "T1w"): T1W_PARAMS, ("func", "task-rest_bold"): BOLD_PARAMS}
    make_bids(root, series_data({("01", None): instrument}, series))
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [instrument], instrument_tags=tags)
    write_protocol(root, BOLD_SCHEMA, BOLD_PARAMS, [instrument], instrument_tags=tags)
    write_protocol(root, DWI_SCHEMA, DWI_PARAMS, [instrument], instrument_tags=tags, optional=optional)
    return run_validate(root, "01")


@pytest.mark.xfail(strict=True, reason="#5 missing series passes silently")
def test_required_series_missing(tmp_path):
    result = _missing_dwi(tmp_path / "ds", SIEMENS_PRISMA, False)
    assert [i.kind for i in result.issues] == ["missing"]
    assert "sub-01" in result.issues[0].file and "dwi" in result.issues[0].file


@pytest.mark.xfail(strict=True, reason="#5 optional rules not evaluated; #4 run counts on absent series")
def test_conditionally_optional_series_missing(tmp_path):
    result = _missing_dwi(tmp_path / "ds", GE_PREMIER, "Manufacturer == 'GE'")
    assert result.compliant, result.issues
    infos = [r.getMessage() for r in result.logs if r.levelno == logging.INFO and "dwi" in r.getMessage()]
    assert any("not present" in m or "absent" in m for m in infos)


@pytest.mark.xfail(strict=True, reason="#5 optional rules not evaluated")
def test_optional_rule_cannot_be_evaluated(tmp_path):
    no_coil = {k: v for k, v in SIEMENS_PRISMA.items() if k != "ReceiveCoilName"}
    result = _missing_dwi(tmp_path / "ds", no_coil, "ReceiveCoilName == 'HeadNeck_64'")
    assert [i.kind for i in result.issues] == ["rule"]
    assert "dwi" in (result.issues[0].file or "") + result.issues[0].message
    assert "ReceiveCoilName" in result.issues[0].message


# --- Requirement: Run counts ----------------------------------------------------------


def test_too_many_runs(bids_builder):
    runs = {("01", None, "task-rest_bold"): 3}
    root = bids_builder(
        series_data({("01", None): SIEMENS_PRISMA}, {("func", "task-rest_bold"): BOLD_PARAMS}, runs=runs)
    )
    write_protocol(root, BOLD_SCHEMA, BOLD_PARAMS, [SIEMENS_PRISMA], min_runs=1, max_runs=2)
    result = run_validate(root, "01")
    assert [i.kind for i in result.issues] == ["runs"]
    assert "at most 2" in result.issues[0].message and "found 3" in result.issues[0].message


@pytest.mark.xfail(strict=True, reason="#4 run counts checked for absent optional series")
def test_absent_series_not_counted(tmp_path):
    result = _missing_dwi(tmp_path / "ds", SIEMENS_PRISMA, True)
    assert result.of_kind("runs") == []


# --- Requirement: Metadata compliance -------------------------------------------------


def test_parameter_deviation(bids_builder):
    root = bids_builder(series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): dict(T1W_PARAMS, FlipAngle=9)}))
    write_protocol(root, T1W_SCHEMA, dict(T1W_PARAMS, FlipAngle=8), [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert [(i.kind, i.field) for i in result.issues] == [("metadata", "FlipAngle")]
    assert "sub-01_T1w" in result.issues[0].file


def test_unknown_instrument(bids_builder):
    root = bids_builder(series_data({("01", None): GE_PREMIER}, {("anat", "T1w"): T1W_PARAMS}))
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert [i.kind for i in result.issues] == ["instrument"]


def test_required_field_missing(bids_builder):
    params = {k: v for k, v in T1W_PARAMS.items() if k != "EchoTime"}
    root = bids_builder(series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): params}))
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert len(result.issues) == 1
    assert "EchoTime" in result.issues[0].message and "sub-01_T1w" in result.issues[0].file


# --- Requirement: Unexpected data files ------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#7 unexpected sidecars reported instead of data files")
def test_unplanned_acquisition(bids_builder):
    series = {("anat", "T1w"): T1W_PARAMS, ("anat", "acq-test_T2w"): T1W_PARAMS}
    root = bids_builder(series_data({("01", None): SIEMENS_PRISMA}, series))
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert [i.kind for i in result.issues] == ["unexpected"]
    assert result.issues[0].file.endswith("sub-01_acq-test_T2w.nii.gz")


@pytest.mark.xfail(strict=True, reason="#1 unsupported datatypes reported as unexpected")
def test_unsupported_datatype_ignored(bids_builder):
    data = series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data[bids_path("01", None, "eeg", "eeg", task="rest")] = {"SamplingFrequency": 512, "Manufacturer": "Biosemi"}
    root = bids_builder(data)
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert result.compliant, result.issues
    assert any("eeg" in r.getMessage() for r in result.logs if r.levelno == logging.WARNING)


# --- Requirement: Companion files not checked ------------------------------------------


def test_missing_events_file(bids_builder):
    series = {("func", "task-rest_bold"): BOLD_PARAMS, ("dwi", "dwi"): DWI_PARAMS}
    extra = {
        bids_path("01", None, "dwi", "dwi", extension=".bval"): "0 1000\n",
        bids_path("01", None, "dwi", "dwi", extension=".bvec"): "0 1\n0 0\n0 0\n",
    }
    root = bids_builder(series_data({("01", None): SIEMENS_PRISMA}, series), extra_files=extra)
    write_protocol(root, BOLD_SCHEMA, BOLD_PARAMS, [SIEMENS_PRISMA])
    write_protocol(root, DWI_SCHEMA, DWI_PARAMS, [SIEMENS_PRISMA])
    assert run_validate(root, "01").compliant  # no events.tsv required, bval/bvec not unexpected


# --- Requirement: Complete error reporting ---------------------------------------------


@pytest.mark.xfail(strict=True, reason="#5 missing series passes silently")
def test_multiple_errors(tmp_path):
    root = tmp_path / "ds"
    series = {
        ("anat", "T1w"): dict(T1W_PARAMS, FlipAngle=8),
        ("func", "task-rest_bold"): dict(BOLD_PARAMS, EchoTime=0.02),
    }
    make_bids(root, series_data({("01", None): SIEMENS_PRISMA}, series))
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    write_protocol(root, BOLD_SCHEMA, BOLD_PARAMS, [SIEMENS_PRISMA])
    write_protocol(root, DWI_SCHEMA, DWI_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert sorted((i.kind, i.field) for i in result.issues) == [
        ("metadata", "EchoTime"),
        ("metadata", "FlipAngle"),
        ("missing", None),
    ]
    assert not result.compliant
