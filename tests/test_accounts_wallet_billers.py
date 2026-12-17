from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.billers.authorization import require_admin
from app.database import Base, get_db
from app.main import app
from app.models.accounts import LedgerEntry, User, Wallet
from app.wallet.service import capture_funds, hold_funds, release_funds

TEST_ENGINE = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
app.dependency_overrides[require_admin] = lambda: type("Admin", (), {"role": "Admin"})()


def setup_function():
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)


def test_register_creates_basic_customer_and_wallet():
    with TestClient(app) as client:
        response = client.post(
            "/accounts/register",
            json={
                "name": "Moataz",
                "email": "moataz@example.com",
                "phone": "01000000000",
                "role": "Customer",
            },
        )

        assert response.status_code == 201
        assert response.json()["role"] == "Customer"
        assert response.json()["verification_level"] == "Basic"
        assert response.json()["status"] == "Active"

        wallet = client.get(f"/wallets/{response.json()['user_id']}")

        assert wallet.status_code == 200
        assert wallet.json()["available_balance"] == "0.00"


def test_register_agent_creates_agent_and_wallet():
    with TestClient(app) as client:
        response = client.post(
            "/accounts/register",
            json={
                "name": "Test Agent",
                "email": "agent@example.com",
                "phone": "01000000001",
                "role": "Agent",
            },
        )

        assert response.status_code == 201
        assert response.json()["role"] == "Agent"
        assert response.json()["verification_level"] == "Basic"
        assert response.json()["status"] == "Active"

        wallet = client.get(f"/wallets/{response.json()['user_id']}")

        assert wallet.status_code == 200
        assert wallet.json()["available_balance"] == "0.00"


def test_register_rejects_admin_role():
    with TestClient(app) as client:
        response = client.post(
            "/accounts/register",
            json={
                "name": "Test Admin",
                "email": "admin@example.com",
                "phone": "01000000002",
                "role": "Admin",
            },
        )

        assert response.status_code == 422


def test_duplicate_email_is_rejected():
    with TestClient(app) as client:
        payload = {
            "name": "Moataz",
            "email": "same@example.com",
            "phone": "01000000001",
        }

        assert client.post("/accounts/register", json=payload).status_code == 201

        payload["phone"] = "01000000002"

        assert client.post("/accounts/register", json=payload).status_code == 409


def test_topup_is_recorded_in_ledger_and_balance_is_derived():
    with TestClient(app) as client:
        user = client.post(
            "/accounts/register",
            json={
                "name": "Test User",
                "email": "test@example.com",
                "phone": "01000000003",
            },
        ).json()

        topup = client.post(
            f"/wallets/{user['user_id']}/topups",
            json={"amount": "125.50", "method": "SimulatedCard"},
        )

        assert topup.status_code == 201

        wallet = client.get(f"/wallets/{user['user_id']}").json()

        assert wallet["available_balance"] == "125.50"
        assert len(wallet["history"]) == 1


def test_biller_service_and_required_fields():
    with TestClient(app) as client:
        biller = client.post("/billers", json={"name": "ElectroCo"})

        assert biller.status_code == 201

        biller_id = biller.json()["biller_id"]

        service = client.post(
            f"/billers/{biller_id}/services",
            json={
                "name": "Electricity Bill",
                "service_type": "electricity",
                "required_fields": [
                    {"name": "meter_number", "label": "Meter Number"}
                ],
            },
        )

        assert service.status_code == 201

        listing = client.get("/billers").json()

        assert listing[0]["services"][0]["required_fields"][0]["name"] == (
            "meter_number"
        )


def test_failed_topup_does_not_change_wallet_balance():
    with TestClient(app) as client:
        user = client.post(
            "/accounts/register",
            json={
                "name": "Failure User",
                "email": "failure@example.com",
                "phone": "01000000004",
            },
        ).json()

        topup = client.post(
            f"/wallets/{user['user_id']}/topups",
            json={
                "amount": "90.00",
                "method": "AgentCash",
                "simulate_success": False,
            },
        )

        assert topup.status_code == 201
        assert topup.json()["status"] == "Failed"

        wallet = client.get(f"/wallets/{user['user_id']}").json()

        assert wallet["available_balance"] == "0.00"
        assert wallet["history"] == []


