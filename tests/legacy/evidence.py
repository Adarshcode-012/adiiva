import hashlib
import re
from datetime import UTC, datetime

import httpx
from bs4 import BeautifulSoup

from adiiva.articles import EvidenceError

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


def extract(source: str, html: str) -> dict:
    url, pattern = SOURCES[source]
    page = BeautifulSoup(html, "html.parser")
    for node in page.select(
        "script, style, template, [hidden], [aria-hidden=true], nav, footer, aside, [style*='display:none'], [style*='display: none']"
    ):
        node.decompose()
    paragraphs = [" ".join(p.stripped_strings) for p in page.select("p")]
    text = "\n".join(" ".join(p.split()) for p in paragraphs)
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise EvidenceError(f"{source} passage changed or ambiguous")
    match = matches[0]
    context = match[0]
    return {
        "section": "rotation and orbital periods",
        "attribution": source,
        "reuse": "Internal verification only. Publish independently worded facts.",
        "anchor": {
            "start": match.start(),
            "end": match.end(),
            "text": context,
            "prefix": text[max(0, match.start() - 20) : match.start()],
            "suffix": text[match.end() : match.end() + 20],
            "sha256": hashlib.sha256(context.encode()).hexdigest(),
        },
        "source": source,
        "url": url,
        "revision": hashlib.sha256(text.encode()).hexdigest(),
        "retrieved_at": datetime.now(UTC).isoformat(),
        "observations": [
            {
                "attribute": attr,
                "days": int(match[i]),
                "unit": "Earth days",
                "end": match.end(i) + len(" Earth days"),
                "offset": match.start(i),
                "excerpt": match[i] + " Earth days",
            }
            for i, attr in enumerate(("rotation", "orbit"), 1)
        ],
    }


def validate(record: dict) -> None:
    name = record["source"]
    if record["url"] != SOURCES[name][0] or len(record["observations"]) != 2:
        raise EvidenceError("Wrong origin or observation count")
    if any(item["unit"] != "Earth days" for item in record["observations"]):
        raise EvidenceError("Wrong unit")
    if record["revision"] == "venus-fixture-v1" or record.get("legacy"):
        return
    anchor = record["anchor"]
    text = anchor["text"]
    match = re.fullmatch(SOURCES[name][1], text)
    if (
        not match
        or anchor["start"] < 0
        or anchor["end"] - anchor["start"] != len(text)
        or hashlib.sha256(text.encode()).hexdigest() != anchor["sha256"]
    ):
        raise EvidenceError("Invalid passage")
    for i, obs in enumerate(record["observations"], 1):
        start = obs["offset"] - anchor["start"]
        end = obs["end"] - anchor["start"]
        if (
            start != match.start(i)
            or int(match[i]) != obs["days"]
            or obs["excerpt"] != text[start:end]
            or obs["excerpt"] != f"{obs['days']} Earth days"
        ):
            raise EvidenceError("Invalid quote")


def verify_origin(snapshots: list[dict], mode: str) -> None:
    if mode == "fixture":
        if snapshots != fixture():
            raise EvidenceError("Unexpected fixture")
    elif mode == "live":
        for record in snapshots:
            if (
                record.get("legacy")
                or not record.get("retrieved_at")
                or not re.fullmatch("[0-9a-f]{64}", record["revision"])
                or "anchor" not in record
            ):
                raise EvidenceError("Unanchored live input")
            validate(record)
    else:
        raise EvidenceError("Cannot publish replay evidence")


def fixture() -> list[dict]:
    return [
        {
            "source": name,
            "url": url,
            "revision": "venus-fixture-v1",
            "observations": [
                {"attribute": "rotation", "days": 243, "unit": "Earth days"},
                {"attribute": "orbit", "days": 225, "unit": "Earth days"},
            ],
        }
        for name, (url, _) in SOURCES.items()
    ]


def collect(mode: str) -> list[dict]:
    if mode == "fixture":
        return fixture()
    if mode != "live":
        raise ValueError("Unknown evidence mode")
    with httpx.Client(
        timeout=8, headers={"User-Agent": "ADIIVA/0.1 educational evidence check"}
    ) as client:
        return [
            extract(name, client.get(url).raise_for_status().text)
            for name, (url, _) in SOURCES.items()
        ]
