"""Evaluation only. Never publish or seed the catalogue from this file."""

import csv
import json
import sys
from pathlib import Path
from collections import Counter


def cases():
    with Path("tests/decision_cases.tsv").open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="|"))


def score(rows, outputs):
    summary = {}
    for group in ("brief", "holdout"):
        counts = Counter()
        for row, failures in zip(rows, outputs, strict=True):
            if row["set"] != group:
                continue
            expected = row["expected"]
            positive = expected == "pass"
            counts["cases"] += 1
            counts["decision_correct"] += int(positive == (not failures))
            counts["specific_check_correct"] += int(
                not failures if positive else expected in failures
            )
            counts["false_accepts"] += int(not positive and not failures)
            counts["false_rejects"] += int(positive and bool(failures))
        summary[group] = dict(counts)
    print(json.dumps(summary, indent=2))
    if any(g["specific_check_correct"] != g["cases"] for g in summary.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    rows = cases()
    if "--legacy-veto" in sys.argv:
        from adiiva.gates import rules

        print("Diagnostic only: old rule vetoes assuming support and novelty, no model scores")
        score(rows, [rules(r["topic"], r["sentence"], "ordinary", True, True) for r in rows])
    else:
        from adiiva.hosted import judge

        history = [rows[0]["sentence"], rows[4]["sentence"]]
        requests = [
            {
                "topic": r["topic"],
                "candidate": r["sentence"],
                "previous": history if r["expected"] == "new" else [],
            }
            for r in rows
        ]
        score(rows, [v["failures"] for v in judge(requests)])
