# Softlend — Credit Gap Analyser & Loan Eligibility Evaluator

A configurable, two-stage rule engine that powers Softlend's credit-gap
analysis and loan-eligibility decisions. Every threshold and rule lives in
`rules.yaml` — adding or changing a rule never requires touching the Python
code.

Built as the Rule Engine intern evaluation activity for Softlend
(Activity: *Credit Gap Analyser & Loan Eligibility Evaluator*).

---

## Table of Contents

- [How It Works](#how-it-works)
- [Project Structure](#project-structure)
- [Setup](#setup)
- [Running Each Mode](#running-each-mode)
- [Operators Reference](#operators-reference)
- [Adding a New Rule](#adding-a-new-rule)
- [Test Suite](#test-suite)
- [Bonus Features](#bonus-features)
- [Design Notes](#design-notes)

---

## How It Works

The engine has two independent modes, both driven by the same `rules.yaml`:

1. **`gap_analysis`** — takes a credit report, checks it against every rule
   in `gap_rules`, and returns a ranked list of improvement actions (sorted
   by impact, then by potential score gain).
2. **`eligibility`** — takes a customer profile, checks it against every
   rule group in `eligibility_rules` (each group has its own `AND`/`OR`
   logic), and returns a pass/fail breakdown plus an overall eligibility
   decision.

Both modes are exposed via:
- A CLI (`engine.py`) — the primary interface
- A bonus HTTP endpoint (`http_server.py`) — `POST /analyse`

---

## Project Structure

```
softlend-rule-engine/
├── rules.yaml              # All thresholds and rule definitions — the only
│                            # file you edit to change engine behaviour
├── operators.py             # Implements all 8 comparison operators
├── gap_analysis.py          # Stage 1: gap analysis logic
├── eligibility.py           # Stage 2: eligibility evaluation logic
├── engine.py                 # CLI entrypoint (--mode, --input, --rules)
├── http_server.py            # Bonus: Flask HTTP endpoint (POST /analyse)
├── requirements.txt
├── test_output.txt           # Captured output of the full test run (for submission)
├── sample_data/
│   ├── report_sample.json    # Sample credit report (gap_analysis input)
│   └── profile_sample.json   # Sample customer profile (eligibility input)
└── tests/
    └── test_engine.py        # 14 tests — the 6 required cases + extra coverage
```

---

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run a quick sanity check
python engine.py --mode gap_analysis --input sample_data/report_sample.json --pretty
```

---

## Running Each Mode

### Gap Analysis

```bash
python engine.py --mode gap_analysis --input sample_data/report_sample.json --pretty
```

**Input** (`sample_data/report_sample.json`):
```json
{
  "customer_id": "C001",
  "credit_utilisation_pct": 87,
  "missed_payments_12m": 2,
  "written_off_accounts": 0,
  "credit_age_months": 14,
  "hard_enquiries_6m": 2
}
```

**Output:**
```json
{
  "customer_id": "C001",
  "mode": "gap_analysis",
  "gaps_found": 3,
  "total_potential_score_gain": 70,
  "gaps": [
    { "id": "high_utilisation", "impact": "high", "estimated_score_gain": 35, "action": "Reduce credit card utilisation from 87% to below 30%" },
    { "id": "missed_payments", "impact": "high", "estimated_score_gain": 25, "action": "Clear 2 overdue EMI(s) to remove missed payment flag" },
    { "id": "short_credit_age", "impact": "medium", "estimated_score_gain": 10, "action": "Avoid closing old accounts — your oldest account is only 14 months old" }
  ]
}
```

### Eligibility

```bash
python engine.py --mode eligibility --input sample_data/profile_sample.json --pretty
```

**Input** (`sample_data/profile_sample.json`):
```json
{
  "customer_id": "C001",
  "age": 29,
  "cibil_score": 620,
  "monthly_income": 60000,
  "existing_emis": 15000,
  "foir": 0.25,
  "employment_type": "salaried",
  "written_off_accounts": 0,
  "requested_amount": 400000
}
```

**Output:**
```json
{
  "customer_id": "C001",
  "mode": "eligibility",
  "eligible": false,
  "rules": [
    { "rule": "age", "passed": true },
    { "rule": "cibil_score", "passed": false, "reason": "CIBIL score must be at least 650" },
    { "rule": "foir", "passed": true },
    { "rule": "employment_type", "passed": true },
    { "rule": "no_written_off_accounts", "passed": true },
    { "rule": "loan_amount_cap", "passed": true }
  ],
  "fail_reasons": ["cibil_score"],
  "next_step": "Improve CIBIL score by at least 30 points. See gap analysis for an improvement plan.",
  "risk_score": 35.0
}
```

### Other useful flags

```bash
# Use a different rules file
python engine.py --mode gap_analysis --input my_report.json --rules custom_rules.yaml

# Compact (non-pretty) JSON output — useful for piping to other tools
python engine.py --mode eligibility --input sample_data/profile_sample.json
```

---

## Operators Reference

| Operator | Meaning | Example |
|---|---|---|
| `gte` | actual ≥ value | `cibil_score >= 650` |
| `lte` | actual ≤ value | `foir <= 0.5` |
| `gt` | actual > value | `credit_utilisation_pct > 30` |
| `lt` | actual < value | `credit_age_months < 36` |
| `eq` | actual == value | `written_off_accounts == 0` |
| `between` | min ≤ actual ≤ max | `21 <= age <= 60` |
| `in` | actual is in a list | `employment_type in [salaried, self_employed]` |
| `lte_multiplier` | actual ≤ another field × multiplier | `requested_amount <= monthly_income * 10` |

All operators are implemented in `operators.py` as small, independent
functions. Each one raises a `MissingFieldError` if the field it needs isn't
present in the input — callers (`gap_analysis.py`, `eligibility.py`) catch
this and convert it into a clear, non-crashing result rather than letting the
program blow up.

---

## Adding a New Rule

**No code changes are required for either rule type.**

### Adding a gap rule

Add a new entry under `gap_rules:` in `rules.yaml`:

```yaml
gap_rules:
  # ...existing rules...
  - id: low_savings_ratio
    field: savings_ratio_pct
    operator: lt
    value: 10
    impact: low
    estimated_score_gain: 5
    action_template: "Increase your savings ratio from {current_value}% to at least 10%"
```

The next time you run `gap_analysis` mode, this rule is evaluated
automatically — no Python file needs to change.

### Adding an eligibility rule

Add a new entry under the `rules:` list of an existing group (or create a new
group) in `rules.yaml`:

```yaml
eligibility_rules:
  - name: standard_eligibility
    logic: AND
    rules:
      # ...existing rules...
      - id: min_employment_tenure
        field: employment_tenure_months
        operator: gte
        value: 6
        message: "Must have at least 6 months in current employment"
        weight: 0.1
```

`weight` is optional — it's used only for the bonus risk-score calculation
(see below). If omitted, it defaults to `0` and simply doesn't contribute to
the risk score.

### Adding a new group with OR logic

```yaml
eligibility_rules:
  - name: alternate_path
    logic: OR
    rules:
      - id: high_score
        field: cibil_score
        operator: gte
        value: 750
        message: "Score 750+ qualifies directly"
      - id: high_income
        field: monthly_income
        operator: gte
        value: 200000
        message: "Income above ₹2L/month qualifies directly"
```

A customer passes a group if **any** rule in an `OR` group passes, or **all**
rules in an `AND` group pass. The overall `eligible` result is `true` only if
every group passes (groups are combined with `AND` logic between them).

---

## Test Suite

Run all tests:

```bash
pytest tests/test_engine.py -v
```

The suite includes the 6 required test cases from the brief, plus 8
additional tests covering each operator individually and OR-group logic:

| # | Test | What it checks |
|---|---|---|
| 1 | `test_all_gap_rules_fire` | All 5 gap rules fire on a report that violates every threshold; correct sort order (impact, then gain descending) |
| 2 | `test_no_gaps_found` | A clean report produces `gaps_found: 0` and an empty list |
| 3 | `test_action_template_substitution` | `{current_value}` is correctly replaced with the real value, not left as a literal placeholder |
| 4 | `test_all_eligibility_rules_pass` | A fully qualifying profile returns `eligible: true`, `fail_reasons: []` |
| 5 | `test_multiple_eligibility_rules_fail` | A profile failing every rule lists all 6 failures in `fail_reasons` |
| 6 | `test_missing_field_*` (×2) | Missing input fields produce a clear, non-crashing result for both modes |
| 7–14 | Operator unit tests + OR-group test | Each operator (`gte`, `lte`, `between`, `in`, `lte_multiplier`, missing-field) verified individually; OR-group logic verified independently of the brief's AND example |

A captured run of this suite is saved at [`test_output.txt`](./test_output.txt)
for the submission requirement ("GitHub repo link + test output").

---

## Bonus Features

### Weighted risk score

Each eligibility rule can carry an optional `weight` (0–1). The engine computes:

```
risk_score = (sum of weights of failed rules / sum of all weights) × 100
```

This is included in every `eligibility` response as `"risk_score": <number>`.
In the sample data above, only `cibil_score` (weight `0.35` out of a total
weight of `1.0`) fails, giving `risk_score: 35.0`.

### HTTP endpoint

```bash
python http_server.py
```

Then:
```bash
curl -X POST http://localhost:5000/analyse \
  -H "Content-Type: application/json" \
  -d '{"mode": "gap_analysis", "customer_id": "C001", "credit_utilisation_pct": 87, "missed_payments_12m": 2, "written_off_accounts": 0, "credit_age_months": 14, "hard_enquiries_6m": 2}'
```

The endpoint shares the exact same `gap_analysis.py` / `eligibility.py`
functions as the CLI — there is no separate logic path, so CLI and HTTP
results are always identical for the same input.

---

## Design Notes

- **Zero hardcoded thresholds:** every numeric threshold, every field name,
  every message string lives in `rules.yaml`. `operators.py`, `gap_analysis.py`,
  and `eligibility.py` contain no business logic specific to credit scoring —
  they're generic rule-evaluation machinery that would work for a completely
  different rule set without any code change.
- **Missing fields never crash the engine.** Both modes catch
  `MissingFieldError` and convert it into a clear result: gap analysis simply
  skips the affected rule (other rules still evaluate normally), and
  eligibility marks that specific rule as failed with an explicit
  "missing from input" reason, plus a top-level `warning` flag.
- **Gap sort order** is enforced via `IMPACT_ORDER = {"high": 0, "medium": 1, "low": 2}`
  combined with a secondary descending sort on `estimated_score_gain` — this
  exactly matches the brief's required ordering and is covered by
  `test_all_gap_rules_fire`.
- **`next_step` text** prioritises the `cibil_score` failure specifically
  (matching the brief's exact sample wording: *"Improve CIBIL score by at
  least 30 points..."*) since that's the one failure the gap-analysis stage
  can directly help resolve. Other failures fall back to that rule's own
  `message`.
