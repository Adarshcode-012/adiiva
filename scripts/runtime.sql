GRANT SELECT,INSERT ON revoked_handles TO adiiva_api;
GRANT DELETE ON reader_seen,receipts TO adiiva_api;
GRANT USAGE ON SCHEMA public TO adiiva_api, adiiva_worker;

GRANT SELECT ON jobs, generation_keys, claims TO adiiva_api, adiiva_worker;
GRANT SELECT ON attempts, receipts, reader_seen, topic_claims TO adiiva_api;
GRANT INSERT ON generation_keys, receipts, reader_seen TO adiiva_api;
GRANT INSERT (id, input, mode, parent_id) ON jobs TO adiiva_api;
GRANT UPDATE (active, withdrawn_reason, withdrawn_at) ON claims TO adiiva_api;
GRANT UPDATE (rank) ON topic_claims TO adiiva_api;

GRANT UPDATE ON jobs TO adiiva_worker;
GRANT SELECT, INSERT, UPDATE ON attempts, topic_fill TO adiiva_worker;
GRANT SELECT ON topic_claims TO adiiva_worker;
GRANT INSERT ON claims, topic_claims, publishable_claims TO adiiva_worker;
GRANT INSERT, SELECT ON verification_batches, candidates TO adiiva_worker;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO adiiva_worker;
REVOKE EXECUTE ON FUNCTION new_claim_id(int), fetch_facts(uuid,text,int,int,int,int) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION new_claim_id(int) TO adiiva_worker;
GRANT EXECUTE ON FUNCTION fetch_facts(uuid,text,int,int,int,int) TO adiiva_api;

GRANT SELECT ON subjects,subject_names,alternate_names TO adiiva_api;
GRANT SELECT,INSERT ON subjects,subject_names,alternate_names TO adiiva_worker;
REVOKE EXECUTE ON FUNCTION deliver(uuid,uuid,int,int,int,int) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION deliver(uuid,uuid,int,int,int,int) TO adiiva_api;
