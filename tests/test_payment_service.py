import pytest

from app.models.accounts import User, Wallet
from app.models.catalog import Biller, BillerService
from app.models.payment import Payment
from app.models.payment_history import PaymentStatusHistory
from app.payments.service import transition_payment
from app.payments.status import PaymentStatus


@pytest.fixture
def sample_payment(db_session):
    user = User(
        name="Test User",
        email="test@example.com",
        phone="01000000000",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(user_id=user.user_id)

    biller = Biller(name="Test Biller")
    db_session.add_all([wallet, biller])
    db_session.flush()

    service = BillerService(
        biller_id=biller.biller_id,
        name="Electricity",
        service_type="Electricity",
    )
    db_session.add(service)
    db_session.flush()

    payment = Payment(
        user_id=user.user_id,
        wallet_id=wallet.wallet_id,
        service_id=service.service_id,
        amount=100,
        fee=5,
        total_amount=105,
        status=PaymentStatus.INITIATED.value,
        idempotency_key="test-key-001",
        request_hash="test-hash",
    )

    db_session.add(payment)
    db_session.commit()

    return payment


def test_transition_payment_success(db_session, sample_payment):
    result = transition_payment(
        db=db_session,
        payment=sample_payment,
        new_status=PaymentStatus.FUNDS_HELD,
        reason="Funds successfully held",
    )

    assert result.status == PaymentStatus.FUNDS_HELD.value

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .first()
    )

    assert history is not None
    assert history.old_status == PaymentStatus.INITIATED.value
    assert history.new_status == PaymentStatus.FUNDS_HELD.value
    assert history.reason == "Funds successfully held"


def test_transition_payment_invalid(db_session, sample_payment):
    with pytest.raises(ValueError, match="Invalid payment transition"):
        transition_payment(
            db=db_session,
            payment=sample_payment,
            new_status=PaymentStatus.COMPLETED,
            reason="Trying to skip payment steps",
        )

    assert sample_payment.status == PaymentStatus.INITIATED.value

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .first()
    )

    assert history is None


@pytest.mark.parametrize("reason", ["", "   ", "\t"])
def test_transition_payment_empty_reason(db_session, sample_payment, reason):
    with pytest.raises(ValueError, match="Reason is required"):
        transition_payment(
            db=db_session,
            payment=sample_payment,
            new_status=PaymentStatus.FUNDS_HELD,
            reason=reason,
        )

    assert sample_payment.status == PaymentStatus.INITIATED.value

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .first()
    )

    assert history is None


def test_transition_payment_rollback_on_commit_failure(
    db_session, sample_payment, monkeypatch
):
    def mock_commit():
        raise Exception("Database commit failed")

    monkeypatch.setattr(db_session, "commit", mock_commit)

    with pytest.raises(Exception, match="Database commit failed"):
        transition_payment(
            db=db_session,
            payment=sample_payment,
            new_status=PaymentStatus.FUNDS_HELD,
            reason="Funds held",
        )

    assert sample_payment.status == PaymentStatus.INITIATED.value

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .first()
    )

    assert history is None


def test_transition_payment_creates_only_one_history(db_session, sample_payment):
    transition_payment(
        db=db_session,
        payment=sample_payment,
        new_status=PaymentStatus.FUNDS_HELD,
        reason="Funds held",
    )

    history_count = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .count()
    )

    assert history_count == 1
