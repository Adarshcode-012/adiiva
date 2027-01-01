"""Evaluate new domains without writing to the reader catalogue."""

import argparse
import json
import time
from pathlib import Path
from statistics import median

from scripts.compare_writers import WRITERS, complete, serve, weights
from tests.legacy import domains, quality


def trial(writer, packets):
    results = []
    for key, packet in packets.items():
        rule = domains.RULES[int(key)]
        start = time.perf_counter()
        text, usage = writer(rule, packet)
        candidate = domains.evaluate(rule, text, packet)
        quality.record(candidate, "unseen")
        results.append(
            {
                "topic": rule.label,
                "candidate": candidate,
                "usage": usage,
                "ms": round((time.perf_counter() - start) * 1000, 3),
            }
        )
    times = sorted(r["ms"] for r in results)
    return {
        "attempts": len(results),
        "passed": sum(all(r["candidate"]["checks"].values()) for r in results),
        "per_gate": {
            gate: sum(r["candidate"]["checks"][gate] for r in results) for gate in quality.GATES
        },
        "p50_ms": median(times),
        "p95_ms": times[(95 * len(times) - 1) // 100],
        "results": results,
    }


def draft(client, rule, packet):
    text = " | ".join(item["excerpt"] for item in packet)
    question = (
        f"Subject: {rule.label}. Two sources: {text}. "
        "Write one short, true sentence for children, using only what both sources agree on. "
        f"Complete this pattern by replacing the blank. Output only the sentence: {rule.render('___')}"
    )
    return complete(client, question, 42, temperature=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    if args.snapshot:
        packets = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))["packets"]
    else:
        packets = {str(i): domains.collect(rule) for i, rule in domains.RULES.items()}
    if set(packets) != set(map(str, domains.RULES)):
        raise ValueError("Incomplete panel")
    for i, packet in packets.items():
        if not domains.controls(domains.RULES[int(i)], packet)["cleared"]:
            raise ValueError("Control failed")
    reports = {"template": trial(lambda rule, _: (rule.render(), {}), packets)}
    for name in WRITERS:
        with serve(args.server, weights(args.models, name, False), 18767) as client:
            reports[name] = trial(lambda rule, packet: draft(client, rule, packet), packets)
    print(
        json.dumps(
            {
                "version": domains.VERSION,
                "provider_usd": 0,
                "compute_usd": None,
                "packets": packets,
                "writers": reports,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
