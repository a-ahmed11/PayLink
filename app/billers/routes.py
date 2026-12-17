from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.billers.authorization import require_admin
from app.billers.schemas import (
    BillerCreate,
    BillerOut,
    BillerUpdate,
    BillInquiryRequest,
    BillInquiryResponse,
    PromotionCreate,
    PromotionOut,
    PromotionUpdate,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
)
from app.billers.service import (
    create_biller,
    create_promotion,
    create_service,
    list_billers,
    list_promotions,
    list_services,
    update_biller,
    update_promotion,
    update_service,
)
from app.database import get_db
from app.fees.service import calculate_fee
from app.integrations.base_adapter import (
    BillerIntegrationError,
    BillerOperationNotSupportedError,
    BillerProtocolError,
    BillerTimeoutError,
)
from app.integrations.biller_factory import UnsupportedBillerError
from app.integrations.container import get_biller_factory
from app.models.catalog import BillerService
from app.payments.validation import validate_customer_fields

router = APIRouter(tags=["Biller Catalog"])


@router.get("", response_model=list[BillerOut])
def get_billers(db: Session = Depends(get_db)):
    return list_billers(db)


@router.post("", response_model=BillerOut, status_code=201)
def add_biller(
    data: BillerCreate,
    _admin=Depends(require_admin),
    db: Session = Depends(get_db),
):
    return create_biller(db, data)


@router.patch("/{biller_id}", response_model=BillerOut)
def edit_biller(
    biller_id: int,
    data: BillerUpdate,
    _admin=Depends(require_admin),
    db: Session = Depends(get_db),
):
    return update_biller(db, biller_id, data)


@router.post("/{biller_id}/services", response_model=ServiceOut, status_code=201)
def add_service(
    biller_id: int,
    data: ServiceCreate,
    _admin=Depends(require_admin),
    db: Session = Depends(get_db),
):
    return create_service(db, biller_id, data)


@router.patch("/services/{service_id}", response_model=ServiceOut)
def edit_service(
    service_id: int,
    data: ServiceUpdate,
    _admin=Depends(require_admin),
    db: Session = Depends(get_db),
):
    return update_service(db, service_id, data)


@router.get("/{biller_id}/services", response_model=list[ServiceOut])
def get_services(
    biller_id: int,
    db: Session = Depends(get_db),
):
    return list_services(db, biller_id)


@router.post(
    "/{biller_id}/promotions",
    response_model=PromotionOut,
    status_code=201,
)
def add_promotion(
    biller_id: int,
    data: PromotionCreate,
    _admin=Depends(require_admin),
    db: Session = Depends(get_db),
):
    return create_promotion(db, biller_id, data)


@router.get(
    "/{biller_id}/promotions",
    response_model=list[PromotionOut],
)
def get_promotions(
    biller_id: int,
    db: Session = Depends(get_db),
):
    return list_promotions(db, biller_id)


@router.patch(
    "/promotions/{promotion_id}",
    response_model=PromotionOut,
)
def edit_promotion(
    promotion_id: int,
    data: PromotionUpdate,
    _admin=Depends(require_admin),
    db: Session = Depends(get_db),
):
    return update_promotion(db, promotion_id, data)


@router.post(
    "/services/{service_id}/inquiry",
    response_model=BillInquiryResponse,
)
async def inquire_bill(
    service_id: int,
    data: BillInquiryRequest,
    db: Session = Depends(get_db),
):
    # 1. Find the requested service.
    service = (
        db.query(BillerService).filter(BillerService.service_id == service_id).first()
    )

    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")

    # 2. Validate service and biller availability.
    if not service.is_active:
        raise HTTPException(status_code=400, detail="Service is inactive")

    if not service.biller.is_active:
        raise HTTPException(status_code=400, detail="Biller is inactive")

    # 3. Validate customer fields against the service catalog.
    try:
        validate_customer_fields(db, service_id, data.customer_fields)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # 4. Select the configured adapter for this biller.
    try:
        adapter = get_biller_factory().create(service.biller.name)
    except UnsupportedBillerError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc

    # 5. Ask the biller for the outstanding bill.
    try:
        inquiry = await adapter.inquire(data.customer_fields)
    except BillerTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="Biller inquiry timed out",
        ) from exc
    except BillerOperationNotSupportedError as exc:
        raise HTTPException(
            status_code=501,
            detail="This biller does not support bill inquiry",
        ) from exc
    except BillerProtocolError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except BillerIntegrationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # 6. Only a successful inquiry can produce a payment quote.
    inquiry_status = inquiry.get("status")

    if inquiry_status != "SUCCESS":
        raise HTTPException(
            status_code=422,
            detail=f"Bill inquiry was not successful: {inquiry_status}",
        )

    try:
        bill_amount = Decimal(str(inquiry["bill_amount"]))
    except (KeyError, InvalidOperation, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Biller returned an invalid bill amount",
        ) from exc

    if not bill_amount.is_finite() or bill_amount <= 0:
        raise HTTPException(
            status_code=502,
            detail="Biller returned an invalid bill amount",
        )

    # 7. Calculate the fee, including active biller promotions.
    try:
        fee = calculate_fee(
            amount=bill_amount,
            service_type=service.service_type,
            db=db,
            biller_id=service.biller_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    total_amount = bill_amount + fee

    # 8. Return the quote. No wallet operation happens during inquiry.
    return BillInquiryResponse(
        service_id=service.service_id,
        biller=service.biller.name,
        service_name=service.name,
        status=inquiry_status,
        bill_amount=bill_amount,
        fee=fee,
        total_amount=total_amount,
        biller_reference=inquiry.get("biller_reference"),
        message=inquiry.get("message"),
    )
