"""
Telecom adapter for normalizing airtime purchases, call patterns, and SMS data.

Designed for African MNOs (MTN, Safaricom, Airtel, etc.) that expose usage
records via partner APIs. Data is normalized to "usage" or "purchase" categories.
"""

import hashlib
import hmac
import json
import logging
from datetime import datetime
from typing import Any

from .base import BaseAdapter, DataCategory, NormalizedDataPoint, AdapterError

logger = logging.getLogger(__name__)


class TelecomAdapter(BaseAdapter):
    """
    Adapter for telecom / MNO partner APIs.

    Ingests three record types:

    1. **Airtime purchases** — prepaid top-ups (category: ``purchase``).
    2. **Call records** — voice call metadata (category: ``usage``).
    3. **SMS records** — outgoing/incoming message metadata (category: ``usage``).
    """

    ADAPTER_NAME = "telecom"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        webhook_secret: str = "",
        page_size: int = 200,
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
            data = await self._request("POST", "/auth/token", json_body={"api_key": self.api_key})
            token = data.get("access_token")
            if token:
                logger.info("TelecomAdapter authenticated successfully.")
                return True
            return False
        except AdapterError as exc:
            logger.error("TelecomAdapter authentication failed: %s", exc)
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
        Fetch airtime, call, and SMS records in parallel-style (sequential
        requests per record type) and return unified NormalizedDataPoints.
        """
        all_points: list[NormalizedDataPoint] = []

        all_points.extend(
            await self._fetch_airtime(external_subject_id, start_date, end_date)
        )
        all_points.extend(
            await self._fetch_calls(external_subject_id, start_date, end_date)
        )
        all_points.extend(
            await self._fetch_sms(external_subject_id, start_date, end_date)
        )

        logger.info(
            "TelecomAdapter fetched %d data points for %s.",
            len(all_points),
            external_subject_id,
        )
        return all_points

    # ------------------------------------------------------------------
    # Airtime purchases
    # ------------------------------------------------------------------

    async def _fetch_airtime(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params = {
            "msisdn": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "limit": self.page_size,
        }
        points: list[NormalizedDataPoint] = []
        offset = 0

        while True:
            params["offset"] = offset
            try:
                data = await self._request("GET", "/api/v1/airtime/purchases", params=params)
            except AdapterError:
                logger.exception("Failed to fetch airtime records for %s", subject)
                break

            records: list[dict] = data.get("purchases") or []
            for rec in records:
                point = self._normalize_airtime(rec, subject)
                if point:
                    points.append(point)

            if len(records) < self.page_size:
                break
            offset += self.page_size

        return points

    def _normalize_airtime(self, raw: dict, subject: str) -> NormalizedDataPoint | None:
        try:
            return NormalizedDataPoint(
                source_type="telecom:airtime",
                external_subject_id=subject,
                timestamp=self._parse_ts(raw.get("timestamp") or raw.get("purchase_date")),
                category=DataCategory.PURCHASE,
                amount=float(raw.get("amount", 0)),
                currency=raw.get("currency", ""),
                metadata={
                    "purchase_id": raw.get("id", ""),
                    "channel": raw.get("channel", ""),
                    "bundle_type": raw.get("bundle_type", "airtime"),
                    "frequency_hint": raw.get("frequency"),
                },
            )
        except Exception:
            logger.exception("Failed to normalize airtime record: %s", raw)
            return None

    # ------------------------------------------------------------------
    # Call records
    # ------------------------------------------------------------------

    async def _fetch_calls(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params = {
            "msisdn": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "limit": self.page_size,
        }
        points: list[NormalizedDataPoint] = []
        offset = 0

        while True:
            params["offset"] = offset
            try:
                data = await self._request("GET", "/api/v1/cdr/calls", params=params)
            except AdapterError:
                logger.exception("Failed to fetch call records for %s", subject)
                break

            records: list[dict] = data.get("calls") or []
            for rec in records:
                point = self._normalize_call(rec, subject)
                if point:
                    points.append(point)

            if len(records) < self.page_size:
                break
            offset += self.page_size

        return points

    def _normalize_call(self, raw: dict, subject: str) -> NormalizedDataPoint | None:
        try:
            duration = int(raw.get("duration_seconds", 0))
            return NormalizedDataPoint(
                source_type="telecom:call",
                external_subject_id=subject,
                timestamp=self._parse_ts(raw.get("start_time") or raw.get("timestamp")),
                category=DataCategory.USAGE,
                amount=float(duration),
                currency=None,
                metadata={
                    "call_id": raw.get("id", ""),
                    "direction": raw.get("direction", ""),  # inbound / outbound
                    "duration_seconds": duration,
                    "other_party": raw.get("other_msisdn", ""),
                    "call_type": raw.get("call_type", "voice"),  # voice / video
                    "unique_contact": raw.get("other_msisdn", ""),
                },
            )
        except Exception:
            logger.exception("Failed to normalize call record: %s", raw)
            return None

    # ------------------------------------------------------------------
    # SMS records
    # ------------------------------------------------------------------

    async def _fetch_sms(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params = {
            "msisdn": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "limit": self.page_size,
        }
        points: list[NormalizedDataPoint] = []
        offset = 0

        while True:
            params["offset"] = offset
            try:
                data = await self._request("GET", "/api/v1/cdr/sms", params=params)
            except AdapterError:
                logger.exception("Failed to fetch SMS records for %s", subject)
                break

            records: list[dict] = data.get("messages") or []
            for rec in records:
                point = self._normalize_sms(rec, subject)
                if point:
                    points.append(point)

            if len(records) < self.page_size:
                break
            offset += self.page_size

        return points

    def _normalize_sms(self, raw: dict, subject: str) -> NormalizedDataPoint | None:
        try:
            return NormalizedDataPoint(
                source_type="telecom:sms",
                external_subject_id=subject,
                timestamp=self._parse_ts(raw.get("timestamp") or raw.get("sent_at")),
                category=DataCategory.USAGE,
                amount=None,
                currency=None,
                metadata={
                    "message_id": raw.get("id", ""),
                    "direction": raw.get("direction", ""),
                    "other_party": raw.get("other_msisdn", ""),
                    "message_type": raw.get("type", "sms"),  # sms / mms
                },
            )
        except Exception:
            logger.exception("Failed to normalize SMS record: %s", raw)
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
        ):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        raise ValueError(f"Unable to parse timestamp: {value}")
