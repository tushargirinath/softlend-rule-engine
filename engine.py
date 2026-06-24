#!/usr/bin/env python3
"""
engine.py

Softlend Credit Gap Analyser & Loan Eligibility Evaluator — CLI entrypoint.

Usage:
    python engine.py --mode gap_analysis --input sample_data/report.json
    python engine.py --mode eligibility --input sample_data/profile.json
    python engine.py --mode gap_analysis --input sample_data/report.json --rules custom_rules.yaml

All thresholds and rule definitions live in rules.yaml (or whatever file is
passed via --rules). No thresholds are hardcoded in this file.
"""

import argparse
import json
import sys

import yaml

from gap_analysis import run_gap_analysis
from eligibility import run_eligibility

MODE_HANDLERS = {
    "gap_analysis": run_gap_analysis,
    "eligibility": run_eligibility,
}


def load_yaml(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(json.dumps({"error": f"Rules file not found: {path}", "code": "RULES_FILE_NOT_FOUND"}))
        sys.exit(1)
    except yaml.YAMLError as e:
        print(json.dumps({"error": f"Invalid YAML in rules file: {e}", "code": "INVALID_RULES_YAML"}))
        sys.exit(1)


def load_json_input(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(json.dumps({"error": f"Input file not found: {path}", "code": "INPUT_FILE_NOT_FOUND"}))
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"Invalid JSON in input file: {e}", "code": "INVALID_INPUT_JSON"}))
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Softlend Credit Gap Analyser & Loan Eligibility Evaluator"
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=list(MODE_HANDLERS.keys()),
        help="Which evaluation mode to run.",
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to a JSON file containing the credit report (gap_analysis) "
        "or customer profile (eligibility).",
    )
    parser.add_argument(
        "--rules",
        default="rules.yaml",
        help="Path to the rules YAML config (default: rules.yaml).",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print the JSON output (default: compact).",
    )

    args = parser.parse_args()

    rules_config = load_yaml(args.rules)
    input_data = load_json_input(args.input)

    handler = MODE_HANDLERS[args.mode]
    result = handler(input_data, rules_config)

    indent = 2 if args.pretty else None
    print(json.dumps(result, indent=indent))


if __name__ == "__main__":
    main()
