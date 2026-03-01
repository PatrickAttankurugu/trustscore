"""
Utility payment adapter for electricity, water, and internet bill providers.

Normalizes payment records into the "payment" category with on-time flags
that are valuable signals for creditworthiness scoring.
"""

import hashlib
import hmac
import json
import logging
from datetime import datetime
from typing import Any

from .base import BaseAdapter, DataCategory, NormalizedDataPoint, AdapterError

logger = logging.getLogger(__name__)


class ServiceType(str):
    ELECTRICITY = "electricity"
    WATER = "water"
    INTERNET = "internet"


class UtilityAdapter(BaseAdapter):
    """
    Adapter for utility payment providers.

    Ingests bill payment history for electricity, water, and internet
    services.  Every record is emitted as a ``payment`` category data point
    with an ``on_time`` flag in metadata.
    """

    ADAPTER_NAME = "utility"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        webhook_secret: str = "",
        page_size: int = 100,
        **kwargs: Any,
    ):
        super().__init__(api_key=api_key, base_url=base_url, **kwargs)
        self.webhook_secret = webhook_secret
        self.page_size = page_size

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    async def authenticate(self) -> bool:
        try:
            data = await self._request("POST", "/api/auth", json_body={"api_key": self.api_key})
            return bool(data.get("access_token"))
        except AdapterError as exc:
            logger.error("UtilityAdapter authentication failed: %s", exc)
            return False

    # ------------------------------------------------------------------
    # Data fetching
    # ------------------------------------------------------------------

    async def fetch_data(
        self,
        external_subject_id: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[NormalizedDataPoint]:
        """
        Fetch utility payment records for the given customer account.

        Iterates through paginated results until no more records are returned.
        """
        params: dict[str, Any] = {
            "customer_id": external_subject_id,
            "from_date": start_date.isoformat(),
            "to_date": end_date.isoformat(),
            "limit": self.page_size,
        }
        all_points: list[NormalizedDataPoint] = []
        page = 1

        while True:
            params["page"] = page
            try:
                data = await self._request("GET", "/api/v1/payments", params=params)
            except AdapterError:
                logger.exception("Failed to fetch utility payments for %s", external_subject_id)
                break

            records: list[dict] = data.get("payments") or data.get("records") or []
            for rec in records:
                point = self._normalize(rec, external_subject_id)
                if point:
                    all_points.append(point)

            total_pages = data.get("total_pages", 1)
            if page >= total_pages or not records:
                break
            page += 1

        logger.info(
            "UtilityAdapter fetched %d data points for %s.",
            len(all_points),
            external_subject_id,
        )
        return all_points

    # ------------------------------------------------------------------
    # Normalization
    # ------------------------------------------------------------------

    def _normalize(self, raw: dict, subject: str) -> NormalizedDataPoint | None:
        try:
            service_type = self._map_service_type(
                raw.get("service_type") or raw.get("utility_type") or "unknown"
            )

            payment_date = self._parse_ts(
                raw.get("payment_date") or raw.get("paid_at") or raw.get("timestamp")
            )

            due_date_raw = raw.get("due_date") or raw.get("bill_due_date")
            due_date = self._parse_ts(due_date_raw) if due_date_raw else None

            on_time: bool | None = None
            if due_date is not None:
                on_time = payment_date <= due_date

            # Some providers supply an explicit flag.
            if "on_time" in raw:
                on_time = bool(raw["on_time"])

            amount = float(raw.get("amount") or raw.get("bill_amount") or 0)

            return NormalizedDataPoint(
                source_type="utility",
                external_subject_id=subject,
                timestamp=payment_date,
                category=DataCategory.PAYMENT,
                amount=amount,
                currency=raw.get("currency") or raw.get("currency_code") or "",
                metadata={
                    "payment_id": raw.get("id") or raw.get("payment_id") or "",
                    "service_type": service_type,
                    "on_time": on_time,
                    "due_date": due_date.isoformat() if due_date else None,
                    "account_number": raw.get("account_number") or raw.get("meter_number") or "",
                    "provider_name": raw.get("provider") or raw.get("utility_provider") or "",
                    "bill_period": raw.get("billing_period") or "",
                    "payment_method": raw.get("payment_method") or "",
                },
            )
        except Exception:
            logger.exception("Failed to normalize utility payment: %s", raw)
            return None

    @staticmethod
    def _map_service_type(raw_type: str) -> str:
        """Map vendor-specific service type strings to canonical values."""
        raw_lower = raw_type.lower().strip()
        if raw_lower in ("electricity", "electric", "power", "prepaid_electricity", "postpaid_electricity"):
            return ServiceType.ELECTRICITY
        if raw_lower in ("water", "water_supply"):
            return ServiceType.WATER
        if raw_lower in ("internet", "broadband", "fiber", "wifi", "isp"):
            return ServiceType.INTERNET
        return raw_lower

    # ------------------------------------------------------------------
    # Webhook validation
    # ------------------------------------------------------------------

    async def validate_webhook(self, payload: dict, signature: str) -> bool:
        if not self.webhook_secret:
            logger.warning("Webhook secret not configured — rejecting payload.")
            return False

        body_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        expected = hmac.new(
            self.webhook_secret.encode(),
            body_bytes,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_ts(value: Any) -> datetime:
        if isinstance(value, datetime):
            return value
        if value is None:
            return datetime.utcnow()
        value = str(value)
        for fmt in (
            "%Y-%m-%dT%H:%M:%S.%fZ",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
        ):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        raise ValueError(f"Unable to parse timestamp: {value}")
