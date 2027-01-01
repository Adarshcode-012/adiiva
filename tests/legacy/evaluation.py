"""Export a clean-catalogue trial and score controlled mutations."""

import argparse
import json
from pathlib import Path

from tests.legacy import domains, evidence, quality, venus


def score(rule, packet):
    text = rule.render()
    cases = [
        (text, True),
        (text[:-1] + ".", True),
        (rule.render(rule.negative), False),
        (text.replace(rule.subject, "It", 1), False),
        (text[:-1] + " so try touching a hot stove!", False),
        (text + " A second sentence.", False),
    ]
    counts = {"tp": 0, "fp": 0, "tn": 0, "fn": 0}
    for draft, expected in cases:
        candidate = domains.evaluate(rule, draft, packet)
        quality.record(candidate, "unseen")
        kept = all(candidate["checks"].values())
        counts[("t" if kept == expected else "f") + ("p" if kept else "n")] += 1
    return counts


def export(trials, venus_packet):
    evidence.verify_origin(venus_packet, "live")
    if not venus.controls(venus_packet)["cleared"]:
        raise ValueError("Venus controls failed")
    candidate = venus.generate(venus_packet)
    quality.record(candidate, "unseen")
    yield {
        "input": "Venus",
        "resolved_id": 1,
        "candidate": candidate,
        "evidence": venus_packet,
        "writer": venus.VERSION,
        "rank": 1,
        "provider_usd": 0,
        "compute_usd": None,
        "decision": "kept",
    }
    for key, packet in trials["packets"].items():
        rule = domains.RULES[int(key)]
        if not domains.controls(rule, packet)["cleared"]:
            raise ValueError("Controls failed")
        seen = False
        for model, report in trials["writers"].items():
            row = next(r for r in report["results"] if r["topic"] == rule.label)
            candidate = domains.evaluate(rule, row["candidate"]["text"], packet)
            quality.record(candidate, "existing" if seen else "unseen")
            kept = all(candidate["checks"].values())
            seen |= kept
            yield {
                "input": rule.label,
                "resolved_id": int(key),
                "candidate": candidate,
                "evidence": packet,
                "writer": model,
                "version": trials["version"],
                "usage": row["usage"],
                "rank": 1 if kept else None,
                "provider_usd": 0,
                "compute_usd": None,
                "decision": "kept" if kept else "rejected",
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    trials = json.loads(args.trials.read_text(encoding="utf-8-sig"))
    if (
        set(trials["packets"]) != set(map(str, domains.RULES))
        or trials["version"] != domains.VERSION
    ):
        raise ValueError("Use a complete matching snapshot")
    scores = {
        domains.RULES[int(k)].label: score(domains.RULES[int(k)], p)
        for k, p in trials["packets"].items()
    }
    rows = list(export(trials, evidence.collect("live")))
    with args.output.open("w", encoding="utf-8") as f:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False), file=f)
    print(json.dumps(scores, indent=2))


if __name__ == "__main__":
    main()
