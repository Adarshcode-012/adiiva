"""Probe writing against a pinned public article without touching the catalogue."""

import json
import sys
from pathlib import Path

from adiiva import hosted


def main():
    doc = json.loads(Path(sys.argv[1]).read_text())
    passages = doc["sentences"][:10]
    items = hosted.write(doc["title"], passages)
    assert items
    assert all(
        doc["body"][p["evidence"]["start"] : p["evidence"]["end"]] == p["evidence"]["quote"]
        for p in items
    )
    print(
        json.dumps(
            {
                "topic": doc["title"],
                "revision": doc["revision"],
                "inputs": len(passages),
                "proposals": len(items),
                "within_limit": sum(len(p["text"]) <= 140 for p in items),
                "usage": items[0]["usage"],
            }
        )
    )


if __name__ == "__main__":
    main()
