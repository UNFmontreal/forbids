"""Instrument keys and session values (design D5).

Acquisitions are validated per series against their own sidecar. Session values are only needed
to evaluate the `optional` rule of a series absent from a session, and are resolved lazily for the
fields that rule references: unreferenced fields are never compared across acquisitions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Iterable

INSTRUMENT_PROPERTY = "__instrument__"


class MissingTagError(KeyError):
    """Instrument tags missing from an acquisition's metadata."""

    def __init__(self, tags: list[str]):
        super().__init__(tags)
        self.tags = tags

    def __str__(self) -> str:
        return f"missing instrument tag(s) {', '.join(self.tags)}"


def tag_value(value: Any) -> str:
    """String form of a tag value in an instrument key (numbers, eg. MagneticFieldStrength, included)."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, int):
        return str(int(value))
    return str(value)


def instrument_key(metadata: dict[str, Any], tags: list[str]) -> str:
    """Values of the instrument tags joined with `-`; raises MissingTagError if any tag is absent."""
    missing = [tag for tag in tags if tag not in metadata]
    if missing:
        raise MissingTagError(missing)
    return "-".join(tag_value(metadata[tag]) for tag in tags)


@dataclass
class Resolution:
    """Session values of referenced fields."""

    values: dict[str, Any] = field(default_factory=dict)  # fields with a single value
    missing: list[str] = field(default_factory=list)  # fields absent from all acquisitions
    ambiguous: dict[str, dict[str, list[str]]] = field(default_factory=dict)  # field -> value -> files

    @property
    def complete(self) -> bool:
        """Whether every referenced field resolved to a single value."""
        return not self.missing and not self.ambiguous


def resolve(fields: Iterable[str], acquisitions: Iterable[Any]) -> Resolution:
    """Resolve each field to its value in the own sidecars of the session's acquisitions.

    acquisitions: objects with `relpath` and `metadata` (own sidecar dict, or None when absent).
    """
    acquisitions = [acq for acq in acquisitions if acq.metadata is not None]
    resolution = Resolution()
    for name in fields:
        by_value: dict[str, list[str]] = {}
        values: dict[str, Any] = {}
        for acq in acquisitions:
            if name in acq.metadata:
                value = acq.metadata[name]
                rendered = json.dumps(value, sort_keys=True)
                values[rendered] = value
                by_value.setdefault(rendered, []).append(acq.relpath)
        if not by_value:
            resolution.missing.append(name)
        elif len(by_value) > 1:
            resolution.ambiguous[name] = {tag_value(values[k]): sorted(files) for k, files in by_value.items()}
        else:
            resolution.values[name] = next(iter(values.values()))
    return resolution
