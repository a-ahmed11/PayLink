from sqlalchemy.orm import Session

from app.models.catalog import RequiredField


def validate_customer_fields(
    db: Session,
    service_id: int,
    customer_fields: dict,
):
    required_fields = (
        db.query(RequiredField).filter(RequiredField.service_id == service_id).all()
    )

    # Get all allowed field names for this service
    allowed_fields = {field.name for field in required_fields}

    # Reject fields that do not belong to this service
    unknown_fields = set(customer_fields.keys()) - allowed_fields

    if unknown_fields:
        raise ValueError(
            f"Unknown customer fields: {', '.join(sorted(unknown_fields))}"
        )

    for field in required_fields:
        value = customer_fields.get(field.name)

        if field.is_required and (
            value is None or (isinstance(value, str) and not value.strip())
        ):
            raise ValueError(f"{field.name} is required")

    return True
