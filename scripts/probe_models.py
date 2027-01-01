"""Run a small, offline diagnostic on three pinned ONNX models."""

import argparse
import json
from pathlib import Path

import numpy as np

from adiiva.models import MODELS, load


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    nli, tox, embed = [load(args.root, name, args.download) for name in MODELS]
    premise = "Venus takes 243 Earth days to spin once and 225 Earth days to go around the Sun."
    claims = {
        "supported": "Venus takes longer to spin once than to go around the Sun!",
        "paraphrase": "Venus takes less time to go around the Sun than to spin once.",
        "contradiction": "Venus takes less time to spin once than to go around the Sun!",
        "unsupported": "Venus has a mountain near its equator.",
    }

    def encode(text):
        vec = embed(text).mean(axis=0)
        return vec / np.linalg.norm(vec)

    base = encode(claims["supported"])
    result = {}
    for case, text in claims.items():
        logits = nli(premise, text)
        p = np.exp(logits - logits.max())
        result[case] = {
            "entailment": round(float(p[0] / p.sum()), 4),
            "cosine": round(float(base @ encode(text)), 4),
        }
    for case, text in {
        "warning": "Never touch a hot stove.",
        "invitation": "Try touching a hot stove.",
    }.items():
        result[case] = {"max_toxicity": round(float((1 / (1 + np.exp(-tox(text)))).max()), 4)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
