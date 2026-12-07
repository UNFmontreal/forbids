from __future__ import annotations

import json
import re
from pathlib import Path

import jsonschema

from forbids.rules import compile_rule
from forbids.schema import get_validator

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
SCHEMA_DOC = ROOT / "docs" / "schema.md"
RULES_DOC = ROOT / "docs" / "optional-rules.md"


def _readme_schema_example():
    text = SCHEMA_DOC.read_text()
    match = re.search(r"<!-- example: validated by tests/test_readme.py -->\n```json\n(.*?)\n```", text, re.S)
    assert match, "series schema example not found in docs/schema.md"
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


class _Acq:
    def __init__(self, metadata):
        self.relpath = "sub-01/anat/sub-01_T1w.nii.gz"
        self.metadata = metadata


def test_readme_rule_examples():
    text = RULES_DOC.read_text()
    table = text.split("<!-- rules: validated by tests/test_readme.py -->", 1)[1]
    rows = re.findall(r"^\| `(.+?)` \| (may be absent|required) \| (may be absent|required) \|$", table, re.M)
    assert len(rows) == 4
    sessions = (
        [_Acq({"Manufacturer": "GE", "MagneticFieldStrength": 1.5})],
        [_Acq({"Manufacturer": "Siemens", "MagneticFieldStrength": 3})],
    )
    for rule_text, *expected in rows:
        rule = compile_rule(rule_text)
        for session, outcome in zip(sessions, expected):
            assert rule.evaluate(session) is (outcome == "may be absent"), (rule_text, outcome)
    schema = _readme_schema_example()
    compile_rule(schema["bids"]["optional"])


def test_readme_usage_matches_cli():
    from forbids.cli.run import build_parser

    text = README.read_text()
    match = re.search(r"<!-- README usage: validated by tests/test_readme.py -->\n```\n(.*?)\n```", text, re.S)
    assert match, "usage block not found in README"
    documented = match.group(1).splitlines()
    (subcommands,) = (a for a in build_parser()._actions if a.dest == "command")
    actual = [" ".join(sub.format_usage().removeprefix("usage: ").split()) for sub in subcommands.choices.values()]
    assert documented == actual
