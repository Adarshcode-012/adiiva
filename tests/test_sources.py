import pytest

from adiiva import articles


def test_source_order_and_offsets():
    html = (
        "<main><h2>Overview</h2><p>"
        + " ".join(
            f"Subject number {i} can move many times faster than another." for i in range(24)
        )
        + "</p><h2>Life</h2><p>Subject can jump further than before.</p></main>"
    )
    doc = articles.parse("Subject", html, "123", "en")
    selected = articles.select(doc, "Subject")
    assert 1 < len(selected) <= 20
    assert len({s["section"] for s in selected}) == 2
    for item in selected:
        assert doc["body"][item["start"] : item["end"]] == item["quote"]
    assert selected == articles.select(doc, "Subject")


@pytest.mark.parametrize("kind", ["fiction", "person"])
def test_special_topics(kind):
    assert not articles.in_scope("Subject is private.", kind)
