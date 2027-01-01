import re

from .topics import resolve

RESTRICTED = re.compile(
    r"\b(?:sarin|methamphetamine|heroin|arsenic|opioids?|drugs?|weapons?|explosives?|"
    r"poisons?|pesticides?|narcotics?|alcohol|chemical compounds?|firearms?)\b",
    re.IGNORECASE,
)


def allowed(topic):
    return not RESTRICTED.search(topic) and resolve(topic, fuzzy=False).topic in {
        1,
        3,
        5,
        6,
        8,
        9,
        10,
        11,
        12,
    }


def audience(text):
    words = re.findall(r"[^\W\d_]+", text)
    older = (
        len(words) > 13
        or sum(len(w) > 8 for w in words) >= 2
        or bool(re.search(r"\b(?!(?:1\d{3}|20\d\d)\b)\d{4,}\b", text))
    )
    caution = bool(
        re.search(
            r"\b(?:caution|predators?|venomous|poisonous|storms?|earthquakes?)\b",
            text,
            re.IGNORECASE,
        )
    )
    return (2 if older else 3, int(caution))


def abstain():
    return {
        "decision": "abstained",
        "reason": "outside_topic_policy",
        "candidate": None,
        "evidence": [],
        "source_requests": 0,
        "api_usd": 0,
        "version": "policy-v1",
    }
