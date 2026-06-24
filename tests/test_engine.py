"""
test_engine.py

Test suite for the Softlend Credit Gap Analyser & Loan Eligibility Evaluator.

Covers the 6 required test cases from the brief:
    1. All gap rules fire                  -> 5 gaps, sorted correctly
    2. No gaps found                        -> gaps_found: 0, empty list
    3. action_template substitution         -> {current_value} replaced correctly
    4. All eligibility rules pass            -> eligible: true, fail_reasons: []
    5. Multiple eligibility rules fail       -> all failures listed in fail_reasons
    6. Missing field in input                -> clear error, does not crash

Plus additional coverage: operator correctness, OR-group logic, risk score.

Run with: pytest test_engine.py -v
"""

import os
import sys

import pytest
import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gap_analysis import run_gap_analysis
from eligibility import run_eligibility
from operators import evaluate, MissingFieldError


RULES_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules.yaml")


@pytest.fixture
def rules_config():
    with open(RULES_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# ---------------------------------------------------------------------------
# Test 1: All gap rules fire
# ---------------------------------------------------------------------------
def test_all_gap_rules_fire(rules_config):
    report = {
        "customer_id": "C999",
        "credit_utilisation_pct": 95,       # > 30 -> fires (high, 35)
        "missed_payments_12m": 3,           # > 0  -> fires (high, 25)
        "written_off_accounts": 1,          # > 0  -> fires (high, 40)
        "credit_age_months": 6,             # < 36 -> fires (medium, 10)
        "hard_enquiries_6m": 5,             # > 3  -> fires (medium, 10)
    }
    result = run_gap_analysis(report, rules_config)

    assert result["gaps_found"] == 5
    assert result["mode"] == "gap_analysis"
    assert result["total_potential_score_gain"] == 35 + 25 + 40 + 10 + 10

    # Verify sort order: all 'high' impact gaps must precede all 'medium' gaps,
    # and within 'high', estimated_score_gain must be descending.
    impacts = [g["impact"] for g in result["gaps"]]
    assert impacts == ["high", "high", "high", "medium", "medium"]

    high_gains = [g["estimated_score_gain"] for g in result["gaps"] if g["impact"] == "high"]
    assert high_gains == sorted(high_gains, reverse=True)
    assert high_gains == [40, 35, 25]  # written_off(40) > utilisation(35) > missed(25)


# ---------------------------------------------------------------------------
# Test 2: No gaps found
# ---------------------------------------------------------------------------
def test_no_gaps_found(rules_config):
    report = {
        "customer_id": "C998",
        "credit_utilisation_pct": 20,    # <= 30, doesn't fire
        "missed_payments_12m": 0,        # not > 0, doesn't fire
        "written_off_accounts": 0,       # not > 0, doesn't fire
        "credit_age_months": 60,         # not < 36, doesn't fire
        "hard_enquiries_6m": 1,          # not > 3, doesn't fire
    }
    result = run_gap_analysis(report, rules_config)

    assert result["gaps_found"] == 0
    assert result["gaps"] == []
    assert result["total_potential_score_gain"] == 0


# ---------------------------------------------------------------------------
# Test 3: action_template substitution
# ---------------------------------------------------------------------------
def test_action_template_substitution(rules_config):
    report = {
        "customer_id": "C997",
        "credit_utilisation_pct": 73,
        "missed_payments_12m": 0,
        "written_off_accounts": 0,
        "credit_age_months": 60,
        "hard_enquiries_6m": 0,
    }
    result = run_gap_analysis(report, rules_config)

    assert result["gaps_found"] == 1
    action_text = result["gaps"][0]["action"]
    # The actual current_value (73) must be substituted into the template,
    # not left as a literal '{current_value}' placeholder.
    assert "{current_value}" not in action_text
    assert "73" in action_text
    assert action_text == "Reduce credit card utilisation from 73% to below 30%"


# ---------------------------------------------------------------------------
# Test 4: All eligibility rules pass
# ---------------------------------------------------------------------------
def test_all_eligibility_rules_pass(rules_config):
    profile = {
        "customer_id": "C996",
        "age": 35,
        "cibil_score": 750,
        "monthly_income": 80000,
        "existing_emis": 10000,
        "foir": 0.125,
        "employment_type": "salaried",
        "written_off_accounts": 0,
        "requested_amount": 500000,
    }
    result = run_eligibility(profile, rules_config)

    assert result["eligible"] is True
    assert result["fail_reasons"] == []
    assert "next_step" not in result
    assert all(r["passed"] for r in result["rules"])
    assert result["risk_score"] == 0.0


# ---------------------------------------------------------------------------
# Test 5: Multiple eligibility rules fail
# ---------------------------------------------------------------------------
def test_multiple_eligibility_rules_fail(rules_config):
    profile = {
        "customer_id": "C995",
        "age": 19,                       # fails: below 21
        "cibil_score": 550,              # fails: below 650
        "monthly_income": 30000,
        "existing_emis": 20000,
        "foir": 0.66,                    # fails: above 0.5
        "employment_type": "freelancer",  # fails: not in [salaried, self_employed]
        "written_off_accounts": 2,       # fails: not eq 0
        "requested_amount": 1000000,     # fails: > 10x monthly_income (300000)
    }
    result = run_eligibility(profile, rules_config)

    assert result["eligible"] is False
    expected_failures = {
        "age",
        "cibil_score",
        "foir",
        "employment_type",
        "no_written_off_accounts",
        "loan_amount_cap",
    }
    assert set(result["fail_reasons"]) == expected_failures
    assert len(result["fail_reasons"]) == 6
    assert result["risk_score"] == 100.0  # every rule failed -> 100% risk


# ---------------------------------------------------------------------------
# Test 6: Missing field in input (both modes) -> clear error, does not crash
# ---------------------------------------------------------------------------
def test_missing_field_gap_analysis_does_not_crash(rules_config):
    # credit_utilisation_pct deliberately omitted
    report = {
        "customer_id": "C994",
        "missed_payments_12m": 1,
        "written_off_accounts": 0,
        "credit_age_months": 60,
        "hard_enquiries_6m": 0,
    }
    # Must not raise — should run and just skip/flag the rule with the missing field.
    result = run_gap_analysis(report, rules_config)

    assert result["mode"] == "gap_analysis"
    # The 'missed_payments' rule should still fire correctly even though a
    # different field was missing.
    fired_ids = [g["id"] for g in result["gaps"]]
    assert "missed_payments" in fired_ids
    # The rule referencing the missing field must not appear as fired.
    assert "high_utilisation" not in fired_ids


def test_missing_field_eligibility_does_not_crash(rules_config):
    # cibil_score deliberately omitted
    profile = {
        "customer_id": "C993",
        "age": 30,
        "monthly_income": 50000,
        "existing_emis": 5000,
        "foir": 0.1,
        "employment_type": "salaried",
        "written_off_accounts": 0,
        "requested_amount": 100000,
    }
    result = run_eligibility(profile, rules_config)

    assert result["eligible"] is False
    assert "cibil_score" in result["fail_reasons"]
    cibil_result = next(r for r in result["rules"] if r["rule"] == "cibil_score")
    assert cibil_result["passed"] is False
    assert "missing" in cibil_result["reason"].lower()
    assert result.get("warning") is not None


# ---------------------------------------------------------------------------
# Additional coverage: operator correctness (unit-level)
# ---------------------------------------------------------------------------
def test_operator_gte():
    assert evaluate({"score": 650}, {"field": "score", "operator": "gte", "value": 650}) is True
    assert evaluate({"score": 649}, {"field": "score", "operator": "gte", "value": 650}) is False


def test_operator_lte():
    assert evaluate({"foir": 0.5}, {"field": "foir", "operator": "lte", "value": 0.5}) is True
    assert evaluate({"foir": 0.51}, {"field": "foir", "operator": "lte", "value": 0.5}) is False


def test_operator_between():
    rule = {"field": "age", "operator": "between", "min": 21, "max": 60}
    assert evaluate({"age": 21}, rule) is True
    assert evaluate({"age": 60}, rule) is True
    assert evaluate({"age": 20}, rule) is False
    assert evaluate({"age": 61}, rule) is False


def test_operator_in():
    rule = {"field": "employment_type", "operator": "in", "values": ["salaried", "self_employed"]}
    assert evaluate({"employment_type": "salaried"}, rule) is True
    assert evaluate({"employment_type": "unemployed"}, rule) is False


def test_operator_lte_multiplier():
    rule = {
        "field": "requested_amount",
        "operator": "lte_multiplier",
        "multiplier_field": "monthly_income",
        "multiplier": 10,
    }
    assert evaluate({"requested_amount": 500000, "monthly_income": 60000}, rule) is True   # 500000 <= 600000
    assert evaluate({"requested_amount": 700000, "monthly_income": 60000}, rule) is False  # 700000 > 600000


def test_operator_missing_field_raises():
    with pytest.raises(MissingFieldError):
        evaluate({}, {"field": "cibil_score", "operator": "gte", "value": 650})


# ---------------------------------------------------------------------------
# Additional coverage: OR-group logic (engine generalises beyond the brief's
# single-group AND example — verifies a synthetic OR group works correctly)
# ---------------------------------------------------------------------------
def test_or_group_logic_passes_if_any_rule_passes():
    synthetic_config = {
        "eligibility_rules": [
            {
                "name": "alt_eligibility",
                "logic": "OR",
                "rules": [
                    {"id": "high_score", "field": "cibil_score", "operator": "gte", "value": 750, "message": "needs 750+", "weight": 0.5},
                    {"id": "high_income", "field": "monthly_income", "operator": "gte", "value": 200000, "message": "needs 2L+ income", "weight": 0.5},
                ],
            }
        ]
    }
    # Fails the score rule but passes the income rule -> OR group should pass overall.
    profile = {"cibil_score": 600, "monthly_income": 250000}
    result = run_eligibility(profile, synthetic_config)

    assert result["eligible"] is True
    assert "high_score" in result["fail_reasons"]  # individual rule still reported as failed
    assert "high_income" not in result["fail_reasons"]
