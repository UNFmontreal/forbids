from __future__ import annotations

import bids
from bids_builder import (BOLD_PARAMS, GE_PREMIER, SIEMENS_PRISMA, T1W_PARAMS,
                          bids_path, series_data)


def test_bids_path():
    assert bids_path("01", "1", "func", "bold", task="rest", run="2") == (
        "sub-01/ses-1/func/sub-01_ses-1_task-rest_run-2_bold.nii.gz"
    )
    assert bids_path("01", None, "anat", "T1w") == "sub-01/anat/sub-01_T1w.nii.gz"


def test_builder_indexed_by_pybids_with_inheritance(bids_builder):
    data = series_data(
        {("01", "1"): SIEMENS_PRISMA, ("02", "1"): GE_PREMIER, ("02", "2"): GE_PREMIER},
        {("anat", "T1w"): T1W_PARAMS},
    )
    # bold for sub-01 relies on a dataset-level sidecar + a file-level override
    bold = bids_path("01", "1", "func", "bold", task="rest")
    data[bold] = {"EchoTime": 0.031}
    root = bids_builder(
        data,
        sidecars={"task-rest_bold.json": dict(BOLD_PARAMS, **SIEMENS_PRISMA)},
    )

    layout = bids.BIDSLayout(root)
    assert sorted(layout.get_subjects()) == ["01", "02"]
    assert sorted(layout.get_sessions()) == ["1", "2"]

    bold_file = layout.get_file(str(root / bold))
    metadata = bold_file.get_metadata()
    # inherited from dataset level
    assert metadata["RepetitionTime"] == BOLD_PARAMS["RepetitionTime"]
    assert metadata["Manufacturer"] == "Siemens"
    # overridden at file level
    assert metadata["EchoTime"] == 0.031

    t1w = layout.get(subject="02", session="2", suffix="T1w", extension=".nii.gz")
    assert len(t1w) == 1
    assert t1w[0].get_metadata()["Manufacturer"] == "GE"
