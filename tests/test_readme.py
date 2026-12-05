from __future__ import annotations

import json
import re
from pathlib import Path

import jsonschema

from forbids.schema import get_validator

README = Path(__file__).resolve().parents[1] / "README.md"


def _readme_schema_example():
    text = README.read_text()
    match = re.search(r"<!-- README example: validated by tests/test_readme.py -->\n```json\n(.*?)\n```", text, re.S)
    assert match, "series schema example not found in README"
    return json.loads(match.group(1))


def test_readme_series_schema_example():
    schema = _readme_schema_example()
    assert set(schema["bids"]) >= {"instrument_tags", "optional", "min_runs", "max_runs"}
    jsonschema.Draft202012Validator.check_schema({k: v for k, v in schema.items() if k != "bids"})
    validator = get_validator(schema)

    siemens = {"__instrument__": "Siemens", "EchoTime": 0.00298, "ImagingFrequency": 123.0, "SeriesDescription": "T1w"}
    assert list(validator.iter_errors(siemens)) == []

    deviations = list(validator.iter_errors(dict(siemens, EchoTime=0.0025)))
    assert [list(e.absolute_path) for e in deviations] == [["EchoTime"]]

    unknown = list(validator.iter_errors(dict(siemens, __instrument__="Philips")))
    assert [list(e.absolute_path) for e in unknown] == [["__instrument__"]]