def test_service_amount_limits_use_global_defaults_and_allow_overrides():
    with TestClient(app) as client:
        biller = client.post("/billers", json={"name": "WaterCo"}).json()
        biller_id = biller["biller_id"]

        default_service = client.post(
            f"/billers/{biller_id}/services",
            json={"name": "Water Bill", "service_type": "water"},
        )

        assert default_service.status_code == 201
        assert default_service.json()["min_amount"] == "5.00"
        assert default_service.json()["max_amount"] == "10000.00"

        custom_service = client.post(
            f"/billers/{biller_id}/services",
            json={
                "name": "Large Water Bill",
                "service_type": "water",
                "min_amount": "10.00",
                "max_amount": "5000.00",
            },
        )

        assert custom_service.status_code == 201
        assert custom_service.json()["min_amount"] == "10.00"
        assert custom_service.json()["max_amount"] == "5000.00"


def test_service_amount_limits_reject_minimum_above_maximum():
    with TestClient(app) as client:
        biller = client.post("/billers", json={"name": "GasCo"}).json()

        response = client.post(
            f"/billers/{biller['biller_id']}/services",
            json={
                "name": "Gas Bill",
                "service_type": "gas",
                "min_amount": "200.00",
                "max_amount": "100.00",
            },
        )

        assert response.status_code == 422


def test_service_amount_limits_can_be_updated():
    with TestClient(app) as client:
        biller = client.post("/billers", json={"name": "InternetCo"}).json()

        service = client.post(
            f"/billers/{biller['biller_id']}/services",
            json={"name": "Internet Bill", "service_type": "internet"},
        ).json()

        response = client.patch(
            f"/billers/services/{service['service_id']}",
            json={"min_amount": "20.00", "max_amount": "3000.00"},
        )

        assert response.status_code == 200
        assert response.json()["min_amount"] == "20.00"
        assert response.json()["max_amount"] == "3000.00"


def create_wallet_with_balance(db, amount="1000.00"):
    user = User(
        name="Wallet Test",
        email="wallet-test@example.com",
        phone="01000000999",
    )

    db.add(user)
    db.flush()

    wallet = Wallet(user_id=user.user_id)

    db.add(wallet)
    db.flush()

    db.add(
        LedgerEntry(
            wallet_id=wallet.wallet_id,
            entry_type="TopUp",
            bucket="available",
            direction="credit",
            amount=Decimal(amount),
            reason="Test opening balance",
            reference="TEST-TOPUP",
        )
    )

    db.commit()

    return wallet.wallet_id


def test_hold_funds_moves_amount_from_available_to_held():
    setup_function()

    db = TestingSession()

    try:
        wallet_id = create_wallet_with_balance(db)

        result = hold_funds(db, wallet_id, Decimal("200.00"), "PAY-100")

        assert result["available"] == Decimal("800.00")
        assert result["held"] == Decimal("200.00")

    finally:
        db.close()


def test_capture_funds_removes_amount_from_held_after_success():
    setup_function()

    db = TestingSession()

    try:
        wallet_id = create_wallet_with_balance(db)

        hold_funds(db, wallet_id, Decimal("200.00"), "PAY-101")

        result = capture_funds(db, wallet_id, Decimal("200.00"), "PAY-101")

        assert result["available"] == Decimal("800.00")
        assert result["held"] == Decimal("0.00")

    finally:
        db.close()


def test_release_funds_returns_amount_to_available_after_failure():
    setup_function()

    db = TestingSession()

    try:
        wallet_id = create_wallet_with_balance(db)

        hold_funds(db, wallet_id, Decimal("200.00"), "PAY-102")

        result = release_funds(db, wallet_id, Decimal("200.00"), "PAY-102")

        assert result["available"] == Decimal("1000.00")
        assert result["held"] == Decimal("0.00")

    finally:
        db.close()


def test_hold_funds_rejects_insufficient_balance_and_duplicate_reference():
    setup_function()

    db = TestingSession()

    try:
        wallet_id = create_wallet_with_balance(db)

        try:
            hold_funds(db, wallet_id, Decimal("1001.00"), "PAY-103")
            raise AssertionError("Expected insufficient balance error")

        except HTTPException as exc:
            assert exc.status_code == 400

        hold_funds(db, wallet_id, Decimal("100.00"), "PAY-104")

        try:
            hold_funds(db, wallet_id, Decimal("100.00"), "PAY-104")
            raise AssertionError("Expected duplicate reference error")

        except HTTPException as exc:
            assert exc.status_code == 409

    finally:
        db.close()


