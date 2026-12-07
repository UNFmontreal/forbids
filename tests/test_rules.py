from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from forbids.rules import (AmbiguousFieldError, MissingFieldError, RuleError,
                           RuleEvaluationError, compile_rule)


@dataclass
class Acq:
    relpath: str
    metadata: dict[str, Any] | None


GE_15 = [Acq("sub-01/anat/sub-01_T1w.nii.gz", {"Manufacturer": "GE", "MagneticFieldStrength": 1.5})]
SIEMENS_3T = [Acq("sub-02/anat/sub-02_T1w.nii.gz", {"Manufacturer": "Siemens", "MagneticFieldStrength": 3})]


@pytest.mark.parametrize("value, expected", [(True, True), (False, False), ("true", True), ("false", False)])
def test_constants(value, expected):
    rule = compile_rule(value)
    assert rule.evaluate([]) is expected
    assert rule.fields == frozenset()


@pytest.mark.parametrize(
    "text, ge_15, siemens_3t",
    [
        ("Manufacturer == 'GE'", True, False),
        ("Manufacturer != 'GE'", False, True),
        ("MagneticFieldStrength < 3", True, False),
        ("MagneticFieldStrength >= 3", False, True),
        ("Manufacturer in ['GE', 'Philips'] and MagneticFieldStrength < 3", True, False),
        ("not (Manufacturer == 'GE') or MagneticFieldStrength > -1", True, True),
        ("(Manufacturer == 'Siemens') or (Manufacturer == 'GE' and MagneticFieldStrength == 3)", False, True),
    ],
)
def test_expressions(text, ge_15, siemens_3t):
    rule = compile_rule(text)
    assert rule.evaluate(GE_15) is ge_15
    assert rule.evaluate(SIEMENS_3T) is siemens_3t


def test_fields():
    assert compile_rule("Manufacturer == 'GE' and MagneticFieldStrength < 3").fields == {
        "Manufacturer",
        "MagneticFieldStrength",
    }


@pytest.mark.parametrize(
    "text",
    [
        "Manufacturer = 'GE'",  # syntax error
        "__import__('os').system('ls')",  # call
        "Manufacturer.lower() == 'ge'",  # attribute / call
        "Manufacturer[0] == 'G'",  # subscript
        "Manufacturer == True",  # python boolean literal
        "Manufacturer == OtherField",  # field on both sides
        "'GE' == Manufacturer",  # literal on the left
        "1 < MagneticFieldStrength < 3",  # chained comparison
        "MagneticFieldStrength + 1 > 3",  # arithmetic
        "Manufacturer in ('GE', 'Philips')",  # tuple instead of list
        "Manufacturer",  # bare field
        "x if Manufacturer == 'GE' else y",  # conditional expression
        "[m for m in Manufacturer]",  # comprehension
    ],
)
def test_invalid_rules_rejected(text):
    with pytest.raises(RuleError, match="invalid rule"):
        compile_rule(text)


def test_non_string_rule_rejected():
    with pytest.raises(RuleError):
        compile_rule(3)


def test_missing_field():
    with pytest.raises(MissingFieldError) as excinfo:
        compile_rule("StationName == 'MRC35049'").evaluate(GE_15)
    assert excinfo.value.fields == ["StationName"]
    assert "StationName" in str(excinfo.value)


def test_ambiguous_field():
    session = GE_15 + [Acq("sub-01/anat/sub-01_T2w.nii.gz", {"Manufacturer": "Siemens"})]
    with pytest.raises(AmbiguousFieldError) as excinfo:
        compile_rule("Manufacturer == 'GE'").evaluate(session)
    message = str(excinfo.value)
    assert "Manufacturer" in message and "'GE'" in message and "'Siemens'" in message
    assert "sub-01_T1w" in message and "sub-01_T2w" in message


def test_unreferenced_fields_ignored():
    session = GE_15 + [Acq("sub-01/anat/sub-01_T2w.nii.gz", {"Manufacturer": "GE", "ReceiveCoilName": "Spine"})]
    assert compile_rule("Manufacturer == 'GE'").evaluate(session) is True


def test_type_mismatch():
    with pytest.raises(RuleEvaluationError, match="cannot compare"):
        compile_rule("Manufacturer < 3").evaluate(GE_15)
