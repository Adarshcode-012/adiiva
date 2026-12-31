CREATE SEQUENCE block_seq AS bigint MAXVALUE 144115188075855871 NO CYCLE;
CREATE TABLE topic_fill(
    topic_id int PRIMARY KEY,
    block_no bigint UNIQUE,
    used int NOT NULL DEFAULT 0 CHECK (used BETWEEN 0 AND 64)
);
CREATE TABLE claims(
    claim_id bigint PRIMARY KEY CHECK (claim_id > 0),
    age_band int NOT NULL CHECK (age_band IN (1,2,3)), -- 3 means eligible for both
    risk int NOT NULL CHECK (risk IN (0,1,2)),
    active boolean NOT NULL DEFAULT true,
    approved_version bigint NOT NULL DEFAULT 1,
    expires_at timestamptz
);
CREATE TABLE topic_claims(
    topic_id int, rank int, claim_id bigint NOT NULL REFERENCES claims,
    PRIMARY KEY(topic_id,rank), UNIQUE(topic_id, claim_id)
);
CREATE TABLE reader_seen(
    reader_id uuid, claim_id bigint REFERENCES claims,
    PRIMARY KEY(reader_id,claim_id)
);
CREATE TABLE receipts(
    reader_id uuid, request_id text, params int[] NOT NULL,
    claim_ids bigint[] NOT NULL, versions bigint[] NOT NULL,
    created timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(reader_id,request_id),
    CHECK (cardinality(claim_ids) = cardinality(versions))
);

CREATE FUNCTION new_claim_id(t int) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE b bigint; u int;
BEGIN
    INSERT INTO topic_fill(topic_id) VALUES(t) ON CONFLICT DO NOTHING;
    SELECT block_no,used INTO STRICT b,u FROM topic_fill WHERE topic_id=t FOR UPDATE;
    IF b IS NULL OR u = 64 THEN
        b := nextval('block_seq');
        u := 0;
    END IF;
    UPDATE topic_fill SET block_no=b,used=u+1 WHERE topic_id=t;
    RETURN b*64::bigint+u;
END $$;

CREATE FUNCTION fetch_facts(r uuid, req text, t int, band int, max_risk int, wanted int DEFAULT 10)
RETURNS SETOF bigint LANGUAGE plpgsql AS $$
DECLARE p bigint[]; v bigint[]; old receipts%ROWTYPE;
        key int[] := ARRAY[t,band,max_risk,wanted];
BEGIN
    IF r IS NULL OR t IS NULL OR req IS NULL OR length(btrim(req)) NOT BETWEEN 1 AND 128
       OR band IS NULL OR band NOT IN (1,2) OR max_risk IS NULL OR max_risk NOT BETWEEN 0 AND 2
       OR wanted IS NULL OR wanted NOT BETWEEN 1 AND 10 THEN
        RAISE EXCEPTION 'invalid fetch parameters';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(r::text, 0));
    SELECT * INTO old FROM receipts WHERE reader_id=r AND request_id=req;
    IF FOUND THEN
        IF old.params IS DISTINCT FROM key THEN
            RAISE EXCEPTION 'request id reused with different parameters';
        END IF;
        RETURN QUERY SELECT x.id
          FROM unnest(old.claim_ids,old.versions) WITH ORDINALITY x(id,ver,n)
          JOIN claims c ON c.claim_id=x.id AND c.approved_version=x.ver
          JOIN topic_claims tc ON tc.claim_id=c.claim_id AND tc.topic_id=t
          WHERE c.active AND (c.expires_at IS NULL OR c.expires_at > statement_timestamp())
            AND c.age_band IN (band,3) AND c.risk<=max_risk ORDER BY x.n;
        RETURN;
    END IF;
    SELECT coalesce(array_agg(q.claim_id ORDER BY q.rank),'{}'),
           coalesce(array_agg(q.approved_version ORDER BY q.rank),'{}') INTO p,v
    FROM (
        SELECT tc.claim_id, tc.rank, c.approved_version FROM topic_claims tc
        JOIN claims c ON c.claim_id=tc.claim_id AND c.active
                        AND c.age_band IN (band,3) AND c.risk<=max_risk
                        AND (c.expires_at IS NULL OR c.expires_at > statement_timestamp())
        WHERE tc.topic_id=t AND NOT EXISTS (
            SELECT 1 FROM reader_seen s WHERE s.reader_id=r AND s.claim_id=tc.claim_id
        )
        ORDER BY tc.rank LIMIT wanted
    ) q;
    INSERT INTO reader_seen SELECT r, x FROM unnest(p) AS ids(x);
    INSERT INTO receipts(reader_id,request_id,params,claim_ids,versions) VALUES(r,req,key,p,v);
    RETURN QUERY SELECT x.id FROM unnest(p) WITH ORDINALITY x(id,n) ORDER BY x.n;
