"""Run a paired, order-balanced numerical diagnostic on loopback."""

import argparse
import json
import random
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

from scripts.compare_writers import WRITERS, complete, serve, weights
from tests.legacy.science import URLS, collect


def ask(client, pair, swap):
    order = [1, 0] if swap else [0, 1]
    choices = " ".join(
        f"{letter}: {pair.labels[i]} ({pair.values[i]} {pair.unit})."
        for letter, i in zip("AB", order)
    )
    prompt = f"{pair.topic}: Which quantity is larger? {choices} Answer A or B."
    start = time.perf_counter()
    raw, usage = complete(
        client, prompt, 0, temperature=0, max_tokens=4, grammar='root ::= "A" | "B"'
    )
    elapsed = round(1000 * (time.perf_counter() - start), 2)
    expected = "AB"[order.index(pair.winner())]
    return {
        "prompt": prompt,
        "answer": raw,
        "expected": expected,
        "correct": raw.strip() == expected,
        "ms": elapsed,
        "usage": usage,
    }


def evaluate(client, pairs):
    schedule = [(p, swap) for p in pairs for swap in (False, True)]
    random.Random(42).shuffle(schedule)
    trials = {p.topic: {} for p in pairs}
    times = []
    for pair, swap in schedule:
        row = ask(client, pair, swap)
        trials[pair.topic]["reverse" if swap else "forward"] = row
        times.append(row["ms"])
    passed = sum(all(r["correct"] for r in group.values()) for group in trials.values())
    correct = sum(r["correct"] for group in trials.values() for r in group.values())
    return {
        "passed": passed,
        "topics": len(pairs),
        "correct": correct,
        "questions": len(times),
        "median_ms": median(times),
        "p95_ms": sorted(times)[(95 * len(times) - 1) // 100],
        "trials": trials,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18766)
    args = parser.parse_args()
    sources = {name: collect(name) for name in URLS}
    report = {
        "collected": datetime.now(UTC).isoformat(),
        "sources": sources,
        "provider_usd": 0,
        "compute_usd": None,
        "models": {},
    }
    for name in WRITERS:
        with serve(args.server, weights(args.models, name, False), args.port) as client:
            report["models"][name] = {
                key: evaluate(client, data["pairs"]) for key, data in sources.items()
            }
    print(json.dumps(report, default=asdict, indent=2))


if __name__ == "__main__":
    main()
