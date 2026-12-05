#   -------------------------------------------------------------
#   Licensed under the MIT License. See LICENSE in project root for information.
#   -------------------------------------------------------------
from __future__ import annotations

import json
import logging
import os
from collections import Counter
from importlib.resources import files

import bids
from jsonschema.exceptions import ValidationError

from . import bidsio, instrument, schema

configs = {}
lgr = logging.getLogger(__name__)

DEBUG = bool(os.environ.get("DEBUG", False))
lgr.setLevel(logging.DEBUG if DEBUG else logging.INFO)


def get_config(datatype):
    if datatype in ["anat", "func", "dwi", "swi", "fmap"]:
        modality = "mri"
    elif datatype in ["eeg", "meg"]:
        modality = "meeg"
    # TODO: add more datatype
    else:
        raise ValueError("unknown data type")
    if modality not in configs:
        cfg_pth = files("forbids").joinpath(f"config/{modality}_tags.json")
        lgr.debug("loading config %s", cfg_pth)
        configs[modality] = json.loads(cfg_pth.read_text())
    return configs[modality]


def initialize(
    bids_layout: bids.BIDSLayout,
    uniform_instruments: bool = True,
    uniform_sessions: bool = False,
    version_specific: bool = False,
) -> bool:
    # generates schemas from exemplar data for all series
    # (data files sharing entities, factoring subject, run and session if uniform_sessions)
    # only acquisitions with their own sidecar are used as exemplars
    # attempts to group exemplar data by shared instrument tags going from coarser to finer grouping
    # if uniform_instruments is false, it also allows to group per unique instruments

    factored = ("subject", "run") + (("session",) if uniform_sessions else ())
    successes = []

    for datatype in bids_layout.get_datatype():
        lgr.info("processing %s", datatype)
        # group acquisitions in series: should result in 1+ series per sequence
        # (eg. rec- acq- variants are distinct series)
        series = {}
        for acq in bidsio.acquisitions(bids_layout, datatype=datatype):
            series.setdefault(bidsio.series_key(acq.entities, factored), []).append(acq)

        for key, series_acquisitions in series.items():
            series_entities = dict(key)
            if not any(acq.has_sidecar for acq in series_acquisitions):
                lgr.info(
                    "no acquisition sidecar for %s, no schema generated",
                    _series_path(bids_layout, series_entities),
                )
                continue
            success = generate_series_model(
                bids_layout,
                series_entities,
                series_acquisitions,
                uniform_instruments=uniform_instruments,
                version_specific=version_specific,
            )
            successes.append(success)
    return all(successes)


def _series_path(bids_layout: bids.BIDSLayout, series_entities: dict) -> str:
    # relative path of the series schema in the protocol folder
    return bids_layout.build_path(dict(series_entities, subject="ref", extension=".json"), absolute_paths=False)


def generate_series_model(
    bids_layout: bids.BIDSLayout,
    series_entities: dict,
    series_acquisitions: list[bidsio.Acquisition],
    uniform_instruments: bool = True,
    version_specific: bool = False,
) -> bool:
    # generates the schema of a single series from its exemplar acquisitions (those with own sidecar)
    # attempts to group exemplar data by shared instrument tags going from coarser to finer grouping
    # if uniform_instruments is false, it also allows to group per unique instruments

    config = get_config(series_entities.get("datatype"))
    grouping_tags = config["instrument"]["grouping_tags"].copy()
    if not uniform_instruments:
        # add instrument-uid based grouping as the last resort
        grouping_tags.extend(config["instrument"]["uid_tags"])
    if version_specific:
        # add version-tag based grouping as the last resort
        grouping_tags.extend(config["instrument"]["version_tags"])

    series_name = _series_path(bids_layout, series_entities)
    exemplars = [acq for acq in series_acquisitions if acq.has_sidecar]
    # only group by instrument tags present in the exemplars
    available_tags = [tag for tag in grouping_tags if any(tag in acq.metadata for acq in exemplars)]

    instrument_query_tags = []
    # try grouping from more global to finer, (eg. first manufacturer, then scanner, then scanner+coil, ...)
    # and keep the first grouping for which each group is consistent with its exemplar
    for instrument_tag in available_tags:
        # cumulate instrument tags for query
        instrument_query_tags.append(instrument_tag)

        exemplars_by_instrument_group = {}
        grouped_exemplars = []
        # groups exemplars by instrument tags, excluding those lacking a tag
        for acq in exemplars:
            missing = [tag for tag in instrument_query_tags if tag not in acq.metadata]
            if missing:
                lgr.warning(
                    "excluding %s from exemplars: missing instrument tag(s) %s", acq.relpath, ", ".join(missing)
                )
                continue
            instr_grp = tuple((instr_tag, acq.metadata[instr_tag]) for instr_tag in instrument_query_tags)
            exemplars_by_instrument_group.setdefault(instr_grp, []).append(acq)
            grouped_exemplars.append(acq)
        if not grouped_exemplars:
            lgr.warning("failed to group %s with %s: no exemplar", series_name, str(instrument_query_tags))
            continue

        try:
            # attempt to generate the schema
            json_schema = schema.acquisitions2seriesschema(
                exemplars_by_instrument_group, config_props=config["properties"]
            )
        except ValidationError as error:
            lgr.warning("failed to group %s with %s", series_name, str(instrument_query_tags))
            lgr.warning(
                "%s %s : %s found %s",
                (error.__notes__ or [""])[0] if hasattr(error, "__notes__") else "",
                ".".join([str(e) for e in error.absolute_path]),
                error.message,
                error.instance if "required" not in error.message else "",
            )
            continue  # move on to next instrument grouping

        # one instrument grouping scheme worked!
        runs = Counter((acq.entities["subject"], acq.entities.get("session")) for acq in series_acquisitions)
        instruments_non_optional = {
            instrument.instrument_key(acq.metadata, instrument_query_tags) for acq in grouped_exemplars
        }
        runs_per_session = [runs.get(subject_session, 0) for subject_session in _sessions(bids_layout, series_entities)]

        # generate paths and folder
        schema_path_abs = os.path.join(bids_layout.root, schema.FORBIDS_SCHEMA_FOLDER, series_name)
        os.makedirs(os.path.dirname(schema_path_abs), exist_ok=True)

        # add BIDS custom json structure
        json_schema["bids"] = {
            "instrument_tags": instrument_query_tags,
            "optional": False,
            "required_for_instruments": sorted(instruments_non_optional),
            "min_runs": min(runs_per_session),
            "max_runs": max(runs_per_session),
        }
        with open(schema_path_abs, "w") as fd:
            json.dump(json_schema, fd, indent=2)

        lgr.info("Successfully generated schema with grouping %s", str(instrument_query_tags))
        return True

    lgr.error("failed to generate a schema for %s", series_name)
    return False


def _sessions(bids_layout: bids.BIDSLayout, series_entities: dict) -> list[tuple[str, str | None]]:
    # (subject, session) pairs the series applies to: all of them, or those of its session if session-specific
    pairs = []
    for subject in bids_layout.get_subjects():
        for session in bids_layout.get_sessions(subject=subject) or [None]:
            if "session" not in series_entities or session == series_entities["session"]:
                pairs.append((subject, session))
    return pairs
