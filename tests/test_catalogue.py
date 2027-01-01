from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError


def test_id_blocks(engine):
    def allocate(topic):
        with engine.begin() as c:
            return c.exec_driver_sql("SELECT new_claim_id(%s)", (topic,)).scalar_one()

    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(allocate, [1, 2] * 129))
    assert len(set(ids)) == 258
    with engine.begin() as c:
        assert c.exec_driver_sql("SELECT last_value FROM block_seq").scalar_one() == 6
        c.exec_driver_sql("SELECT setval('block_seq',33554432,false)")
    assert allocate(3) == 2**31


def test_block_control(engine):
    with engine.begin() as c:
        c.exec_driver_sql("INSERT INTO verification_batches(batch_id,state) VALUES (1,'cleared')")
        c.exec_driver_sql(
            "INSERT INTO candidates(candidate_id,batch_id,origin,approved) VALUES (1,1,'control',true)"
        )
        c.exec_driver_sql("INSERT INTO claims(claim_id,age_band,risk) VALUES(1,3,0)")
    with pytest.raises(IntegrityError), engine.begin() as c:
        c.exec_driver_sql(
            "INSERT INTO publishable_claims(claim_id,candidate_id,batch_id) VALUES(1,1,1)"
        )


def test_empty_receipt(engine):
    with engine.begin() as c:
        reader = uuid4()
        assert not c.exec_driver_sql(
            "SELECT * FROM json_array_elements(deliver(%s,%s,1,1,0,10)->'facts')", (reader, uuid4())
        ).all()
        assert c.exec_driver_sql("SELECT count(*) FROM receipts").scalar_one() == 1
