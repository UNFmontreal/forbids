from __future__ import annotations

import pytest

from forbids.schema import metadata2schema, preset2schema


def test_preset2schema():
    assert preset2schema("any", "*", 10.0) == {"type": "number"}
    assert preset2schema("near", "~=.05", 10.0) == {"type": "number", "minimum": 9.95, "maximum": 10.05}
    assert preset2schema("eq", "=", 10.0) == {"const": 10.0}
    assert preset2schema("regex", "r^[aA]{3}[0-4]$", "AaA3") == {"type": "string", "pattern": "^[aA]{3}[0-4]$"}
    with pytest.raises(ValueError, match="'>'.*eq"):
        preset2schema("eq", ">", 10.0)


def test_metadata2schema():
    config = {"EchoTime": "=", "Missing": "=", "global": {"const": {"Rows": "="}}}
    metadata = {"EchoTime": 0.03, "Other": 1, "global": {"const": {"Rows": 256}}}
    assert metadata2schema(metadata, config) == {
        "type": "object",
        "properties": {
            "EchoTime": {"const": 0.03},
            "global": {
                "type": "object",
                "properties": {
                    "const": {"type": "object", "properties": {"Rows": {"const": 256}}, "required": ["Rows"]}
                },
                "required": ["const"],
            },
        },
        "required": ["EchoTime", "global"],
    }
