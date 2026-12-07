from __future__ import annotations

import pytest

from forbids import tagconfig


def test_datatypes_from_bids_schema():
    modalities = tagconfig.datatype_modalities()
    assert {modalities[d] for d in ("anat", "func", "dwi", "fmap", "perf")} == {"mri"}
    assert modalities["eeg"] == "eeg"
    assert "swi" not in modalities  # not a BIDS datatype


def test_supported_datatypes():
    assert tagconfig.is_supported("perf")
    assert tagconfig.datatype_config("anat") is tagconfig.modality_config("mri")
    for datatype in ("eeg", "meg", "ieeg", "pet"):
        assert tagconfig.is_supported(datatype)
    assert not tagconfig.is_supported("nirs")  # no NIRS tag configuration shipped
    assert not tagconfig.is_supported("not-a-datatype")


def _metadata_names():
    from bidsschematools.schema import load_schema

    return {entry["name"] for entry in load_schema()["objects"]["metadata"].values()}


@pytest.mark.parametrize("modality", ["eeg", "meg", "ieeg", "pet"])
def test_config_fields_defined_by_bids(modality):
    config = tagconfig.modality_config(modality)
    assert set(config) == {"instrument", "properties"}
    assert set(config["instrument"]) == {"uid_tags", "grouping_tags", "version_tags", "other_tags"}
    tags = {t for group in config["instrument"].values() for t in group} | set(config["properties"])
    assert tags - _metadata_names() == set(), f"{modality}: fields not defined by BIDS"
    # instrument tags used for grouping must also be constrained
    assert set(config["instrument"]["grouping_tags"]) <= set(config["properties"])
