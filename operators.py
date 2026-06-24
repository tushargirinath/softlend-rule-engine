"""
operators.py

Implements every comparison operator the rule engine supports. Each operator
is a small pure function: (actual_value, rule_config) -> bool.

Supported operators (per the brief):
    gte             actual >= value
    lte             actual <= value
    gt              actual > value
    lt              actual < value
    eq              actual == value
    between         min <= actual <= max
    in              actual in values
    lte_multiplier  actual <= profile[multiplier_field] * multiplier
"""

from typing import Any, Dict


class MissingFieldError(Exception):
    """Raised when a rule references a field that isn't present in the input."""

    def __init__(self, field_name: str):
        self.field_name = field_name
        super().__init__(f"Required field '{field_name}' is missing from input")


def _require(profile: Dict[str, Any], field: str) -> Any:
    if field not in profile or profile[field] is None:
        raise MissingFieldError(field)
    return profile[field]


def op_gte(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    actual = _require(profile, rule["field"])
    return actual >= rule["value"]


def op_lte(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    actual = _require(profile, rule["field"])
    return actual <= rule["value"]


def op_gt(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    actual = _require(profile, rule["field"])
    return actual > rule["value"]


def op_lt(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    actual = _require(profile, rule["field"])
    return actual < rule["value"]


def op_eq(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    actual = _require(profile, rule["field"])
    return actual == rule["value"]


def op_between(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    actual = _require(profile, rule["field"])
    return rule["min"] <= actual <= rule["max"]


def op_in(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    actual = _require(profile, rule["field"])
    return actual in rule["values"]


def op_lte_multiplier(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    actual = _require(profile, rule["field"])
    multiplier_field_value = _require(profile, rule["multiplier_field"])
    return actual <= multiplier_field_value * rule["multiplier"]


OPERATORS = {
    "gte": op_gte,
    "lte": op_lte,
    "gt": op_gt,
    "lt": op_lt,
    "eq": op_eq,
    "between": op_between,
    "in": op_in,
    "lte_multiplier": op_lte_multiplier,
}


def evaluate(profile: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    """Look up the operator named in `rule['operator']` and apply it to `profile`."""
    operator_name = rule.get("operator")
    if operator_name not in OPERATORS:
        raise ValueError(f"Unknown operator: '{operator_name}'")
    return OPERATORS[operator_name](profile, rule)
