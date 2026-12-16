from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.accounts.service import ensure_customer_active
from app.database import get_db
from app.fees.service import calculate_fee
from app.models.accounts import User, Wallet
from app.models.catalog import BillerService
from app.payments.commission import validate_agent
from app.payments.schemas import PaymentCreate, PaymentResponse
from app.payments.service import process_payment

router = APIRouter(tags=["Payments"])


@router.post(
    "/",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_payment(
    data: PaymentCreate,
    db: Session = Depends(get_db),
):
    # 1. Validate the customer.
    customer = db.query(User).filter(User.user_id == data.user_id).first()

    if not customer:
        raise HTTPException(
            status_code=404,
            detail="Customer not found",
        )

    if customer.role != "Customer":
        raise HTTPException(
            status_code=403,
            detail="Payments must belong to a customer",
        )

    ensure_customer_active(db, customer.user_id)

    # 2. Get the customer's wallet.
    wallet = db.query(Wallet).filter(Wallet.user_id == customer.user_id).first()

    if not wallet:
        raise HTTPException(
            status_code=404,
            detail="Customer wallet not found",
        )

    # 3. Validate the optional agent.
    if data.agent_id is not None:
        try:
            validate_agent(db, data.agent_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc),
            ) from exc

    # 4. Get and validate the requested service.
    service = (
        db.query(BillerService)
        .filter(BillerService.service_id == data.service_id)
        .first()
    )

    if not service:
        raise HTTPException(
            status_code=404,
            detail="Service not found",
        )

    if not service.is_active:
        raise HTTPException(
            status_code=400,
            detail="Service is inactive",
        )

    if not service.biller.is_active:
        raise HTTPException(
            status_code=400,
            detail="Biller is inactive",
        )

    # 5. Validate the service amount limits.
    if data.amount < service.min_amount:
        raise HTTPException(
            status_code=422,
            detail=f"Minimum payment amount is {service.min_amount}",
        )

    if data.amount > service.max_amount:
        raise HTTPException(
            status_code=422,
            detail=f"Maximum payment amount is {service.max_amount}",
        )

    # 6. Calculate the fee, including any active biller promotion.
    try:
        fee = calculate_fee(
            amount=data.amount,
            service_type=service.service_type,
            db=db,
            biller_id=service.biller_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    total_amount = data.amount + fee

    # 7. Process the payment using the customer's wallet.
    try:
        payment = await process_payment(
            db=db,
            user_id=customer.user_id,
            wallet_id=wallet.wallet_id,
            service_id=service.service_id,
            amount=data.amount,
            fee=fee,
            total_amount=total_amount,
            idempotency_key=data.idempotency_key,
            customer_fields=data.customer_fields,
            agent_id=data.agent_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return payment