def test_capture_or_release_cannot_be_applied_twice_for_same_payment():
    setup_function()

    db = TestingSession()

    try:
        wallet_id = create_wallet_with_balance(db)

        hold_funds(db, wallet_id, Decimal("100.00"), "PAY-105")

        capture_funds(db, wallet_id, Decimal("100.00"), "PAY-105")

        repeated = capture_funds(db, wallet_id, Decimal("100.00"), "PAY-105")
        assert repeated["available"] == Decimal("900.00")
        assert repeated["held"] == Decimal("0.00")

    finally:
        db.close()


def test_customer_can_be_blocked_and_unblocked():
    with TestClient(app) as client:
        user = client.post(
            "/accounts/register",
            json={
                "name": "Status User",
                "email": "status@example.com",
                "phone": "01000000888",
            },
        ).json()

        blocked = client.post(f"/accounts/{user['user_id']}/block")

        assert blocked.status_code == 200
        assert blocked.json()["status"] == "Blocked"

        fetched = client.get(f"/accounts/{user['user_id']}")

        assert fetched.status_code == 200
        assert fetched.json()["status"] == "Blocked"

        unblocked = client.post(f"/accounts/{user['user_id']}/unblock")

        assert unblocked.status_code == 200
        assert unblocked.json()["status"] == "Active"


def test_block_customer_returns_404_for_unknown_customer():
    with TestClient(app) as client:
        response = client.post("/accounts/99999/block")

        assert response.status_code == 404


def test_blocked_customer_cannot_top_up_or_hold_funds():
    with TestClient(app) as client:
        user = client.post(
            "/accounts/register",
            json={
                "name": "Blocked User",
                "email": "blocked-wallet@example.com",
                "phone": "01000000777",
            },
        ).json()

        client.post(f"/accounts/{user['user_id']}/block")

        topup = client.post(
            f"/wallets/{user['user_id']}/topups",
            json={"amount": "50.00", "method": "SimulatedCard"},
        )

        assert topup.status_code == 403
        assert topup.json()["detail"] == "Customer account is blocked"

        db = TestingSession()

        try:
            wallet = (
                db.query(Wallet)
                .filter(Wallet.user_id == user["user_id"])
                .first()
            )

            try:
                hold_funds(db, wallet.wallet_id, Decimal("10.00"), "PAY-BLOCKED-1")
                raise AssertionError("Expected blocked customer error")

            except HTTPException as exc:
                assert exc.status_code == 403

        finally:
            db.close()


def test_blocking_customer_does_not_prevent_finishing_existing_held_payment():
    setup_function()

    db = TestingSession()

    try:
        wallet_id = create_wallet_with_balance(db)

        hold_funds(db, wallet_id, Decimal("100.00"), "PAY-BEFORE-BLOCK")

        wallet = db.query(Wallet).filter(Wallet.wallet_id == wallet_id).first()
        user = db.query(User).filter(User.user_id == wallet.user_id).first()

        user.status = "Blocked"
        db.commit()

        # Existing payments must still be settled or released to avoid stuck funds.
        result = release_funds(
            db, wallet_id, Decimal("100.00"), "PAY-BEFORE-BLOCK"
        )

        assert result["available"] == Decimal("1000.00")
        assert result["held"] == Decimal("0.00")

    finally:
        db.close()


def test_rejected_verification_keeps_basic_level():
    with TestClient(app) as client:
        user = client.post(
            "/accounts/register",
            json={
                "name": "Basic User",
                "email": "basic-verification@example.com",
                "phone": "01000000666",
            },
        ).json()

        response = client.post(
            f"/accounts/{user['user_id']}/verification",
            json={"approved": False},
        )

        assert response.status_code == 200
        assert response.json()["verification_level"] == "Basic"


