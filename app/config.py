"""Shared business-rule configuration for PayLink."""

from decimal import Decimal

# Global single-payment limits (EGP), used when a service does not override them.
GLOBAL_MIN_PAYMENT_AMOUNT = Decimal("5.00")
GLOBAL_MAX_PAYMENT_AMOUNT = Decimal("10000.00")
