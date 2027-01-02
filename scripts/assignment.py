"""Gate the assignment positives and negatives against pinned public source passages."""

import hashlib
import json
from pathlib import Path

import httpx

from adiiva import hosted, publishers
from scripts.decisions import cases


def require_pass(failures):
    if len(failures) != 6 or any(failures):
        raise SystemExit("Assignment positives failed")


def negatives():
    return [r for r in cases() if r["set"] == "brief" and r["expected"] != "pass"]


def require_failures(expected, failures):
    if (
        not expected
        or len(expected) != len(failures)
        or any(k not in v for k, v in zip(expected, failures, strict=True))
    ):
        raise SystemExit("Expected rejection missing")


def examples(negative=False):
    fixture = "failure-sources" if negative else "assignment-sources"
    urls = json.loads(Path("tests", fixture + ".json").read_text())
    cache = Path(".local/passages.json")
    pages = json.loads(cache.read_text()) if cache.exists() else {}

    def find(ref):
        url = ref["url"]
        if not pages.get(url):
            with httpx.Client(timeout=20, headers=publishers.AGENT) as client:
                if url.startswith("https://en.wikipedia.org/wiki/"):
                    response = client.get(url)
                    response.raise_for_status()
                    pages[url] = publishers.sentences(response.content)
                else:
                    pages[url] = publishers.fetch(client, url)
        rows = pages[url]
        for i, s in enumerate(rows):
            if hashlib.sha256(s.encode()).hexdigest() == ref["sha256"]:
                return s, rows[i - 1] if i else "", rows[i + 1] if i + 1 < len(rows) else ""
        raise RuntimeError("Pinned passage unavailable: " + url)

    packets = []
    for case, refs in zip(negatives() if negative else cases()[:6], urls, strict=True):
        primary, before, after = find(refs[0])
        packets.append(
            {
                "candidate": case["sentence"],
                "topic": case["topic"],
                "previous": [
                    p["sentence"] for p in cases()[:6] if negative and p["topic"] == case["topic"]
                ],
                "sources": {
                    "primary": primary,
                    "before": before,
                    "after": after,
                    "secondary": [find(ref)[0] for ref in refs[1:]],
                },
            }
        )
    return packets


def main():
    packets = examples()
    votes = list(hosted.judge(packets))
    bad = examples(True)
    packets.extend(bad)
    votes.extend(hosted.judge(bad))
    data = [
        {
            "case": p["candidate"],
            "failures": v["failures"],
            "reasons": v["reasons"],
            "exact": v["support"] == p["sources"]["primary"],
        }
        for p, v in zip(packets, votes, strict=True)
    ]
    print(json.dumps(data, indent=2))
    Path("results/production-gate.json").write_text(json.dumps(data, indent=2) + "\n")
    require_pass([v["failures"] for v in votes[:6]])
    require_failures([r["expected"] for r in negatives()], [v["failures"] for v in votes[6:]])


if __name__ == "__main__":
    main()
