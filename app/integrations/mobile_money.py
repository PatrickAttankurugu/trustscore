"""
Mobile Money adapter for MTN MoMo, M-Pesa (Safaricom), and Orange Money.

Normalizes transaction data — deposits, withdrawals, transfers, and payments —
into NormalizedDataPoint records with category "transfer" or "payment".
"""

import hashlib
import hmac
import logging
from datetime import datetime
from enum import Enum
from typing import Any

from .base import BaseAdapter, DataCategory, NormalizedDataPoint, AdapterError

logger = logging.getLogger(__name__)


class MobileMoneyProvider(str, Enum):
    MTN = "mtn_momo"
    MPESA = "mpesa"
    ORANGE = "orange_money"


# ---------------------------------------------------------------------------
# Provider-specific field mappings
# ---------------------------------------------------------------------------

_FIELD_MAPS: dict[MobileMoneyProvider, dict[str, str]] = {
    MobileMoneyProvider.MTN: {
        "id": "transactionId",
        "sender": "payer.partyId",
        "receiver": "payee.partyId",
        "amount": "amount",
        "currency": "currency",
        "type": "transactionType",
        "timestamp": "createdAt",
    },
    MobileMoneyProvider.MPESA: {
        "id": "TransactionID",
        "sender": "MSISDN",
        "receiver": "ReceiverMSISDN",
        "amount": "TransAmount",
        "currency": "TransCurrency",
        "type": "TransType",
        "timestamp": "TransTime",
    },
    MobileMoneyProvider.ORANGE: {
        "id": "txn_id",
        "sender": "from_account",
        "receiver": "to_account",
        "amount": "amount",
        "currency": "currency_code",
        "type": "operation_type",
        "timestamp": "created_at",
    },
}

_AUTH_PATHS: dict[MobileMoneyProvider, str] = {
    MobileMoneyProvider.MTN: "/collection/token/",
    MobileMoneyProvider.MPESA: "/oauth/v1/generate",
    MobileMoneyProvider.ORANGE: "/oauth/token",
}

_TXN_PATHS: dict[MobileMoneyProvider, str] = {
    MobileMoneyProvider.MTN: "/collection/v1_0/account/{subject}/transactions",
    MobileMoneyProvider.MPESA: "/mpesa/transactionstatus/v1/query",
    MobileMoneyProvider.ORANGE: "/api/v1/transactions",
}

# Map provider-specific transaction type strings to our categories.
_TYPE_CATEGORY: dict[str, DataCategory] = {
    # MTN
    "DEPOSIT": DataCategory.TRANSFER,
    "WITHDRAWAL": DataCategory.TRANSFER,
    "TRANSFER": DataCategory.TRANSFER,
    "PAYMENT": DataCategory.PAYMENT,
    # M-Pesa
    "Pay Merchant": DataCategory.PAYMENT,
    "Send Money": DataCategory.TRANSFER,
    "Receive Money": DataCategory.TRANSFER,
    "Withdraw": DataCategory.TRANSFER,
    "Deposit": DataCategory.TRANSFER,
    # Orange Money
    "merchant_payment": DataCategory.PAYMENT,
    "p2p_transfer": DataCategory.TRANSFER,
    "cash_in": DataCategory.TRANSFER,
    "cash_out": DataCategory.TRANSFER,
}


def _resolve_nested(data: dict, dotted_key: str) -> Any:
    """Resolve 'payer.partyId' style keys from nested dicts."""
    parts = dotted_key.split(".")
    current: Any = data
    for part in parts:
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


