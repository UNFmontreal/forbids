"""Adapter between spec conformance tests and the forbids implementation.

Spec tests express behavior only through this module. When the implementation's
API changes (phases A-F of the baseline-specs change), update this adapter, not the tests.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import bids
import jsonschema

SCHEMA_FOLDER = ".forbids"
SRC = Path(__file__).resolve().parents[2] / "src"

# ---------------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------------


@dataclass
class Issue:
    """A normalized validation error."""

    kind: str  # missing | unexpected | sidecar | runs | metadata | instrument | rule | conflict
    file: str | None = None  # relative path of the data file or expected path
    field: str | None = None  # dotted metadata field path
    message: str = ""


@dataclass
class ValidateResult:
    issues: list[Issue] = field(default_factory=list)
    load_error: Exception | None = None  # protocol schema could not be loaded
    logs: list[logging.LogRecord] = field(default_factory=list)

    def of_kind(self, kind: str) -> list[Issue]:
        return [i for i in self.issues if i.kind == kind]

    def on_field(self, name: str) -> list[Issue]:
        return [i for i in self.issues if i.field == name]

    @property
    def compliant(self) -> bool:
        return self.load_error is None and not self.issues


@dataclass
class InitResult:
    success: bool
    logs: list[logging.LogRecord] = field(default_factory=list)

    def messages(self, level: int = logging.WARNING) -> list[str]:
        return [r.getMessage() for r in self.logs if r.levelno >= level]


class _Collect(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record):
        self.records.append(record)


def _capture():
    handler = _Collect()
    logger = logging.getLogger("forbids")
    logger.addHandler(handler)
    return handler, lambda: logger.removeHandler(handler)


# ---------------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------------


def run_init(
    root: Path,
    session_specific: bool = False,
    scanner_specific: bool = False,
    version_specific: bool = False,
) -> InitResult:
    from forbids.init import initialize

    handler, detach = _capture()
    try:
        success = initialize(
            bids.BIDSLayout(root),
            uniform_sessions=not session_specific,
            uniform_instruments=not scanner_specific,
            version_specific=version_specific,
        )
    finally:
        detach()
    return InitResult(bool(success), handler.records)


# ---------------------------------------------------------------------------------
# protocol schema files
# ---------------------------------------------------------------------------------


def schema_files(root: Path) -> list[str]:
    folder = Path(root) / SCHEMA_FOLDER
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*.json")) if folder.exists() else []


def read_series_schema(root: Path, relpath: str) -> dict[str, Any]:
    return json.loads((Path(root) / SCHEMA_FOLDER / relpath).read_text())


def write_series_schema(root: Path, relpath: str, schema: dict[str, Any] | str) -> None:
    path = Path(root) / SCHEMA_FOLDER / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(schema if isinstance(schema, str) else json.dumps(schema, indent=2))


def const_props(params: dict[str, Any]) -> dict[str, Any]:
    """Exact-value constraints for every given field."""
    return {k: {"const": v} for k, v in params.items()}


def target_series_schema(
    variants: dict[str, dict[str, Any]],
    instrument_tags: list[str],
    optional: bool | str = False,
    min_runs: int = 1,
    max_runs: int = 1,
) -> dict[str, Any]:
    """Build a series schema in the target format (protocol-schema spec, design D3).

    variants: instrument key -> JSON Schema `properties` for that instrument.
    """
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {"__instrument__": {"enum": sorted(variants)}},
        "required": ["__instrument__"],
        "allOf": [
            {
                "if": {"properties": {"__instrument__": {"const": key}}},
                "then": {"type": "object", "properties": props, "required": list(props)},
            }
            for key, props in variants.items()
        ],
        "bids": {
            "instrument_tags": instrument_tags,
            "optional": optional,
            "min_runs": min_runs,
            "max_runs": max_runs,
        },
    }


def variant_schema(metadata: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """JSON Schema that forbids derives for one instrument variant from exemplar metadata and a tag config."""
    from forbids import schema

    return schema.metadata2schema(metadata, config)


def json_schema_errors(series_schema: dict[str, Any], metadata: dict[str, Any]) -> list[jsonschema.ValidationError]:
    """Validate metadata against a series schema with a standard draft 2020-12 validator."""
    schema = {k: v for k, v in series_schema.items() if k != "bids"}
    validator = jsonschema.Draft202012Validator(schema)
    return list(validator.iter_errors(metadata))


def instrument_key(metadata: dict[str, Any], tags: list[str]) -> str:
    return "-".join(str(metadata[t]) for t in tags)


# ---------------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------------


def _normalize(error) -> Issue:
    from jsonschema.exceptions import ValidationError

    from forbids import validation

    notes = getattr(error, "__notes__", None) or []
    file = notes[0] if notes else None
    message = error.message
    if isinstance(error, getattr(validation, "RuleIssueError", ())):
        return Issue("rule", file, None, message)
    if isinstance(error, getattr(validation, "MissingSidecarError", ())):
        return Issue("sidecar", file, None, message)
    if isinstance(error, validation.BIDSFileError):
        if message.startswith("Unexpected"):
            return Issue("unexpected", message.split()[-1], None, message)
        if "runs for" in message:
            return Issue("runs", None, None, message)
        return Issue("missing", message, None, message)
    if isinstance(error, ValidationError):
        path = ".".join(str(p) for p in error.absolute_path) or None
        if path == "__instrument__":
            return Issue("instrument", file, path, message)
        return Issue("metadata", file, path, message)
    return Issue("unknown", file, None, str(error))


def run_validate(root: Path, subject: str, session: str | None = None) -> ValidateResult:
    from forbids.validation import validate

    handler, detach = _capture()
    result = ValidateResult()
    sessions = [session] if session else [bids.layout.Query.NONE, bids.layout.Query.ANY]
    try:
        try:
            layout = bids.BIDSLayout(root)
            for error in validate(layout, subject=[subject], session=sessions):
                result.issues.append(_normalize(error))
        except Exception as exc:  # noqa: BLE001 - surfaced to tests as a load error
            result.load_error = exc
    finally:
        detach()
    result.logs = handler.records
    return result


# ---------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------


def run_cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    full_env = dict(os.environ, PYTHONPATH=str(SRC), **(env or {}))
    full_env.pop("DEBUG", None) if not (env and "DEBUG" in env) else None
    return subprocess.run(
        [sys.executable, "-m", "forbids.cli.run", *args],
        capture_output=True,
        text=True,
        env=full_env,
        timeout=300,
    )
