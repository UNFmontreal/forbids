"""Access to acquisitions (data files) and their own sidecars in a BIDS layout.

forbids checks what conversion produced for each acquisition: the metadata of a data file is
only its own sidecar (same folder, same name with `.json`). BIDS inheritance is deliberately not
applied, as higher-level sidecars are aggregated or hand-written (see design D4).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import bids

# extensions of files that are not acquisitions (sidecars and companion files)
NON_DATA_EXTENSIONS = {
    ".json",
    ".tsv",
    ".tsv.gz",
    ".bval",
    ".bvec",
    ".txt",
    ".md",
    ".rst",
}


@dataclass(frozen=True)
class Acquisition:
    """A data file with its own sidecar metadata (None when it has no own sidecar)."""

    file: bids.layout.BIDSFile
    relpath: str
    entities: dict[str, Any]
    metadata: dict[str, Any] | None

    @property
    def has_sidecar(self) -> bool:
        """Whether the acquisition has its own sidecar."""
        return self.metadata is not None


def is_data_file(bids_file: bids.layout.BIDSFile) -> bool:
    """Whether the file is an acquisition (has a datatype and is not a sidecar or companion file)."""
    entities = bids_file.get_entities(metadata=False)
    return "datatype" in entities and entities.get("extension") not in NON_DATA_EXTENSIONS


def own_sidecar_path(data_path: str | Path) -> Path:
    """Path of the sidecar of a data file: same folder and name, with the `.json` extension."""
    data_path = Path(data_path)
    stem = data_path.name.split(".")[0]
    return data_path.parent / f"{stem}.json"


def read_own_sidecar(data_path: str | Path) -> dict[str, Any] | None:
    """Content of the own sidecar of a data file, or None if it has none."""
    sidecar = own_sidecar_path(data_path)
    if not sidecar.exists():
        return None
    return json.loads(sidecar.read_text(encoding="utf-8"))


def acquisition(bids_file: bids.layout.BIDSFile) -> Acquisition:
    """Acquisition for a data file, with its own sidecar metadata."""
    return Acquisition(
        file=bids_file,
        relpath=bids_file.relpath,
        entities=bids_file.get_entities(metadata=False),
        metadata=read_own_sidecar(bids_file.path),
    )


def acquisitions(layout: bids.BIDSLayout, **filters: Any) -> list[Acquisition]:
    """Data files matching the entity filters (any `extension` filter is ignored), with their own sidecar."""
    filters = {k: v for k, v in filters.items() if k != "extension"}
    return [acquisition(f) for f in layout.get(**filters) if is_data_file(f)]


def series_key(entities: dict[str, Any], factored: tuple[str, ...] = ("subject", "run")) -> tuple:
    """Entities identifying the series of a data file: all but the factored ones and the extension."""
    return tuple((k, v) for k, v in entities.items() if k not in factored and k != "extension")
