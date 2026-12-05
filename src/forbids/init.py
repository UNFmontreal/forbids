#   -------------------------------------------------------------
#   Licensed under the MIT License. See LICENSE in project root for information.
#   -------------------------------------------------------------
from __future__ import annotations

import json
import logging
import os
from collections import OrderedDict
from importlib.resources import files

import bids
from jsonschema.exceptions import ValidationError

from . import schema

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
    instrument_grouping_tags: tuple = tuple(),
) -> None:
    # generates schemas from exemplar data for all unique set of entities
    # (but factoring subject, run and session if uniform_sessions)
    # attempts to group exemplar data by shared instrument tags going from coarser to finer grouping
    # if uniform_instruments is false, it also allows to group per unique instruments

    all_datatypes = bids_layout.get_datatype()

    # group by instrument tags across subject, (session) and runs
    excl_ents = ["subject", "run"] + (["session"] if uniform_sessions else [])

    successes = []

    for datatype in all_datatypes:
        lgr.info("processing %s", datatype)
        # list all unique sets of entities for this datatype
        # should results in 1+ set per series, unless scanner differences requires separate series
        # or results in different number of output series from the same sequence (eg. rec- acq-)
        unique_series_entities = []
        all_sidecars = bids_layout.get(datatype=datatype, extension=".json")
        for sidecar in all_sidecars:
            ents = tuple((k, v) for k, v in sidecar.entities.items() if k not in excl_ents)
            if ents not in unique_series_entities:
                unique_series_entities.append(ents)

        for series_entities in unique_series_entities:
            series_entities = dict(series_entities)
            for entity in schema.ALT_ENTITIES:
                if entity not in series_entities:
                    series_entities[entity] = bids.layout.Query.NONE
            success = generate_series_model(
                bids_layout,
                uniform_instruments=uniform_instruments,
                version_specific=version_specific,
                **series_entities,
            )
            successes.append(success)
    return all(successes)


def generate_series_model(
    bids_layout: bids.BIDSLayout,
    uniform_instruments: bool = True,
    uniform_sessions: bool = True,
    version_specific: bool = False,
    **series_entities: dict,
):
    # generates schemas from exemplar data for single set of entities describing the "series"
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

    # list all unique instruments and models for this datatype
    instrument_groups = OrderedDict()

    for tag in grouping_tags:
        getter = f"get_{tag}"
        if hasattr(bids_layout, getter):
            instrument_groups[tag] = getattr(bids_layout, getter)(**series_entities)

    non_null_entities = {k: v for k, v in series_entities.items() if not isinstance(v, bids.layout.Query)}
    series_name = bids_layout.build_path(dict(non_null_entities, subject="ref"), absolute_paths=False)
    series_sidecars = bids_layout.get(**series_entities)

    instrument_query_tags = []
    # try grouping from more global to finer, (eg. first manufacturer, then scanner, then scanner+coil, ...)
    # and keep the first grouping for which each group is consistent with its exemplar
    for instrument_tag in instrument_groups:
        # cumulate instrument tags for query
        instrument_query_tags.append(instrument_tag)

        sidecars_by_instrument_group = {}
        # groups sidecars by instrument tags
        for sc in series_sidecars:
            sidecar_data = sc.get_dict()
            instr_grp = tuple(
                (instr_tag, sidecar_data.get(instr_tag, "unknown")) for instr_tag in instrument_query_tags
            )
            sidecars_by_instrument_group.setdefault(instr_grp, []).append(sc)

        try:
            # attempt to generate the schema
            json_schema = schema.sidecars2seriesschema(sidecars_by_instrument_group, config_props=config["properties"])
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

        instruments_non_optional = set()
        # one instrument grouping scheme worked!
        runs_per_session = []
        for subject in bids_layout.get_subjects():
            for session in bids_layout.get_session(subject=subject) or [bids.layout.Query.NONE]:
                session_series = bids_layout.get(subject=subject, session=session, **series_entities)
                num_series = len(session_series)
                runs_per_session.append(num_series)
                if num_series:
                    instruments_non_optional.add(
                        schema.get_instrument_key(session_series[0].get_dict(), instrument_query_tags)
                    )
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
