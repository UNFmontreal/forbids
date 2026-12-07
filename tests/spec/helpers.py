"""Dataset and hand-built protocol helpers shared by spec conformance tests."""

# pylint: disable=missing-function-docstring
from __future__ import annotations

from pathlib import Path
from typing import Any

from adapter import const_props, target_series_schema, write_series_schema

T1W_SCHEMA = "sub-ref/anat/sub-ref_T1w.json"
BOLD_SCHEMA = "sub-ref/func/sub-ref_task-rest_bold.json"
DWI_SCHEMA = "sub-ref/dwi/sub-ref_dwi.json"

# fields used in hand-built protocols (a subset of what init would constrain)
PROTOCOL_FIELDS = ("Manufacturer", "EchoTime", "RepetitionTime", "FlipAngle")


def protocol_variant(params: dict[str, Any], instrument: dict[str, Any], fields=PROTOCOL_FIELDS) -> dict[str, Any]:
    merged = dict(params, **instrument)
    return const_props({k: merged[k] for k in fields if k in merged})


def write_protocol(
    root: Path,
    relpath: str,
    params: dict[str, Any],
    instruments: list[dict[str, Any]],
    instrument_tags: tuple[str, ...] = ("Manufacturer",),
    **bids_block: Any,
) -> dict[str, Any]:
    """Write a target-format series schema with one exact-value variant per instrument."""
    tags = list(instrument_tags)
    variants = {"-".join(str(i[t]) for t in tags): protocol_variant(params, i) for i in instruments}
    schema = target_series_schema(variants, tags, **bids_block)
    write_series_schema(root, relpath, schema)
    return schema
