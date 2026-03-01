"""
Behavioral data adapter for device fingerprints, app usage, and location signals.

Ingests data from device-intelligence or analytics partners and normalizes it
into "usage" category data points.  These signals help assess digital
engagement patterns that correlate with creditworthiness.
"""

import hashlib
import hmac
import json
import logging
from datetime import datetime
from typing import Any

from .base import BaseAdapter, DataCategory, NormalizedDataPoint, AdapterError

logger = logging.getLogger(__name__)


class BehavioralAdapter(BaseAdapter):
    """
    Adapter for behavioral / device-intelligence partner APIs.

    Ingests four signal types:

    1. **Device info** — OS, model, screen size, language.
    2. **App usage** — daily hours by app category.
    3. **Location consistency** — how stable the user's primary location is.
    4. **Active days** — number of days the device was active in a period.
    """

    ADAPTER_NAME = "behavioral"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        webhook_secret: str = "",
        **kwargs: Any,
    ):
        super().__init__(api_key=api_key, base_url=base_url, **kwargs)
        self.webhook_secret = webhook_secret

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    async def authenticate(self) -> bool:
        try:
            data = await self._request(
                "POST",
                "/api/v1/auth",
                json_body={"api_key": self.api_key},
            )
            return bool(data.get("access_token"))
        except AdapterError as exc:
            logger.error("BehavioralAdapter authentication failed: %s", exc)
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
            await self._fetch_device_info(external_subject_id, start_date, end_date)
        )
        all_points.extend(
            await self._fetch_app_usage(external_subject_id, start_date, end_date)
        )
        all_points.extend(
            await self._fetch_location(external_subject_id, start_date, end_date)
        )
        all_points.extend(
            await self._fetch_active_days(external_subject_id, start_date, end_date)
        )

        logger.info(
            "BehavioralAdapter fetched %d data points for %s.",
            len(all_points),
            external_subject_id,
        )
        return all_points

    # ------------------------------------------------------------------
    # Device info
    # ------------------------------------------------------------------

    async def _fetch_device_info(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params = {
            "device_id": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
        }
        try:
            data = await self._request("GET", "/api/v1/devices", params=params)
        except AdapterError:
            logger.exception("Failed to fetch device info for %s", subject)
            return []

        records: list[dict] = data.get("devices") or ([data] if "device_id" in data else [])
        points: list[NormalizedDataPoint] = []

        for rec in records:
            try:
                points.append(
                    NormalizedDataPoint(
                        source_type="behavioral:device",
                        external_subject_id=subject,
                        timestamp=self._parse_ts(rec.get("last_seen") or rec.get("timestamp")),
                        category=DataCategory.USAGE,
                        amount=None,
                        currency=None,
                        metadata={
                            "device_id": rec.get("device_id") or rec.get("id") or "",
                            "os": rec.get("os") or rec.get("platform") or "",
                            "os_version": rec.get("os_version") or "",
                            "device_model": rec.get("model") or rec.get("device_model") or "",
                            "manufacturer": rec.get("manufacturer") or "",
                            "screen_resolution": rec.get("screen_resolution") or "",
                            "language": rec.get("language") or rec.get("locale") or "",
                            "is_rooted": rec.get("is_rooted", False),
                            "app_version": rec.get("app_version") or "",
                        },
                    )
                )
            except Exception:
                logger.exception("Failed to normalize device record: %s", rec)

        return points

    # ------------------------------------------------------------------
    # App usage
    # ------------------------------------------------------------------

    async def _fetch_app_usage(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params = {
            "device_id": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
        }
        try:
            data = await self._request("GET", "/api/v1/app-usage", params=params)
        except AdapterError:
            logger.exception("Failed to fetch app usage for %s", subject)
            return []

        records: list[dict] = data.get("usage") or data.get("sessions") or []
        points: list[NormalizedDataPoint] = []

        for rec in records:
            try:
                hours = float(rec.get("usage_hours") or rec.get("duration_hours") or 0)
                points.append(
                    NormalizedDataPoint(
                        source_type="behavioral:app_usage",
                        external_subject_id=subject,
                        timestamp=self._parse_ts(rec.get("date") or rec.get("timestamp")),
                        category=DataCategory.USAGE,
                        amount=hours,
                        currency=None,
                        metadata={
                            "app_category": rec.get("category") or rec.get("app_category") or "",
                            "app_name": rec.get("app_name") or "",
                            "usage_hours": hours,
                            "session_count": int(rec.get("session_count", 0)),
                            "foreground_minutes": float(rec.get("foreground_minutes", 0)),
                        },
                    )
                )
            except Exception:
                logger.exception("Failed to normalize app usage record: %s", rec)

        return points

    # ------------------------------------------------------------------
    # Location consistency
    # ------------------------------------------------------------------

    async def _fetch_location(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params = {
            "device_id": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
        }
        try:
            data = await self._request("GET", "/api/v1/location-summary", params=params)
        except AdapterError:
            logger.exception("Failed to fetch location data for %s", subject)
            return []

        records: list[dict] = data.get("summaries") or ([data] if "consistency_score" in data else [])
        points: list[NormalizedDataPoint] = []

        for rec in records:
            try:
                consistency = float(rec.get("consistency_score") or rec.get("location_stability") or 0)
                points.append(
                    NormalizedDataPoint(
                        source_type="behavioral:location",
                        external_subject_id=subject,
                        timestamp=self._parse_ts(rec.get("period_end") or rec.get("timestamp")),
                        category=DataCategory.USAGE,
                        amount=consistency,  # 0.0 – 1.0 stability score
                        currency=None,
                        metadata={
                            "consistency_score": consistency,
                            "primary_region": rec.get("primary_region") or rec.get("primary_city") or "",
                            "unique_locations": int(rec.get("unique_locations", 0)),
                            "home_location_detected": rec.get("home_detected", False),
                            "work_location_detected": rec.get("work_detected", False),
                            "period_days": int(rec.get("period_days", 0)),
                        },
                    )
                )
            except Exception:
                logger.exception("Failed to normalize location record: %s", rec)

        return points

    # ------------------------------------------------------------------
    # Active days
    # ------------------------------------------------------------------

    async def _fetch_active_days(
        self,
        subject: str,
        start: datetime,
        end: datetime,
    ) -> list[NormalizedDataPoint]:
        params = {
            "device_id": subject,
            "from": start.isoformat(),
            "to": end.isoformat(),
        }
        try:
            data = await self._request("GET", "/api/v1/activity-summary", params=params)
        except AdapterError:
            logger.exception("Failed to fetch active days for %s", subject)
            return []

        records: list[dict] = data.get("summaries") or ([data] if "active_days" in data else [])
        points: list[NormalizedDataPoint] = []

        for rec in records:
            try:
                active_days = int(rec.get("active_days") or 0)
                total_days = int(rec.get("total_days") or rec.get("period_days") or 1)
                activity_ratio = active_days / max(total_days, 1)

                points.append(
                    NormalizedDataPoint(
                        source_type="behavioral:active_days",
                        external_subject_id=subject,
                        timestamp=self._parse_ts(rec.get("period_end") or rec.get("timestamp")),
                        category=DataCategory.USAGE,
                        amount=float(active_days),
                        currency=None,
                        metadata={
                            "active_days": active_days,
                            "total_days": total_days,
                            "activity_ratio": round(activity_ratio, 4),
                            "avg_daily_sessions": float(rec.get("avg_daily_sessions", 0)),
                            "avg_daily_hours": float(rec.get("avg_daily_hours", 0)),
                            "period_start": start.isoformat(),
                            "period_end": end.isoformat(),
                        },
                    )
                )
            except Exception:
                logger.exception("Failed to normalize active days record: %s", rec)

        return points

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
