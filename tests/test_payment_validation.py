import pytest


def test_valid_customer_fields(db_session, sample_service):
    from app.payments.validation import validate_customer_fields

    customer_fields = {
        "meter_number": "123456789",
        "customer_name": "Ahmed",
    }

    result = validate_customer_fields(
        db_session, sample_service.service_id, customer_fields
    )
    assert result is True


def test_missing_required_field(db_session, sample_service):
    from app.payments.validation import validate_customer_fields

    customer_fields = {"customer_name": "Ahmed"}

    with pytest.raises(ValueError):
        validate_customer_fields(db_session, sample_service.service_id, customer_fields)


def test_unknown_field_is_rejected(db_session, sample_service):
    from app.payments.validation import validate_customer_fields

    with pytest.raises(ValueError):
        validate_customer_fields(
            db_session,
            sample_service.service_id,
            {"meter_number": "123456789", "wrong_field": "123"},
        )


def test_empty_required_field_is_rejected(db_session, sample_service):
    from app.payments.validation import validate_customer_fields

    with pytest.raises(ValueError):
        validate_customer_fields(
            db_session, sample_service.service_id, {"meter_number": "   "}
        )


def test_optional_field_can_be_missing(db_session, sample_service):
    from app.payments.validation import validate_customer_fields

    result = validate_customer_fields(
        db_session, sample_service.service_id, {"meter_number": "123456789"}
    )
    assert result is True