END $$;

CREATE TABLE verification_batches(
    batch_id bigint PRIMARY KEY,
    state text NOT NULL CHECK(state IN ('checking','held','cleared')),
    UNIQUE (batch_id,state)
);
CREATE TABLE candidates(
    candidate_id bigint PRIMARY KEY,
    batch_id bigint NOT NULL REFERENCES verification_batches,
    origin text NOT NULL CHECK(origin IN ('live','control')),
    approved boolean NOT NULL DEFAULT false,
    UNIQUE (candidate_id,batch_id,origin,approved)
);
CREATE TABLE publishable_claims(
    claim_id bigint PRIMARY KEY REFERENCES claims,
    candidate_id bigint NOT NULL UNIQUE,
    batch_id bigint NOT NULL,
    origin text NOT NULL DEFAULT 'live' CHECK(origin='live'),
    approved boolean NOT NULL DEFAULT true CHECK(approved),
    batch_state text NOT NULL DEFAULT 'cleared' CHECK(batch_state='cleared'),
    FOREIGN KEY (candidate_id,batch_id,origin,approved)
      REFERENCES candidates(candidate_id,batch_id,origin,approved),
    FOREIGN KEY (batch_id,batch_state) REFERENCES verification_batches(batch_id,state)
);
ALTER TABLE topic_claims ADD CONSTRAINT require_published_claim
    FOREIGN KEY (claim_id) REFERENCES publishable_claims(claim_id);

CREATE TABLE jobs (
    id uuid PRIMARY KEY,
    input text NOT NULL,
    mode text NOT NULL CHECK (mode IN ('live','fixture','replay')),
    parent_id uuid REFERENCES jobs,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','complete','failed')),
    attempts int NOT NULL DEFAULT 0,
    lease_until timestamptz,
    ready_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    error text,
    report jsonb
);
CREATE TABLE attempts (
    job_id uuid REFERENCES jobs,
    number int,
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz,
    outcome text NOT NULL DEFAULT 'started',
    api_usd numeric(12,8) NOT NULL DEFAULT 0,
    PRIMARY KEY(job_id, number)
);
CREATE INDEX job_ready ON jobs(ready_at,created_at) WHERE status IN ('queued','running');
ALTER TABLE verification_batches ALTER COLUMN batch_id ADD GENERATED BY DEFAULT AS IDENTITY;
ALTER TABLE candidates ALTER COLUMN candidate_id ADD GENERATED BY DEFAULT AS IDENTITY;
ALTER TABLE candidates ADD COLUMN job_id uuid UNIQUE REFERENCES jobs;
ALTER TABLE claims ADD COLUMN sentence varchar(140);
ALTER TABLE claims ADD COLUMN signature text UNIQUE;
ALTER TABLE claims ADD COLUMN withdrawn_reason text;
ALTER TABLE claims ADD COLUMN withdrawn_at timestamptz;
CREATE UNIQUE INDEX one_active_topic ON jobs(mode,lower(trim(input)))
    WHERE status IN ('queued','running') AND mode <> 'replay';
CREATE TABLE generation_keys (
    request_id uuid PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES jobs
);
