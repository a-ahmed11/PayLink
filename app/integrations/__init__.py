"""Biller integration contracts and adapter selection."""

from .aquaco_adapter import AquaCoAdapter
from .base_adapter import (
    BillerAdapter,
    BillerIntegrationError,
    BillerNotConfiguredError,
    BillerOperationNotSupportedError,
    BillerProtocolError,
    BillerTimeoutError,
)
from .biller_factory import BillerFactory, UnsupportedBillerError
from .electroco_adapter import ElectroCoAdapter
from .electroco_v2_adapter import ElectroCoV2Adapter, ElectroCoV2FieldMap
from .topupnet_adapter import TopUpNetAdapter

__all__ = [
    "AquaCoAdapter",
    "BillerAdapter",
    "BillerFactory",
    "BillerIntegrationError",
    "BillerNotConfiguredError",
    "BillerOperationNotSupportedError",
    "BillerProtocolError",
    "BillerTimeoutError",
    "ElectroCoAdapter",
    "ElectroCoV2Adapter",
    "ElectroCoV2FieldMap",
    "TopUpNetAdapter",
    "UnsupportedBillerError",
]
