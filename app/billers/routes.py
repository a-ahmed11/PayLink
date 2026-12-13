from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.billers.schemas import (
    BillerCreate,
    BillerOut,
    BillerUpdate,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
)
from app.billers.service import (
    create_biller,
    create_service,
    list_billers,
    list_services,
    update_biller,
    update_service,
)
from app.database import get_db

router = APIRouter(tags=["Biller Catalog"])


@router.get("", response_model=list[BillerOut])
def get_billers(db: Session = Depends(get_db)):
    return list_billers(db)


@router.post("", response_model=BillerOut, status_code=201)
def add_biller(data: BillerCreate, db: Session = Depends(get_db)):
    return create_biller(db, data)


@router.patch("/{biller_id}", response_model=BillerOut)
def edit_biller(biller_id: int, data: BillerUpdate, db: Session = Depends(get_db)):
    return update_biller(db, biller_id, data)


@router.post("/{biller_id}/services", response_model=ServiceOut, status_code=201)
def add_service(biller_id: int, data: ServiceCreate, db: Session = Depends(get_db)):
    return create_service(db, biller_id, data)


@router.patch("/services/{service_id}", response_model=ServiceOut)
def edit_service(service_id: int, data: ServiceUpdate, db: Session = Depends(get_db)):
    return update_service(db, service_id, data)


@router.get("/{biller_id}/services", response_model=list[ServiceOut])
def get_services(biller_id: int, db: Session = Depends(get_db)):
    return list_services(db, biller_id)
