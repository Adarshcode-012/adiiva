"""Resolve open English subjects and join independently published observations."""

import hashlib
import json
import re
import time
import unicodedata
from datetime import UTC, datetime
from functools import lru_cache
from urllib.parse import urlsplit

import httpx

from . import domains, quality
from .evidence import EvidenceError

VERSION = "discovery-v1"
WIKI = "https://www.wikidata.org/w/api.php"
PUBCHEM = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/periodictable/JSON"
COMPOUND = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/"
COUNTRIES = "https://raw.githubusercontent.com/mledoze/countries/master/countries.json"
NOBEL = "https://api.nobelprize.org/2.1/laureates"
GBIF = "https://api.gbif.org/v1/species/match"
GEO = "https://sws.geonames.org/"
UNSAFE = re.compile(
    r"\b(sex\w*|porn\w*|drugs?|beer|wine|cocaine|alcohol\w*|tobacco|gun\w*|bomb\w*|kill\w*|suicid\w*|war|politic\w*|president|murder\w*|terror\w*|death|dead|violence|nude|gambling|rape|cannabis|blood|abuse|explosive\w*|weapon\w*|torture|attack\w*|hate|racis\w*|nazi\w*)\b",
    re.IGNORECASE,
)
PRIZES = {
    "Q38104": "Physics",
    "Q44585": "Chemistry",
    "Q80061": "Physiology or Medicine",
    "Q37922": "Literature",
}
PATTERNS = {
    "formula": ("The chemical formula for {name} is {value}!", "formula", 45),
    "taxon": ("The scientific name for {name} is {value}!", "name", 44),
    "capital": ("The capital city of {name} is {value}!", "capital", 41),
    "element": ("Scientists write {value} as a short code for {name}!", "code", 45),
    "latitude": ("{name} lies {value} of the equator!", "equator", 41),
    "nobel": ("{name} won the Nobel Prize in {value}!", "prize", 42),
}


class Abstain(Exception):
    pass


def normalize(text):
    return quality.normalize(text).casefold()


def appropriate(label):
    return (
        1 <= len(label) <= 48
        and bool(re.fullmatch(r"[^\W\d_][^\W_]*(?:[ '\-][^\W_]+){0,5}", label))
        and not UNSAFE.search(label)
    )


def values(entity, prop):
    rows = [v for v in entity.get("claims", {}).get(prop, []) if v["rank"] != "deprecated"]
    rows = [v for v in rows if v["rank"] == "preferred"] or rows
    for row in rows:
        if "P582" in row.get("qualifiers", {}):
            continue
        data = row["mainsnak"].get("datavalue")
        if data:
            yield data["value"]


def first(entity, key):
    return next(values(entity, key), None)


class Client:
    def __init__(self, client):
        self.client = client
        self.calls = 0
        self.last = 0

    def get(self, url, **params):
        if self.calls >= 5:
            raise Abstain("lookup_limit")
        if url == WIKI:
            time.sleep(max(0, self.last + 0.6 - time.monotonic()))
            self.last = time.monotonic()
        self.calls += 1
        response = self.client.get(url, params=params)
        if response.status_code in (400, 404):
            raise Abstain("no_source")
        response.raise_for_status()
        if len(response.content) > 8_000_000:
            raise Abstain("oversized_record")
        return response


def proof(response, excerpt, observation):
    return {
        "url": str(response.request.url),
        "revision": hashlib.sha256(response.content).hexdigest(),
        "retrieved_at": datetime.now(UTC).isoformat(),
        "excerpt": excerpt,
        "observation": observation,
    }


@lru_cache(maxsize=4)
def decode_table(body):
    return json.loads(body)


