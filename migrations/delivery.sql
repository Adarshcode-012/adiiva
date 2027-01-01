CREATE TABLE subjects(
    id integer GENERATED ALWAYS AS IDENTITY (START WITH 1000001) PRIMARY KEY,
    entity text UNIQUE NOT NULL,
    label text NOT NULL
);
CREATE TABLE subject_names(
    name text PRIMARY KEY,
    subject_id integer NOT NULL REFERENCES subjects
);

CREATE FUNCTION deliver(r uuid, k uuid, t int, band int, risk int, wanted int)
RETURNS json LANGUAGE plpgsql AS $$
DECLARE
    age_seconds double precision;
    result json;
    prior receipts%ROWTYPE;
    ids bigint[];
    versions_seen bigint[];
    params_in int[] := ARRAY[t,band,risk,wanted];
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended(r::text,0));
    IF EXISTS (SELECT 1 FROM revoked_handles WHERE digest=sha256(uuid_send(r))) THEN
        RAISE EXCEPTION 'Retired reader' USING ERRCODE='P0410';
    END IF;
    IF get_byte(uuid_send(k),6) >> 4 = 7 THEN
        age_seconds := extract(epoch from clock_timestamp()) -
            (('x'||left(replace(k::text,'-',''),12))::bit(48)::bigint)/1000.0;
        IF age_seconds < -30 THEN
            RAISE EXCEPTION 'Future request' USING ERRCODE='P0422';
        END IF;
        IF age_seconds >= 900 THEN
            RAISE EXCEPTION 'Expired request' USING ERRCODE='P0410';
        END IF;
    END IF;
    IF wanted NOT BETWEEN 1 AND 10 OR band NOT IN (1,2) OR risk NOT IN (0,1) THEN
        RAISE EXCEPTION 'Invalid options' USING ERRCODE='P0422';
    END IF;
    SELECT * INTO prior FROM receipts WHERE reader_id=r AND request_id=k::text;
    IF FOUND THEN
        IF prior.created<=clock_timestamp()-interval '15 minutes' THEN
            RAISE EXCEPTION 'Expired receipt' USING ERRCODE='P0410';
        END IF;
        IF prior.params IS DISTINCT FROM params_in THEN
            RAISE EXCEPTION 'Request conflict';
        END IF;
        SELECT json_agg(json_build_object('claim_id',x.claim_id,'sentence',x.sentence)) INTO result FROM (
            SELECT c.claim_id,c.sentence
            FROM unnest(prior.claim_ids,prior.versions) WITH ORDINALITY u(id,ver,ord)
            JOIN claims c ON c.claim_id=u.id AND c.approved_version=u.ver
            JOIN topic_claims tc ON tc.claim_id=c.claim_id AND tc.topic_id=t
            WHERE c.active AND (c.expires_at IS NULL OR c.expires_at>statement_timestamp())
              AND c.age_band IN (band,3) AND c.risk<=deliver.risk
            ORDER BY u.ord FOR SHARE OF c,tc
        ) x;
    ELSE
        SELECT coalesce(array_agg(x.claim_id),'{}'),coalesce(array_agg(x.approved_version),'{}'),
               json_agg(json_build_object('claim_id',x.claim_id,'sentence',x.sentence))
        INTO ids,versions_seen,result FROM (
            SELECT c.claim_id,c.approved_version,c.sentence
            FROM topic_claims tc JOIN claims c USING(claim_id)
            WHERE tc.topic_id=t AND c.active AND c.age_band IN (band,3) AND c.risk<=deliver.risk
              AND (c.expires_at IS NULL OR c.expires_at>statement_timestamp())
              AND NOT EXISTS (SELECT 1 FROM reader_seen s WHERE s.reader_id=r AND s.claim_id=c.claim_id)
            ORDER BY tc.rank LIMIT wanted FOR SHARE OF c,tc
        ) x;
        INSERT INTO reader_seen SELECT r,unnest(ids);
        INSERT INTO receipts(reader_id,request_id,params,claim_ids,versions)
            VALUES(r,k::text,params_in,ids,versions_seen);
    END IF;
    RETURN json_build_object('status',CASE WHEN result IS NULL THEN 'empty' ELSE 'ok' END,
                             'facts',coalesce(result,'[]'::json));
END $$;
