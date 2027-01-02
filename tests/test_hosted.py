import pytest

from adiiva import hosted


def test_preview_cannot_publish():
    with pytest.raises(ValueError, match="scope"):
        hosted.request(hosted.PREVIEW, "", [])


def test_judge_needs_evidence():
    with pytest.raises(ValueError, match="Evidence"):
        list(hosted.judge([{}]))


def test_cache_and_retry(tmp_path, monkeypatch):
    import httpx

    monkeypatch.setattr(hosted, "CACHE", tmp_path / "calls.db")
    monkeypatch.setenv("GROQ_API_KEY", "test")
    events = []

    def send(url, headers, json, timeout):
        events.append("post")
        if len(events) == 1:
            return httpx.Response(
                429, json={"error": {"code": "limit"}}, headers={"retry-after": "3"}
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    monkeypatch.setattr(hosted.httpx, "post", send)
    monkeypatch.setattr(hosted.time, "sleep", events.append)
    first = hosted.request(hosted.WRITER, "test", [])
    assert first == hosted.request(hosted.WRITER, "test", [])
    assert events == ["post", 4, "post"]
    assert first[1]["list_usd"] == pytest.approx(0.000035)


def test_reader_data_excluded(monkeypatch):
    def capture(model, instruction, rows, **kwargs):
        assert set(rows[0]) == {"id", "topic", "candidate", "sources"}
        raise RuntimeError("captured")

    monkeypatch.setattr(hosted, "request", capture)
    with pytest.raises(RuntimeError, match="captured"):
        list(
            hosted.judge(
                [
                    {
                        "topic": "Subject",
                        "candidate": "Sample",
                        "sources": ["context"],
                        "reader_id": "private",
                    }
                ]
            )
        )


@pytest.mark.parametrize(
    "change",
    [
        {"support": ""},
        {"support": "Unrelated."},
        {"independent": ""},
        {"independent": "Another."},
        {"contradiction": True},
    ],
)
def test_exact_support_required(change):
    source = {"primary": "Original.", "secondary": ["Separate."]}
    vote = {
        "support": "Original.",
        "independent": "Separate.",
        "contradiction": False,
        "surprising": True,
    }
    assert hosted.evidence_error({"sources": source}, vote) is None
    assert hosted.evidence_error({"sources": source}, {**vote, **change})


def test_context_contains_correction():
    from adiiva import articles, grounded

    doc = articles.parse(
        "Sample", "<p>Initial sentence. Next sentence corrects it.</p>", "212", "en"
    )
    doc["secondary"] = []
    packet = grounded.packet(doc, {"text": "Sample.", "evidence": doc["sentences"][0]})
    assert packet["sources"]["after"] == doc["sentences"][1]["quote"]


def test_invalid_batch_splits_without_changing_model(monkeypatch):
    sizes = []

    def request(model, instruction, rows, **kwargs):
        assert model == hosted.WRITER
        sizes.append(len(rows))
        if len(rows) > 1:
            raise hosted.InvalidOutput()
        return {
            "items": [
                {
                    "id": 0,
                    "checks": {
                        k: {"passed": False, "reason": rows[0]["candidate"]} for k in hosted.AXES
                    },
                }
            ]
        }, {}

    monkeypatch.setattr(hosted, "request", request)
    votes = list(
        hosted.judge(
            [{"candidate": x} for x in ("first", "second")], hosted.WRITER, evaluation=True
        )
    )
    assert sizes == [2, 1, 1]
    assert [v["reasons"]["true"] for v in votes] == ["first", "second"]
    assert all(v["batch_size"] == 1 for v in votes)


def test_invalid_singleton_stops(monkeypatch):
    def invalid(*args, **kwargs):
        raise hosted.InvalidOutput()

    monkeypatch.setattr(hosted, "request", invalid)
    with pytest.raises(hosted.InvalidOutput):
        list(hosted.judge([{"candidate": "sample"}], evaluation=True))
