"""Typed, source-specific measurements for offline evaluation."""

import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal

import httpx
from bs4 import BeautifulSoup

URLS = {
    "moons": "https://ssd.jpl.nasa.gov/sats/elem/",
    "isotopes": "https://physics.nist.gov/cgi-bin/Compositions/stand_alone.pl?ele=&ascii=ascii2&isotype=all",
}
MOONS = [
    "Moon",
    "Phobos",
    "Deimos",
    "Io",
    "Europa",
    "Ganymede",
    "Callisto",
    "Amalthea",
    "Thebe",
    "Adrastea",
    "Metis",
    "Himalia",
    "Titan",
    "Tethys",
    "Mimas",
    "Enceladus",
    "Dione",
    "Rhea",
    "Iapetus",
    "Hyperion",
    "Pan",
    "Atlas",
    "Prometheus",
    "Miranda",
    "Ariel",
    "Umbriel",
    "Titania",
    "Oberon",
    "Triton",
    "Nereid",
]


@dataclass(frozen=True)
class Pair:
    topic: str
    labels: tuple[str, str]
    values: tuple[str, str]
    unit: str
    source_row: str

    def winner(self):
        a, b = map(Decimal, self.values)
        if not a.is_finite() or not b.is_finite() or min(a, b) < 0 or a == b:
            raise ValueError("No strict comparison")
        return int(b > a)


def moons(html):
    table = BeautifulSoup(html, "html.parser").select_one("table")
    if not table or not table.select_one("tr"):
        raise ValueError("Missing JPL table")
    rows = table.select("tr")
    headers = [c.get_text(strip=True) for c in rows[0].select("th,td")]
    if headers[1:4] != ["Planet", "Satellite", "Code"] or headers[13:14] != ["P(days)"]:
        raise ValueError("JPL layout changed")
    found = {}
    for row in rows[1:]:
        data = [c.get_text(strip=True) for c in row.select("td")]
        if len(data) < 14 or data[2] not in MOONS:
            continue
        parent, name, code = data[1:4]
        if name in found or not re.fullmatch("[A-Za-z]+", parent) or not code.isdigit():
            raise ValueError("Ambiguous moon")
        if not re.fullmatch(r"\d+(\.\d+)?", data[13]) or Decimal(data[13]) <= 0:
            raise ValueError("Invalid period")
        found[name] = Pair(
            name,
            (f"one orbit of {name} around {parent}", "one Earth day"),
            (data[13], "1"),
            "days",
            f"JPL {code} {parent} {name} {data[4]} {data[6]} P={data[13]} days",
        )
    if set(found) != set(MOONS):
        raise ValueError(f"Missing moons {set(MOONS) - set(found)}")
    return [found[name] for name in MOONS]


def isotopes(html):
    pre = BeautifulSoup(html, "html.parser").pre
    if not pre:
        raise ValueError("Missing NIST data")
    text = pre.get_text()
    records = {}
    for block in text.split("\n\n"):
        fields = dict(line.split(" = ", 1) for line in block.splitlines() if " = " in line)
        if not fields.get("Isotopic Composition"):
            continue
        z = int(fields["Atomic Number"])
        mass = int(fields["Mass Number"])
        symbol = fields["Atomic Symbol"]
        if not re.fullmatch("[A-Z][a-z]?", symbol) or mass < z:
            raise ValueError("Invalid nuclide")
        if mass == 2 * z:
            continue
        abundance = Decimal(fields["Isotopic Composition"].split("(")[0])
        if not 0 < abundance <= 1:
            raise ValueError("Invalid fraction")
        if mass in records.setdefault(z, {}):
            raise ValueError("Duplicate isotope")
        records[z][mass] = (abundance, symbol)
    result = []
    for z in sorted(records)[:30]:
        group = records[z]
        mass = max(group, key=lambda m: group[m][0])
        symbol = group[mass][1]
        result.append(
            Pair(
                f"{symbol}-{mass}",
                ("protons", "neutrons"),
                (str(z), str(mass - z)),
                "particles",
                f"NIST {symbol} Z={z} A={mass}",
            )
        )
    return result


def extract(source, html):
    pairs = {"moons": moons, "isotopes": isotopes}[source](html)
    if len(pairs) != 30 or len({p.topic for p in pairs}) != 30:
        raise ValueError("Expected 30 distinct topics")
    for pair in pairs:
        pair.winner()
    if source == "isotopes" and [p.topic for p in pairs] != [
        "H-1",
        "He-3",
        "Li-7",
        "Be-9",
        "B-11",
        "C-13",
        "N-15",
        "O-18",
        "F-19",
        "Ne-22",
        "Na-23",
        "Mg-26",
        "Al-27",
        "Si-29",
        "P-31",
        "S-34",
        "Cl-35",
        "Ar-40",
        "K-39",
        "Ca-44",
        "Sc-45",
        "Ti-48",
        "V-51",
        "Cr-52",
        "Mn-55",
        "Fe-56",
        "Co-59",
        "Ni-58",
        "Cu-63",
        "Zn-64",
    ]:
        raise ValueError("NIST panel changed")
    return {"url": URLS[source], "sha256": hashlib.sha256(html).hexdigest(), "pairs": pairs}


def collect(source):
    response = httpx.get(
        URLS[source], timeout=30, headers={"User-Agent": "ADIIVA educational measurement study/0.2"}
    )
    return extract(source, response.raise_for_status().content)
