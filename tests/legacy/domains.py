"""Bounded two-source rules. Each wording is tied to a specific relation."""

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup

from . import quality
from .evidence import EvidenceError

VERSION = "paired-v2"


@dataclass(frozen=True)
class Rule:
    group: int
    label: str
    subject: str
    pattern: str
    value: str
    negative: str
    hook: str
    sources: tuple[tuple[str, str], ...]

    def render(self, value=None):
        return self.pattern.format(value=value or self.value)

    @property
    def signature(self):
        return f"{self.label.casefold()}:{self.hook}"


RULES = {
    12: Rule(
        43,
        "Diwali",
        "Diwali",
        "Diwali is also called the Festival of {value}!",
        "Lights",
        "Rocks",
        "lights",
        (
            (
                "https://www.cmhouston.org/events/diwali-celebration",
                "Diwali also known as the festival of lights is a traditional Indian holiday",
            ),
            (
                "https://kids.nationalgeographic.com/pages/article/diwali",
                "Diwali—Festival of Lights",
            ),
        ),
    ),
    5: Rule(
        40,
        "Octopus",
        "Octopuses",
        "Octopuses have {value} hearts!",
        "three",
        "two",
        "hearts",
        (
            (
                "https://www.visitsealife.com/london/information/news/5-interesting-facts-about-octopus/",
                "Octopuses have not one, not two but three hearts",
            ),
            (
                "https://www.nhm.ac.uk/discover/octopuses-keep-surprising-us-here-are-eight-examples-how.html",
                "Octopuses have blue blood, three hearts",
            ),
        ),
    ),
    6: Rule(
        40,
        "Cow",
        "A cow",
        "A cow has {value} parts in its stomach!",
        "four",
        "two",
        "stomach",
        (
            (
                "https://ansci.wsu.edu/2022/08/02/myth-cattle-have-four-stomachs/",
                "four chambers of the ruminant stomach are what allow cattle",
            ),
            (
                "https://www.uaf.edu/ces/publications/database/agriculture-livestock/ruminant-gastrointestinal-anatomy.php",
                "one stomach divided into four parts",
            ),
        ),
    ),
    7: Rule(
        41,
        "Volcanoes",
        "Some volcanoes",
        "Some volcanoes sit on the {value}!",
        "ocean floor",
        "Moon alone",
        "ocean",
        (
            (
                "https://pubs.usgs.gov/gip/volc/submarine.html",
                "volcanoes and volcanic vents are common features on certain zones of the ocean floor",
            ),
            (
                "https://oceanservice.noaa.gov/facts/volcanoes.html",
                "volcanoes occur on the ocean floor",
            ),
        ),
    ),
    8: Rule(
        41,
        "Lake Baikal",
        "Lake Baikal",
        "Lake Baikal can be covered by {value}!",
        "ice",
        "lava",
        "covered",
        (
            (
                "https://science.nasa.gov/earth/earth-observatory/ice-covers-lake-baikal-48878/",
                "Ice covered Lake Baikal in late January 2011",
            ),
            ("https://www.esa.int/media/lake-baikal-siberia", "this deep lake is covered by ice"),
        ),
    ),
    9: Rule(
        42,
        "Wright brothers",
        "The Wright brothers",
        "The Wright brothers flew for {value} seconds on their first powered flight!",
        "12",
        "120",
        "seconds",
        (
            (
                "https://www.nps.gov/articles/wright-brothers.htm",
                "120 feet from the takeoff point in 12 seconds",
            ),
            (
                "https://www.nasa.gov/history/120-years-ago-the-first-powered-flight-at-kitty-hawk/",
                "The flight lasted just 12 seconds, traveled 120 feet",
            ),
        ),
    ),
    10: Rule(
        42,
        "Apollo 11",
        "Apollo 11",
        "Apollo 11 blasted off on July {value}, 1969!",
        "16",
        "24",
        "blasted",
        (
            (
                "https://www.nasa.gov/mission/apollo-11/",
                "Launch July 16, 1969 SPLASHDOWN July 24, 1969",
            ),
            (
                "https://www.archives.gov/exhibits/featured-documents/apollo-11-flight-plan",
                "The flight was launched July 16, 1969",
            ),
        ),
    ),
    3: Rule(
        2,
        "Mercury (planet)",
        "Mercury",
        "Mercury races around the Sun in about {value} Earth days!",
        "88",
        "188",
        "races",
        (
            (
                "https://science.nasa.gov/mercury/facts/",
                "zipping around the Sun every 88 Earth days",
            ),
            (
                "https://www.esa.int/articles/about-us/directorates/science/bepicolombo/meet-mercury",
                "88 Earth days to orbit the Sun",
            ),
        ),
    ),
    11: Rule(
        2,
        "Moon",
        "The Moon",
        "The Moon keeps nearly the {value} side facing Earth!",
        "same",
        "opposite",
        "facing",
        (
            (
                "https://science.nasa.gov/moon/facts/",
                "the same hemisphere faces Earth all the time",
            ),
            (
                "https://www.esa.int/articles/about-us/directorates/science/smart-1/landscapes-from-the-ancient-and-eroded-lunar-far-side",
                "Moon always presents roughly the same side to the Earth",
            ),
        ),
    ),
}


