"""
E-Commerce adapter for normalizing order, return, and purchase data.

Designed for African e-commerce platforms (Jumia, Takealot, Konga, etc.)
that expose order history via partner APIs. Data is normalized to "purchase"
category data points.
"""

import hashlib
import hmac
import json
import logging
from datetime import datetime
from typing import Any

from .base import BaseAdapter, DataCategory, NormalizedDataPoint, AdapterError

logger = logging.getLogger(__name__)


class ECommerceAdapter(BaseAdapter):
    """
    Adapter for e-commerce partner APIs.

    Ingests two record types:

    1. **Orders** — completed purchases (category: ``purchase``).
    2. **Returns** — refund/return records stored as negative-amount
       purchase points with ``is_return=True`` in metadata.
    """

    ADAPTER_NAME = "ecommerce"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        webhook_secret: str = "",
        page_size: int = 50,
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
            data = await self._request(
                "POST",
                "/api/v1/auth/token",
                json_body={"api_key": self.api_key},
            )
            return bool(data.get("access_token"))
        except AdapterError as exc:
            logger.error("ECommerceAdapter authentication failed: %s", exc)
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
        all_points: list[NormalizedDataPoint] = []

        all_points.extend(
            await self._fetch_orders(external_subject_id, start_date, end_date)
        )
        all_points.extend(
            await self._fetch_returns(external_subject_id, start_date, end_date)
        )

        logger.info(
            "ECommerceAdapter fetched %d data points for %s.",
            len(all_points),
            external_subject_id,
        )
        return all_points

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    async def _fetch_orders(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params: dict[str, Any] = {
            "customer_id": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "limit": self.page_size,
            "status": "completed",
        }
        points: list[NormalizedDataPoint] = []
        cursor: str | None = None

        while True:
            if cursor:
                params["cursor"] = cursor
            try:
                data = await self._request("GET", "/api/v1/orders", params=params)
            except AdapterError:
                logger.exception("Failed to fetch orders for %s", subject)
                break

            records: list[dict] = data.get("orders") or data.get("data") or []
            for rec in records:
                point = self._normalize_order(rec, subject)
                if point:
                    points.append(point)

            cursor = data.get("next_cursor") or data.get("next_page")
            if not cursor or not records:
                break

        return points

    def _normalize_order(self, raw: dict, subject: str) -> NormalizedDataPoint | None:
        try:
            items: list[dict] = raw.get("items") or raw.get("line_items") or []
            product_categories = list({
                item.get("category") or item.get("product_category") or "unknown"
                for item in items
            })
            item_count = sum(int(item.get("quantity", 1)) for item in items)

            amount = float(raw.get("total") or raw.get("order_total") or raw.get("amount") or 0)

            return NormalizedDataPoint(
                source_type="ecommerce:order",
                external_subject_id=subject,
                timestamp=self._parse_ts(
                    raw.get("created_at") or raw.get("order_date") or raw.get("timestamp")
                ),
                category=DataCategory.PURCHASE,
                amount=amount,
                currency=raw.get("currency") or raw.get("currency_code") or "",
                metadata={
                    "order_id": raw.get("id") or raw.get("order_id") or "",
                    "status": raw.get("status") or "completed",
                    "product_categories": product_categories,
                    "item_count": item_count,
                    "payment_method": raw.get("payment_method") or "",
                    "shipping_address_city": (raw.get("shipping_address") or {}).get("city", ""),
                    "is_return": False,
                },
            )
        except Exception:
            logger.exception("Failed to normalize order: %s", raw)
            return None

    # ------------------------------------------------------------------
    # Returns / Refunds
    # ------------------------------------------------------------------

    async def _fetch_returns(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params: dict[str, Any] = {
            "customer_id": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "limit": self.page_size,
        }
        points: list[NormalizedDataPoint] = []
        cursor: str | None = None

        while True:
            if cursor:
                params["cursor"] = cursor
            try:
                data = await self._request("GET", "/api/v1/returns", params=params)
            except AdapterError:
                logger.exception("Failed to fetch returns for %s", subject)
                break

            records: list[dict] = data.get("returns") or data.get("data") or []
            for rec in records:
                point = self._normalize_return(rec, subject)
                if point:
                    points.append(point)

            cursor = data.get("next_cursor") or data.get("next_page")
            if not cursor or not records:
                break

        return points

    def _normalize_return(self, raw: dict, subject: str) -> NormalizedDataPoint | None:
        try:
            refund_amount = float(raw.get("refund_amount") or raw.get("amount") or 0)
            product_category = raw.get("product_category") or raw.get("category") or "unknown"

            return NormalizedDataPoint(
                source_type="ecommerce:return",
                external_subject_id=subject,
                timestamp=self._parse_ts(
                    raw.get("returned_at") or raw.get("created_at") or raw.get("timestamp")
                ),
                category=DataCategory.PURCHASE,
                amount=-abs(refund_amount),  # negative to signal refund
                currency=raw.get("currency") or raw.get("currency_code") or "",
                metadata={
                    "return_id": raw.get("id") or raw.get("return_id") or "",
                    "order_id": raw.get("order_id") or "",
                    "reason": raw.get("reason") or raw.get("return_reason") or "",
                    "product_category": product_category,
                    "status": raw.get("status") or "completed",
                    "is_return": True,
                },
            )
        except Exception:
            logger.exception("Failed to normalize return: %s", raw)
            return None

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
