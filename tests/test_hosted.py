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
