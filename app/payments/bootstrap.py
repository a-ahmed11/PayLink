"""Register Payment Processing event consumers."""

from app.payments.callback_consumer import topupnet_callback_consumer

__all__ = ["topupnet_callback_consumer"]
