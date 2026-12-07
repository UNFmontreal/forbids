"""The `optional` rule language (protocol-schema spec, design D6).

A rule is `true`, `false`, or an expression over metadata fields resolved from the session:

    rule     := true | false | expr
    expr     := expr and expr | expr or expr | not expr | ( expr ) | cmp
    cmp      := Field op literal | Field in [literal, ...]
    op       := == | != | < | <= | > | >=
    literal  := 'string' | number

Rules are parsed with Python's `ast` module and checked against this whitelist; evaluation walks
the checked tree. Nothing is ever passed to `eval`/`exec`.
"""

from __future__ import annotations

import ast
import operator
from dataclasses import dataclass
from typing import Any, Iterable, NoReturn

from . import instrument

COMPARISONS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda value, options: value in options,
}
BOOL_NAMES = {"true": True, "false": False}


class RuleError(ValueError):
    """The rule is not a valid expression of the rule language."""


class RuleEvaluationError(Exception):
    """The rule could not be evaluated against a session."""


class MissingFieldError(RuleEvaluationError):
    """Fields referenced by the rule are absent from all acquisitions of the session."""

    def __init__(self, fields: list[str]):
        super().__init__(f"missing field(s) {', '.join(fields)} in the session")
        self.fields = fields


class AmbiguousFieldError(RuleEvaluationError):
    """Fields referenced by the rule have several values across the acquisitions of the session."""

    def __init__(self, ambiguous: dict[str, dict[str, list[str]]]):
        details = "; ".join(
            f"{name} has values " + ", ".join(f"{value!r} ({', '.join(files)})" for value, files in values.items())
            for name, values in ambiguous.items()
        )
        super().__init__(f"ambiguous field(s) in the session: {details}")
        self.ambiguous = ambiguous


@dataclass(frozen=True)
class Rule:
    """A compiled `optional` rule."""

    text: str
    tree: ast.expr | None  # None for constant rules
    constant: bool | None
    fields: frozenset[str]

    def evaluate(self, acquisitions: Iterable[Any]) -> bool:
        """Evaluate against the session's acquisitions (objects with `relpath` and own sidecar `metadata`)."""
        if self.constant is not None:
            return self.constant
        resolution = instrument.resolve(sorted(self.fields), acquisitions)
        if resolution.missing:
            raise MissingFieldError(resolution.missing)
        if resolution.ambiguous:
            raise AmbiguousFieldError(resolution.ambiguous)
        return _evaluate(self.tree, resolution.values)


def compile_rule(value: bool | str) -> Rule:
    """Compile an `optional` value; raises RuleError if it is not valid."""
    if isinstance(value, bool):
        return Rule(str(value).lower(), None, value, frozenset())
    if not isinstance(value, str):
        raise RuleError(f"rule must be true, false or a string, got {value!r}")
    try:
        tree = ast.parse(value.strip(), mode="eval").body
    except SyntaxError as error:
        raise RuleError(f"invalid rule {value!r}: {error.msg}") from None
    fields: set[str] = set()
    _check(tree, value, fields)
    if isinstance(tree, ast.Name):  # plain `true` / `false`
        return Rule(value, None, BOOL_NAMES[tree.id], frozenset())
    return Rule(value, tree, None, frozenset(fields))


def _reject(node: ast.AST, text: str) -> NoReturn:
    raise RuleError(f"invalid rule {text!r}: {ast.unparse(node)!r} is not allowed")


def _literal(node: ast.expr, text: str) -> Any:
    if isinstance(node, ast.Constant) and type(node.value) in (str, int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _literal(node.operand, text)
        if isinstance(value, (int, float)):
            return -value if isinstance(node.op, ast.USub) else value
    _reject(node, text)


def _check(node: ast.expr, text: str, fields: set[str]) -> None:
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        for value in node.values:
            _check(value, text, fields)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        _check(node.operand, text, fields)
    elif isinstance(node, ast.Name) and node.id in BOOL_NAMES:
        pass
    elif isinstance(node, ast.Compare):
        if len(node.ops) != 1 or type(node.ops[0]) not in COMPARISONS:
            _reject(node, text)
        if not isinstance(node.left, ast.Name) or node.left.id in BOOL_NAMES:
            _reject(node, text)
        (comparator,) = node.comparators
        if isinstance(node.ops[0], ast.In):
            if not isinstance(comparator, ast.List):
                _reject(node, text)
            for element in comparator.elts:
                _literal(element, text)
        else:
            _literal(comparator, text)
        fields.add(node.left.id)
    else:
        _reject(node, text)


def _evaluate(node: ast.expr, values: dict[str, Any]) -> bool:
    if isinstance(node, ast.BoolOp):
        results = (_evaluate(value, values) for value in node.values)
        return all(results) if isinstance(node.op, ast.And) else any(results)
    if isinstance(node, ast.UnaryOp):
        return not _evaluate(node.operand, values)
    if isinstance(node, ast.Name):
        return BOOL_NAMES[node.id]
    # ast.Compare
    value = values[node.left.id]
    (comparator,) = node.comparators
    if isinstance(comparator, ast.List):
        expected = [_literal(element, "") for element in comparator.elts]
    else:
        expected = _literal(comparator, "")
    try:
        return bool(COMPARISONS[type(node.ops[0])](value, expected))
    except TypeError:
        raise RuleEvaluationError(f"cannot compare {node.left.id}={value!r} with {ast.unparse(comparator)}") from None
