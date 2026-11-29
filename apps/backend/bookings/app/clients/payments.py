"""Simulated payment provider.

TripNest never sees card numbers: the front end exchanges the card for a token
with the provider and sends only the token. Here the provider is simulated, and
special tokens trigger specific outcomes, as with real providers' test modes.
"""

import logging
import uuid
from decimal import Decimal

from tripnest_common.errors import BadRequestError, PaymentDeclinedError

logger = logging.getLogger("bookings.payments")

_APPROVED = {"tok_visa", "tok_mastercard", "tok_amex"}
_DECLINED = {
    "tok_declined": "Card was declined",
    "tok_insufficient_funds": "Insufficient funds",
}


class PaymentGateway:
    def charge(self, *, token: str, amount: Decimal, currency: str, reference: str) -> str:
        if token in _DECLINED:
            raise PaymentDeclinedError(_DECLINED[token])
        if token not in _APPROVED:
            raise BadRequestError("Unknown payment token", code="invalid_payment_token")
        payment_ref = f"pay_{uuid.uuid4().hex[:20]}"
        logger.info("Payment captured", extra={"fields": {"reference": reference, "amount": str(amount), "currency": currency, "payment_ref": payment_ref}})
        return payment_ref

    def refund(self, payment_ref: str) -> None:
        logger.info("Payment refunded", extra={"fields": {"payment_ref": payment_ref}})
