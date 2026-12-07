"""Validation of acquisitions against the protocol schema, reporting errors by kind."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import bids
from jsonschema.exceptions import SchemaError, ValidationError

from . import bidsio, instrument, rules, schema, tagconfig

lgr = logging.getLogger(__name__)


class BIDSJSONError(ValidationError):
    """BIDS metadata error."""

    kind = "metadata"


class BIDSFileError(ValidationError):
    """Error of a BIDS file missing or unexpected."""

    kind = "file"


class MissingSeriesError(BIDSFileError):
    """A required series is absent from a session."""

    kind = "missing"


class UnexpectedAcquisitionError(BIDSFileError):
    """An acquisition (with its own sidecar) matching no series schema."""

    kind = "unexpected"


class RunCountError(BIDSFileError):
    """A present series has fewer or more runs than allowed."""

    kind = "runs"


class MissingSidecarError(BIDSFileError):
    """An acquisition of a planned series without its own sidecar."""

    kind = "sidecar"


class RuleIssueError(ValidationError):
    """An `optional` rule that cannot be evaluated for a session."""

    kind = "rule"


def _with_file(error: ValidationError, path: str) -> ValidationError:
    """Attach the file (or expected path) the error is about."""
    error.add_note(path)
    return error


def error_kind(error: ValidationError) -> str:
    """Kind of a reported error: missing, unexpected, runs, sidecar, rule, instrument or metadata."""
    kind = getattr(error, "kind", None)
    if kind:
        return kind
    # errors from a series schema validator: the synthetic `__instrument__` or a metadata field
    return "instrument" if list(error.absolute_path) == ["__instrument__"] else "metadata"


def error_file(error: ValidationError) -> str | None:
    """File, or expected path, the error is about."""
    notes = getattr(error, "__notes__", None)
    return notes[0] if notes else None


def format_error(error: ValidationError) -> str:
    """One-line report of an error: kind, file, field and message."""
    field = ".".join(str(p) for p in error.absolute_path)
    message = error.message
    if field and not isinstance(error.instance, (dict, list)):
        message += f" (found {error.instance!r})"
    return " ".join(part for part in (error_kind(error), error_file(error), field) if part) + f": {message}"


class ProtocolSchemaError(Exception):
    """An invalid protocol schema file in the `.forbids` folder (detected before validating anything)."""


@dataclass
class SeriesSchema:
    """A series schema of the protocol, with its validator and constraints."""

    relpath: str
    entities: dict
    validator: Any
    instrument_tags: list[str]
    rule: rules.Rule
    min_runs: int
    max_runs: int


def _as_list(value) -> list:
    """Session label(s) as a list; None stands for the session-less data."""
    if value is None:
        return [bids.layout.Query.NONE]
    return list(value) if isinstance(value, (list, tuple)) else [value]


def load_protocol(ref_layout: bids.BIDSLayout, session=None) -> list[SeriesSchema]:
    """Load and check every series schema applicable to the session label(s).

    These are the schemas of those sessions and the schemas factored across sessions.
    Raises ProtocolSchemaError if one is invalid.
    """
    sessions = _as_list(session)
    if bids.layout.Query.NONE not in sessions:
        sessions.append(bids.layout.Query.NONE)
    protocol = []
    for ref_sidecar in ref_layout.get(session=sessions, extension=".json"):
        relpath = ref_sidecar.relpath
        try:
            sidecar_schema = json.loads(Path(ref_sidecar.path).read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ProtocolSchemaError(f"{relpath}: invalid JSON: {error}") from None
        constraints = sidecar_schema.pop("bids", None)
        if not isinstance(constraints, dict) or not isinstance(constraints.get("instrument_tags"), list):
            raise ProtocolSchemaError(f"{relpath}: missing or invalid `bids` block (instrument_tags)")
        try:
            validator = schema.get_validator(sidecar_schema)
        except SchemaError as error:
            raise ProtocolSchemaError(f"{relpath}: invalid JSON Schema: {error.message}") from None
        try:
            rule = rules.compile_rule(constraints.get("optional", False))
        except rules.RuleError as error:
            raise ProtocolSchemaError(f"{relpath}: {error}") from None
        protocol.append(
            SeriesSchema(
                relpath=relpath,
                entities=ref_sidecar.entities.copy(),
                validator=validator,
                instrument_tags=constraints["instrument_tags"],
                rule=rule,
                min_runs=constraints.get("min_runs", 0),
                max_runs=constraints.get("max_runs", float("inf")),
            )
        )
    return protocol


def validate(  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    bids_layout: bids.BIDSLayout, **entities: dict[str, str | list]
):
    """Validate the data specified by entities using the schema present in the `.forbids` folder.

    Yields the errors found. Raises ProtocolSchemaError before validating anything if the protocol schema is invalid.
    """
    ref_layout = bids.BIDSLayout(os.path.join(bids_layout.root, schema.FORBIDS_SCHEMA_FOLDER), validate=False)
    # series schemas for the session or ones factored at a higher level
    protocol = load_protocol(ref_layout, entities.get("session"))

    subjects = bids_layout.get_subject(subject=entities.pop("subject"))

    is_multisession = len(bids_layout.get_session())
    if is_multisession:
        lgr.info("The dataset is multi-session.")

    # acquisitions of the validated subjects/sessions not yet matched to a series
    unmatched = {
        acq.relpath: acq for acq in bidsio.acquisitions(bids_layout, subject=subjects, session=entities["session"])
    }
    session_acquisitions = {}

    for series in protocol:
        lgr.info("validating %s", series.relpath)
        query_entities = series.entities.copy()
        for entity in schema.ALT_ENTITIES:
            if entity not in query_entities:
                query_entities[entity] = bids.layout.Query.NONE

        for subject in subjects:
            query_entities["subject"] = subject
            subject_sessions = bids_layout.get_session(subject=subject, session=entities["session"])
            if "session" in series.entities:
                # session-specific series: only checked for that session, when validated
                sessions = [s for s in subject_sessions if s == series.entities["session"]]
            else:
                sessions = subject_sessions or [bids.layout.Query.NONE]

            for session in sessions:
                session_label = "ses-" + session if isinstance(session, str) else ""
                lgr.info("validating sub-%s %s", subject, session_label)
                query_entities["session"] = session
                non_null_entities = {k: v for k, v in query_entities.items() if not isinstance(v, bids.layout.Query)}
                expected_sidecar = bids_layout.build_path(non_null_entities, absolute_paths=False)

                acquisitions = bidsio.acquisitions(bids_layout, **query_entities)

                if not acquisitions:
                    key = (subject, session)
                    if key not in session_acquisitions:
                        session_acquisitions[key] = bidsio.acquisitions(bids_layout, subject=subject, session=session)
                    try:
                        may_be_absent = series.rule.evaluate(session_acquisitions[key])
                    except rules.RuleEvaluationError as error:
                        issue = RuleIssueError(
                            f"optional rule {series.rule.text!r} of {expected_sidecar} cannot be evaluated: {error}"
                        )
                        issue.add_note(expected_sidecar)
                        yield issue
                        continue
                    if may_be_absent:
                        lgr.info("optional %s not present for sub-%s %s", series.relpath, subject, session_label)
                    else:
                        yield _with_file(MissingSeriesError(f"Missing series {expected_sidecar}"), expected_sidecar)
                    continue  # run counts only apply to present series

                num_runs = len(acquisitions)
                if num_runs < series.min_runs:
                    yield _with_file(
                        RunCountError(f"Expected at least {series.min_runs} runs, found {num_runs}"), expected_sidecar
                    )
                elif num_runs > series.max_runs:
                    yield _with_file(
                        RunCountError(f"Expected at most {series.max_runs} runs, found {num_runs}"), expected_sidecar
                    )

                for acq in acquisitions:
                    unmatched.pop(acq.relpath, None)
                    if not acq.has_sidecar:
                        error = MissingSidecarError(f"No acquisition sidecar for {acq.relpath}")
                        error.add_note(acq.relpath)
                        yield error
                        continue
                    lgr.debug("validating %s", acq.relpath)
                    try:
                        sidecar_data = schema.prepare_metadata(acq.metadata, series.instrument_tags)
                    except instrument.MissingTagError as missing:
                        error = BIDSJSONError(f"{missing} in {acq.relpath}")
                        error.add_note(acq.relpath)
                        yield error
                        continue
                    yield from add_path_note_to_error(series.validator, sidecar_data, acq.relpath)
    unsupported = sorted({acq.entities["datatype"] for acq in unmatched.values()} - _supported(unmatched.values()))
    for datatype in unsupported:
        lgr.warning("not checking unsupported datatype %s (no tag configuration for its modality)", datatype)
    for acq in unmatched.values():
        if acq.entities["datatype"] in unsupported:
            continue
        if acq.has_sidecar:
            yield _with_file(UnexpectedAcquisitionError("Unexpected acquisition (no series schema)"), acq.relpath)
        else:
            lgr.debug("ignoring %s: no acquisition sidecar and no series schema", acq.relpath)


def _supported(acquisitions) -> set[str]:
    """Datatypes of the acquisitions that have a tag configuration."""
    return {acq.entities["datatype"] for acq in acquisitions if tagconfig.is_supported(acq.entities["datatype"])}


def add_path_note_to_error(validator, sidecar_data, filepath):
    """Add the path of the file that triggers the error, for better reporting in process_validation."""
    for error in validator.iter_errors(sidecar_data):
        error.add_note(filepath)
        yield error


def process_validation(layout, subject, session):
    """Run validation on the BIDS layout and specified subject/session, and log the errors found.

    Returns whether the data complies to the protocol.
    """
    no_error = True
    try:
        errors = list(validate(layout, subject=subject, session=session))
    except ProtocolSchemaError as error:
        lgr.error("invalid protocol schema: %s", error)
        lgr.error("The dataset failed to comply to the protocol.")
        return False
    for error in errors:
        no_error = False
        lgr.error("%s", format_error(error))
        lgr.debug(error)
    if no_error:
        lgr.info("The dataset was successfully checked as compliant to the protocol.")
    else:
        lgr.error("The dataset failed to comply to the protocol.")
    return no_error
