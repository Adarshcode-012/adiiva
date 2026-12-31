import hashlib
import re
from datetime import UTC, datetime

import httpx
from bs4 import BeautifulSoup

NASA = "https://science.nasa.gov/venus/venus-facts/"
ESA = "https://www.esa.int/articles/about-us/directorates/science/venus-express/venusian-geography"
SOURCES = {
    "NASA": (
        NASA,
        r"day” would be (\d+) Earth days long — longer even than a Venus year \(one trip around the Sun\), which takes only (\d+) Earth days",
    ),
    "ESA": (
        ESA,
        r"one rotation, or sidereal day, takes (\d+) Earth days\. This is longer than the Venusian year, (\d+) Earth days",
    ),
}


class EvidenceError(Exception):
    pass


def extract(source: str, html: str) -> dict:
    url, pattern = SOURCES[source]
    page = BeautifulSoup(html, "html.parser")
    for node in page.select("script, style, template, [hidden], [aria-hidden=true]"):
        node.decompose()
    paragraphs = [" ".join(p.stripped_strings) for p in page.select("p")]
    text = "\n".join(" ".join(p.split()) for p in paragraphs)
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise EvidenceError(f"{source} passage changed or ambiguous")
    match = matches[0]
    return {
        "source": source,
        "url": url,
        "revision": hashlib.sha256(text.encode()).hexdigest(),
        "retrieved_at": datetime.now(UTC).isoformat(),
        "observations": [
            {
                "attribute": attr,
                "days": int(match[i]),
                "offset": match.start(i),
                "excerpt": match[i] + " Earth days",
            }
            for i, attr in enumerate(("rotation", "orbit"), 1)
        ],
    }


def collect(mode: str) -> list[dict]:
    if mode == "fixture":
        return [
            {
                "source": name,
                "url": url,
                "revision": "venus-fixture-v1",
                "observations": [
                    {"attribute": "rotation", "days": 243},
                    {"attribute": "orbit", "days": 225},
                ],
            }
            for name, (url, _) in SOURCES.items()
        ]
    if mode != "live":
        raise ValueError("Unknown evidence mode")
    with httpx.Client(
        timeout=8, headers={"User-Agent": "ADIIVA/0.1 educational evidence check"}
    ) as client:
        return [
            extract(name, client.get(url).raise_for_status().text)
            for name, (url, _) in SOURCES.items()
        ]
