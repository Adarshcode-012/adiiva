"""Evaluation only. Never publish or seed the catalogue from this file."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path


def cases(name="decision_cases"):
    with Path("tests", name + ".tsv").open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="|"))


def score(rows, outputs):
    summary = {}
    for group in dict.fromkeys(r["set"] for r in rows):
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
    name = "fresh" if "--fresh" in sys.argv else "decision_cases"
    rows = cases(name)
    if "--legacy-veto" in sys.argv:
        from adiiva.gates import rules

        print("Diagnostic only: old rule vetoes assuming support and novelty, no model scores")
        score(rows, [rules(r["topic"], r["sentence"], "ordinary", True, True) for r in rows])
    else:
        from adiiva.hosted import judge

        history = {}
        requests = []
        for r in rows:
            previous = history.setdefault(r["topic"], [])
            requests.append(
                {"topic": r["topic"], "candidate": r["sentence"], "previous": previous.copy()}
            )
            previous.append(r["sentence"])
        votes = []
        if name == "decision_cases":
            from scripts.assignment import examples, negatives, require_failures, require_pass

            votes = list(judge(examples()))
            require_pass([v["failures"] for v in votes])
            bad = list(judge(examples(True)))
            require_failures([r["expected"] for r in negatives()], [v["failures"] for v in bad])
            by_text = {r["sentence"]: v for r, v in zip(negatives(), bad, strict=True)}
            other = [i for i in range(6, len(rows)) if rows[i]["sentence"] not in by_text]
            extra = iter(judge([requests[i] for i in other], evaluation=True))
            for row in rows[6:]:
                votes.append(
                    by_text[row["sentence"]] if row["sentence"] in by_text else next(extra)
                )
        else:
            votes.extend(judge(requests, evaluation=True))
        Path(".local", name + "-votes.json").write_text(json.dumps(votes))
        score(rows, [v["failures"] for v in votes])
