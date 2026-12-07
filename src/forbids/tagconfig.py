"""Tag configurations per modality, with datatypes resolved from the BIDS specification (design D8).

A datatype is supported when the BIDS schema maps it to a modality and forbids ships a tag
configuration `config/<modality>_tags.json` for that modality.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from importlib.resources import files
from typing import Any

from bidsschematools.schema import load_schema

lgr = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def datatype_modalities() -> dict[str, str]:
    """Map each BIDS datatype to its modality, per the installed BIDS schema."""
    bids_schema = load_schema()
    lgr.debug("datatypes from BIDS schema version %s", bids_schema["bids_version"])
    mapping = {}
    for modality, rule in bids_schema["rules"]["modalities"].items():
        for datatype in rule["datatypes"]:
            mapping[datatype] = modality
    return mapping


@lru_cache(maxsize=None)
def modality_config(modality: str) -> dict[str, Any] | None:
    """Tag configuration shipped for a modality, or None if there is none."""
    config_file = files("forbids").joinpath(f"config/{modality}_tags.json")
    if not config_file.is_file():
        return None
    lgr.debug("loading config %s", config_file)
    return json.loads(config_file.read_text(encoding="utf-8"))


def datatype_config(datatype: str) -> dict[str, Any] | None:
    """Tag configuration for a datatype, or None if the datatype is not supported."""
    modality = datatype_modalities().get(datatype)
    return modality_config(modality) if modality else None


def is_supported(datatype: str) -> bool:
    """Whether a tag configuration exists for the datatype."""
    return datatype_config(datatype) is not None
