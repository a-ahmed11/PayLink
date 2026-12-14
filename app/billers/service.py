from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.catalog import Biller, BillerService, RequiredField


def create_biller(db: Session, data):
    if db.query(Biller).filter(Biller.name == data.name).first():
        raise HTTPException(status_code=409, detail="Biller name already exists")
    obj = Biller(name=data.name, integration_type=data.integration_type)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update_biller(db: Session, biller_id: int, data):
    obj = db.query(Biller).filter(Biller.biller_id == biller_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Biller not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(obj, key, value)
    db.commit()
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
    service = BillerService(
        biller_id=biller_id, name=data.name, service_type=data.service_type
    )
    service.required_fields = [
        RequiredField(**field.model_dump()) for field in data.required_fields
    ]
    db.add(service)
    db.commit()
    db.refresh(service)
    return service


def update_service(db: Session, service_id: int, data):
    obj = db.query(BillerService).filter(BillerService.service_id == service_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Service not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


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
