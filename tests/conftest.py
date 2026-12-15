import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.catalog import Biller, BillerService, RequiredField


@pytest.fixture
def db_session():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=test_engine)

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture
def sample_service(db_session):
    # Create a test biller
    biller = Biller(name="TestElectroCo")
    db_session.add(biller)
    db_session.flush()

    # Create a service for this biller
    service = BillerService(
        biller_id=biller.biller_id,
        name="TestElectricity",
        service_type="Electricity",
    )
    db_session.add(service)
    db_session.flush()

    # Define the fields required by this service
    required_fields = [
        RequiredField(
            service_id=service.service_id,
            name="meter_number",
            label="Meter Number",
            data_type="string",
            is_required=True,
        ),
        RequiredField(
            service_id=service.service_id,
            name="customer_name",
            label="Customer Name",
            data_type="string",
            is_required=False,
        ),
    ]

    db_session.add_all(required_fields)
    db_session.flush()

    return service