def test_rejected_verification_does_not_downgrade_verified_customer():
    with TestClient(app) as client:
        user = client.post(
            "/accounts/register",
            json={
                "name": "Verified User",
                "email": "verified-user@example.com",
                "phone": "01000000667",
            },
        ).json()

        approved = client.post(
            f"/accounts/{user['user_id']}/verification",
            json={"approved": True},
        )

        assert approved.status_code == 200
        assert approved.json()["verification_level"] == "Verified"

        rejected = client.post(
            f"/accounts/{user['user_id']}/verification",
            json={"approved": False},
        )

        assert rejected.status_code == 200
        assert rejected.json()["verification_level"] == "Verified"


def test_duplicate_service_name_is_rejected_for_same_biller_but_allowed_for_another():
    with TestClient(app) as client:
        first_biller = client.post("/billers", json={"name": "FirstCo"}).json()
        second_biller = client.post("/billers", json={"name": "SecondCo"}).json()

        payload = {"name": "Electricity", "service_type": "electricity"}

        created = client.post(
            f"/billers/{first_biller['biller_id']}/services",
            json=payload,
        )

        duplicate = client.post(
            f"/billers/{first_biller['biller_id']}/services",
            json={**payload, "name": " electricity "},
        )

        same_name_other_biller = client.post(
            f"/billers/{second_biller['biller_id']}/services",
            json=payload,
        )

        assert created.status_code == 201
        assert duplicate.status_code == 409
        assert same_name_other_biller.status_code == 201


def test_update_service_rejects_duplicate_name_within_same_biller():
    with TestClient(app) as client:
        biller = client.post("/billers", json={"name": "UpdateCo"}).json()
        biller_id = biller["biller_id"]

        first = client.post(
            f"/billers/{biller_id}/services",
            json={"name": "Electricity", "service_type": "electricity"},
        ).json()

        second = client.post(
            f"/billers/{biller_id}/services",
            json={"name": "Water", "service_type": "water"},
        ).json()

        response = client.patch(
            f"/billers/services/{second['service_id']}",
            json={"name": first["name"]},
        )

        assert response.status_code == 409


def test_service_update_does_not_allow_changing_service_or_biller_ids():
    with TestClient(app) as client:
        first_biller = client.post("/billers", json={"name": "OwnerCo"}).json()
        other_biller = client.post("/billers", json={"name": "OtherCo"}).json()

        service = client.post(
            f"/billers/{first_biller['biller_id']}/services",
            json={"name": "Electricity", "service_type": "electricity"},
        ).json()

        response = client.patch(
            f"/billers/services/{service['service_id']}",
            json={
                "service_id": 9999,
                "biller_id": other_biller["biller_id"],
                "name": "Power",
            },
        )

        assert response.status_code == 200
        assert response.json()["service_id"] == service["service_id"]
        assert response.json()["biller_id"] == first_biller["biller_id"]
        assert response.json()["name"] == "Power"


def test_biller_catalog_rolls_back_when_commit_fails(monkeypatch):
    from app.billers.schemas import ServiceCreate
    from app.billers.service import create_service
    from app.models.catalog import Biller, BillerService

    setup_function()

    db = TestingSession()

    try:
        biller = Biller(name="RollbackCo", integration_type="REST_JSON")

        db.add(biller)
        db.commit()

        def fail_commit():
            raise RuntimeError("simulated database commit failure")

        monkeypatch.setattr(db, "commit", fail_commit)

        try:
            create_service(
                db,
                biller.biller_id,
                ServiceCreate(name="Electricity", service_type="electricity"),
            )

            raise AssertionError("Expected commit failure")

        except RuntimeError as exc:
            assert "simulated database commit failure" in str(exc)

        assert db.query(BillerService).count() == 0

    finally:
        db.close()



