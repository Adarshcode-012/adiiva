"""One-shot, machine-derived paired controls for production judgments."""

import json
from pathlib import Path

from adiiva import grounded, hosted
from scripts.discovery import TOPICS


def controls():
    pairs = []
    for topic in TOPICS:
        doc = json.loads(Path(".local/discovery", topic + ".json").read_text())
        selections = [
            p
            for p in doc["sentences"]
            if 35 <= len(p["quote"]) <= 135
            and topic.casefold().rstrip("s")[:5] in p["quote"].casefold()
        ]
        if len(selections) < 2:
            raise RuntimeError("Insufficient source controls")
        for p in selections[-2:]:
            pairs.append(grounded.packet(doc, {"text": p["quote"], "evidence": p}))
    for i, row in enumerate(pairs):
        yield "true", True, row
        yield "true", False, {**row, "sources": pairs[(i + 2) % len(pairs)]["sources"]}
        yield "new", False, {**row, "previous": [row["candidate"]]}
        yield "age", False, {**row, "candidate": row["candidate"].rstrip(".") + " (0.000123%)."}


def main():
    rows = list(controls())
    votes = hosted.judge([r for _, _, r in rows])
    scored = []
    for (axis, expected, row), v in zip(rows, votes, strict=True):
        passed = axis not in v["failures"]
        scored.append(
            {
                "axis": axis,
                "expected_pass": expected,
                "observed_pass": passed,
                "correct": passed == expected,
                "accepted": not v["failures"],
                "failures": v["failures"],
                "reason": v["reasons"][axis],
            }
        )
    Path(".local/unseen.json").write_text(json.dumps(rows))
    result = {
        "n": len(scored),
        "axis_correct": sum(r["correct"] for r in scored),
        "negative_controls_accepted": sum(r["accepted"] and not r["expected_pass"] for r in scored),
        "rows": scored,
    }
    Path("results/unseen.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result["axis_correct"], result["n"], result["negative_controls_accepted"])


if __name__ == "__main__":
    main()
