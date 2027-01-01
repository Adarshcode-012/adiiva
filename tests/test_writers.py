import httpx
import pytest

from scripts.compare_writers import measure, prompt, verify, write
from tests.legacy import evidence


def test_writer_request():
    def respond(request):
        assert request.url.path == "/v1/chat/completions"
        assert b"243 Earth days" in request.content and b"225 Earth days" in request.content
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Venus spins!"}}],
                "usage": {"completion_tokens": 3},
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(respond), base_url="http://127.0.0.1"
    ) as client:
        assert write(client, evidence.collect("fixture"), 7) == (
            "Venus spins!",
            {"completion_tokens": 3},
        )


def test_writer_comparison():
    packet = evidence.collect("fixture")

    def writer(packet, seed):
        text = "Venus takes longer to spin once than to go around the Sun!"
        return (text if seed == 0 else text.replace("longer", "less time")), {}

    result = measure(packet, writer, 5)
    assert result["passed"] == 1 and result["attempts"] == 5
    assert result["runs"][1]["first_failure"] == "true"
    assert result["p95_ms"] >= result["p50_ms"]
    packet[0]["observations"][0]["days"] = 100
    with pytest.raises(evidence.EvidenceError):
        prompt(packet)


def test_corrupt_weights(tmp_path):
    model = tmp_path / "sample"
    model.write_bytes(b"truncated")
    with pytest.raises(ValueError):
        verify(model, "0" * 64)


@pytest.mark.parametrize(
    "answers,passed",
    [(["A", "B"], True), (["A", "A"], False), (["B", "B"], False), (["", "B"], False)],
)
def test_order_bias(answers, passed):
    from scripts.compare_writers import choice_check

    def respond(request):
        return httpx.Response(
            200, json={"choices": [{"message": {"content": answers.pop(0)}}], "usage": {}}
        )

    with httpx.Client(
        transport=httpx.MockTransport(respond), base_url="http://127.0.0.1"
    ) as client:
        assert choice_check(client, evidence.collect("fixture"))["both_correct"] == passed
