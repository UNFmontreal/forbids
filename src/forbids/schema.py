from __future__ import annotations

import logging
import os
import re
from typing import Any

import bids.layout
import jsonschema

lgr = logging.getLogger(__name__)
DEBUG = bool(os.environ.get("DEBUG", False))
lgr.setLevel(logging.DEBUG if DEBUG else logging.INFO)

FORBIDS_SCHEMA_FOLDER = ".forbids"
JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
INSTRUMENT_PROPERTY = "__instrument__"

# entities that differentiate files from the same series
# where it might be None for one of the files.
ALT_ENTITIES = ["reconstruction", "acquisition"]

JSON_TYPES = {
    bool: "boolean",
    int: "integer",
    float: "number",
    str: "string",
    list: "array",
    dict: "object",
    type(None): "null",
}


def json_type(value: Any) -> str:
    # JSON type name of a metadata value (subclasses such as pybids' PaddedInt map to their base type)
    for py_type, name in JSON_TYPES.items():
        if type(value) is py_type:
            return name
    for py_type, name in JSON_TYPES.items():
        if py_type is not bool and isinstance(value, py_type):
            return name
    raise TypeError(f"unsupported metadata value type {type(value).__name__}")


def preset2schema(field: str, preset: str, value: Any) -> dict[str, Any]:
    # Converts a tag preset from the tag configuration into a JSON Schema constraint

    # Parameters:
    #   field: dotted path of the metadata field (for error messages)
    #   preset: the expression to set constraint from
    #   value: the exemplar value to determine type and constants
    if preset == "=":
        return {"const": value}
    if preset == "*":
        return {"type": json_type(value)}
    if isinstance(preset, str) and preset.startswith("~="):
        tol = float(preset[2:])
        return {"type": "number", "minimum": value - tol, "maximum": value + tol}
    if isinstance(preset, str) and preset.startswith("r"):
        pattern = preset[1:]
        re.compile(pattern)
        return {"type": "string", "pattern": pattern}
    raise ValueError(f"Unsupported constraint preset {preset!r} for {field} in the tag configuration.")


def metadata2schema(metadata: dict[str, Any], config_props: dict[str, Any], path: str = "") -> dict[str, Any]:
    # from exemplar metadata and the tag configuration, generate an object schema
    # constraining configured fields present in the exemplar (recursively for nested objects)
    properties = {}
    for tag, preset in config_props.items():
        if tag not in metadata:
            continue
        value = metadata[tag]
        field = f"{path}{tag}"
        if isinstance(preset, dict):
            if isinstance(value, dict):
                properties[tag] = metadata2schema(value, preset, f"{field}.")
            else:
                lgr.debug("skipping %s: configured as an object but exemplar value is %r", field, value)
        else:
            properties[tag] = preset2schema(field, preset, value)
    return {"type": "object", "properties": properties, "required": list(properties)}


def series_schema(variants: dict[str, dict[str, Any]]) -> dict[str, Any]:
    # assemble per-instrument variant schemas into a series schema:
    # an enumeration of known instrument keys, and each variant applied only to its instrument
    return {
        "$schema": JSON_SCHEMA_DIALECT,
        "type": "object",
        "properties": {INSTRUMENT_PROPERTY: {"enum": sorted(variants)}},
        "required": [INSTRUMENT_PROPERTY],
        "allOf": [
            {
                "if": {"properties": {INSTRUMENT_PROPERTY: {"const": key}}, "required": [INSTRUMENT_PROPERTY]},
                "then": variant,
            }
            for key, variant in variants.items()
        ],
    }


def get_validator(sidecar_schema: dict[str, Any]) -> jsonschema.protocols.Validator:
    # return a draft 2020-12 validator, ignoring the forbids-specific `bids` block
    sidecar_schema = {k: v for k, v in sidecar_schema.items() if k != "bids"}
    validator_cls = jsonschema.Draft202012Validator
    validator_cls.check_schema(sidecar_schema)
    return validator_cls(sidecar_schema)


def sidecars2seriesschema(
    sidecars_groups: dict[Any, list[bids.layout.BIDSJSONFile]],
    config_props: dict[str, Any],
) -> dict[str, Any]:
    # from sidecars grouped by instrument, generate a series schema with one variant per group
    # raises jsonschema.ValidationError if a group's sidecars are not consistent with its exemplar

    variants = {}
    for keys, sidecars in sidecars_groups.items():
        instrument_tags = [k[0] for k in keys]
        sidecars = list(sidecars)
        # generate schema from first exemplar
        exemplar = sidecars[0]
        lgr.info("generating schema from %s", exemplar.relpath)
        metadata = prepare_metadata(exemplar, instrument_tags)
        variant = metadata2schema(metadata, config_props)
        # check if we can apply the schema from 1st sidecar to the others:
        validator = get_validator(variant)
        for sidecar in sidecars[1:]:
            lgr.info("validating schema from %s", sidecar.relpath)
            error = jsonschema.exceptions.best_match(validator.iter_errors(prepare_metadata(sidecar, instrument_tags)))
            if error is not None:
                error.add_note(sidecar.relpath)
                raise error
        variants[metadata[INSTRUMENT_PROPERTY]] = variant
    return series_schema(variants)


def get_instrument_key(
    sidecar_data: dict[str, Any],
    instrument_tags: list[str],
):
    # composes a instrument key from the metadata and tags list
    return "-".join([sidecar_data.get(instr_tag, "unknown") for instr_tag in instrument_tags])


def prepare_metadata(
    sidecar: bids.layout.BIDSJSONFile,
    instrument_tags: list[str],
):
    # prepares sidecar data for use with json_schema:
    # adds an aggregate tag of all schema-defined instrument tags
    sidecar_data = dict(sidecar.get_dict())
    sidecar_data[INSTRUMENT_PROPERTY] = get_instrument_key(sidecar_data, instrument_tags)
    return sidecar_data