def corroborate(client, entity, label):
    symbol = first(entity, "P246")
    if symbol and re.fullmatch("[A-Z][a-z]?", symbol):
        number = int(first(entity, "P1086")["amount"])
        source = client.get(PUBCHEM)
        rows = decode_table(source.content)["Table"]["Row"]
        for row in rows:
            n, short, name = row["Cell"][:3]
            if int(n) == number and short == symbol and normalize(name) == normalize(label):
                return (
                    "element",
                    symbol,
                    source,
                    f"Atomic number {number}, symbol {symbol}",
                    f"{name} ({number}) = {short}",
                )
        raise Abstain("element_conflict")

    cid, formula = first(entity, "P662"), first(entity, "P274")
    if cid and formula and re.fullmatch(r"\d+", cid):
        formula = unicodedata.normalize("NFKC", formula)
        if not re.fullmatch(r"(?:[A-Z][a-z]?\d*){1,8}", formula) or not appropriate(formula):
            raise Abstain("complex_formula")
        source = client.get(f"{COMPOUND}{cid}/property/MolecularFormula/JSON")
        row = source.json()["PropertyTable"]["Properties"][0]
        if str(row["CID"]) != cid or row["MolecularFormula"] != formula:
            raise Abstain("formula_conflict")
        return (
            "formula",
            formula,
            source,
            f"P662 = {cid}, P274 = {formula}",
            f"CID {cid} formula = {formula}",
        )

    taxon = first(entity, "P225")
    if taxon and appropriate(taxon) and normalize(taxon) != normalize(label):
        source = client.get(GBIF, name=taxon)
        match = source.json()
        if (
            match.get("matchType") == "EXACT"
            and match.get("status") == "ACCEPTED"
            and match.get("canonicalName") == taxon
            and match.get("kingdom") in ("Plantae", "Animalia")
        ):
            return (
                "taxon",
                taxon,
                source,
                f"P225 = {taxon}",
                f"Accepted taxon {taxon}, GBIF {match['usageKey']}",
            )
        raise Abstain("taxon_conflict")

    iso = first(entity, "P297")
    capitals = list(values(entity, "P36"))
    if iso and len(capitals) == 1:
        capital_id = capitals[0]["id"]
        linked = client.get(
            WIKI,
            action="wbgetentities",
            ids=capital_id,
            props="labels",
            languages="en",
            format="json",
        )
        city = linked.json()["entities"][capital_id]["labels"]["en"]["value"]
        source = client.get(COUNTRIES)
        for country in decode_table(source.content):
            if country["cca2"] == iso and country["capital"] == [city] and appropriate(city):
                return (
                    "capital",
                    city,
                    source,
                    f"P36 = {capital_id} ({city}), P297 = {iso}",
                    f"{iso} capital = {city}",
                )
        raise Abstain("capital_conflict")

    coords = first(entity, "P625")
    geo = first(entity, "P1566")
    if geo and re.fullmatch(r"\d+", geo) and coords and coords["globe"].endswith("/Q2"):
        source = client.get(f"{GEO}{geo}/about.rdf")

        def read(tag):
            return float(
                re.search(rf"<wgs84_pos:{tag}>(-?[\d.]+)</wgs84_pos:{tag}>", source.text)[1]
            )

        lat, lon = read("lat"), read("long")
        if (
            1 <= abs(lat) <= 90
            and abs(lon) <= 180
            and abs(coords["latitude"] - lat) < 0.1
            and abs(coords["longitude"] - lon) < 0.1
        ):
            return (
                "latitude",
                "north" if lat > 0 else "south",
                source,
                f"P1566 = {geo}, latitude {coords['latitude']}",
                f"GeoNames {geo} latitude {lat}",
            )
        raise Abstain("location_conflict")

    prizes = [PRIZES[v["id"]] for v in values(entity, "P166") if v.get("id") in PRIZES]
    if prizes:
        source = client.get(NOBEL, name=label.split()[0], surname=label.split()[-1])
        for person in source.json()["laureates"]:
            if person.get("knownName", {}).get("en") != label:
                continue
            for award in person["nobelPrizes"]:
                category = award["category"]["en"]
                if category in prizes:
                    return (
                        "nobel",
                        category,
                        source,
                        f"P166 Nobel Prize in {category}",
                        f"{label}, {category}, {award['awardYear']}",
                    )
    raise Abstain("no_supported_relation")


