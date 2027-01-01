"""Measure table and index bytes in a disposable transaction."""

import os

import psycopg

with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
    db.execute("CREATE TEMP TABLE sample(r uuid,c bigint,primary key(r,c))")
    db.execute("INSERT INTO sample SELECT gen_random_uuid(),n FROM generate_series(1,100000) n")
    print(
        db.execute(
            "SELECT pg_total_relation_size('sample')/count(*)::numeric FROM sample"
        ).fetchone()[0]
    )