class MobileMoneyAdapter(BaseAdapter):
    """
    Adapter for mobile money providers (MTN MoMo, M-Pesa, Orange Money).

    Usage::

        adapter = MobileMoneyAdapter(
            api_key="key",
            base_url="https://sandbox.momodeveloper.mtn.com",
            provider=MobileMoneyProvider.MTN,
            webhook_secret="whsec_...",
        )
        ok = await adapter.authenticate()
        points = await adapter.fetch_data("+2547001234", start, end)
        await adapter.close()
    """

    ADAPTER_NAME = "mobile_money"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        provider: MobileMoneyProvider = MobileMoneyProvider.MTN,
        webhook_secret: str = "",
        page_size: int = 100,
        **kwargs: Any,
    ):
        super().__init__(api_key=api_key, base_url=base_url, **kwargs)
        self.provider = provider
        self.webhook_secret = webhook_secret
        self.page_size = page_size
        self._access_token: str | None = None
        self._field_map = _FIELD_MAPS[provider]

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    async def authenticate(self) -> bool:
        """
        Exchange the API key for a short-lived access token.

        Returns True if a token was obtained successfully.
        """
        path = _AUTH_PATHS[self.provider]
        try:
            data = await self._request("POST", path, json_body={"grant_type": "client_credentials"})
            self._access_token = data.get("access_token") or data.get("token")
            if self._access_token:
                logger.info("MobileMoneyAdapter[%s] authenticated successfully.", self.provider.value)
                return True
            logger.warning("MobileMoneyAdapter[%s] auth response missing token.", self.provider.value)
            return False
        except AdapterError as exc:
            logger.error("MobileMoneyAdapter[%s] authentication failed: %s", self.provider.value, exc)
            return False

    # ------------------------------------------------------------------
    # Data fetching with cursor-based pagination
    # ------------------------------------------------------------------

    async def fetch_data(
        self,
        external_subject_id: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[NormalizedDataPoint]:
        """
        Fetch all transactions for *external_subject_id* in the given window.

        Follows cursor-based pagination until the provider signals no more pages.
        """
        path_template = _TXN_PATHS[self.provider]
        path = path_template.format(subject=external_subject_id)

        params: dict[str, Any] = {
            "account_id": external_subject_id,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "limit": self.page_size,
        }

        all_points: list[NormalizedDataPoint] = []
        cursor: str | None = None

        while True:
            if cursor:
                params["cursor"] = cursor

            try:
                data = await self._request("GET", path, params=params)
            except AdapterError:
                logger.exception("Failed to fetch page for subject %s", external_subject_id)
                break

            raw_transactions: list[dict] = data.get("transactions") or data.get("data") or data.get("items") or []
            for raw in raw_transactions:
                point = self._normalize(raw, external_subject_id)
                if point is not None:
                    all_points.append(point)

            # Cursor / pagination handling
            cursor = data.get("next_cursor") or data.get("nextPage") or data.get("cursor")
            if not cursor or not raw_transactions:
                break

        logger.info(
            "MobileMoneyAdapter[%s] fetched %d data points for %s.",
            self.provider.value,
            len(all_points),
            external_subject_id,
        )
        return all_points

    # ------------------------------------------------------------------
    # Webhook validation
    # ------------------------------------------------------------------

    async def validate_webhook(self, payload: dict, signature: str) -> bool:
        """
        Validate an incoming webhook using HMAC-SHA256.

        The provider is expected to sign the raw JSON body with the shared
        webhook secret. We recompute the HMAC and compare.
        """
        if not self.webhook_secret:
            logger.warning("Webhook secret not configured — rejecting payload.")
            return False

        import json

        body_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        expected = hmac.new(
            self.webhook_secret.encode(),
            body_bytes,
            hashlib.sha256,
        ).hexdigest()

        return hmac.compare_digest(expected, signature)

    # ------------------------------------------------------------------
    # Normalization
    # ------------------------------------------------------------------

    def _normalize(self, raw: dict, external_subject_id: str) -> NormalizedDataPoint | None:
        """Map a raw provider transaction to a NormalizedDataPoint."""
        fm = self._field_map
        try:
            txn_type_raw = str(_resolve_nested(raw, fm["type"]) or "UNKNOWN").strip()
            category = _TYPE_CATEGORY.get(txn_type_raw, DataCategory.TRANSFER)

            amount_raw = _resolve_nested(raw, fm["amount"])
            amount = float(amount_raw) if amount_raw is not None else None

            ts_raw = _resolve_nested(raw, fm["timestamp"])
            timestamp = self._parse_timestamp(ts_raw) if ts_raw else datetime.utcnow()

            return NormalizedDataPoint(
                source_type=f"mobile_money:{self.provider.value}",
                external_subject_id=external_subject_id,
                timestamp=timestamp,
                category=category,
                amount=amount,
                currency=str(_resolve_nested(raw, fm["currency"]) or ""),
                metadata={
                    "transaction_id": str(_resolve_nested(raw, fm["id"]) or ""),
                    "sender": str(_resolve_nested(raw, fm["sender"]) or ""),
                    "receiver": str(_resolve_nested(raw, fm["receiver"]) or ""),
                    "transaction_type": txn_type_raw,
                    "raw_provider": self.provider.value,
                },
            )
        except Exception:
            logger.exception("Failed to normalize mobile money transaction: %s", raw)
            return None

    @staticmethod
    def _parse_timestamp(value: Any) -> datetime:
        """Best-effort timestamp parsing from multiple provider formats."""
        if isinstance(value, datetime):
            return value
        value = str(value)
        for fmt in (
            "%Y-%m-%dT%H:%M:%S.%fZ",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S",
            "%Y%m%d%H%M%S",  # M-Pesa compact format
            "%Y-%m-%d %H:%M:%S",
        ):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        raise ValueError(f"Unable to parse timestamp: {value}")
