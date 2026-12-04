"""Conformance tests for openspec capability `cli`."""

from __future__ import annotations

import pytest
from adapter import run_cli, schema_files
from bids_builder import BOLD_PARAMS, SIEMENS_PRISMA, T1W_PARAMS, series_data
from helpers import T1W_SCHEMA, write_protocol

TWO_PRISMA = {("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}


def _output(proc):
    return proc.stdout + proc.stderr


def _no_crash(proc):
    assert "Traceback" not in _output(proc), _output(proc)


# --- Requirement: Init command ----------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash")
def test_successful_init(bids_builder):
    root = bids_builder(series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS}))
    proc = run_cli("init", str(root))
    _no_crash(proc)
    assert proc.returncode == 0
    assert schema_files(root) == [T1W_SCHEMA]


@pytest.mark.xfail(strict=True, reason="#11 init crash")
def test_init_with_unmodeled_series(bids_builder):
    data = series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("01", None): SIEMENS_PRISMA}, {("func", "task-rest_bold"): BOLD_PARAMS}))
    data.update(
        series_data({("02", None): SIEMENS_PRISMA}, {("func", "task-rest_bold"): dict(BOLD_PARAMS, FlipAngle=60)})
    )
    root = bids_builder(data)
    proc = run_cli("init", str(root))
    _no_crash(proc)
    assert proc.returncode != 0
    assert "bold" in _output(proc)


# --- Requirement: Init options ------------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash; #2 --session-specific not propagated; #12")
def test_session_specific_init(bids_builder):
    sessions = {(s, ses): SIEMENS_PRISMA for s in ("01", "02") for ses in ("1", "2")}
    root = bids_builder(series_data(sessions, {("anat", "T1w"): T1W_PARAMS}))
    proc = run_cli("init", str(root), "--session-specific")
    _no_crash(proc)
    assert proc.returncode == 0
    assert schema_files(root) == [
        "sub-ref/ses-1/anat/sub-ref_ses-1_T1w.json",
        "sub-ref/ses-2/anat/sub-ref_ses-2_T1w.json",
    ]


@pytest.mark.xfail(strict=True, reason="#11 init crash")
def test_default_init_factors_sessions(bids_builder):
    sessions = {(s, ses): SIEMENS_PRISMA for s in ("01", "02") for ses in ("1", "2")}
    root = bids_builder(series_data(sessions, {("anat", "T1w"): T1W_PARAMS}))
    proc = run_cli("init", str(root))
    _no_crash(proc)
    assert proc.returncode == 0
    assert schema_files(root) == [T1W_SCHEMA]


# --- Requirement: Validate command ---------------------------------------------------------


def _two_session_dataset(bids_builder, ses2_t1w=T1W_PARAMS):
    data = series_data({("01", "1"): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("01", "2"): SIEMENS_PRISMA}, {("anat", "T1w"): ses2_t1w}))
    root = bids_builder(data)
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    return root


def test_compliant_session(bids_builder):
    root = _two_session_dataset(bids_builder)
    proc = run_cli("validate", str(root), "--participant-label", "01", "--session-label", "1")
    _no_crash(proc)
    assert proc.returncode == 0
    assert "compliant" in _output(proc)


def test_non_compliant_session(bids_builder):
    root = _two_session_dataset(bids_builder, ses2_t1w=dict(T1W_PARAMS, EchoTime=0.004, FlipAngle=8))
    proc = run_cli("validate", str(root), "--participant-label", "01", "--session-label", "2")
    _no_crash(proc)
    assert proc.returncode != 0
    out = _output(proc)
    assert "EchoTime" in out and "FlipAngle" in out
    assert "failed" in out


def test_no_session_label(bids_builder):
    root = _two_session_dataset(bids_builder, ses2_t1w=dict(T1W_PARAMS, EchoTime=0.004))
    proc = run_cli("validate", str(root), "--participant-label", "01")
    _no_crash(proc)
    assert proc.returncode != 0
    assert "ses-2" in _output(proc) and "EchoTime" in _output(proc)


# --- Requirement: Error reporting -----------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#18 error lines show exception class names, not error kinds")
def test_metadata_error_report(bids_builder):
    root = _two_session_dataset(bids_builder, ses2_t1w=dict(T1W_PARAMS, RepetitionTime=2.5))
    proc = run_cli("validate", str(root), "--participant-label", "01", "--session-label", "2")
    _no_crash(proc)
    lines = [line for line in _output(proc).splitlines() if "RepetitionTime" in line]
    assert len(lines) == 1
    line = lines[0]
    assert "metadata" in line.lower()
    assert "sub-01_ses-2_T1w" in line
    assert "2.3" in line  # expected value in the mismatch message


# --- Requirement: Unknown command ------------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#9 unknown command exits silently")
def test_typo_in_command(bids_builder):
    root = bids_builder(series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS}))
    proc = run_cli("valdiate", str(root))
    assert proc.returncode != 0
    out = _output(proc)
    assert "usage" in out.lower()
    assert "init" in out and "validate" in out


# --- Requirement: Debug logging ---------------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#19 DEBUG shows source locations but filters debug messages")
def test_debug_enabled(bids_builder):
    root = _two_session_dataset(bids_builder)
    proc = run_cli("validate", str(root), "--participant-label", "01", "--session-label", "1", env={"DEBUG": "1"})
    _no_crash(proc)
    assert "DEBUG" in _output(proc)
    assert ".py:" in _output(proc)  # source locations


def test_debug_disabled(bids_builder):
    root = _two_session_dataset(bids_builder)
    proc = run_cli("validate", str(root), "--participant-label", "01", "--session-label", "1")
    assert "DEBUG" not in _output(proc)
