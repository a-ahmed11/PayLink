from sqlalchemy.orm import Session, joinedload

from app.models.catalog import BillerService


def build_biller_request(
    db: Session,
    payment,
    customer_fields: dict,
):
    service = (
        db.query(BillerService)
        .options(joinedload(BillerService.biller))
        .filter(BillerService.service_id == payment.service_id)
        .first()
    )

    if not service:
        raise ValueError("Biller service not found")

    if not service.is_active:
        raise ValueError("Biller service is inactive")

    if not service.biller.is_active:
        raise ValueError("Biller is inactive")

    return {
        "payment_id": payment.payment_id,
        "service_id": service.service_id,
        "service_name": service.name,
        "biller_id": service.biller.biller_id,
        "biller_name": service.biller.name,
        "integration_type": service.biller.integration_type,
        "amount": payment.amount,
        "customer_fields": customer_fields,
        "idempotency_key": payment.idempotency_key,
    }


def build_adapter_request(biller_request: dict) -> dict:
    return {
        "payment_reference": str(biller_request["payment_id"]),
        "amount": biller_request["amount"],
        **biller_request["customer_fields"],
    }
