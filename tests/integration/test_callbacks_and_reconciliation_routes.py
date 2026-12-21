import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from threading import Barrier
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.integrations.topupnet_callbacks import (
    TopUpNetCallback,
    process_callback,
    sign_callback,
)
from app.integrations.topupnet_callbacks import router as callback_router
from app.models.accounts import LedgerEntry, User, Wallet
from app.models.catalog import Biller, BillerService
from app.models.payment import Payment
from app.reconciliation.routes import router as reconciliation_router


def make_test_app():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    test_app = FastAPI()
    test_app.state.test_engine = engine
    test_app.include_router(callback_router)
    test_app.include_router(reconciliation_router, prefix="/reconciliation")
    test_app.dependency_overrides[get_db] = override_get_db
    return test_app, factory


def seed_payment(factory, *, payment_id_status="Failed", created_at=None):
    db = factory()
    try:
        unique_suffix = uuid4().hex
        user = User(
            name="Test User",
            email=f"test-{unique_suffix}@example.com",
            phone=f"01{int(unique_suffix[:9], 16) % 10**9:09d}",
        )
        db.add(user)
        db.flush()
        wallet = Wallet(user_id=user.user_id)
        db.add(wallet)
        biller = db.query(Biller).filter(Biller.name == "ElectroCo").first()
        if biller is None:
            biller = Biller(name="ElectroCo", integration_type="REST_JSON")
            db.add(biller)
            db.flush()
        service = BillerService(
            biller_id=biller.biller_id,
            name="Electricity",
            service_type="electricity",
        )
        db.add(service)
        db.flush()
        payment = Payment(
            user_id=user.user_id,
            wallet_id=wallet.wallet_id,
            service_id=service.service_id,
            amount="350.00",
            fee="2.50",
            total_amount="352.50",
            status=payment_id_status,
            idempotency_key=f"seed-{uuid4().hex}",
            request_hash=uuid4().hex,
            created_at=created_at,
        )
        db.add(payment)
        db.commit()
        return payment.payment_id
    finally:
        db.close()


