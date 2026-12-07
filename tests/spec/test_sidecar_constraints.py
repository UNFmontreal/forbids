"""Conformance tests for openspec capability `sidecar-constraints`."""

from __future__ import annotations

import logging

import jsonschema
import pytest
from adapter import read_series_schema, run_init, schema_files, variant_schema
from bids_builder import (BIOSEMI, BOLD_PARAMS, DWI_PARAMS, EEG_PARAMS,
                          PET_PARAMS, SIEMENS_PET, SIEMENS_PRISMA, T1W_PARAMS,
                          bids_path, series_data)


def _errors(schema, metadata):
    return list(jsonschema.Draft202012Validator(schema).iter_errors(metadata))


def _paths(errors):
    return [".".join(str(p) for p in e.absolute_path) for e in errors]


def _single_vendor(bids_builder, series, **kwargs):
    data = series_data({("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}, series, **kwargs)
    return bids_builder(data)


def _constrained_fields(root, relpath):
    """Fields constrained for the (single) instrument variant of a generated series schema."""
    schema = read_series_schema(root, relpath)
    (branch,) = (b["then"] for b in schema["allOf"])
    return set(branch["properties"])


# --- Requirement: Per-modality tag configuration --------------------------------


def test_mri_configuration(bids_builder):
    root = _single_vendor(bids_builder, {("anat", "T1w"): T1W_PARAMS})
    assert run_init(root).success
    fields = _constrained_fields(root, "sub-ref/anat/sub-ref_T1w.json")
    assert {"EchoTime", "RepetitionTime", "FlipAngle", "Manufacturer"} <= fields


def test_eeg_meg_ieeg_pet_configurations(bids_builder):
    data = series_data({("01", None): BIOSEMI, ("02", None): BIOSEMI}, {("eeg", "task-rest_eeg"): EEG_PARAMS})
    data.update(series_data({("01", None): SIEMENS_PET, ("02", None): SIEMENS_PET}, {("pet", "pet"): PET_PARAMS}))
    root = bids_builder(data)
    result = run_init(root)
    assert result.success
    assert not any("unsupported" in m for m in result.messages(logging.WARNING))
    assert {"SamplingFrequency", "EEGReference"} <= _constrained_fields(root, "sub-ref/eeg/sub-ref_task-rest_eeg.json")
    assert {"TracerName", "ModeOfAdministration"} <= _constrained_fields(root, "sub-ref/pet/sub-ref_pet.json")


def test_cap_identifies_eeg_instrument(bids_builder):
    other_cap = dict(BIOSEMI, CapManufacturer="ActiCap")
    data = series_data({("01", None): BIOSEMI, ("02", None): other_cap}, {("eeg", "task-rest_eeg"): EEG_PARAMS})
    data[bids_path("02", None, "eeg", "eeg", task="rest")]["EEGReference"] = "Cz"
    root = bids_builder(data)
    assert run_init(root).success
    schema = read_series_schema(root, "sub-ref/eeg/sub-ref_task-rest_eeg.json")
    assert len(schema["allOf"]) == 2  # one variant per cap


def test_pet_tracer_constrained_dose_not(bids_builder):
    data = series_data({("01", None): SIEMENS_PET, ("02", None): SIEMENS_PET}, {("pet", "pet"): PET_PARAMS})
    data[bids_path("02", None, "pet", "pet")]["InjectedRadioactivity"] = 250
    root = bids_builder(data)
    assert run_init(root).success
    fields = _constrained_fields(root, "sub-ref/pet/sub-ref_pet.json")
    assert "TracerName" in fields and "InjectedRadioactivity" not in fields


# --- Requirement: Constrained fields only ---------------------------------------


def test_unlisted_field(bids_builder):
    root = _single_vendor(bids_builder, {("anat", "T1w"): dict(T1W_PARAMS, AcquisitionTime="10:00:00")})
    assert run_init(root).success
    assert "AcquisitionTime" not in _constrained_fields(root, "sub-ref/anat/sub-ref_T1w.json")


def test_listed_field_absent_from_exemplar(bids_builder):
    assert "InversionTime" not in BOLD_PARAMS
    root = _single_vendor(bids_builder, {("func", "task-rest_bold"): BOLD_PARAMS})
    assert run_init(root).success
    assert "InversionTime" not in _constrained_fields(root, "sub-ref/func/sub-ref_task-rest_bold.json")


# --- Requirement: Exact-value preset ---------------------------------------------


def test_exact_match():
    schema = variant_schema({"EchoTime": 0.03}, {"EchoTime": "="})
    assert _paths(_errors(schema, {"EchoTime": 0.031})) == ["EchoTime"]
    assert _errors(schema, {"EchoTime": 0.03}) == []


def test_list_value():
    exemplar = ["ORIGINAL", "PRIMARY"]
    schema = variant_schema({"ImageType": exemplar}, {"ImageType": "="})
    assert _paths(_errors(schema, {"ImageType": ["DERIVED", "PRIMARY"]})) != []
    assert all(p.startswith("ImageType") for p in _paths(_errors(schema, {"ImageType": ["DERIVED", "PRIMARY"]})))
    assert _errors(schema, {"ImageType": ["ORIGINAL", "PRIMARY", "M"]}) != []  # length must match
    assert _errors(schema, {"ImageType": exemplar}) == []


# --- Requirement: Type-only preset -----------------------------------------------


def test_different_value_same_type():
    schema = variant_schema({"SeriesDescription": "T1w_mprage"}, {"SeriesDescription": "*"})
    assert _errors(schema, {"SeriesDescription": "T1w_mprage_repeat"}) == []
    assert _paths(_errors(schema, {"SeriesDescription": 12})) == ["SeriesDescription"]


# --- Requirement: Tolerance preset -----------------------------------------------


def test_within_tolerance():
    schema = variant_schema({"ImagingFrequency": 123.25}, {"ImagingFrequency": "~=.5"})
    assert _errors(schema, {"ImagingFrequency": 123.5}) == []
    assert _errors(schema, {"ImagingFrequency": 122.75}) == []  # closed interval


def test_outside_tolerance():
    schema = variant_schema({"ImagingFrequency": 123.25}, {"ImagingFrequency": "~=.5"})
    assert _paths(_errors(schema, {"ImagingFrequency": 124.0})) == ["ImagingFrequency"]


# --- Requirement: Regular-expression preset --------------------------------------


def test_pattern_mismatch():
    schema = variant_schema({"ProtocolName": "T1w_mprage"}, {"ProtocolName": "r^T1w"})
    assert _paths(_errors(schema, {"ProtocolName": "localizer"})) == ["ProtocolName"]
    assert _errors(schema, {"ProtocolName": "T1w_other"}) == []


# --- Requirement: Nested field constraints ---------------------------------------


def test_nested_constant():
    config = {"global": {"const": {"Rows": "="}}}
    schema = variant_schema({"global": {"const": {"Rows": 256}}}, config)
    assert _paths(_errors(schema, {"global": {"const": {"Rows": 512}}})) == ["global.const.Rows"]


# --- Requirement: Invalid preset --------------------------------------------------


def test_unknown_preset():
    with pytest.raises(Exception) as excinfo:
        variant_schema({"EchoTime": 0.03}, {"EchoTime": ">"})
    assert "EchoTime" in str(excinfo.value)
    assert "'>'" in str(excinfo.value) or '">"' in str(excinfo.value)


# --- Requirement: Datatypes from the BIDS specification --------------------------


def test_supported_datatype(bids_builder):
    root = _single_vendor(
        bids_builder,
        {
            ("anat", "T1w"): T1W_PARAMS,
            ("func", "task-rest_bold"): BOLD_PARAMS,
            ("dwi", "dwi"): DWI_PARAMS,
            ("fmap", "dir-AP_epi"): dict(BOLD_PARAMS, PhaseEncodingDirection="j-"),
        },
    )
    assert run_init(root).success
    datatypes = {f.split("/")[1] for f in schema_files(root)}
    assert datatypes == {"anat", "func", "dwi", "fmap"}


def test_new_bids_datatype(bids_builder):
    root = _single_vendor(bids_builder, {("perf", "asl"): dict(T1W_PARAMS, SeriesDescription="asl")})
    assert run_init(root).success
    assert schema_files(root) == ["sub-ref/perf/sub-ref_asl.json"]


# --- Requirement: Unsupported datatype -------------------------------------------


def test_modality_without_configuration(bids_builder):
    data = series_data({("01", None): SIEMENS_PRISMA, ("02", None): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data[bids_path("01", None, "nirs", "nirs", task="rest")] = {"SamplingFrequency": 512, "Manufacturer": "Biosemi"}
    root = bids_builder(data)
    result = run_init(root)
    assert any("nirs" in m for m in result.messages(logging.WARNING))
    assert schema_files(root) == ["sub-ref/anat/sub-ref_T1w.json"]
