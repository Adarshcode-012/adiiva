"""Replay existing proposals against their original evidence, without publication."""

import json
from pathlib import Path

from adiiva import grounded, hosted
from scripts.compare_hosted import TOPICS


def main():
    packets = []
    before = []
    for topic in TOPICS:
        data = json.loads(Path(".local/before", topic + ".json").read_text())
        for item in data.get("items", []):
            doc = data["snapshot"]
            evidence = doc["sentences"][item["evidence"]["id"]]
            packets.append(grounded.packet(doc, {"text": item["text"], "evidence": evidence}))
            before.append(item)
    votes = list(hosted.judge(packets))
    Path(".local/rechecked-final.json").write_text(
        json.dumps(
            [{"text": p["candidate"], "vote": v} for p, v in zip(packets, votes, strict=True)]
        )
    )
    for axis in hosted.AXES:
        print(
            axis,
            sum(not x["checks"][axis] for x in before),
            sum(axis in v["failures"] for v in votes),
        )


if __name__ == "__main__":
    main()
