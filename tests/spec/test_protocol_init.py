"""Conformance tests for openspec capability `protocol-init`."""

from __future__ import annotations

import json
import logging

import pytest
from adapter import (read_series_schema, run_init, run_validate, schema_files,
                     write_series_schema)
from bids_builder import (BOLD_PARAMS, GE_PREMIER, SIEMENS_PRISMA,
                          SIEMENS_SKYRA, T1W_PARAMS, bids_path, series_data)
from helpers import BOLD_SCHEMA, T1W_SCHEMA

TWO_PRISMA = {("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}

# --- Requirement: Learning from acquisition sidecars --------------------------------


def _bold_variant_properties(root):
    (branch,) = read_series_schema(root, BOLD_SCHEMA)["allOf"]
    return branch["then"]["properties"]


def test_inherited_value_not_learned(bids_builder):
    own = {k: v for k, v in dict(BOLD_PARAMS, **SIEMENS_PRISMA).items() if k != "RepetitionTime"}
    data = {bids_path(s, None, "func", "bold", task="rest"): own for s in ("01", "02")}
    root = bids_builder(data, sidecars={"task-rest_bold.json": {"RepetitionTime": 2.0}})
    assert run_init(root).success
    assert "RepetitionTime" not in _bold_variant_properties(root)


def test_own_sidecar_value_learned(bids_builder):
    own = dict(BOLD_PARAMS, RepetitionTime=2.0, **SIEMENS_PRISMA)
    data = {bids_path(s, None, "func", "bold", task="rest"): own for s in ("01", "02")}
    root = bids_builder(data, sidecars={"task-rest_bold.json": {"RepetitionTime": 2.5}})
    assert run_init(root).success
    assert _bold_variant_properties(root)["RepetitionTime"] == {"const": 2.0}


# --- Requirement: No schema for series without acquisition sidecars ----------------


def test_only_dataset_level_sidecar(bids_builder):
    data = series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS})
    data.update({bids_path(s, None, "func", "bold", task="rest"): None for s in ("01", "02")})
    root = bids_builder(data, sidecars={"task-rest_bold.json": dict(BOLD_PARAMS, **SIEMENS_PRISMA)})
    result = run_init(root)
    assert result.success
    assert schema_files(root) == [T1W_SCHEMA]
    assert not any("bold" in m for m in result.messages(logging.ERROR))


# --- Requirement: Series identification --------------------------------------------


def test_runs_factored(bids_builder):
    runs = {("01", None, "task-rest_bold"): 2, ("02", None, "task-rest_bold"): 2}
    root = bids_builder(series_data(TWO_PRISMA, {("func", "task-rest_bold"): BOLD_PARAMS}, runs=runs))
    assert run_init(root).success
    assert schema_files(root) == [BOLD_SCHEMA]


def test_reconstruction_variants(bids_builder):
    series = {("anat", "T1w"): T1W_PARAMS, ("anat", "rec-norm_T1w"): dict(T1W_PARAMS, ImageType=["DERIVED", "NORM"])}
    root = bids_builder(series_data(TWO_PRISMA, series))
    assert run_init(root).success
    assert schema_files(root) == ["sub-ref/anat/sub-ref_T1w.json", "sub-ref/anat/sub-ref_rec-norm_T1w.json"]


def test_session_specific_series(bids_builder):
    sessions = {(s, ses): SIEMENS_PRISMA for s in ("01", "02") for ses in ("1", "2")}
    root = bids_builder(series_data(sessions, {("anat", "T1w"): T1W_PARAMS}))
    assert run_init(root, session_specific=True).success
    assert schema_files(root) == [
        "sub-ref/ses-1/anat/sub-ref_ses-1_T1w.json",
        "sub-ref/ses-2/anat/sub-ref_ses-2_T1w.json",
    ]


# --- Requirement: Per-instrument exemplar schema ------------------------------------


def test_consistent_group(bids_builder):
    root = bids_builder(series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS}))
    assert run_init(root).success
    assert read_series_schema(root, T1W_SCHEMA)["properties"]["__instrument__"]["enum"] == ["Siemens"]


def test_inconsistent_group(bids_builder):
    data = series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("03", None): SIEMENS_SKYRA}, {("anat", "T1w"): dict(T1W_PARAMS, FlipAngle=8)}))
    root = bids_builder(data)
    result = run_init(root)
    assert result.success  # next finer grouping (model) succeeded
    assert any("FlipAngle" in m for m in result.messages(logging.WARNING))
    assert read_series_schema(root, T1W_SCHEMA)["bids"]["instrument_tags"] == ["Manufacturer", "ManufacturersModelName"]


# --- Requirement: Derived optional rule ----------------------------------------------


