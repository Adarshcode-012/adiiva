"""Select public passages for negative controls without encoding any verdicts."""

import hashlib
import json
from pathlib import Path
from urllib.parse import quote

import httpx

from adiiva import publishers
from scripts.decisions import cases


def main():
    out = []
    cache = Path(".local/passages.json")
    pages = json.loads(cache.read_text()) if cache.exists() else {}
    with httpx.Client(headers=publishers.AGENT, timeout=20) as client:
        for r in cases():
            if r["set"] != "brief" or r["expected"] == "pass":
                continue
            url = "https://en.wikipedia.org/wiki/" + quote(r["topic"].replace(" ", "_"))
            if not pages.get(url):
                page = client.get(url)
                page.raise_for_status()
                pages[url] = publishers.sentences(page.content)
                cache.write_text(json.dumps(pages))
            sentences = pages[url]
            best = (
                publishers.retrieve({"secondary": sentences}, r["sentence"] + " " + r["topic"])
                or sentences
            )
            out.append([{"url": url, "sha256": hashlib.sha256(best[0].encode()).hexdigest()}])
            print(r["topic"], len(sentences), flush=True)
    Path("tests/failure-sources.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