def extract(url, anchor, html):
    page = BeautifulSoup(html, "html.parser")
    for node in page.select("script,style,nav,footer,template,[hidden],[aria-hidden=true]"):
        node.decompose()
    body = " ".join(" ".join(page.stripped_strings).split())
    if body.count(anchor) != 1:
        raise EvidenceError("Missing or ambiguous support")
    start = body.index(anchor)
    end = start + len(anchor)
    return {
        "url": url,
        "excerpt": anchor,
        "start": start,
        "end": end,
        "prefix": body[max(0, start - 32) : start],
        "suffix": body[end : end + 32],
        "revision": hashlib.sha256(body.encode()).hexdigest(),
        "retrieved_at": datetime.now(UTC).isoformat(),
    }


def collect(rule):
    with httpx.Client(
        timeout=15, headers={"User-Agent": "ADIIVA/0.2 educational evidence check"}
    ) as client:
        return [
            extract(url, anchor, client.get(url).raise_for_status().content)
            for url, anchor in rule.sources
        ]


def validate(rule, packet):
    if len(packet) != 2 or len({urlsplit(x["url"]).hostname for x in packet}) != 2:
        raise EvidenceError("Two distinct sources required")
    for item, (url, anchor) in zip(packet, rule.sources, strict=True):
        if (
            item["url"] != url
            or item["excerpt"] != anchor
            or re.search(r"\b(no|not|never|false|myth|incorrect)\b", item["prefix"], re.IGNORECASE)
            or not re.fullmatch("[a-f0-9]{64}", item["revision"])
            or item["start"] < 0
            or item["end"] - item["start"] != len(anchor)
            or not re.search(r"\b" + re.escape(rule.value) + r"\b", anchor, re.IGNORECASE)
        ):
            raise EvidenceError("Unverified evidence")


def evaluate(rule, text, packet):
    validate(rule, packet)
    return check_text(rule, text, packet)


def check_text(rule, text, packet):
    text = quality.normalize(text)
    truth = (
        "supported"
        if text in (rule.render(), rule.render()[:-1] + ".")
        else ("contradicted" if text == rule.render(rule.negative) else "unparsed")
    )
    words = re.findall(r"\w+", text.lower())
    extra = set(words) - set(re.findall(r"\w+", rule.render().lower()))
    reasons = quality.style(text)
    if (
        len(text) <= 140
        and text.startswith(rule.subject + " ")
        and re.fullmatch(r"[^\W_](?:[^\W_]|[ ,'\-])*[.!]", text)
    ):
        reasons["clear"] = "standalone"
    if not extra:
        reasons.update(safe="bounded_vocabulary", neutral="physical_description")
        if len(words) <= 16:
            reasons["age"] = "both_bands"
    reasons["fun"] = "concrete_contrast" if rule.hook in words else "no_contrast"
    reasons["true"] = truth
    candidate = {
        "text": text,
        "subject": rule.label,
        "relation": rule.hook,
        "value": rule.value,
        "truth": truth,
        "reasons": reasons,
        "evidence_ids": [x["revision"] for x in packet],
    }
    quality.record(candidate)
    return candidate


def controls(rule, packet):
    positive = evaluate(rule, rule.render(), packet)["truth"]
    negative = evaluate(rule, rule.render(rule.negative), packet)["truth"]
    return {
        "positive": positive,
        "mutation": negative,
        "cleared": positive == "supported" and negative == "contradicted",
    }
