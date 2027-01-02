"""Recheck 20B survivors with 120B, without publishing a second catalogue."""

import json
from pathlib import Path

from adiiva import grounded, hosted
from scripts.compare_hosted import cost
from scripts.decisions import cases


def main():
    reports = json.loads(Path(".local/variant.json").read_text())
    summary = {}
    initial = cost(reports)
    reviews = {}
    for report in reports:
        doc = report["snapshot"]
        rows = [
            grounded.packet(
                doc, {"text": x["text"], "evidence": doc["sentences"][x["evidence"]["id"]]}
            )
            for x in report["kept"]
        ]
        by_signature = {x["signature"]: x for x in report["items"]}
        survivors = []
        for x, v in zip(report["kept"], hosted.judge(rows), strict=True):
            by_signature[x["signature"]]["usage"]["review"] = v["usage"]
            reviews[v["usage"]["call"]] = v["usage"]
            if not v["failures"]:
                survivors.append(x)
        summary[doc["title"]] = {"reviewed": len(rows), "passed": len(survivors)}
        report["kept"] = survivors

    comparison = json.loads(Path("results/comparison.json").read_text())
    rejected = set()
    for model in (hosted.JUDGE, hosted.WRITER):
        errors = set(comparison[model]["development"]["errors"])
        rejected.update(
            r["sentence"]
            for r in cases()
            if r["set"] == "brief" and ((r["expected"] == "pass") == (r["sentence"] in errors))
        )
    brief = [r for r in cases() if r["set"] == "brief"]
    correct = sum((r["sentence"] not in rejected) == (r["expected"] == "pass") for r in brief)
    data = {
        "topics": summary,
        "cost": cost(reports),
        "development_intersection_correct": correct,
        "n": len(brief),
    }
    for metric, field in (("input", "input_tokens"), ("output", "output_tokens")):
        assert data["cost"][metric] == initial[metric] + sum(r[field] for r in reviews.values())
    data["review_calls"] = list(reviews.values())
    print(data["cost"])
    Path("results/first-pass.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
