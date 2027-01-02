"""Measure primary attribution on copied sentences and mismatched articles."""

import json
from pathlib import Path

from adiiva import grounded, hosted
from scripts.compare_hosted import TOPICS


def controls():
    sources = []
    for topic in TOPICS:
        report = json.loads(Path(".local", topic + ".json").read_text())
        if "snapshot" not in report:
            continue
        doc = report["snapshot"]
        passage = next(
            p for p in doc["sentences"] if 30 <= len(p["quote"]) <= 140 and p["quote"].endswith(".")
        )
        sources.append(grounded.packet(doc, {"text": passage["quote"], "evidence": passage}))
    return sources, [
        {**row, "sources": sources[(i + 2) % len(sources)]["sources"]}
        for i, row in enumerate(sources)
    ]


def main():
    matched, swapped = controls()
    results = {}
    for model in (hosted.JUDGE, hosted.WRITER):
        scores = {}
        for label, rows in (("copy", matched), ("wrong_article", swapped)):
            votes = list(hosted.judge(rows, model))
            scores[label] = {
                "n": len(rows),
                "quoted_primary": sum(
                    v["support"] == row["sources"]["primary"]
                    for v, row in zip(votes, rows, strict=True)
                ),
                "true_pass": sum("true" not in v["failures"] for v in votes),
            }
        results[model] = scores
        print(model, scores, flush=True)
        Path("results/support-controls.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
