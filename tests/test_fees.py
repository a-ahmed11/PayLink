from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.fees.service import calculate_fee
from app.models.catalog import Biller, BillerPromotion


@pytest.mark.parametrize(
    ("amount", "service_type", "expected"),
    [
        (Decimal("100"), "electricity", Decimal("2.50")),
        (Decimal("100"), "water", Decimal("2.50")),
        (Decimal("100"), "mobile", Decimal("1.50")),
        (Decimal("50"), "mobile", Decimal("1.00")),
        (Decimal("200"), "internet", Decimal("2.00")),
        (Decimal("200.01"), "internet", Decimal("4.00")),
        (Decimal("500"), "internet", Decimal("4.00")),
    ],
)
def test_calculate_fee(amount, service_type, expected):
    assert calculate_fee(amount, service_type) == expected


def test_calculate_fee_rejects_unsupported_service():
    with pytest.raises(ValueError, match="Unsupported service type"):
        calculate_fee(Decimal("100"), "gas")


def create_biller(db_session, name="TestBiller"):
    biller = Biller(name=name)
    db_session.add(biller)
    db_session.flush()
    return biller


def create_promotion(
    db_session,
    biller_id,
    start_at,
    end_at,
    is_active=True,
):
    promotion = BillerPromotion(
        biller_id=biller_id,
        start_at=start_at,
        end_at=end_at,
        is_active=is_active,
    )
    db_session.add(promotion)
    db_session.flush()
    return promotion


def test_active_promotion_makes_fee_zero(db_session):
    now = datetime(2026, 12, 17, 12, 0, 0)
    biller = create_biller(db_session)

    create_promotion(
        db_session,
        biller.biller_id,
        now - timedelta(hours=1),
        now + timedelta(hours=1),
    )

    fee = calculate_fee(
        Decimal("100"),
        "electricity",
        db=db_session,
        biller_id=biller.biller_id,
        now=now,
    )

    assert fee == Decimal("0.00")


def test_expired_promotion_does_not_affect_fee(db_session):
    now = datetime(2026, 12, 17, 12, 0, 0)
    biller = create_biller(db_session)

    create_promotion(
        db_session,
        biller.biller_id,
        now - timedelta(hours=2),
        now - timedelta(hours=1),
    )

    fee = calculate_fee(
        Decimal("100"),
        "electricity",
        db=db_session,
        biller_id=biller.biller_id,
        now=now,
    )

    assert fee == Decimal("2.50")


def test_future_promotion_does_not_affect_fee(db_session):
    now = datetime(2026, 12, 17, 12, 0, 0)
    biller = create_biller(db_session)

    create_promotion(
        db_session,
        biller.biller_id,
        now + timedelta(hours=1),
        now + timedelta(hours=2),
    )

    fee = calculate_fee(
        Decimal("100"),
        "electricity",
        db=db_session,
        biller_id=biller.biller_id,
        now=now,
    )

    assert fee == Decimal("2.50")


def test_inactive_promotion_does_not_affect_fee(db_session):
    now = datetime(2026, 12, 17, 12, 0, 0)
    biller = create_biller(db_session)

    create_promotion(
        db_session,
        biller.biller_id,
        now - timedelta(hours=1),
        now + timedelta(hours=1),
        is_active=False,
    )

    fee = calculate_fee(
        Decimal("100"),
        "electricity",
        db=db_session,
        biller_id=biller.biller_id,
        now=now,
    )

    assert fee == Decimal("2.50")


def test_promotion_for_another_biller_does_not_affect_fee(db_session):
    now = datetime(2026, 12, 17, 12, 0, 0)
    biller = create_biller(db_session, "FirstBiller")
    another_biller = create_biller(db_session, "SecondBiller")

    create_promotion(
        db_session,
        another_biller.biller_id,
        now - timedelta(hours=1),
        now + timedelta(hours=1),
    )

    fee = calculate_fee(
        Decimal("100"),
        "electricity",
        db=db_session,
        biller_id=biller.biller_id,
        now=now,
    )

    assert fee == Decimal("2.50")


def test_no_promotion_keeps_normal_fee(db_session):
    biller = create_biller(db_session)

    fee = calculate_fee(
        Decimal("100"),
        "electricity",
        db=db_session,
        biller_id=biller.biller_id,
        now=datetime(2026, 12, 17, 12, 0, 0),
    )

    assert fee == Decimal("2.50")
