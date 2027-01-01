"""Measure local retrieval separately from choice accuracy."""

import argparse
import json
import re
from pathlib import Path

from tests.legacy.research import load_panel, resolve_science


def identify(query, index):
    terms = set(re.findall(r"[a-z]+(?:-\d+)?", query.casefold()))
    matches = terms.intersection(index)
    return next(iter(matches)) if len(matches) == 1 else None


def challenges(index):
    for key, item in index.items():
        if item["group"] == "isotopes":
            symbol, mass = key.split("-")
            yield "prefix", f"Neutron count for {mass}{symbol}?", key
            yield "spacing", f"Tell me about {symbol} {mass}", key
            yield "unknown", f"Tell me about {symbol}-999", None
        else:
            yield "typo", f"Orbit of {key[:1] + key[2:]}?", key
            other = "europa" if key == "io" else "io"
            yield "ambiguous", f"Compare {key} with {other}", None


def challenge_scores(index, nearest):
    scores = {}
    rows = []
    for group, query, target in challenges(index):
        result = resolve_science(query, index)
        selected = result["topics"][0] if result["status"] == "matched" else None
        guesses = {
            "exact": identify(query, index),
            "normalized": selected,
            "minilm": nearest(query)[0],
        }
        rows.append(
            {
                "case": group,
                "query": query,
                "target": target,
                "guesses": guesses,
                "response": result,
            }
        )
        for method, guess in guesses.items():
            counts = scores.setdefault(group, {}).setdefault(
                method, {"correct": 0, "wrong": 0, "abstained": 0}
            )
            outcome = "abstained" if guess is None else "correct" if guess == target else "wrong"
            counts[outcome] += 1
    return {"summary": scores, "cases": rows}


def evaluate(index, encode):
    documents = {
        k: encode(v["topic"] + " " + v["measurement"]["source_row"]) for k, v in index.items()
    }

    def nearest(query):
        vector = encode(query)
        return sorted(documents, key=lambda k: float(vector @ documents[k]), reverse=True)

    result = {}
    for key, item in index.items():
        name = item["topic"]
        query = (
            f"How long is one orbit of {name}?"
            if item["group"] == "moons"
            else f"How many neutrons are in {name}?"
        )
        ranked = nearest(query)
        result[key] = {
            "query": query,
            "identifier": identify(query, index),
            "nearest": ranked[:5],
            "rank": ranked.index(key) + 1,
        }
    return {
        "topics": len(index),
        "exact_correct": sum(v["identifier"] == k for k, v in result.items()),
        "top_one": sum(v["rank"] == 1 for v in result.values()),
        "top_five": sum(v["rank"] <= 5 for v in result.values()),
        "records": result,
        "challenges": challenge_scores(index, nearest),
    }


def main():
    import numpy as np

    from scripts.probe_models import load

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    parser.add_argument("models", type=Path)
    args = parser.parse_args()
    model = load(args.models, "all-MiniLM-L6-v2", False)

    def encode(text):
        vec = model(text).mean(axis=0)
        return vec / np.linalg.norm(vec)

    print(json.dumps(evaluate(load_panel(args.panel), encode), indent=2))


if __name__ == "__main__":
    main()
