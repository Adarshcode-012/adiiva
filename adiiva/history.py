import hashlib
import time
import uuid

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


def request_id():
    value = (int(time.time() * 1000) << 80) | (uuid.uuid4().int & ((1 << 76) - 1)) | (7 << 76)
    return uuid.UUID(int=value)


def prune(conn):
    return conn.exec_driver_sql("""DELETE FROM receipts WHERE ctid IN (
      SELECT ctid FROM receipts WHERE created<clock_timestamp()-interval '20 minutes'
      AND substring(request_id,15,1)='7' ORDER BY created LIMIT 1000)""").rowcount