def test_concurrent_holds_cannot_spend_the_same_available_balance(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'wallet-concurrency.db'}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = factory()
    try:
        user = User(
            name="Concurrent User",
            email="concurrent@example.com",
            phone="01000000991",
        )
        wallet = Wallet(user=user)
        db.add_all([user, wallet])
        db.flush()
        db.add(
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="TopUp",
                bucket="available",
                direction="credit",
                amount=Decimal("100.00"),
                reason="Opening balance",
                reference="CONCURRENT-OPENING",
            )
        )
        db.commit()
        wallet_id = wallet.wallet_id
    finally:
        db.close()

    barrier = Barrier(2)

    def attempt(reference):
        session = factory()
        try:
            barrier.wait()
            try:
                hold_funds(session, wallet_id, Decimal("80.00"), reference)
                return "held"
            except HTTPException as exc:
                if exc.status_code == 400:
                    return "insufficient"
                raise
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(attempt, ["CONCURRENT-A", "CONCURRENT-B"]))

    assert sorted(outcomes) == ["held", "insufficient"]
    verify = factory()
    try:
        from app.wallet.service import balances

        totals = balances(verify, wallet_id)
        assert totals["available"] == Decimal("20.00")
        assert totals["held"] == Decimal("80.00")
        held_rows = (
            verify.query(LedgerEntry)
            .filter(LedgerEntry.entry_type == "Hold", LedgerEntry.bucket == "held")
            .count()
        )
        assert held_rows == 1
    finally:
        verify.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_concurrent_duplicate_capture_is_applied_once(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'capture-concurrency.db'}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = factory()
    try:
        user = User(
            name="Capture User",
            email="capture-concurrent@example.com",
            phone="01000000992",
        )
        wallet = Wallet(user=user)
        db.add_all([user, wallet])
        db.flush()
        db.add(
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="TopUp",
                bucket="available",
                direction="credit",
                amount=Decimal("100.00"),
                reason="Opening balance",
                reference="CAPTURE-OPENING",
            )
        )
        db.commit()
        wallet_id = wallet.wallet_id
        hold_funds(db, wallet_id, Decimal("75.00"), "CAPTURE-ONCE")
    finally:
        db.close()

    barrier = Barrier(2)

    def capture():
        session = factory()
        try:
            barrier.wait()
            return capture_funds(
                session, wallet_id, Decimal("75.00"), "CAPTURE-ONCE"
            )
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: capture(), range(2)))

    assert all(result["available"] == Decimal("25.00") for result in results)
    assert all(result["held"] == Decimal("0.00") for result in results)
    verify = factory()
    try:
        capture_rows = (
            verify.query(LedgerEntry)
            .filter(
                LedgerEntry.entry_type == "Capture",
                LedgerEntry.reference == "CAPTURE-ONCE",
            )
            .count()
        )
        assert capture_rows == 1
    finally:
        verify.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_concurrent_duplicate_release_is_applied_once(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'release-concurrency.db'}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = factory()
    try:
        user = User(
            name="Release User",
            email="release-concurrent@example.com",
            phone="01000000993",
        )
        wallet = Wallet(user=user)
        db.add_all([user, wallet])
        db.flush()
        db.add(
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="TopUp",
                bucket="available",
                direction="credit",
                amount=Decimal("100.00"),
                reason="Opening balance",
                reference="RELEASE-OPENING",
            )
        )
        db.commit()
        wallet_id = wallet.wallet_id
        hold_funds(db, wallet_id, Decimal("75.00"), "RELEASE-ONCE")
    finally:
        db.close()

    barrier = Barrier(2)

    def release():
        session = factory()
        try:
            barrier.wait()
            return release_funds(
                session, wallet_id, Decimal("75.00"), "RELEASE-ONCE"
            )
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: release(), range(2)))

    assert all(result["available"] == Decimal("100.00") for result in results)
    assert all(result["held"] == Decimal("0.00") for result in results)
    verify = factory()
    try:
        release_rows = (
            verify.query(LedgerEntry)
            .filter(
                LedgerEntry.entry_type == "Release",
                LedgerEntry.reference == "RELEASE-ONCE",
            )
            .count()
        )
        assert release_rows == 2
    finally:
        verify.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_biller_admin_authorization_fails_closed_without_authenticated_user():
    from starlette.requests import Request

    from app.billers.authorization import require_admin

    request = Request({"type": "http", "headers": [], "query_string": b""})
    try:
        require_admin(request)
        raise AssertionError("Expected unauthenticated request to be rejected")
    except HTTPException as exc:
        assert exc.status_code == 401


def test_biller_admin_authorization_rejects_non_admin_user():
    from starlette.requests import Request

    from app.billers.authorization import require_admin

    request = Request({"type": "http", "headers": [], "query_string": b""})
    request.state.authenticated_user = type("Customer", (), {"role": "Customer"})()
    try:
        require_admin(request)
        raise AssertionError("Expected non-admin request to be rejected")
    except HTTPException as exc:
        assert exc.status_code == 403
