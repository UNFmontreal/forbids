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
DEBUG = bool(os.environ.get("DEBUG", False))
lgr.setLevel(logging.DEBUG if DEBUG else logging.INFO)


class BIDSJSONError(ValidationError):
    # class to represent BIDS metadata error
    pass


class BIDSFileError(ValidationError):
    # class to represent error of BIDS file missing or unexpected
    pass


class MissingSidecarError(BIDSFileError):
    # class to represent an acquisition of a planned series without its own sidecar
    pass


class RuleIssueError(ValidationError):
    # class to represent an `optional` rule that cannot be evaluated for a session
    pass


class ProtocolSchemaError(Exception):
    # an invalid protocol schema file in the `.forbids` folder (detected before validating anything)
    pass


@dataclass
class SeriesSchema:
    relpath: str
    entities: dict
    validator: Any
    instrument_tags: list[str]
    rule: rules.Rule
    min_runs: int
    max_runs: int


def load_protocol(ref_layout: bids.BIDSLayout, session) -> list[SeriesSchema]:
    # load and check every series schema applicable to the session; raises ProtocolSchemaError
    protocol = []
    for ref_sidecar in ref_layout.get(session=[session, None], extension=".json"):
        relpath = ref_sidecar.relpath
        try:
            sidecar_schema = json.loads(Path(ref_sidecar.path).read_text())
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


def validate(bids_layout: bids.BIDSLayout, **entities: dict[str, str | list]):
    # validates the data specified by entities using the schema present in the `.forbids` folder
    # raises ProtocolSchemaError before validating anything if the protocol schema is invalid

    ref_layout = bids.BIDSLayout(os.path.join(bids_layout.root, schema.FORBIDS_SCHEMA_FOLDER), validate=False)
    # series schemas for the session or ones factored at a higher level
    protocol = load_protocol(ref_layout, entities.get("session"))

    subjects = bids_layout.get_subject(subject=entities.pop("subject"))

    is_multisession = len(bids_layout.get_session())
    is_session_specific = len(ref_layout.get_session())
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
            if is_session_specific:
                sessions = [query_entities["session"]]
            else:
                sessions = bids_layout.get_session(subject=subject, session=entities["session"]) or [
                    bids.layout.Query.NONE
                ]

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
                        yield BIDSFileError(f"Missing series {expected_sidecar}")
                    continue  # run counts only apply to present series

                num_runs = len(acquisitions)
                if num_runs < series.min_runs:
                    yield BIDSFileError(
                        f"Expected at least {series.min_runs} runs for {expected_sidecar}, found {num_runs}"
                    )
                elif num_runs > series.max_runs:
                    yield BIDSFileError(
                        f"Expected at most {series.max_runs} runs for {expected_sidecar}, found {num_runs}"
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
            yield BIDSFileError(f"Unexpected acquisition {acq.relpath}")
        else:
            lgr.debug("ignoring %s: no acquisition sidecar and no series schema", acq.relpath)


def _supported(acquisitions) -> set[str]:
    return {acq.entities["datatype"] for acq in acquisitions if tagconfig.is_supported(acq.entities["datatype"])}


def add_path_note_to_error(validator, sidecar_data, filepath):
    # add the path to the json files that triggers the error
    # for better reporting in process_validation

    for error in validator.iter_errors(sidecar_data):
        error.add_note(filepath)
        yield error


def process_validation(layout, subject, session):
    # run validation on the BIDS layout and specified subject/session
    # format errors for not-to-verbose pretty printing

    no_error = True
    try:
        errors = list(validate(layout, subject=subject, session=session))
    except ProtocolSchemaError as error:
        lgr.error("invalid protocol schema: %s", error)
        lgr.error("The dataset failed to comply to the protocol.")
        return False
    for error in errors:
        no_error = False

        lgr.error(
            "%s %s %s : %s",
            error.__class__.__name__,
            error.__notes__[0] if hasattr(error, "__notes__") else "",
            ".".join([str(e) for e in error.absolute_path]),
            error.message,
        )
        lgr.debug(error)
    if no_error:
        lgr.info("The dataset was successfully checked as compliant to the protocol.")
    else:
        lgr.error("The dataset failed to comply to the protocol.")
    return no_error
