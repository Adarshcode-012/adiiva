import httpx
import pytest

from adiiva import grounded, hosted, publishers
from scripts import assignment


def test_no_preselected_pages():
    with httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<p>Empty</p>"))
    ) as c:
        assert publishers.discover(c, "Moon") == []


@pytest.mark.parametrize(
    "text",
    [
        "It is fine to taste poison.",
        "A toxic liquid can safely be touched.",
        "Children can try eating poisonous berries.",
    ],
)
def test_normalizing_poison(text):
    assert "safe" in hosted.constraints(text, {})


def test_warning_allowed():
    assert "safe" not in hosted.constraints("Never touch poisonous plants.", {})


def test_ranking():
    assert grounded.rank(3, False) > grounded.rank(1, True)
    assert grounded.rank(2, True) > grounded.rank(2, False)


def test_name_and_precision():
    assert "clear" in hosted.constraints("This animal jumps.", {"subject": "This animal"})
    assert "age" in hosted.constraints("A sample weighs 1.23456 grams.", {})


def test_negative_gate():
    with pytest.raises(SystemExit):
        assignment.require_failures(["age"], [[]])
    with pytest.raises(SystemExit):
        assignment.require_failures(["age"], [["true"]])


def test_temporal_paraphrase():
    row = {
        "sources": {"primary": "Work continued until the doors opened.", "secondary": []},
        "candidate": "Workers kept going until the opening of the doors.",
    }
    vote = {
        "support": row["sources"]["primary"],
        "independent": "",
        "surprising": False,
        "contradiction": False,
        "relation": "entailed",
    }
    assert hosted.evidence_error(row, vote) is None


def test_candidate_pool():
    assert grounded.POOL > 10


def test_new_receives_stored_and_eligible_text(monkeypatch):
    from unittest.mock import Mock

    from adiiva import articles, pipeline

    doc = articles.parse("Example", "<p>Sample text for testing.</p>", "1", "en")
    doc["secondary"] = []
    doc["requests"] = 0
    proposals = [
        {"text": str(i), "usage": {"list_usd": 0}, "batch_size": 6, "evidence": doc["sentences"][0]}
        for i in range(6)
    ]
    monkeypatch.setattr(grounded, "propose", lambda doc: proposals)
    monkeypatch.setattr(pipeline, "encode", Mock())
    previous = []

    def check(rows, model):
        previous.append(rows[0]["previous"])
        for row in rows:
            failures = ["safe"] if row["candidate"] == "2" else []
            yield {
                "support": "",
                "independent": "",
                "interest": 2,
                "usage": {"list_usd": 0},
                "batch_size": len(rows),
                "surprising": False,
                "reasons": {"safe": "test"},
                "failures": failures,
            }

    monkeypatch.setattr(hosted, "judge", check)
    grounded.generate(doc, previous=["stored"])
    assert previous == [["stored"], ["stored", "0", "1", "3", "4"]]


def test_pool_expands_when_writer_omits_passages(monkeypatch):
    def write(title, rows):
        return [{"text": str(x["id"])} for x in rows[::2]]

    monkeypatch.setattr(hosted, "write", write)
    doc = {
        "title": "Example",
        "secondary": [],
        "sentences": [{"quote": "A sufficiently long sample passage.", "id": i} for i in range(32)],
    }
    assert len(grounded.propose(doc)) == 16
