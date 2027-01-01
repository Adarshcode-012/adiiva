from psycopg.types.json import Jsonb

from .articles import EvidenceError, normalize
from .topics import resolve

GROUPS = {1: 2, 3: 2, 5: 40, 6: 40, 7: 41, 8: 41, 9: 42, 10: 42, 11: 2, 12: 43}


def topic_for(sql, raw, title, lead=""):
    import re

    from .gates import unsafe

    topic = resolve(raw, fuzzy=False).topic or resolve(title, fuzzy=False).topic
    if topic:
        return topic
    canonical = normalize(title)
    existing = sql(
        """SELECT s.id,s.label FROM subjects s JOIN subject_names n ON n.subject_id=s.id
        WHERE n.name=%s""",
        (canonical,),
    ).first()
    if existing:
        if normalize(existing.label) != canonical:
            raise EvidenceError("Conflicting name")
        topic = existing.id
    else:
        entity = "wiki:" + canonical
        sql(
            "INSERT INTO subjects(entity,label) VALUES(%s,%s) ON CONFLICT DO NOTHING",
            (entity, title),
        )
        topic = sql("SELECT id FROM subjects WHERE entity=%s", (entity,)).scalar_one()
    for name in {normalize(title), normalize(raw)}:
        sql("INSERT INTO subject_names VALUES(%s,%s) ON CONFLICT DO NOTHING", (name, topic))
        if sql("SELECT subject_id FROM subject_names WHERE name=%s", (name,)).scalar_one() != topic:
            raise EvidenceError("Conflicting name")
    pattern = (
        r"^(?:the )?"
        + re.escape(normalize(title))
        + r"[, (]+(?:also (?:known as|called)|or) ([a-z -]{3,60})[,.)]"
    )
    hit = re.match(pattern, normalize(lead))
    if hit:
        alias = hit[1].strip()
        if (
            len(alias.split()) <= 5
            and not unsafe(alias)
            and resolve(alias, fuzzy=False).topic is None
        ):
            sql("INSERT INTO alternate_names VALUES(%s,%s) ON CONFLICT DO NOTHING", (alias, topic))
    return topic


def add(sql, job, topic, item):
    batch = sql(
        "INSERT INTO verification_batches(state) VALUES('cleared') RETURNING batch_id"
    ).scalar_one()
    cid = sql(
        """INSERT INTO candidates(batch_id,origin,approved,job_id)
        VALUES(%s,'live',true,%s) RETURNING candidate_id""",
        (batch, job),
    ).scalar_one()
    claim = sql(
        """INSERT INTO claims(claim_id,age_band,risk,sentence,signature,score,proof,subject_key,embedding)
    VALUES(new_claim_id(%s),%s,%s,%s,%s,%s,%s,%s,%s) RETURNING claim_id""",
        (
            topic,
            item["age_band"],
            item["risk"],
            item["text"],
            item["signature"],
            item["score"],
            Jsonb(item["evidence"]),
            normalize(item["claim"]["subject"]),
            item.get("embedding"),
        ),
    ).scalar_one()
    sql(
        "INSERT INTO publishable_claims(claim_id,candidate_id,batch_id) VALUES(%s,%s,%s)",
        (claim, cid, batch),
    )
    for link in sorted({topic, GROUPS.get(topic, topic)}):
        sql("SELECT pg_advisory_xact_lock(18,%s)", (link,))
        sql(
            """INSERT INTO topic_claims SELECT %s,coalesce(max(rank),0)+1,%s,%s FROM topic_claims WHERE topic_id=%s""",
            (link, claim, item["score"], link),
        )
    return claim
