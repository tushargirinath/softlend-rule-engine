#!/usr/bin/env python3
"""
http_server.py

Bonus feature: exposes both gap_analysis and eligibility modes via a single
HTTP endpoint.

    POST /analyse
    Content-Type: application/json

    {
      "mode": "gap_analysis",
      "customer_id": "C001",
      "credit_utilisation_pct": 87,
      ...
    }

Run with: python http_server.py
Then:     curl -X POST http://localhost:5000/analyse -H "Content-Type: application/json" -d @sample_data/report_sample.json
(Note: the sample JSON files don't include a "mode" key by default — add one
when posting, e.g. via `jq '. + {mode: "gap_analysis"}'` or just edit the body.)
"""

import yaml
from flask import Flask, request, jsonify

from gap_analysis import run_gap_analysis
from eligibility import run_eligibility

app = Flask(__name__)

with open("rules.yaml", "r", encoding="utf-8") as f:
    RULES_CONFIG = yaml.safe_load(f)

MODE_HANDLERS = {
    "gap_analysis": run_gap_analysis,
    "eligibility": run_eligibility,
}


@app.route("/analyse", methods=["POST"])
def analyse():
    body = request.get_json(silent=True)
    if body is None:
        return jsonify({"error": "Request body must be valid JSON", "code": "INVALID_JSON"}), 400

    mode = body.get("mode")
    if mode not in MODE_HANDLERS:
        return jsonify(
            {
                "error": f"mode must be one of: {', '.join(MODE_HANDLERS.keys())}",
                "code": "INVALID_MODE",
            }
        ), 400

    handler = MODE_HANDLERS[mode]
    result = handler(body, RULES_CONFIG)
    return jsonify(result), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
