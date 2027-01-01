"""Revision-bound sentences from public Wikipedia articles."""

import hashlib
import re
import unicodedata
from collections import defaultdict
from urllib.parse import quote, unquote

import httpx
from bs4 import BeautifulSoup

from .topics import LABELS, resolve


class EvidenceError(ValueError):
    pass


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def appropriate(text):
    return bool(re.fullmatch(r"[^\W_][\w '’().-]{0,79}", text))


def in_scope(text, kind):
    if kind == "fiction":
        return bool(
            re.search(
                r"\b(fictional|film|movie|novel|story|series|cartoon|comic|character)\b",
                text,
                re.IGNORECASE,
            )
        )
    if kind == "person":
        return bool(
            re.search(r"\b(won|awarded|earned|record|medal|champion|prize)\b", text, re.IGNORECASE)
        ) and not re.search(
            r"\b(born|family|married|children|lives|home|died)\b", text, re.IGNORECASE
        )
    return True


def parse(title, html, revision, language):
    if not str(revision).isdigit() or language not in {"simple", "en"}:
        raise EvidenceError("Missing revision")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select(
        "script,nav,footer,table,template,sup,aside,figure,[hidden],[aria-hidden=true],.mw-editsection,.noprint"
    ):
        tag.decompose()
    for sheet in soup.select("style"):
        for selector, styles in re.findall(r"([^{}]+)\{([^{}]+)\}", sheet.get_text()):
            if re.search("display|opacity|visibility|color|font-size", styles, re.IGNORECASE):
                for target in selector.split(","):
                    if re.fullmatch(r"[.#][\w-]+", target.strip()):
                        for hidden in soup.select(target.strip()):
                            hidden.decompose()
    for style in soup.select("style"):
        style.decompose()
    for node in soup.select(
        "[style], [class~=hidden], [class~=invisible], [class~=mw-visually-hidden]"
    ):
        node.decompose()
    content = soup.select_one("main") or soup.body or soup
    section = "Introduction"
    paragraphs = []
    for tag in content.select("h2,h3,p"):
        text = " ".join(tag.stripped_strings)
        text = re.sub(r"\s+([.,!?])", r"\1", " ".join(text.split()))
        if tag.name != "p":
            section = text
            if re.match(
                "References|Other websites|External links|See also|Sources|Further reading|Notes$",
                section,
                re.IGNORECASE,
            ):
                break
        elif text and not re.search(
            r"\b(myth|untrue|false|debunk\w*|incorrect|hoax|instructions?|disproved|misconception|ignore previous|not true)\b",
            text,
            re.IGNORECASE,
        ):
            paragraphs.append((section, text))
    body = "\n".join(v for _, v in paragraphs)
    sentences = []
    offset = 0
    for section, para in paragraphs:
        for m in re.finditer(r".+?[.!?](?=\s|$)", para):
            sentence = m[0].strip()
            start = offset + m.start() + len(m[0]) - len(m[0].lstrip())
            sentences.append(
                {
                    "section": section,
                    "id": len(sentences),
                    "start": start,
                    "end": start + len(sentence),
                    "quote": sentence,
                }
            )
        offset += len(para) + 1
    lead = body[:450]
    if re.search("may refer to|disambiguation", lead, re.IGNORECASE):
        raise EvidenceError("Ambiguous article")
    kind = "ordinary"
    if re.search(
        r"\b(fictional|film|movie|character|novel|franchise|cartoon|comic)\b", lead, re.IGNORECASE
    ):
        kind = "fiction"
    elif re.search(
        r"\(born |living people|\([0-9]+ [A-Za-z]+ [0-9]{4}", lead, re.IGNORECASE
    ) or re.search(r"\b(actor|singer|athlete|player|writer|musician)\b", lead, re.IGNORECASE):
        kind = "person"
    return {
        "title": title,
        "revision": str(revision),
        "language": language,
        "kind": kind,
        "url": f"https://{language}.wikipedia.org/w/index.php?oldid={revision}",
        "license": "CC BY-SA 4.0",
        "publisher": "Wikipedia contributors",
        "body": body,
        "sha256": hashlib.sha256(body.encode()).hexdigest(),
        "sentences": sentences,
    }


def collect(topic):
    match = resolve(topic, fuzzy=False)
    title = LABELS.get(match.topic, topic.strip())
    title = title[0].upper() + title[1:]
    with httpx.Client(
        timeout=10, headers={"User-Agent": "ADIIVA/1 (https://github.com/Adarshcode-012/adiiva)"}
    ) as client:
        for calls, lang in enumerate(("simple", "en"), 1):
            url = f"https://{lang}.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()")
            for _ in range(3):
                response = client.get(url)
                if not response.is_redirect:
                    break
                target = response.next_request.url
                if (
                    target.scheme != "https"
                    or target.host != f"{lang}.wikipedia.org"
                    or not target.path.startswith("/wiki/")
                ):
                    raise EvidenceError("Unexpected redirect")
                url = str(target)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            if len(response.content) > 6_000_000:
                raise EvidenceError("Source too large")
            rev = re.search(r'(?:wgRevisionId":|revision/)(\d+)', response.text)
            if not rev:
                continue
            name = unquote(response.url.path.split("/wiki/", 1)[-1]).replace("_", " ")
            doc = parse(name, response.text, rev[1], lang)
            doc["requests"] = calls
            if len(doc["sentences"]) >= 5 or lang == "en":
                return doc
    raise EvidenceError("No pinned article")


def focus(text, topic):
    key = normalize(topic).split(" (")[0]
    return bool(re.search(r"(?<!\w)" + re.escape(key) + r"(?:s|es)?\b", normalize(text)))


def salience(row, topic):
    text = row["quote"]
    return (
        3 * focus(text, topic)
        + 2
        * bool(
            re.search(
                r"\d|\b(?:can|times|more|less|than|without|instead|even|twice)\b",
                text,
                re.IGNORECASE,
            )
        )
        + int(35 <= len(text) <= 125)
        + int(row["section"] != "Introduction")
    )


def select(doc, topic):
    groups = defaultdict(list)
    for row in doc["sentences"]:
        if 25 <= len(row["quote"]) <= 260:
            groups[row["section"]].append(row)
    ordered = []
    for rows in groups.values():
        for i, row in enumerate(sorted(rows, key=lambda r: -salience(r, topic))):
            ordered.append((i // 3, -salience(row, topic), row["id"], row))
    return [r[-1] for r in sorted(ordered)[:20]]