def test_topupnet_callback_route_checks_signature_and_logs_callback(monkeypatch):
    test_app, factory = make_test_app()
    payment_id = seed_payment(factory, payment_id_status="SentToBiller")
    monkeypatch.setenv("TOPUPNET_CALLBACK_SECRET", "test-secret")
    payload = {
        "callback_id": "CB-ROUTE-1",
        "payment_reference": str(payment_id),
        "status": "success",
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    signature = sign_callback(raw, "test-secret")
    with TestClient(test_app) as client:
        invalid = client.post(
            "/integrations/callbacks/topupnet",
            content=raw,
            headers={"X-TopUpNet-Signature": "bad"},
        )
        accepted = client.post(
            "/integrations/callbacks/topupnet",
            content=raw,
            headers={"X-TopUpNet-Signature": signature},
        )
        duplicate = client.post(
            "/integrations/callbacks/topupnet",
            content=raw,
            headers={"X-TopUpNet-Signature": signature},
        )
    assert invalid.status_code == 401
    assert accepted.status_code == 200
    assert accepted.json()["duplicate"] is False
    assert accepted.json()["ignored"] is False
    assert duplicate.json()["duplicate"] is True
    test_app.state.test_engine.dispose()


def test_callback_cannot_change_a_final_payment_state(monkeypatch):
    test_app, factory = make_test_app()
    payment_id = seed_payment(factory, payment_id_status="Completed")
    monkeypatch.setenv("TOPUPNET_CALLBACK_SECRET", "test-secret")
    payload = {
        "callback_id": "CB-LATE-1",
        "payment_reference": str(payment_id),
        "status": "failed",
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    signature = sign_callback(raw, "test-secret")
    with TestClient(test_app) as client:
        response = client.post(
            "/integrations/callbacks/topupnet",
            content=raw,
            headers={"X-TopUpNet-Signature": signature},
        )
    assert response.status_code == 200
    assert response.json()["ignored"] is True
    assert response.json()["ignored_reason"] == "payment_already_final"
    test_app.state.test_engine.dispose()


def test_reconciliation_endpoint_persists_hard_case_7_report():
    test_app, factory = make_test_app()
    seed_payment(factory, payment_id_status="Failed")
    with TestClient(test_app) as client:
        response = client.post(
            "/reconciliation/ElectroCo?settlement_date=2026-12-14",
            content="payment_reference,amount,status\n1,350.00,success\n",
            headers={"Content-Type": "text/csv"},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        stored = client.get(f"/reconciliation/reports/{payload['report_id']}")
    assert payload["mismatch_count"] == 1
    assert payload["discrepancies"][0]["discrepancy_type"] == "STATUS_MISMATCH"
    assert stored.status_code == 200
    assert stored.json()["discrepancies"][0]["reviewed"] is False
    test_app.state.test_engine.dispose()


def test_duplicate_topupnet_callback_publishes_payment_event_only_once(monkeypatch):
    import app.integrations.topupnet_callbacks as callback_module

    test_app, factory = make_test_app()
    payment_id = seed_payment(factory, payment_id_status="SentToBiller")
    monkeypatch.setenv("TOPUPNET_CALLBACK_SECRET", "test-secret")
    published_events = []

    async def capture_publish(event_name, payload):
        published_events.append((event_name, dict(payload)))
        return 1

    monkeypatch.setattr(callback_module.event_bus, "publish", capture_publish)
    payload = {
        "callback_id": "CB-DEDUP-ONCE",
        "payment_reference": str(payment_id),
        "status": "success",
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    signature = sign_callback(raw, "test-secret")

    with TestClient(test_app) as client:
        first = client.post(
            "/integrations/callbacks/topupnet",
            content=raw,
            headers={"X-TopUpNet-Signature": signature},
        )
        second = client.post(
            "/integrations/callbacks/topupnet",
            content=raw,
            headers={"X-TopUpNet-Signature": signature},
        )

    assert first.status_code == 200
    assert first.json()["duplicate"] is False
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert len(published_events) == 1
    assert published_events[0][0] == "topupnet.callback.received"
    # Event identity must remain stable so a broker redelivery can be deduplicated.
    assert published_events[0][1]["event_id"] == "topupnet:CB-DEDUP-ONCE"
    assert published_events[0][1]["occurred_at"].endswith("+00:00")
    test_app.state.test_engine.dispose()


def test_simultaneous_duplicate_callbacks_are_persisted_once(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'callback-concurrency.db'}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    payment_id = seed_payment(factory, payment_id_status="SentToBiller")
    callback = TopUpNetCallback(
        callback_id="CB-CONCURRENT-ONCE",
        payment_reference=str(payment_id),
        status="success",
    )
    barrier = Barrier(2)

    def deliver():
        db = factory()
        try:
            barrier.wait()
            return process_callback(db, callback)
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: deliver(), range(2)))

    assert sorted(result["duplicate"] for result in results) == [False, True]
    verify = factory()
    try:
        from app.models.integration import BillerCallbackRecord

        assert (
            verify.query(BillerCallbackRecord)
            .filter(
                BillerCallbackRecord.biller_name == "TopUpNet",
                BillerCallbackRecord.callback_id == "CB-CONCURRENT-ONCE",
            )
            .count()
            == 1
        )
    finally:
        verify.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_reconciliation_publishes_persisted_report_and_mismatch_events(monkeypatch):
    from types import SimpleNamespace

    import app.reconciliation.routes as reconciliation_module
    from app.models.reconciliation import ReconciliationReportRecord

    test_app, factory = make_test_app()
    seed_payment(factory, payment_id_status="Failed")
    published_events = []

    async def capture_publish(event_name, payload):
        # A separate DB session proves the report is committed before publication.
        verifier = factory()
        try:
            assert (
                verifier.get(ReconciliationReportRecord, payload["report_id"])
                is not None
            )
        finally:
            verifier.close()
        published_events.append((event_name, dict(payload)))
        return 1

    monkeypatch.setattr(
        reconciliation_module,
        "event_bus",
        SimpleNamespace(publish=capture_publish),
        raising=False,
    )

    with TestClient(test_app) as client:
        response = client.post(
            "/reconciliation/ElectroCo?settlement_date=2026-12-14",
            content="payment_reference,amount,status\n1,350.00,success\n",
            headers={"Content-Type": "text/csv"},
        )

    assert response.status_code == 200, response.text
    assert [name for name, _ in published_events] == [
        "reconciliation.report.created",
        "reconciliation.mismatch.detected",
    ]
    report_id = response.json()["report_id"]
    assert published_events[0][1]["event_id"] == f"reconciliation-report:{report_id}"
    assert published_events[1][1]["event_id"] == f"reconciliation-mismatch:{report_id}"
    assert (
        published_events[1][1]["discrepancies"][0]["discrepancy_type"]
        == "STATUS_MISMATCH"
    )
    test_app.state.test_engine.dispose()


def test_reconciliation_uses_system_day_and_keeps_older_unknown_payments():
    test_app, factory = make_test_app()
    previous_day = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    selected_day = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)

    # This completed payment belongs to the previous Cairo business day and
    # must not be reported as missing from the selected day's settlement file.
    old_completed_id = seed_payment(
        factory,
        payment_id_status="Completed",
        created_at=previous_day,
    )
    # Unknown payments remain eligible for later settlement resolution even
    # when they were originally created on an earlier day.
    old_unknown_id = seed_payment(
        factory,
        payment_id_status="Unknown",
        created_at=previous_day,
    )
    old_unknown_missing_id = seed_payment(
        factory,
        payment_id_status="Unknown",
        created_at=previous_day,
    )
    current_payment_id = seed_payment(
        factory,
        payment_id_status="Completed",
        created_at=selected_day,
    )

    csv_body = (
        "payment_reference,amount,status\n"
        f"{current_payment_id},350.00,success\n"
        f"{old_unknown_id},350.00,success\n"
    )
    with TestClient(test_app) as client:
        response = client.post(
            "/reconciliation/ElectroCo?settlement_date=2026-12-14",
            content=csv_body,
            headers={"Content-Type": "text/csv"},
        )

    assert response.status_code == 200, response.text
    report = response.json()
    assert report["matched_count"] == 2
    assert report["unmatched_count"] == 1
    assert report["mismatch_count"] == 0
    assert report["resolution_candidates"] == [
        {
            "payment_reference": str(old_unknown_id),
            "target_status": "Completed",
            "reason": "Settlement confirms the biller received the payment.",
            "requires_wallet_release": False,
        }
    ]
    # The older completed payment was deliberately outside this day's scope.
    assert str(old_completed_id) not in {
        item["payment_reference"] for item in report["discrepancies"]
    }
    # An older Unknown payment remains visible and flagged when this file has
    # no row for it; absence alone must not create an automatic refund.
    assert any(
        item["payment_reference"] == str(old_unknown_missing_id)
        and item["discrepancy_type"] == "PAYLINK_PAYMENT_MISSING_FROM_SETTLEMENT"
        for item in report["discrepancies"]
    )
    assert str(old_unknown_missing_id) not in {
        item["payment_reference"] for item in report["resolution_candidates"]
    }
    test_app.state.test_engine.dispose()


def test_settlement_window_uses_cairo_system_timezone():
    from app.reconciliation.routes import _settlement_window_utc

    start, end = _settlement_window_utc(date(2026, 12, 14))
    assert start == datetime(2026, 12, 13, 22, 0)
    assert end == datetime(2026, 12, 14, 22, 0)


def test_reuploading_same_settlement_file_returns_existing_report():
    test_app, factory = make_test_app()
    seed_payment(factory, payment_id_status="Completed")
    csv_body = "payment_reference,amount,status\n1,350.00,success\n"
    with TestClient(test_app) as client:
        first = client.post(
            "/reconciliation/ElectroCo?settlement_date=2026-12-14",
            content=csv_body,
            headers={"Content-Type": "text/csv"},
        )
        second = client.post(
            "/reconciliation/ElectroCo?settlement_date=2026-12-14",
            content=csv_body,
            headers={"Content-Type": "text/csv"},
        )
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["report_id"] == second.json()["report_id"]
    assert first.json()["duplicate_upload"] is False
    assert second.json()["duplicate_upload"] is True
    verifier = factory()
    try:
        from app.models.reconciliation import ReconciliationReportRecord

        assert verifier.query(ReconciliationReportRecord).count() == 1
    finally:
        verifier.close()
        test_app.state.test_engine.dispose()


def test_unknown_payment_resolution_updates_payment_wallet_and_applied_flag():
    test_app, factory = make_test_app()
    payment_id = seed_payment(factory, payment_id_status="Unknown")
    setup = factory()
    try:
        payment = setup.get(Payment, payment_id)
        setup.add_all(
            [
                LedgerEntry(
                    wallet_id=payment.wallet_id,
                    entry_type="Hold",
                    bucket="available",
                    direction="debit",
                    amount="352.50",
                    reason="Funds held for payment",
                    reference=str(payment_id),
                ),
                LedgerEntry(
                    wallet_id=payment.wallet_id,
                    entry_type="Hold",
                    bucket="held",
                    direction="credit",
                    amount="352.50",
                    reason="Funds held for payment",
                    reference=str(payment_id),
                ),
            ]
        )
        setup.commit()
    finally:
        setup.close()

    csv_body = (
        "payment_reference,amount,status\n"
        f"{payment_id},350.00,failed\n"
    )
    with TestClient(test_app) as client:
        uploaded = client.post(
            "/reconciliation/ElectroCo?settlement_date=2026-12-14",
            content=csv_body,
            headers={"Content-Type": "text/csv"},
        )
        assert uploaded.status_code == 200, uploaded.text
        report_id = uploaded.json()["report_id"]
        report = client.get(f"/reconciliation/reports/{report_id}")
        resolution_id = report.json()["resolution_candidates"][0]["resolution_id"]
        applied = client.post(
            f"/reconciliation/reports/{report_id}/resolutions/{resolution_id}/apply",
            json={"confirmed": True},
        )
    assert applied.status_code == 200, applied.text
    assert applied.json()["applied"] is True
    assert applied.json()["payment_status"] == "Refunded"

    verifier = factory()
    try:
        payment = verifier.get(Payment, payment_id)
        from app.models.reconciliation import ReconciliationResolutionRecord

        resolution = verifier.get(ReconciliationResolutionRecord, resolution_id)
        ledger = (
            verifier.query(LedgerEntry)
            .filter_by(wallet_id=payment.wallet_id, reference=str(payment_id))
            .all()
        )
        assert payment.status == "Refunded"
        assert resolution.applied is True
        assert any(item.entry_type == "Release" for item in ledger)
    finally:
        verifier.close()
        test_app.state.test_engine.dispose()
