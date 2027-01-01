from uuid import uuid4

import httpx
import pytest

from adiiva import jobs
from tests.legacy import discovery as d
from tests.legacy.evidence import EvidenceError


def collect(properties, source, title="Gold", description="element"):
    def handle(request):
        if request.url.host == "www.wikidata.org":
            entity = {
                "id": "Q897",
                "labels": {"en": {"value": title}},
                "descriptions": {"en": {"value": description}},
                "sitelinks": {"enwiki": {"title": title}},
                "claims": {
                    key: [{"rank": "normal", "mainsnak": {"datavalue": {"value": value}}}]
                    for key, value in properties.items()
                },
            }
            return httpx.Response(200, json={"entities": {"Q897": entity}})
        return httpx.Response(200, json=source)

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        return d.discover(d.Client(http), title)


def gold(symbol="Au"):
    return collect(
        {"P246": "Au", "P1086": {"amount": "+79"}},
        {"Table": {"Row": [{"Cell": ["79", symbol, "Gold"]}]}},
    )


def test_compound():
    packet = collect(
        {"P274": "H₂O", "P662": "962"},
        {"PropertyTable": {"Properties": [{"CID": 962, "MolecularFormula": "H2O"}]}},
        "Water",
    )
    assert d.verify(packet)["candidate"]["text"] == "The chemical formula for Water is H2O!"


def test_abstention():
    with pytest.raises(d.Abstain, match="element_conflict"):
        gold("Ag")
    with pytest.raises(d.Abstain, match="ambiguous"):
        collect({}, {}, description="Wikimedia disambiguation page")
    with pytest.raises(d.Abstain, match="no_supported"):
        collect({}, {})
    with pytest.raises(d.Abstain, match="outside_topic"):
        d.discover(None, "https://localhost/")


def test_mismatches():
    packet = gold()
    packet[1]["observation"]["value"] = "Ag"
    with pytest.raises(EvidenceError):
        d.verify(packet)
    packet[0]["observation"]["value"] = "Ag"
    with pytest.raises(EvidenceError):
        d.verify(packet)
    packet = gold()
    packet[1]["url"] = d.WIKI
    with pytest.raises(EvidenceError):
        d.verify(packet)


def test_dynamic_publication(engine, monkeypatch):
    monkeypatch.setattr(d, "report", lambda _: d.verify(gold(), 2))
    job = None
    for mode, decision in [("live", "kept"), ("replay", "replay"), ("live", "existing")]:
        with engine.begin() as c:
            job = jobs.enqueue(c, uuid4(), "gold", mode, job if mode == "replay" else None)
        assert jobs.process_one(engine)
        with engine.connect() as c:
            report = c.exec_driver_sql("SELECT report FROM jobs WHERE id=%s", (job,)).scalar_one()
            assert report["decision"] == decision
            assert len(report["candidate"]["checks"]) == 7
            if mode == "replay":
                assert report["source_requests"] == 0
    with engine.begin() as c:
        topic = c.exec_driver_sql(
            "SELECT subject_id FROM subject_names WHERE name='gold'"
        ).scalar_one()
        reader = uuid4()
        for key, status in [(topic, "ok"), (45, "empty")]:
            assert (
                c.exec_driver_sql(
                    "SELECT deliver(%s,%s,%s,1,0,3)", (reader, uuid4(), key)
                ).scalar_one()["status"]
                == status
            )


def test_wrong_subject(engine):
    with engine.begin() as c, pytest.raises(EvidenceError):
        jobs.publish(c, uuid4(), d.verify(gold()), None, "Silver")


def test_snapshot_import(engine, monkeypatch):
    import io
    import json

    from tests.legacy import snapshots

    original = httpx.Client

    def handle(request):
        if request.url.host == "www.wikidata.org":
            return httpx.Response(
                200,
                json={
                    "entities": {
                        "Q283": {
                            "id": "Q283",
                            "labels": {"en": {"value": "water"}},
                            "sitelinks": {"enwiki": {"title": "Water"}},
                            "claims": {
                                key: [
                                    {"rank": "normal", "mainsnak": {"datavalue": {"value": value}}}
                                ]
                                for key, value in {"P662": "962", "P274": "H₂O"}.items()
                            },
                        }
                    }
                },
            )
        return httpx.Response(
            200, json={"PropertyTable": {"Properties": [{"CID": 962, "MolecularFormula": "H2O"}]}}
        )

    monkeypatch.setattr(
        httpx, "Client", lambda **kw: original(transport=httpx.MockTransport(handle), **kw)
    )
    stream = io.StringIO()
    snapshots.capture(["Water"], stream)
    row = json.loads(stream.getvalue())
    assert snapshots.ingest(engine, row) == "kept"
    assert snapshots.ingest(engine, row) == "existing"
    first = next(iter(row["records"].values()))
    first["retrieved_at"] = "2001-01-01T00:00:00+00:00"
    with pytest.raises(d.Abstain, match="stale_snapshot"):
        snapshots.ingest(engine, row)
    first["body"] += " "
    with pytest.raises(d.Abstain, match="damaged_record"):
        snapshots.ingest(engine, row)
