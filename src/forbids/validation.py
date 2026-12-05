from __future__ import annotations

import logging
import os

import bids
from jsonschema.exceptions import ValidationError

from . import bidsio, instrument, schema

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


def validate(bids_layout: bids.BIDSLayout, **entities: dict[str, str | list]):
    # validates the data specified by entities using the schema present in the `.forbids` folder

    ref_layout = bids.BIDSLayout(os.path.join(bids_layout.root, schema.FORBIDS_SCHEMA_FOLDER), validate=False)

    # get sidecars for the session or ones factored at a higher level
    ref_sidecars = ref_layout.get(session=[entities.get("session"), None], extension=".json")

    subjects = bids_layout.get_subject(subject=entities.pop("subject"))

    is_multisession = len(bids_layout.get_session())
    is_session_specific = len(ref_layout.get_session())
    if is_multisession:
        lgr.info("The dataset is multi-session.")

    # acquisitions of the validated subjects/sessions not yet matched to a series
    unmatched = {
        acq.relpath: acq for acq in bidsio.acquisitions(bids_layout, subject=subjects, session=entities["session"])
    }

    for ref_sidecar in ref_sidecars:
        lgr.info("validating %s", str(ref_sidecar.relpath))
        # load the schema
        sidecar_schema = ref_sidecar.get_dict()
        bidsfile_constraints = sidecar_schema.pop("bids", dict())
        query_entities = ref_sidecar.entities.copy()

        for entity in schema.ALT_ENTITIES:
            if entity not in query_entities:
                query_entities[entity] = bids.layout.Query.NONE
        validator = schema.get_validator(sidecar_schema)

        for subject in subjects:
            query_entities["subject"] = subject
            if is_session_specific:
                sessions = [query_entities["session"]]
            else:
                sessions = bids_layout.get_session(subject=subject, session=entities["session"]) or [
                    bids.layout.Query.NONE
                ]

            for session in sessions:
                lgr.info("validating sub-%s %s", subject, "ses-" + session if isinstance(session, str) else "")
                query_entities["session"] = session
                non_null_entities = {k: v for k, v in query_entities.items() if not isinstance(v, bids.layout.Query)}
                expected_sidecar = bids_layout.build_path(non_null_entities, absolute_paths=False)

                lgr.debug(query_entities)

                # instrument of the session, from its acquisitions' own sidecars (used if the series is absent)
                instrument_tags = bidsfile_constraints["instrument_tags"]
                session_values = instrument.resolve(
                    instrument_tags, bidsio.acquisitions(bids_layout, subject=subject, session=session)
                )
                session_instrument_key = (
                    instrument.instrument_key(session_values.values, instrument_tags)
                    if session_values.complete
                    else None
                )

                acquisitions = bidsio.acquisitions(bids_layout, **query_entities)

                if not acquisitions:
                    if not bidsfile_constraints.get("optional", False):
                        if session_instrument_key in bidsfile_constraints.get("required_for_instruments", []):
                            yield BIDSFileError(f"{expected_sidecar}", "no match")
                            continue  # no point going further
                    else:
                        lgr.info(f"optional {ref_sidecar.relpath} not present for sub-{subject} ses-{session}")

                num_sidecars = len(acquisitions)
                min_runs = bidsfile_constraints.get("min_runs", 0)
                max_runs = bidsfile_constraints.get("max_runs", 1e10)

                if num_sidecars < min_runs:
                    yield BIDSFileError(
                        f"Expected at least {min_runs} runs for {expected_sidecar}, found {num_sidecars}"
                    )
                elif num_sidecars > max_runs:
                    yield BIDSFileError(
                        f"Expected at most {max_runs} runs for {expected_sidecar}, found {num_sidecars}"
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
                        sidecar_data = schema.prepare_metadata(acq.metadata, instrument_tags)
                    except instrument.MissingTagError as missing:
                        error = BIDSJSONError(f"{missing} in {acq.relpath}")
                        error.add_note(acq.relpath)
                        yield error
                        continue
                    yield from add_path_note_to_error(validator, sidecar_data, acq.relpath)
    for acq in unmatched.values():
        if acq.has_sidecar:
            yield BIDSFileError(f"Unexpected acquisition {acq.relpath}")
        else:
            lgr.debug("ignoring %s: no acquisition sidecar and no series schema", acq.relpath)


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
    for error in validate(layout, subject=subject, session=session):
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
