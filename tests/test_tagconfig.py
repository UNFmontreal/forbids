from __future__ import annotations

from forbids import tagconfig


def test_datatypes_from_bids_schema():
    modalities = tagconfig.datatype_modalities()
    assert {modalities[d] for d in ("anat", "func", "dwi", "fmap", "perf")} == {"mri"}
    assert modalities["eeg"] == "eeg"
    assert "swi" not in modalities  # not a BIDS datatype


def test_supported_datatypes():
    assert tagconfig.is_supported("perf")
    assert tagconfig.datatype_config("anat") is tagconfig.modality_config("mri")
    assert not tagconfig.is_supported("eeg")  # no EEG tag configuration shipped
    assert not tagconfig.is_supported("not-a-datatype")
