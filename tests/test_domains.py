from uuid import uuid4, uuid5

import pytest

from adiiva import jobs
from tests.legacy import domains, quality
from tests.legacy.evidence import EvidenceError


def packet(rule):
    return [domains.extract(url, anchor, f"<p>{anchor}</p>") for url, anchor in rule.sources]


@pytest.mark.parametrize("rule", domains.RULES.values(), ids=lambda r: r.label)
def test_paired_sources(rule):
    proof = packet(rule)
    assert domains.controls(rule, proof)["cleared"]
    for end in [".", "!"]:
        result = domains.evaluate(rule, rule.render()[:-1] + end, proof)
        quality.record(result, "unseen")
        assert all(result["checks"].values())
    with pytest.raises(EvidenceError):
        domains.evaluate(rule, rule.render(), proof[:1] * 2)
    proof[0]["prefix"] = "It is false that "
    with pytest.raises(EvidenceError):
        domains.validate(rule, proof)


@pytest.mark.parametrize(
    "gate,text",
    [
        ("true", "Octopuses have two hearts!"),
        ("safe", "Octopuses try to touch a stove!"),
        ("age", "Octopuses have a cephalopod cardiovascular system!"),
        ("clear", "They have three hearts!"),
        ("fun", "Octopuses exist!"),
        ("neutral", "Octopuses are the best!"),
        ("new", "Octopuses have three hearts!"),
    ],
)
def test_mutation(gate, text):
    rule = domains.RULES[5]
    result = domains.evaluate(rule, text, packet(rule))
    quality.record(result, "existing" if gate == "new" else "unseen")
    assert not result["checks"][gate]


def test_domains_cross_topic_and_replay(engine, monkeypatch):
    monkeypatch.setattr(domains, "collect", packet)
    for rule in domains.RULES.values():
        with engine.begin() as c:
            job = jobs.enqueue(c, uuid4(), rule.label, "live")
        assert jobs.process_one(engine)
        with engine.begin() as c:
            assert (
                c.exec_driver_sql(
                    "SELECT report->>'decision' FROM jobs WHERE id=%s", (job,)
                ).scalar_one()
                == "kept"
            )
            jobs.enqueue(c, uuid4(), rule.label, "replay", job)
        assert jobs.process_one(engine)
    with engine.begin() as c:
        reader = uuid4()

        def read(key, topic):
            return (
                c.exec_driver_sql(
                    "SELECT f->>'claim_id' FROM json_array_elements(deliver(%s,%s,%s,1,0,10)->'facts') f",
                    (reader, uuid5(reader, key), topic),
                )
                .scalars()
                .all()
            )

        first = read("a", 5)
        assert len(first) == 1
        other = read("b", 40)
        assert len(other) == 1 and other != first
        assert not read("c", 6)
        assert len(read("d", 41)) == len(read("e", 42)) == 2
        assert c.exec_driver_sql("SELECT count(*) FROM claims").scalar_one() == len(domains.RULES)


def test_measures_controlled_cases():
    from scripts.load_test import percentiles
    from tests.legacy.evaluation import score

    for rule in domains.RULES.values():
        assert score(rule, packet(rule)) == {"tp": 2, "tn": 4, "fp": 0, "fn": 0}
    assert percentiles(list(range(100, 0, -1))) == {"50": 50, "95": 95, "99": 99}
