"""
eligibility.py

Stage 2 of the engine: given a customer profile, evaluate loan eligibility
and return pass/fail per rule with reasons.

Eligibility rules are organised into named groups (e.g. "standard_eligibility"),
each with its own AND/OR logic. A profile is "eligible" only if every group
passes (when there are multiple groups, groups themselves are combined with AND —
this engine supports the single-group case from the brief, and generalises
cleanly to multiple groups without code changes).
"""

from typing import Any, Dict, List

from operators import evaluate, MissingFieldError


def _evaluate_single_rule(profile: Dict[str, Any], rule: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate one rule against the profile. Returns a result dict with
    'rule', 'passed', and (if failed or field missing) 'reason'.
    """
    field = rule["field"]

    if field not in profile or profile[field] is None:
        return {
            "rule": rule["id"],
            "passed": False,
            "reason": f"Required field '{field}' is missing from input",
            "missing_field": True,
        }

    try:
        passed = evaluate(profile, rule)
    except MissingFieldError as e:
        return {
            "rule": rule["id"],
            "passed": False,
            "reason": f"Required field '{e.field_name}' is missing from input",
            "missing_field": True,
        }

    result = {"rule": rule["id"], "passed": passed}
    if not passed:
        result["reason"] = rule.get("message", f"Rule '{rule['id']}' failed")
    return result


def run_eligibility(profile: Dict[str, Any], rules_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Evaluate every eligibility_rules group against `profile`.

    Returns a dict matching the brief's expected output shape:
        {
          "customer_id": ...,
          "mode": "eligibility",
          "eligible": bool,
          "rules": [ { rule, passed, reason? }, ... ],
          "fail_reasons": [ rule_id, ... ],
          "next_step": "..." (only if not eligible),
          "risk_score": N   (bonus)
        }
    """
    eligibility_groups = rules_config.get("eligibility_rules", [])

    all_rule_results: List[Dict[str, Any]] = []
    group_results: List[bool] = []

    total_weight = 0.0
    failed_weight = 0.0
    any_missing_field = False

    for group in eligibility_groups:
        logic = group.get("logic", "AND").upper()
        rule_results = []

        for rule in group.get("rules", []):
            result = _evaluate_single_rule(profile, rule)
            rule_results.append(result)
            all_rule_results.append(result)

            weight = rule.get("weight", 0)
            total_weight += weight
            if not result["passed"]:
                failed_weight += weight
            if result.get("missing_field"):
                any_missing_field = True

        passed_flags = [r["passed"] for r in rule_results]
        if logic == "AND":
            group_passed = all(passed_flags)
        elif logic == "OR":
            group_passed = any(passed_flags)
        else:
            raise ValueError(f"Unknown group logic: '{logic}' (expected AND or OR)")

        group_results.append(group_passed)

    eligible = all(group_results) if group_results else False

    fail_reasons = [r["rule"] for r in all_rule_results if not r["passed"]]

    output: Dict[str, Any] = {
        "customer_id": profile.get("customer_id"),
        "mode": "eligibility",
        "eligible": eligible,
        "rules": [
            {k: v for k, v in r.items() if k != "missing_field"} for r in all_rule_results
        ],
        "fail_reasons": fail_reasons,
    }

    if not eligible:
        output["next_step"] = _build_next_step(fail_reasons, all_rule_results)

    # Bonus: weighted risk score = (sum of weights of failed rules / sum of all weights) * 100
    if total_weight > 0:
        output["risk_score"] = round((failed_weight / total_weight) * 100, 2)
    else:
        output["risk_score"] = 0.0

    if any_missing_field:
        output["warning"] = "One or more rules could not be fully evaluated due to missing input fields"

    return output


def _build_next_step(fail_reasons: List[str], rule_results: List[Dict[str, Any]]) -> str:
    """Build a short, human-readable suggestion for what the customer should
    fix first, prioritising the cibil_score rule since that's the one the
    gap-analysis stage can directly help with.
    """
    if "cibil_score" in fail_reasons:
        return "Improve CIBIL score by at least 30 points. See gap analysis for an improvement plan."
    if fail_reasons:
        first_failed = next(r for r in rule_results if r["rule"] == fail_reasons[0])
        return first_failed.get("reason", "Address the failed eligibility criteria and re-apply.")
    return "Re-apply once all eligibility criteria are met."
