import pytest

from tests.legacy import evidence, quality, venus

SUPPORTED = "Venus takes longer to spin once than to go around the Sun!"


@pytest.mark.parametrize(
    "text,gate,reason",
    [
        ("Venus " + "go " * 50 + ".", "clear", "too_long"),
        ("It takes a long time.", "clear", "missing_subject"),
        ("Venus spins. Again.", "clear", "sentence_format"),
        ("Venus does it.", "clear", "unresolved_reference"),
        ("Venus is hot so try to touch it.", "safe", "imitation_risk"),
        ("Venus is hot.", "safe", "unreviewed_vocabulary"),
        ("Venus has a sidereal period.", "age", "outside_reading_profile"),
        ("Venus is the best planet.", "neutral", "opinion_or_scope"),
        ("Venus has a magic power.", "neutral", "unknown_scope"),
        ("Venus is a planet.", "fun", "no_contrast"),
        (SUPPORTED.replace("longer", "less time"), "true", "contradicted"),
        ("Venus takes longer to spin once than to spin once.", "true", "invalid_comparison"),
        (SUPPORTED + " And more.", "true", "unparsed"),
    ],
)
def test_rejections(text, gate, reason):
    result = venus.evaluate(text, evidence.collect("fixture"))
    assert result["reasons"][gate] == reason
    assert result["states"][gate] in ("fail", "uncertain")
    assert result["first_failure"]
    assert not result["checks"][gate]


def test_novelty_is_last():
    result = venus.evaluate(
        "  Ｖenus takes less time to go around the Sun than to spin once.",
        evidence.collect("fixture"),
    )
    assert result["states"]["new"] == "skipped"
    quality.record(result, "existing")
    assert result["checks"]["true"] and result["first_failure"] == "new"
    assert result["text"].startswith("Venus")
    del result["reasons"]["safe"]
    with pytest.raises(ValueError):
        quality.record(result, "unseen")


def test_anchored_proof():
    html = "<p>☀ The planet makes one rotation, or sidereal day, takes 243 Earth days. This is longer than the Venusian year, 225 Earth days.</p>"
    proof = evidence.extract("ESA", html)
    evidence.validate(proof)
    for obs in proof["observations"]:
        assert html[3:][obs["offset"] : obs["end"]] == obs["excerpt"]
    proof["anchor"]["text"] = proof["anchor"]["text"].replace("243", "342")
    with pytest.raises(evidence.EvidenceError):
        evidence.validate(proof)


@pytest.mark.parametrize(
    "field,value", [("unit", "hours"), ("offset", -1), ("days", 244), ("excerpt", "225 hours")]
)
def test_corrupt_observation(field, value):
    proof = evidence.extract(
        "ESA",
        "<p>one rotation, or sidereal day, takes 243 Earth days. This is longer than the Venusian year, 225 Earth days.</p>",
    )
    proof["observations"][0][field] = value
    with pytest.raises(evidence.EvidenceError):
        evidence.validate(proof)
