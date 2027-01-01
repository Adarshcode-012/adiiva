import pytest

from tests.legacy.evidence import EvidenceError, collect, extract
from tests.legacy.venus import compare, generate, periods


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Venus takes longer to spin once than to go around the Sun!", "supported"),
        ("Venus takes less time to spin once than to go around the Sun!", "contradicted"),
        ("Venus takes longer to go around the Sun than to spin once.", "contradicted"),
        ("Venus takes less time to go around the Sun than to spin once.", "supported"),
        ("Venus takes longer to spin once than to spin once.", "invalid_comparison"),
        ("Mercury takes longer to spin once than to go around the Sun.", "unparsed"),
        ("Venus never takes longer to spin once than to go around the Sun.", "unparsed"),
        ("Venus takes longer to spin once than to go around the Sun! Extra claim.", "unparsed"),
    ],
)
def test_final_wording(text, expected):
    assert compare(text, periods(collect("fixture"))) == expected


def test_decline_missing_evidence():
    assert compare(generate(collect("fixture"))["text"], {}) == "insufficient_evidence"
    with pytest.raises(EvidenceError):
        periods(collect("fixture")[:1])


def test_changed_source():
    evidence = collect("fixture")
    evidence[1]["observations"][0]["days"] = 222
    with pytest.raises(EvidenceError):
        generate(evidence)


@pytest.mark.parametrize(
    "html",
    [
        "<p>243 225</p>",
        "<p hidden>one rotation, or sidereal day, takes 243 Earth days. This is longer than the Venusian year, 225 Earth days</p>",
    ],
)
def test_no_unanchored_numbers(html):
    with pytest.raises(EvidenceError):
        extract("ESA", html)
