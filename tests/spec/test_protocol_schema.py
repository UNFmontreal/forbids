"""Conformance tests for openspec capability `protocol-schema`."""

from __future__ import annotations

import json

import jsonschema
import pytest
from adapter import (json_schema_errors, read_series_schema, run_init,
                     run_validate, schema_files, write_series_schema)
from bids_builder import (BOLD_PARAMS, GE_PREMIER, PHILIPS_ACHIEVA,
                          SIEMENS_PRISMA, T1W_PARAMS, make_bids, series_data)
from helpers import BOLD_SCHEMA, T1W_SCHEMA, write_protocol

# --- Requirement: Schema folder layout -------------------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash")
def test_session_factored_series(bids_builder):
    root = bids_builder(
        series_data({("01", "1"): SIEMENS_PRISMA, ("02", "1"): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    )
    assert run_init(root).success
    assert schema_files(root) == [T1W_SCHEMA]


@pytest.mark.xfail(strict=True, reason="#11 init crash; #12 session-specific init crash")
def test_session_specific_series(bids_builder):
    root = bids_builder(
        series_data({("01", "1"): SIEMENS_PRISMA, ("02", "1"): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    )
    assert run_init(root, session_specific=True).success
    assert schema_files(root) == ["sub-ref/ses-1/anat/sub-ref_ses-1_T1w.json"]


# --- Requirement: Series schema is a JSON Schema ----------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash; #10 OpenAPI discriminator keyword")
def test_standard_tooling(bids_builder):
    root = bids_builder(
        series_data({("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    )
    assert run_init(root).success
    schema = read_series_schema(root, T1W_SCHEMA)
    jsonschema.Draft202012Validator.check_schema({k: v for k, v in schema.items() if k != "bids"})
    assert "discriminator" not in json.dumps(schema)


def test_unconstrained_field(bids_builder):
    data = series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): dict(T1W_PARAMS, AcquisitionTime="10:00")})
    root = bids_builder(data)
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert result.compliant, result


@pytest.mark.xfail(strict=True, reason="#15 schema load error does not name the file")
def test_invalid_schema_file(bids_builder):
    data = series_data(
        {("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS, ("func", "task-rest_bold"): BOLD_PARAMS}
    )
    root = bids_builder(data)
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    write_series_schema(root, BOLD_SCHEMA, {"type": 12, "bids": {"instrument_tags": ["Manufacturer"]}})
    result = run_validate(root, "01")
    assert result.load_error is not None
    assert "task-rest_bold" in str(result.load_error)
    assert result.issues == []  # nothing validated before the failure


# --- Requirement: Instrument variants ----------------------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash; #13 multi-vendor grouping; #10 schema format")
def test_multi_vendor_series(bids_builder):
    root = bids_builder(
        series_data({("01", None): SIEMENS_PRISMA, ("02", None): GE_PREMIER}, {("anat", "T1w"): T1W_PARAMS})
    )
    assert run_init(root).success
    schema = read_series_schema(root, T1W_SCHEMA)
    assert schema["bids"]["instrument_tags"] == ["Manufacturer"]
    assert sorted(schema["properties"]["__instrument__"]["enum"]) == ["GE", "Siemens"]
    keys = sorted(b["if"]["properties"]["__instrument__"]["const"] for b in schema["allOf"])
    assert keys == ["GE", "Siemens"]


def test_no_variant_for_instrument(bids_builder):
    root = bids_builder(series_data({("01", None): GE_PREMIER}, {("anat", "T1w"): T1W_PARAMS}))
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    result = run_validate(root, "01")
    assert result.load_error is None
    assert [i.kind for i in result.issues] == ["instrument"]
    assert result.issues[0].field == "__instrument__"
    assert "GE" in result.issues[0].message


# --- Requirement: Per-field error reporting ---------------------------------------


def test_single_deviation_in_multi_vendor_series(bids_builder):
    root = bids_builder(
        series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): dict(T1W_PARAMS, EchoTime=0.031)})
    )
    ge_params = dict(T1W_PARAMS, EchoTime=0.0025)
    schema = write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA])
    ge = write_protocol(root, "unused.json", ge_params, [GE_PREMIER])
    schema["allOf"] += ge["allOf"]
    schema["properties"]["__instrument__"]["enum"] = ["GE", "Siemens"]
    write_series_schema(root, T1W_SCHEMA, schema)
    (root / ".forbids" / "unused.json").unlink()

    result = run_validate(root, "01")
    assert result.load_error is None
    assert [(i.kind, i.field) for i in result.issues] == [("metadata", "EchoTime")]
    assert "0.00298" in result.issues[0].message


def test_nested_deviation():
    schema = {
        "properties": {"__instrument__": {"enum": ["Siemens"]}},
        "allOf": [
            {
                "if": {"properties": {"__instrument__": {"const": "Siemens"}}},
                "then": {"properties": {"global": {"properties": {"const": {"properties": {"Rows": {"const": 256}}}}}}},
            }
        ],
    }
    errors = json_schema_errors(schema, {"__instrument__": "Siemens", "global": {"const": {"Rows": 512}}})
    assert [".".join(map(str, e.absolute_path)) for e in errors] == ["global.const.Rows"]


# --- Requirement: Field names preserved -------------------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash; #8 keyword fields renamed")
def test_field_named_like_a_programming_keyword(bids_builder):
    params = dict(T1W_PARAMS, **{"global": {"const": {"Rows": 256}}})
    root = bids_builder(
        series_data({("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}, {("anat", "T1w"): params})
    )
    assert run_init(root).success
    text = json.dumps(read_series_schema(root, T1W_SCHEMA))
    assert '"global"' in text and "global__" not in text


# --- Requirement: BIDS block -------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="#11 init crash")
def test_complete_bids_block(bids_builder):
    root = bids_builder(
        series_data({("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    )
    assert run_init(root).success
    block = read_series_schema(root, T1W_SCHEMA)["bids"]
    assert {"instrument_tags", "optional", "min_runs", "max_runs"} <= set(block)


def test_hand_edited_constraints(bids_builder):
    data = series_data({("01", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS}, runs={("01", None, "T1w"): 2})
    root = bids_builder(data)
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA], min_runs=1, max_runs=1)
    assert [i.kind for i in run_validate(root, "01").issues] == ["runs"]
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [SIEMENS_PRISMA], min_runs=1, max_runs=2)
    assert run_validate(root, "01").compliant


# --- Requirement: Optional rule values --------------------------------------------


def _missing_bold(root, instrument, optional, tags=("Manufacturer",)):
    """Dataset with a T1w but no bold; protocol requires both, bold with the given `optional`."""
    make_bids(root, series_data({("01", None): instrument}, {("anat", "T1w"): T1W_PARAMS}))
    write_protocol(root, T1W_SCHEMA, T1W_PARAMS, [instrument])
    write_protocol(root, BOLD_SCHEMA, BOLD_PARAMS, [instrument], instrument_tags=tags, optional=optional)
    return run_validate(root, "01")


@pytest.mark.xfail(strict=True, reason="#4 run counts checked for absent optional series")
def test_always_optional(tmp_path):
    assert _missing_bold(tmp_path / "ds", SIEMENS_PRISMA, True).compliant


@pytest.mark.xfail(strict=True, reason="#5 missing series passes when instrument not in required_for_instruments")
def test_always_required(tmp_path):
    result = _missing_bold(tmp_path / "ds", SIEMENS_PRISMA, False)
    assert [i.kind for i in result.issues] == ["missing"]
    assert "task-rest_bold" in result.issues[0].file


@pytest.mark.xfail(strict=True, reason="#5 optional rules not evaluated")
def test_conditional_optional(tmp_path):
    result = _missing_bold(tmp_path / "ds", SIEMENS_PRISMA, "Manufacturer == 'GE'")
    assert [i.kind for i in result.issues] == ["missing"]


# --- Requirement: Rule expression grammar -----------------------------------------


@pytest.mark.xfail(
    strict=True,
    reason="#5 optional rules not evaluated; #4 run counts on absent series; #16 numeric instrument tag crash",
)
def test_compound_rule(tmp_path):
    rule = "Manufacturer in ['GE', 'Philips'] and MagneticFieldStrength < 3"
    tags = ("Manufacturer", "MagneticFieldStrength")
    ge_15 = dict(GE_PREMIER, MagneticFieldStrength=1.5)
    assert _missing_bold(tmp_path / "a", ge_15, rule, tags).compliant  # rule true: may be absent
    assert [i.kind for i in _missing_bold(tmp_path / "b", GE_PREMIER, rule, tags).issues] == ["missing"]


@pytest.mark.xfail(strict=True, reason="#5 optional rules not evaluated")
def test_grouped_alternatives(tmp_path):
    rule = "(Manufacturer == 'GE') or (Manufacturer == 'Philips' and ManufacturersModelName == 'Ingenia')"
    assert [i.kind for i in _missing_bold(tmp_path / "ds", PHILIPS_ACHIEVA, rule).issues] == ["missing"]


# --- Requirement: Rule expressions are sandboxed ----------------------------------


@pytest.mark.xfail(strict=True, reason="#5 optional rules not parsed (invalid rule not rejected)")
def test_function_call_rejected(tmp_path):
    marker = tmp_path / "pwned"
    rule = f"__import__('pathlib').Path({str(marker)!r}).touch()"
    result = _missing_bold(tmp_path / "ds", SIEMENS_PRISMA, rule)
    assert not marker.exists()
    assert result.load_error is not None


# --- Requirement: Rules validated at load time ------------------------------------


@pytest.mark.xfail(strict=True, reason="#5 optional rules not parsed at load time")
def test_syntax_error_in_rule(tmp_path):
    result = _missing_bold(tmp_path / "ds", SIEMENS_PRISMA, "Manufacturer = 'GE'")
    assert result.load_error is not None
    assert "task-rest_bold" in str(result.load_error)
    assert "Manufacturer = 'GE'" in str(result.load_error)
    assert result.issues == []


# --- Requirement: Missing tag in rule evaluation -----------------------------------


@pytest.mark.xfail(strict=True, reason="#5 optional rules not evaluated")
def test_tag_missing_from_context(tmp_path):
    instrument = {k: v for k, v in SIEMENS_PRISMA.items() if k != "ReceiveCoilName"}
    result = _missing_bold(tmp_path / "ds", instrument, "ReceiveCoilName == 'HeadNeck_64'")
    rule_issues = result.of_kind("rule")
    assert len(rule_issues) == 1
    assert "task-rest_bold" in (rule_issues[0].file or "") + rule_issues[0].message
    assert "ReceiveCoilName" in rule_issues[0].message