def test_required_everywhere(bids_builder):
    root = bids_builder(series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS}))
    assert run_init(root).success
    assert read_series_schema(root, T1W_SCHEMA)["bids"]["optional"] is False


@pytest.mark.xfail(strict=True, reason="#4 optional never derived; #5 rules")
def test_never_acquired_on_one_vendor(bids_builder):
    vendors = {
        ("01", None): SIEMENS_PRISMA,
        ("02", None): SIEMENS_PRISMA,
        ("03", None): GE_PREMIER,
        ("04", None): GE_PREMIER,
    }
    skip = {("03", None, "task-rest_bold"), ("04", None, "task-rest_bold")}
    series = {("anat", "T1w"): T1W_PARAMS, ("func", "task-rest_bold"): BOLD_PARAMS}
    root = bids_builder(series_data(vendors, series, skip=skip))
    assert run_init(root).success
    rule = read_series_schema(root, BOLD_SCHEMA)["bids"]["optional"]
    assert isinstance(rule, str)
    # the rule is true exactly for GE sessions: a GE session may lack bold, a Siemens one may not
    assert run_validate(root, "03").compliant
    (root / bids_path("01", None, "func", "bold", task="rest")).unlink()
    (root / bids_path("01", None, "func", "bold", task="rest", extension=".json")).unlink()
    assert [i.kind for i in run_validate(root, "01").issues] == ["missing"]


@pytest.mark.xfail(strict=True, reason="#4 optional never derived")
def test_optional_everywhere(bids_builder):
    vendors = {
        ("01", None): SIEMENS_PRISMA,
        ("02", None): SIEMENS_PRISMA,
        ("03", None): GE_PREMIER,
        ("04", None): GE_PREMIER,
    }
    skip = {("02", None, "task-rest_bold"), ("04", None, "task-rest_bold")}
    series = {("anat", "T1w"): T1W_PARAMS, ("func", "task-rest_bold"): BOLD_PARAMS}
    root = bids_builder(series_data(vendors, series, skip=skip))
    assert run_init(root).success
    assert read_series_schema(root, BOLD_SCHEMA)["bids"]["optional"] is True


# --- Requirement: Partial presence warning ------------------------------------------


@pytest.mark.xfail(strict=True, reason="#4 optional never derived, no warning")
def test_missing_in_some_sessions(bids_builder):
    subjects = {(s, None): SIEMENS_PRISMA for s in ("01", "02", "03")}
    series = {("anat", "T1w"): T1W_PARAMS, ("func", "task-rest_bold"): BOLD_PARAMS}
    root = bids_builder(series_data(subjects, series, skip={("03", None, "task-rest_bold")}))
    result = run_init(root)
    assert result.success
    assert read_series_schema(root, BOLD_SCHEMA)["bids"]["optional"] is not False
    warnings = [m for m in result.messages(logging.WARNING) if "2/3" in m]
    assert len(warnings) == 1
    assert "bold" in warnings[0] and "Siemens" in warnings[0]


# --- Requirement: Derived run counts -------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#4 min_runs counts absent sessions")
def test_run_counts_ignore_absent_sessions(bids_builder):
    subjects = {(s, None): SIEMENS_PRISMA for s in ("01", "02", "03")}
    series = {("anat", "T1w"): T1W_PARAMS, ("func", "task-rest_bold"): BOLD_PARAMS}
    runs = {("01", None, "task-rest_bold"): 2, ("02", None, "task-rest_bold"): 3}
    root = bids_builder(series_data(subjects, series, runs=runs, skip={("03", None, "task-rest_bold")}))
    assert run_init(root).success
    block = read_series_schema(root, BOLD_SCHEMA)["bids"]
    assert (block["min_runs"], block["max_runs"]) == (2, 3)


# --- Requirement: Schema output -------------------------------------------------------


def test_re_running_init(bids_builder):
    root = bids_builder(series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS}))
    write_series_schema(root, T1W_SCHEMA, "{stale content")
    assert run_init(root).success
    assert "bids" in json.loads((root / ".forbids" / T1W_SCHEMA).read_text())


# --- Requirement: Init outcome --------------------------------------------------------


def test_one_failing_series(bids_builder):
    data = series_data(TWO_PRISMA, {("anat", "T1w"): T1W_PARAMS})
    data.update(series_data({("01", None): SIEMENS_PRISMA}, {("func", "task-rest_bold"): BOLD_PARAMS}))
    data.update(
        series_data({("02", None): SIEMENS_PRISMA}, {("func", "task-rest_bold"): dict(BOLD_PARAMS, FlipAngle=60)})
    )
    root = bids_builder(data)
    result = run_init(root)
    assert not result.success
    assert schema_files(root) == [T1W_SCHEMA]
    assert any("bold" in m for m in result.messages(logging.ERROR))
