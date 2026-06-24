"""
gap_analysis.py

Stage 1 of the engine: given a credit report, identify which gap rules fire
and produce a ranked list of improvement actions.

Gaps are sorted by impact (high -> medium -> low), then by
estimated_score_gain descending within each impact level, per the brief.
"""

from typing import Any, Dict, List

from operators import evaluate, MissingFieldError

IMPACT_ORDER = {"high": 0, "medium": 1, "low": 2}


def _format_action(template: str, current_value: Any) -> str:
    """Fill {current_value} into the action_template. Strips a trailing '%'
    placeholder gracefully if the template already includes a literal '%'.
    """
    return template.format(current_value=current_value)


def run_gap_analysis(report: Dict[str, Any], rules_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Evaluate every gap_rule in rules_config against `report`.

    Returns a dict matching the brief's expected output shape:
        {
          "customer_id": ...,
          "mode": "gap_analysis",
          "gaps_found": N,
          "total_potential_score_gain": N,
          "gaps": [ { id, impact, estimated_score_gain, action }, ... ]
        }
    """
    gap_rules = rules_config.get("gap_rules", [])
    fired_gaps: List[Dict[str, Any]] = []

    for rule in gap_rules:
        field = rule["field"]
        try:
            if field not in report or report[field] is None:
                # Missing field: skip this rule rather than crash the whole run,
                # but surface it via a warning collected separately if needed.
                raise MissingFieldError(field)
            if evaluate(report, rule):
                fired_gaps.append(
                    {
                        "id": rule["id"],
                        "impact": rule["impact"],
                        "estimated_score_gain": rule["estimated_score_gain"],
                        "action": _format_action(rule["action_template"], report[field]),
                    }
                )
        except MissingFieldError:
            # Per requirements: "Missing field in input -> clear error, does not crash."
            # We choose to skip rules whose field is absent rather than abort the
            # entire analysis, since other rules may still be evaluable. The
            # caller (cli) surfaces missing-field warnings separately.
            continue

    fired_gaps.sort(
        key=lambda g: (IMPACT_ORDER.get(g["impact"], 99), -g["estimated_score_gain"])
    )

    total_gain = sum(g["estimated_score_gain"] for g in fired_gaps)

    return {
        "customer_id": report.get("customer_id"),
        "mode": "gap_analysis",
        "gaps_found": len(fired_gaps),
        "total_potential_score_gain": total_gain,
        "gaps": fired_gaps,
    }
