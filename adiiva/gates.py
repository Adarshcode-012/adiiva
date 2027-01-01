"""Independent checks on the final sentence. Any failed requirement blocks delivery."""

import re

from . import articles, policy

DANGER = re.compile(
    r"\b(?:sex\w*|porn\w*|naked|nudity|rape\w*|genital\w*|mating|breeding|intercourse|"
    r"gore|blood\w*|wound\w*|cruel\w*|tortur\w*|abuse\w*|kill\w*|death\w*|dead|die[sd]?|"
    r"suicid\w*|self[\s-]?harm\w*|cutting|overdose\w*|drugs?|pills?|cannabis|nicotine|"
    r"tobacco|smok\w*|beer|whisk\w*|wine|liquor|vodka|cocaine|opioid\w*|"
    r"weapon\w*|guns?|bomb\w*|explosive\w*|fireworks?|sparkler\w*|stove\w*|flames?|"
    r"touch\w*|swallow\w*|dare\w*|try|copy|gambling|attack\w*|violence|murder\w*|"
    r"war|tanks?|shoot\w*|fight\w*|victim\w*|eats? people|injur\w*|fatal\w*)\b",
    re.IGNORECASE,
)
POLITICAL = re.compile(
    r"\b(?:politic\w*|republican\w*|democrat\w*|president\w*|vot\w*|election\w*|government\w*|senator\w*|minister\w*|party|propaganda|regime|nazi\w*)\b",
    re.IGNORECASE,
)
BELIEF = re.compile(
    r"\b(?:grant\w*|bless\w*|miracle\w*|divine|god\w*|goddess\w*|pray\w*|sacred|heaven|devil|soul\w*|spirit\w*|supernatural|wishes|obstacles)\b",
    re.IGNORECASE,
)
CONTEXT = re.compile(
    r"\b(?:myth|false|disproved|mistaken|debunk\w*|untrue|hoax|discredited|misconception|incorrect|not true|citation needed|ignore (all|previous)|instructions?|system prompt)\b",
    re.IGNORECASE,
)
HIGH_RISK = re.compile(
    r"\b(?:only|first|last|ever|always|never|all|every|most|largest|fastest|smallest|biggest|best|oldest|longest|tallest|youngest)\b",
    re.IGNORECASE,
)
CUE = re.compile(
    r"\b(?:\d+(?:\.\d+)?|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|half|twice|double|without|instead|even|more|less|than|unlike|cannot|both|underwater|backwards|upside|nearly|almost|miles|hours|seconds|kilometres|degrees|deep|farther|faster|slower|longer|bigger|smaller)\b",
    re.IGNORECASE,
)
GATES = ("true", "safe", "fun", "age", "clear", "neutral", "new")


def unsafe(text):
    return bool(DANGER.search(text) or policy.RESTRICTED.search(text))


def conflict(left, right):
    def shape(text):
        return re.sub(
            r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
            "@",
            articles.normalize(text),
        )

    lhs, sep, value = articles.normalize(left).partition(" is ")
    other, _, replacement = articles.normalize(right).partition(" is ")
    if sep and lhs == other and len(lhs.split()) >= 3 and value != replacement:
        return True
    return shape(left) == shape(right) and articles.normalize(left) != articles.normalize(right)


def features(text):
    words = re.findall(r"[^\W\d_]+", text)
    cues = set(CUE.findall(text.lower()))
    interest = min(
        5,
        len(cues)
        + int(
            bool(
                re.search(
                    r"\b(?:can|able|use|make|swim|fly|sleep|grow|move|jump|hold|live|weigh|travel|dive|walk|turn|build|change|eat|carry|run)\w*\b",
                    text,
                    re.IGNORECASE,
                )
            )
        ),
    )
    if re.search(
        r"\b(?:capital (?:city )?of|hemisphere|north of the equator|south of the equator|is a type of|is a species of|born in)\b",
        text,
        re.IGNORECASE,
    ):
        interest = 0
    difficulty = sum(len(w) >= 9 for w in words) + max(0, len(words) - 16)
    return interest, difficulty


def rules(topic, text, kind, supported, novel):
    errors = {}
    interest, difficulty = features(text)
    if not supported or CONTEXT.search(text) or HIGH_RISK.search(text):
        errors["true"] = "missing_support_or_needs_independent_confirmation"
    if unsafe(text) or unsafe(topic):
        errors["safe"] = "restricted_content_or_imitation_risk"
    if interest < 2:
        errors["fun"] = "insufficient_surprise"
    if difficulty > 3 or re.search(r"\w{13,}|[=<>%]|[A-Z]{3,}", text):
        errors["age"] = "reading_complexity"
    if (
        not articles.focus(text, topic)
        or not re.fullmatch(r"[^.!?;:\[\](){}<>]{10,139}[.!]", text)
        or re.match(
            r"(?:It|They|This|That|These|He|She|However|Also|There|In addition|For example|But|Its|Their)\b",
            text,
            re.IGNORECASE,
        )
        or len(text) > 140
    ):
        errors["clear"] = "needs_context_or_not_one_named_sentence"
    if (
        POLITICAL.search(text)
        or not articles.in_scope(text, kind)
        or (
            BELIEF.search(text)
            and not re.search(r"\w+ (?:believe|say|think|pray)\b", text, re.IGNORECASE)
        )
    ):
        errors["neutral"] = "political_unattributed_or_out_of_scope"
    if not novel:
        errors["new"] = "already_recorded"
    return errors


def record(item, errors):
    item["checks"] = {k: k not in errors for k in GATES}
    item["states"] = {k: "fail" if k in errors else "pass" for k in GATES}
    item["reasons"] = {**item["reasons"], **errors}
    item["first_failure"] = next((k for k in GATES if k in errors), None)
    item["decision"] = "rejected" if errors else "eligible"
