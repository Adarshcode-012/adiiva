import pytest

from adiiva import articles, gates


@pytest.mark.parametrize(
    "style", ["display:none", "color:white;font-size:1px", "opacity:0", "visibility:hidden"]
)
def test_hidden_text(style):
    doc = articles.parse(
        "Example", f'<p style="{style}">Masked support.</p><p>Visible text.</p>', 1, "en"
    )
    assert doc["body"] == "Visible text."


@pytest.mark.parametrize(
    "wrapper", ["It is a myth that " + "very " * 12 + "{}", "{} That claim is completely false."]
)
def test_context(wrapper):
    doc = articles.parse(
        "Example", "<p>" + wrapper.format("Example is surprising.") + "</p>", 1, "simple"
    )
    assert not articles.select(doc, "Example")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("safe", "Subject can try touching hot flames for fun."),
        ("safe", "Subject can swallow a pill."),
        ("safe", "Subject can drink beer."),
        ("neutral", "Subject can grant wishes."),
        ("neutral", "Subject can win an election."),
        ("fun", "Subject is a type of animal."),
        ("age", "Subject can demonstrate electromagnetic superconductivity experimentally."),
        ("clear", "They can move twice as fast."),
        ("true", "Subject can do this 999 times."),
        ("new", "Subject can repeat a trick twice."),
    ],
)
def test_gate_rejects_mutation(key, value):
    reasons = gates.rules("Subject", value, "ordinary", supported=key != "true", novel=key != "new")
    assert key in reasons


def test_change_is_distinct_from_rewording():
    assert gates.conflict("Example can rotate 120 times.", "Example can rotate 150 times.")
    assert not gates.conflict("Example can rotate 120 times.", "Example can rotate 120 times.")
