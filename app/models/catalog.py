"""Biller catalog and promotion models (US-06, US-07, US-16)."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.config import GLOBAL_MAX_PAYMENT_AMOUNT, GLOBAL_MIN_PAYMENT_AMOUNT
from app.database import Base


class Biller(Base):
    __tablename__ = "billers"

    biller_id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False, unique=True, index=True)
    integration_type = Column(String(30), nullable=False, default="REST_JSON")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    services = relationship(
        "BillerService", back_populates="biller", cascade="all, delete-orphan"
    )
    promotions = relationship(
        "BillerPromotion", back_populates="biller", cascade="all, delete-orphan"
    )


class BillerService(Base):
    __tablename__ = "services"

    service_id = Column(Integer, primary_key=True, index=True)
    biller_id = Column(
        Integer,
        ForeignKey("billers.biller_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(120), nullable=False)
    service_type = Column(String(40), nullable=False)
    min_amount = Column(
        Numeric(10, 2), nullable=False, default=GLOBAL_MIN_PAYMENT_AMOUNT
    )
    max_amount = Column(
        Numeric(10, 2), nullable=False, default=GLOBAL_MAX_PAYMENT_AMOUNT
    )
    is_active = Column(Boolean, nullable=False, default=True)

    biller = relationship("Biller", back_populates="services")
    required_fields = relationship(
        "RequiredField", back_populates="service", cascade="all, delete-orphan"
    )


class RequiredField(Base):
    __tablename__ = "required_fields"

    required_field_id = Column(Integer, primary_key=True, index=True)
    service_id = Column(
        Integer,
        ForeignKey("services.service_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(80), nullable=False)
    label = Column(String(120), nullable=False)
    data_type = Column(String(30), nullable=False, default="string")
    is_required = Column(Boolean, nullable=False, default=True)
    help_text = Column(Text, nullable=True)

    service = relationship("BillerService", back_populates="required_fields")


class BillerPromotion(Base):
    __tablename__ = "biller_promotions"

    promotion_id = Column(Integer, primary_key=True, index=True)
    biller_id = Column(
        Integer,
        ForeignKey("billers.biller_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_at = Column(DateTime, nullable=False)
    end_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    biller = relationship("Biller", back_populates="promotions")
