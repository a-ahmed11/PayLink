from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config import GLOBAL_MAX_PAYMENT_AMOUNT, GLOBAL_MIN_PAYMENT_AMOUNT
from app.fees.service import validate_promotion_period
from app.models.catalog import (
    Biller,
    BillerPromotion,
    BillerService,
    RequiredField,
)


def _commit_or_rollback(db: Session):
    """Commit the current catalog operation, or rollback if saving fails."""
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


def _to_system_datetime(value: datetime) -> datetime:
    """Convert timezone-aware datetimes to the system's local time."""
    if value.tzinfo is not None:
        return value.astimezone().replace(tzinfo=None)
    return value


def _ensure_service_name_available(
    db: Session,
    biller_id: int,
    name: str,
    exclude_service_id: int | None = None,
):
    normalized_name = name.strip()
    query = db.query(BillerService).filter(
        BillerService.biller_id == biller_id,
        func.lower(func.trim(BillerService.name)) == normalized_name.lower(),
    )

    if exclude_service_id is not None:
        query = query.filter(BillerService.service_id != exclude_service_id)

    if query.first():
        raise HTTPException(
            status_code=409,
            detail="Service name already exists for this biller",
        )


def create_biller(db: Session, data):
    if db.query(Biller).filter(Biller.name == data.name).first():
        raise HTTPException(status_code=409, detail="Biller name already exists")

    obj = Biller(name=data.name, integration_type=data.integration_type)
    db.add(obj)
    _commit_or_rollback(db)
    db.refresh(obj)
    return obj


def update_biller(db: Session, biller_id: int, data):
    obj = db.query(Biller).filter(Biller.biller_id == biller_id).first()

    if not obj:
        raise HTTPException(status_code=404, detail="Biller not found")

    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(obj, key, value)

    _commit_or_rollback(db)
    db.refresh(obj)
    return obj


def create_service(db: Session, biller_id: int, data):
    biller = (
        db.query(Biller)
        .filter(Biller.biller_id == biller_id, Biller.is_active.is_(True))
        .first()
    )

    if not biller:
        raise HTTPException(status_code=404, detail="Active biller not found")

    min_amount = (
        data.min_amount if data.min_amount is not None else GLOBAL_MIN_PAYMENT_AMOUNT
    )
    max_amount = (
        data.max_amount if data.max_amount is not None else GLOBAL_MAX_PAYMENT_AMOUNT
    )

    if min_amount > max_amount:
        raise HTTPException(
            status_code=422,
            detail="min_amount cannot be greater than max_amount",
        )

    _ensure_service_name_available(db, biller_id, data.name)

    service = BillerService(
        biller_id=biller_id,
        name=data.name.strip(),
        service_type=data.service_type,
        min_amount=min_amount,
        max_amount=max_amount,
    )

    service.required_fields = [
        RequiredField(**field.model_dump()) for field in data.required_fields
    ]

    db.add(service)
    _commit_or_rollback(db)
    db.refresh(service)
    return service


def update_service(db: Session, service_id: int, data):
    obj = db.query(BillerService).filter(BillerService.service_id == service_id).first()

    if not obj:
        raise HTTPException(status_code=404, detail="Service not found")

    updates = data.model_dump(exclude_unset=True)
    updates = {key: value for key, value in updates.items() if value is not None}

    if "name" in updates:
        updates["name"] = updates["name"].strip()
        _ensure_service_name_available(
            db,
            obj.biller_id,
            updates["name"],
            exclude_service_id=service_id,
        )

    effective_min = updates.get("min_amount", obj.min_amount)
    effective_max = updates.get("max_amount", obj.max_amount)

    if (
        effective_min is not None
        and effective_max is not None
        and effective_min > effective_max
    ):
        raise HTTPException(
            status_code=422,
            detail="min_amount cannot be greater than max_amount",
        )

    for key, value in updates.items():
        setattr(obj, key, value)

    _commit_or_rollback(db)
    db.refresh(obj)
    return obj


def create_promotion(db: Session, biller_id: int, data):
    """Create a promotion after validating its period and biller."""
    biller = db.query(Biller).filter(Biller.biller_id == biller_id).first()

    if biller is None:
        raise HTTPException(status_code=404, detail="Biller not found")

    start_at = _to_system_datetime(data.start_at)
    end_at = _to_system_datetime(data.end_at)

    try:
        validate_promotion_period(
            db=db,
            biller_id=biller_id,
            start_at=start_at,
            end_at=end_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    promotion = BillerPromotion(
        biller_id=biller_id,
        start_at=start_at,
        end_at=end_at,
        is_active=True,
    )

    db.add(promotion)
    _commit_or_rollback(db)
    db.refresh(promotion)
    return promotion


def update_promotion(db: Session, promotion_id: int, data):
    """Update a promotion while preserving the no-overlap rule."""
    promotion = (
        db.query(BillerPromotion)
        .filter(BillerPromotion.promotion_id == promotion_id)
        .first()
    )

    if promotion is None:
        raise HTTPException(status_code=404, detail="Promotion not found")

    updates = data.model_dump(exclude_unset=True)
    updates = {key: value for key, value in updates.items() if value is not None}

    effective_start = _to_system_datetime(updates.get("start_at", promotion.start_at))
    effective_end = _to_system_datetime(updates.get("end_at", promotion.end_at))

    try:
        validate_promotion_period(
            db=db,
            biller_id=promotion.biller_id,
            start_at=effective_start,
            end_at=effective_end,
            exclude_promotion_id=promotion_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    promotion.start_at = effective_start
    promotion.end_at = effective_end

    if "is_active" in updates:
        promotion.is_active = updates["is_active"]

    _commit_or_rollback(db)
    db.refresh(promotion)
    return promotion


def list_promotions(db: Session, biller_id: int):
    """List all promotions belonging to a biller."""
    biller = db.query(Biller).filter(Biller.biller_id == biller_id).first()

    if biller is None:
        raise HTTPException(status_code=404, detail="Biller not found")

    return (
        db.query(BillerPromotion)
        .filter(BillerPromotion.biller_id == biller_id)
        .order_by(BillerPromotion.start_at.desc())
        .all()
    )


def list_billers(db: Session):
    return (
        db.query(Biller)
        .options(joinedload(Biller.services).joinedload(BillerService.required_fields))
        .filter(Biller.is_active.is_(True))
        .all()
    )


def list_services(db: Session, biller_id: int):
    biller = (
        db.query(Biller)
        .filter(Biller.biller_id == biller_id, Biller.is_active.is_(True))
        .first()
    )

    if not biller:
        raise HTTPException(status_code=404, detail="Active biller not found")

    return (
        db.query(BillerService)
        .options(joinedload(BillerService.required_fields))
        .filter(
            BillerService.biller_id == biller_id,
            BillerService.is_active.is_(True),
        )
        .all()
    )
