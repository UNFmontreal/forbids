#   -------------------------------------------------------------
#   Licensed under the MIT License. See LICENSE in project root for information.
#   -------------------------------------------------------------
"""Generation of the protocol schema from exemplar data (`forbids init`)."""

from __future__ import annotations

import json
import logging
import os
from collections import Counter

import bids
from jsonschema.exceptions import ValidationError

from . import bidsio, instrument, schema, tagconfig

lgr = logging.getLogger(__name__)


def initialize(
    bids_layout: bids.BIDSLayout,
    uniform_instruments: bool = True,
    uniform_sessions: bool = False,
    version_specific: bool = False,
) -> bool:
    """Generate schemas from exemplar data for all series.

    A series is made of data files sharing entities, factoring subject, run and session if uniform_sessions.
    Only acquisitions with their own sidecar are used as exemplars.
    Exemplar data are grouped by shared instrument tags, going from coarser to finer grouping;
    if uniform_instruments is false, it also allows to group per unique instruments.
    Returns whether a schema could be generated for every series.
    """
    factored = ("subject", "run") + (("session",) if uniform_sessions else ())
    failed = []

    # acquisitions of each (subject, session), to know the instrument of sessions lacking a series
    session_acquisitions = {}
    for acq in bidsio.acquisitions(bids_layout):
        session_acquisitions.setdefault((acq.entities["subject"], acq.entities.get("session")), []).append(acq)

    for datatype in bids_layout.get_datatype():
        config = tagconfig.datatype_config(datatype)
        if config is None:
            lgr.warning("skipping unsupported datatype %s (no tag configuration for its modality)", datatype)
            continue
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
                session_acquisitions,
                config,
                uniform_instruments=uniform_instruments,
                version_specific=version_specific,
            )
            if not success:
                failed.append(_series_path(bids_layout, series_entities))
    if failed:
        lgr.error("failed to generate a schema for %d series: %s", len(failed), ", ".join(failed))
    else:
        lgr.info("generated the protocol schema in %s", os.path.join(bids_layout.root, schema.FORBIDS_SCHEMA_FOLDER))
    return not failed


def _series_path(bids_layout: bids.BIDSLayout, series_entities: dict) -> str:
    # relative path of the series schema in the protocol folder
    return bids_layout.build_path(dict(series_entities, subject="ref", extension=".json"), absolute_paths=False)


def generate_series_model(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    bids_layout: bids.BIDSLayout,
    series_entities: dict,
    series_acquisitions: list[bidsio.Acquisition],
    session_acquisitions: dict[tuple, list[bidsio.Acquisition]],
    config: dict,
    uniform_instruments: bool = True,
    version_specific: bool = False,
) -> bool:
    """Generate the schema of a single series from its exemplar acquisitions (those with own sidecar).

    Exemplar data are grouped by shared instrument tags, going from coarser to finer grouping;
    if uniform_instruments is false, it also allows to group per unique instruments.
    Returns whether a schema could be generated.
    """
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
        sessions = _sessions(bids_layout, series_entities)
        runs = Counter((acq.entities["subject"], acq.entities.get("session")) for acq in series_acquisitions)
        present_runs = [runs[subject_session] for subject_session in sessions if runs[subject_session]]
        optional = derive_optional(series_name, instrument_query_tags, sessions, runs, session_acquisitions)

        # generate paths and folder
        schema_path_abs = os.path.join(bids_layout.root, schema.FORBIDS_SCHEMA_FOLDER, series_name)
        os.makedirs(os.path.dirname(schema_path_abs), exist_ok=True)

        # add BIDS custom json structure
        json_schema["bids"] = {
            "instrument_tags": instrument_query_tags,
            "optional": optional,
            "min_runs": min(present_runs),
            "max_runs": max(present_runs),
        }
        with open(schema_path_abs, "w", encoding="utf-8") as fd:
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


def _rule_literal(value) -> str:
    return repr(value) if isinstance(value, str) else str(value)


def derive_optional(  # pylint: disable=too-many-locals
    series_name: str,
    grouping_tags: list[str],
    sessions: list[tuple],
    runs: Counter,
    session_acquisitions: dict[tuple, list[bidsio.Acquisition]],
) -> bool | str:
    """Derive the `optional` rule of a series from its presence per instrument group.

    A group is required if all its sessions contain the series; the rule is true exactly for the other groups.
    Only grouping tags with a single literal value in every session can be used in the rule.
    """
    resolutions = {s: instrument.resolve(grouping_tags, session_acquisitions.get(s, [])) for s in sessions}
    rule_tags = []
    for tag in grouping_tags:
        if any(tag in r.ambiguous for r in resolutions.values()):
            lgr.info("%s: %s varies within sessions, not used in the optional rule", series_name, tag)
        elif any(type(r.values.get(tag, "")) not in (str, int, float) for r in resolutions.values()):
            lgr.info("%s: %s values cannot be expressed in a rule, not used in the optional rule", series_name, tag)
        else:
            rule_tags.append(tag)

    groups = {}  # instrument values -> [sessions with the series, sessions]
    for subject_session, resolution in resolutions.items():
        missing = [tag for tag in rule_tags if tag not in resolution.values]
        if missing:
            subject, session = subject_session
            lgr.warning(
                "%s: instrument of sub-%s%s unknown (missing %s), session ignored for the optional rule",
                series_name,
                subject,
                f" ses-{session}" if session else "",
                ", ".join(missing),
            )
            continue
        stats = groups.setdefault(tuple(resolution.values[tag] for tag in rule_tags), [0, 0])
        stats[0] += runs[subject_session] > 0
        stats[1] += 1

    def label(values):
        return ", ".join(f"{tag}={value}" for tag, value in zip(rule_tags, values)) or "any instrument"

    not_required = []
    for values, (present, total) in sorted(groups.items(), key=lambda item: str(item[0])):
        if present < total:
            not_required.append(values)
            if present:
                lgr.warning("%s present in %d/%d sessions acquired with %s", series_name, present, total, label(values))
    if not not_required:
        return False
    if len(not_required) == len(groups):
        return True
    terms = [
        " and ".join(f"{tag} == {_rule_literal(v)}" for tag, v in zip(rule_tags, values)) for values in not_required
    ]
    if len(terms) > 1:
        terms = [f"({term})" if " and " in term else term for term in terms]
    return " or ".join(terms)
