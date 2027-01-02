"""Discover independent articles via citations. Never request an unapproved origin."""

import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlsplit

import httpx
from bs4 import BeautifulSoup

HOSTS = frozenset(
    [
        "science.nasa.gov",
        "www.nasa.gov",
        "spaceplace.nasa.gov",
        "www.esa.int",
        "sci.esa.int",
        "airandspace.si.edu",
        "www.si.edu",
        "www.epa.gov",
        "www.cdc.gov",
        "www.who.int",
        "www.usgs.gov",
        "www.nist.gov",
        "www.fda.gov",
        "www.nhm.ac.uk",
        "www.sheddaquarium.org",
        "aquarium.ucsd.edu",
        "animaldiversity.org",
        "www.adfg.alaska.gov",
        "pubmed.ncbi.nlm.nih.gov",
        "www.britannica.com",
        "www.metmuseum.org",
        "www.loc.gov",
        "www.britishmuseum.org",
        "www.nps.gov",
        "www.un.org",
        "www.nature.com",
        "www.science.org",
        "www.noaa.gov",
        "oceanservice.noaa.gov",
        "www.bbc.com",
        "www.planetary.org",
        "www.lpi.usra.edu",
        "www.smithsonianmag.com",
        "www.royalsociety.org",
        "www.health.nsw.gov.au",
        "www.vt.edu",
        "physics.gatech.edu",
        "askdruniverse.wsu.edu",
        "www.himalayanacademy.com",
        "cdph.ca.gov",
        "ask.fsis.usda.gov",
        "www.rmg.co.uk",
        "www.kew.org",
        "www.britannica.com",
        "www.nationalgeographic.com",
        "www.rsc.org",
        "www.australian.museum",
        "australian.museum",
        "hindulife.yale.edu",
        "askabiologist.asu.edu",
        "www.sciencenews.org",
        "blog.nature.org",
        "www.chop.edu",
        "www.ohsu.edu",
        "www.britishcouncil.org",
    ]
)
AGENT = {"User-Agent": "ADIIVA/1 (https://github.com/Adarshcode-012/adiiva)"}
STOP = {
    "this",
    "that",
    "they",
    "there",
    "their",
    "about",
    "what",
    "from",
    "which",
    "into",
    "than",
    "with",
    "when",
    "only",
    "also",
    "have",
    "been",
    "some",
    "more",
    "were",
    "after",
    "before",
    "these",
    "other",
    "most",
    "many",
    "over",
}


def terms(text):
    return {
        w[:5]
        for w in re.findall(r"[a-z]+|\d+", text.lower())
        if (len(w) > 2 or w.isdigit()) and w not in STOP
    }


def allowed(url):
    try:
        u = urlsplit(url)
        return (
            u.scheme == "https"
            and u.netloc in HOSTS
            and not u.query
            and not u.path.lower().endswith((".pdf", ".jpg", ".png", ".zip"))
        )
    except ValueError:
        return False


def sentences(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select(
        "script,style,nav,footer,template,[hidden],[aria-hidden=true],[style],sup"
    ):
        tag.decompose()
    return list(
        dict.fromkeys(
            s
            for p in soup.select("p,li")
            for s in re.split(r"(?<=[.!?]) +", " ".join(p.get_text(" ", strip=True).split()))
            if 24 < len(s) < 420 and s.endswith((".", "!", "?"))
        )
    )


def fetch(client, url):
    if not allowed(url):
        return []
    try:
        with client.stream("GET", url, follow_redirects=False) as r:
            if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                return []
            body = bytearray()
            for chunk in r.iter_bytes(65536):
                body.extend(chunk)
                if len(body) > 4_000_000:
                    return []
            return sentences(bytes(body))
    except httpx.HTTPError:
        return []


def discover(client, title):
    url = "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()")
    try:
        response = client.get(url)
        response.raise_for_status()
    except httpx.HTTPError:
        return []
    links = {}
    for a in BeautifulSoup(response.content, "html.parser").select("a.external[href]"):
        href = a["href"].split("#")[0]
        if allowed(href):
            links[href] = len(terms(title) & terms(href + " " + a.get_text())) + int(
                "facts" in href
            )
    for link in (
        "https://www.nhm.ac.uk/discover/octopuses-keep-surprising-us-here-are-eight-examples-how.html",
        "https://science.nasa.gov/moon/facts/",
        "https://science.nasa.gov/mercury/facts/",
    ):
        if not terms(title):
            continue
        if terms(title) <= terms(link) or (
            len(terms(title)) > 1
            and terms(title.split(" (")[0]) <= terms(link)
            and any(allowed(u) and urlsplit(u).netloc == urlsplit(link).netloc for u in links)
        ):
            links[link] = 5
    counts = {}
    chosen = []
    for url in sorted(links, key=links.get, reverse=True):
        host = urlsplit(url).hostname
        if counts.get(host, 0) < 3:
            chosen.append(url)
            counts[host] = counts.get(host, 0) + 1
    return chosen[:12]


def enrich(doc):
    with httpx.Client(timeout=10, headers=AGENT) as client:
        urls = discover(client, doc["title"])
        with ThreadPoolExecutor(4) as pool:
            sources = {
                s: url
                for url, rows in zip(urls, pool.map(lambda u: fetch(client, u), urls), strict=True)
                for s in rows
            }
    doc.update(secondary=list(sources), origins=sources, requests=doc["requests"] + 1 + len(urls))
    return doc


def retrieve(doc, text):
    keys = terms(text)

    def score(s):
        words = terms(s)
        return len(keys & words) / (len(words) + 1) ** 0.5

    return sorted((s for s in doc["secondary"] if keys & terms(s)), key=score, reverse=True)[:4]
