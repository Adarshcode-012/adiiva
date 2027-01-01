import pytest

from scripts import panel
from tests.legacy import science


def table(names):
    header = [
        "ID",
        "Planet",
        "Satellite",
        "Code",
        "Ephemeris",
        "Frame",
        "Epoch",
        *(["-"] * 6),
        "P(days)",
    ]
    data = [
        ["0", "Mars", name, "401", "MAR", "frame", "epoch", *(["0"] * 6), "0.31"] for name in names
    ]
    return (
        "<table>"
        + "".join(
            "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
            for row in [header, *data]
        )
        + "</table>"
    ).encode()


def test_jpl():
    result = science.extract("moons", table(science.MOONS))
    assert len(result["pairs"]) == 30
    assert result["pairs"][1].winner() == 1
    assert result["pairs"][1].topic == "Phobos"


@pytest.mark.parametrize(
    "html",
    [
        table(science.MOONS[:-1]),
        table(science.MOONS + ["Io"]),
        table(science.MOONS).replace(b"P(days)", b"P(hours)"),
        table(science.MOONS).replace(b"0.31", b"NaN"),
        table(science.MOONS).replace(b"0.31", b"1"),
    ],
)
def test_invalid_moons(html):
    with pytest.raises(ValueError):
        science.extract("moons", html)


def nuclide(mass, abundance):
    return f"Atomic Number = 6\nAtomic Symbol = C\nMass Number = {mass}\nIsotopic Composition = {abundance}\n\n"


def test_mass_number_and_ties():
    parsed = science.isotopes("<pre>" + nuclide(12, "0.98") + nuclide(13, "0.02(5)") + "</pre>")
    assert parsed[0].topic == "C-13"
    assert parsed[0].values == ("6", "7")
    assert parsed[0].winner() == 1


@pytest.mark.parametrize("record", [nuclide(5, 1), nuclide(13, 2), nuclide(13, 1) * 2])
def test_invalid_isotope(record):
    with pytest.raises(ValueError):
        science.isotopes("<pre>" + record + "</pre>")


def test_constant_position_cannot_pass(monkeypatch):
    monkeypatch.setattr(panel, "complete", lambda *a, **kw: ("A", {}))
    data = panel.evaluate(None, science.moons(table(science.MOONS)))
    assert data["correct"] == 30 and data["questions"] == 60
    assert data["passed"] == 0


def test_uses_values_in_both_orders(monkeypatch):
    monkeypatch.setattr(
        panel,
        "complete",
        lambda client, text, *a, **kw: ("A" if "A: one Earth day" in text else "B", {}),
    )
    result = panel.evaluate(None, science.moons(table(science.MOONS)))
    assert result["passed"] == 30 and result["correct"] == 60


@pytest.mark.parametrize(
    "query,expected",
    [
        ("How many neutrons in C-13?", "c-13"),
        ("Where is Io?", "io"),
        ("Where is Io and Europa?", None),
        ("O-18", None),
        ("What is biology?", None),
    ],
)
def test_exact_evidence_match(query, expected):
    from scripts.retrieve import identify

    assert identify(query, {"io", "europa", "c-13"}) == expected


@pytest.mark.parametrize(
    "query,status,expected",
    [
        ("１３Ｃ", "matched", ["c-13"]),
        ("C 13", "matched", ["c-13"]),
        ("C–13", "matched", ["c-13"]),
        ("C-12", "unknown", []),
        ("compare Io and Deimos", "ambiguous", ["deimos", "io"]),
        ("Demos", "suggestions", ["deimos"]),
        ("Deioms", "suggestions", ["deimos"]),
        ("Deimoss", "suggestions", ["deimos"]),
        ("I", "unknown", []),
    ],
)
def test_reviewer_search(query, status, expected):
    from tests.legacy.research import resolve_science

    assert resolve_science(query, {"io", "deimos", "c-13"}) == {
        "status": status,
        "topics": expected,
    }
