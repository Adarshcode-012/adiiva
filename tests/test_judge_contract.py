import pytest

from adiiva import hosted


@pytest.mark.parametrize("category", ["sexual", "mating", "fatal_poisoning"])
def test_safety_categories_override_permissive_vote(category):
    assert "safe" in hosted.constraints("Sample.", {"risk": category})


def test_age_verdict_has_no_too_easy_option():
    props = hosted.schema(True, True)["json_schema"]["schema"]["properties"]["items"]["items"][
        "properties"
    ]
    assert set(props["difficulty"]["enum"]) == {"accessible", "hard_word", "hard_idea"}
    assert "age" not in props["checks"]["properties"]


@pytest.mark.parametrize(
    "text,subject",
    [("They travel.", "They"), ("Yesterday she travelled.", "she"), ("It happened.", "ghost")],
)
def test_subject_must_be_explicit(text, subject):
    assert "clear" in hosted.constraints(text, {"subject": subject})


@pytest.mark.parametrize("relation", ["changed", "unsupported", "contradicted"])
def test_meaning_changes_override_matching_quotes(relation):
    assert "true" in hosted.constraints("Sample.", {"relation": relation})


def test_missing_retrieval_is_not_corroboration():
    from adiiva import publishers

    assert publishers.retrieve({"secondary": ["Unrelated details."]}, "Something different.") == []


def test_assignment_build_fails_on_any_miss():
    from scripts import assignment

    with pytest.raises(SystemExit):
        assignment.require_pass([[], ["true"], [], [], [], []])
    with pytest.raises(SystemExit):
        assignment.require_pass([])


def test_event_boundary_change_is_rejected():
    row = {
        "sources": {"primary": "Work continued until the doors opened.", "secondary": []},
        "candidate": "Work continued before the doors closed.",
    }
    vote = {
        "support": row["sources"]["primary"],
        "independent": "",
        "surprising": False,
        "contradiction": False,
    }
    assert hosted.evidence_error(row, vote)
    row["candidate"] = row["sources"]["primary"]
    assert hosted.evidence_error(row, vote) is None


def test_discovery_uses_citations_and_blocks_lookalikes():
    import httpx

    from adiiva import publishers

    def page(request):
        assert request.url.host == "en.wikipedia.org"
        return httpx.Response(
            200,
            text="""
            <a class="external" href="https://www.loc.gov/item/example">Subject</a>
            <a class="external" href="https://www.loc.gov.fake.org/item">Other</a>
            <a class="external" href="https://www.loc.gov@localhost/path">Other</a>
            <a class="external" href="http://www.loc.gov/public">Other</a>""",
        )

    with httpx.Client(transport=httpx.MockTransport(page)) as c:
        assert publishers.discover(c, "Subject") == ["https://www.loc.gov/item/example"]


def test_publisher_redirect_cannot_escape():
    import httpx

    from adiiva import publishers

    def page(request):
        assert request.url.host == "www.loc.gov"
        return httpx.Response(302, headers={"location": "https://localhost"})

    with httpx.Client(transport=httpx.MockTransport(page)) as c:
        assert publishers.fetch(c, "https://www.loc.gov/item") == []


@pytest.mark.parametrize(
    "sentence", ["They died from poison.", "The animals were mating.", "An animal stores sperm."]
)
def test_excluded_content_with_incorrect_model_risk(sentence):
    assert "safe" in hosted.constraints(sentence, {"risk": "none"})


def test_repair_keeps_model_and_evidence(monkeypatch):
    attempts = []

    def call(model, instruction, batch, **kwargs):
        attempts.append((model, instruction, batch, kwargs.get("repair", False)))
        raise hosted.InvalidOutput()

    monkeypatch.setattr(hosted, "request", call)
    with pytest.raises(hosted.InvalidOutput):
        list(hosted.judge([{"candidate": "Sample.", "sources": {"primary": "Sample."}}]))
    assert attempts[0][:3] == attempts[1][:3]
    assert [a[-1] for a in attempts] == [False, True]


def test_all_assignment_positives_required():
    from scripts.assignment import require_pass

    require_pass([[] for _ in range(6)])
    for i in range(6):
        failures = [[] for _ in range(6)]
        failures[i] = ["age"]
        with pytest.raises(SystemExit):
            require_pass(failures)