def discover(client, topic):
    title = quality.normalize(topic)
    if not appropriate(title):
        raise Abstain("outside_topic_policy")
    title = title[0].upper() + title[1:]
    params = {
        "action": "wbgetentities",
        "sites": "enwiki",
        "props": "claims|labels|sitelinks|descriptions|info",
        "languages": "en",
        "sitefilter": "enwiki",
        "format": "json",
    }
    for attempt in dict.fromkeys([title, title.title()]):
        response = client.get(WIKI, titles=attempt, **params)
        entity = next(iter(response.json()["entities"].values()))
        if "id" in entity:
            break
    else:
        raise Abstain("no_exact_entity")
    label = entity["labels"]["en"]["value"]
    desc = entity.get("descriptions", {}).get("en", {}).get("value", "")
    if (
        "disambiguation" in desc
        or UNSAFE.search(desc)
        or not appropriate(label)
        or normalize(entity["sitelinks"]["enwiki"]["title"]) != normalize(title)
    ):
        raise Abstain("ambiguous_or_sensitive")
    relation, value, second, left, right = corroborate(client, entity, label)
    observation = {"entity": entity["id"], "label": label, "relation": relation, "value": value}
    return [proof(response, left, observation), proof(second, right, observation.copy())]


def rule_for(packet):
    if len(packet) != 2 or packet[0]["observation"] != packet[1]["observation"]:
        raise EvidenceError("Mismatched observation")
    obs = packet[0]["observation"]
    relation = obs["relation"]
    pattern, hook, group = PATTERNS[relation]
    label, value = obs["label"], obs["value"]
    host = {
        "taxon": GBIF,
        "formula": COMPOUND,
        "element": PUBCHEM,
        "capital": COUNTRIES,
        "latitude": GEO,
        "nobel": NOBEL,
    }[relation]
    if not appropriate(label) or not appropriate(value) or not re.fullmatch(r"Q\d+", obs["entity"]):
        raise EvidenceError("Unsafe observation")
    for item, expected in zip(packet, [WIKI, host]):
        if (
            urlsplit(item["url"]).hostname != urlsplit(expected).hostname
            or not item["url"].startswith(expected)
            or not re.fullmatch("[0-9a-f]{64}", item["revision"])
        ):
            raise EvidenceError("Wrong origin")
    left, right = (item["excerpt"] for item in packet)
    if relation == "latitude":
        if value not in ("north", "south") or any(
            ("north" if float(line.split()[-1]) > 0 else "south") != value for line in (left, right)
        ):
            raise EvidenceError("Inconsistent hemisphere")
    elif value not in left or value not in right:
        raise EvidenceError("Missing corroboration")
    phrase = pattern.replace("{name}", label)
    return domains.Rule(
        group, label, phrase.split("{value}")[0].strip(), phrase, value, "unknown", hook, ()
    )


def evaluate(text, packet):
    rule = rule_for(packet)
    return domains.check_text(rule, text, packet)


def report(topic):
    with httpx.Client(
        timeout=7,
        headers={
            "User-Agent": "ADIIVA-fact-library/0.3 (educational verification; https://github.com/Adarshcode-012)"
        },
    ) as http:
        client = Client(http)
        try:
            packet = discover(client, topic)
            return verify(packet, client.calls)
        except Abstain as exc:
            reason = str(exc)
        except (KeyError, TypeError, ValueError, StopIteration, AttributeError, IndexError):
            reason = "incomplete_source"
        return {
            "version": VERSION,
            "decision": "abstained",
            "reason": reason,
            "evidence": [],
            "candidate": None,
            "source_requests": client.calls,
            "provider_calls": 0,
            "api_usd": 0,
            "compute_usd": None,
        }


def verify(packet, calls=0):
    rule = rule_for(packet)
    candidate = evaluate(rule.render(), packet)
    mutation = evaluate(rule.render("unknown"), packet)
    return {
        "candidate": candidate,
        "evidence": packet,
        "version": VERSION,
        "provider_calls": 0,
        "source_requests": calls,
        "api_usd": 0,
        "compute_usd": None,
        "formula": rule.pattern,
        "controls": {
            "cleared": candidate["checks"]["true"] and not mutation["checks"]["true"],
            "mutation": mutation["truth"],
        },
    }
