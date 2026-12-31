import hashlib
import time
import uuid

from fastapi import HTTPException

WINDOW = 900


def lock(conn, reader):
    conn.exec_driver_sql(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s::text,0))", (str(reader),)
    )


def digest(reader):
    return hashlib.sha256(reader.bytes).digest()


def erase(conn, reader):
    lock(conn, reader)
    conn.exec_driver_sql(
        "INSERT INTO revoked_handles VALUES(%s) ON CONFLICT DO NOTHING", (digest(reader),)
    )
    for table in ("receipts", "reader_seen"):
        conn.exec_driver_sql(f"DELETE FROM {table} WHERE reader_id=%s", (reader,))


def authorize(conn, reader, key):
    lock(conn, reader)
    if conn.exec_driver_sql(
        "SELECT 1 FROM revoked_handles WHERE digest=%s", (digest(reader),)
    ).first():
        raise HTTPException(410, "Retired reader")
    if key.version == 7:
        age = time.time() - (key.int >> 80) / 1000
        if age < -30:
            raise HTTPException(422, "Request timestamp is in the future")
        if age >= WINDOW:
            raise HTTPException(410, "Request expired")
    if conn.exec_driver_sql(
        """SELECT 1 FROM receipts WHERE reader_id=%s AND request_id=%s
        AND created<=clock_timestamp()-make_interval(secs=>%s)""",
        (reader, str(key), WINDOW),
    ).first():
        raise HTTPException(410, "Request expired")


def request_id():
    value = (int(time.time() * 1000) << 80) | (uuid.uuid4().int & ((1 << 76) - 1)) | (7 << 76)
    return uuid.UUID(int=value)


def prune(conn):
    return conn.exec_driver_sql("""DELETE FROM receipts WHERE ctid IN (
      SELECT ctid FROM receipts WHERE created<clock_timestamp()-interval '20 minutes'
      AND substring(request_id,15,1)='7' ORDER BY created LIMIT 1000 FOR UPDATE SKIP LOCKED)""").rowcount
