"""Measure local retrieval separately from choice accuracy."""

import argparse
import json
import re
from pathlib import Path

from adiiva.research import load_panel


def identify(query, index):
    terms = set(re.findall(r"[a-z]+(?:-\d+)?", query.casefold()))
    matches = terms.intersection(index)
    return next(iter(matches)) if len(matches) == 1 else None


def evaluate(index, encode):
    documents = {
        k: encode(v["topic"] + " " + v["measurement"]["source_row"]) for k, v in index.items()
    }
    result = {}
    for key, item in index.items():
        name = item["topic"]
        query = (
            f"How long is one orbit of {name}?"
            if item["group"] == "moons"
            else f"How many neutrons are in {name}?"
        )
        vector = encode(query)
        ranked = sorted(documents, key=lambda k: float(vector @ documents[k]), reverse=True)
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
