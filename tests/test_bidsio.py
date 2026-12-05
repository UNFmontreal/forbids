from __future__ import annotations

import bids
from bids_builder import (BOLD_PARAMS, SIEMENS_PRISMA, T1W_PARAMS, bids_path,
                          series_data)

from forbids import bidsio

BOLD_01 = bids_path("01", "1", "func", "bold", task="rest", run="1")
BOLD_02 = bids_path("01", "1", "func", "bold", task="rest", run="2")


def _layout(bids_builder):
    data = series_data({("01", "1"): SIEMENS_PRISMA}, {("anat", "T1w"): T1W_PARAMS})
    data[BOLD_01] = {"EchoTime": 0.031}
    data[BOLD_02] = None  # no own sidecar
    extra = {bids_path("01", "1", "func", "events", task="rest", run="1", extension=".tsv"): "onset\tduration\n"}
    root = bids_builder(data, sidecars={"task-rest_bold.json": dict(BOLD_PARAMS, **SIEMENS_PRISMA)}, extra_files=extra)
    return bids.BIDSLayout(root)


def test_acquisitions_are_data_files_only(bids_builder):
    layout = _layout(bids_builder)
    paths = sorted(a.relpath for a in bidsio.acquisitions(layout, subject="01"))
    assert paths == sorted([BOLD_01, BOLD_02, bids_path("01", "1", "anat", "T1w")])


def test_own_sidecar_only_no_inheritance(bids_builder):
    layout = _layout(bids_builder)
    by_path = {a.relpath: a for a in bidsio.acquisitions(layout, subject="01", datatype="func")}
    assert by_path[BOLD_01].metadata == {"EchoTime": 0.031}  # dataset-level values not merged
    assert by_path[BOLD_02].metadata is None
    assert not by_path[BOLD_02].has_sidecar


def test_extension_filter_ignored(bids_builder):
    layout = _layout(bids_builder)
    assert len(bidsio.acquisitions(layout, subject="01", suffix="T1w", extension=".json")) == 1


def test_series_key():
    entities = {"subject": "01", "session": "1", "task": "rest", "run": "2", "suffix": "bold", "extension": ".nii.gz"}
    assert bidsio.series_key(entities) == (("session", "1"), ("task", "rest"), ("suffix", "bold"))
    assert bidsio.series_key(entities, ("subject", "run", "session")) == (("task", "rest"), ("suffix", "bold"))
