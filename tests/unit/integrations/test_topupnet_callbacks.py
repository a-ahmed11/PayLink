import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.integrations.topupnet_callbacks import (
    TopUpNetCallback,
    process_callback,
    sign_callback,
    verify_callback_signature,
)
from app.models.integration import BillerCallbackRecord


def make_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    db.info["test_engine"] = engine
    return db


def test_callback_signature_verification():
    body = b'{"callback_id":"cb-1"}'
    signature = sign_callback(body, "secret")
    assert verify_callback_signature(body, signature, "secret")
    assert not verify_callback_signature(body, signature, "wrong-secret")
    assert not verify_callback_signature(body, "", "secret")


def test_duplicate_topupnet_callback_is_ignored_and_counted():
    db = make_session()
    try:
        callback = TopUpNetCallback(
            callback_id="CB-1001",
            payment_reference="1001",
            status="success",
        )
        first = process_callback(db, callback)
        second = process_callback(db, callback)
        record = db.query(BillerCallbackRecord).one()
        assert first["duplicate"] is False
        assert second["duplicate"] is True
        assert record.duplicate_count == 1
        assert record.outcome == "SUCCESS"
    finally:
        engine = db.info.pop("test_engine")
        db.close()
        engine.dispose()


def test_callback_without_known_payment_is_logged_but_not_published():
    db = make_session()
    try:
        result = process_callback(
            db,
            TopUpNetCallback(
                callback_id="CB-UNKNOWN",
                payment_reference="NOT-A-LOCAL-ID",
                status="failed",
                reason="not found",
            ),
        )
        record = db.query(BillerCallbackRecord).one()
        assert result["ignored"] is True
        assert record.ignored_reason == "payment_not_found_or_reference_not_numeric"
        assert json.loads(record.payload_json)["status"] == "failed"
    finally:
        engine = db.info.pop("test_engine")
        db.close()
        engine.dispose()
