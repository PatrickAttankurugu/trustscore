"""
Base adapter abstract class for all data integration adapters.

Defines the NormalizedDataPoint schema and the BaseAdapter interface that
all provider-specific adapters must implement.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Any

import httpx
from pydantic import BaseModel, Field
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)


class DataCategory(str, Enum):
    """Categories that normalized data points can belong to."""

    PAYMENT = "payment"
    TRANSFER = "transfer"
    PURCHASE = "purchase"
    USAGE = "usage"


class NormalizedDataPoint(BaseModel):
    """
    Universal schema for data coming from any integration partner.

    Every adapter must map its raw API response into one or more of these
    data points so that downstream scoring logic never needs to know the
    original provider format.
    """

    source_type: str = Field(
        ..., description="Identifier for the adapter that produced this point, e.g. 'mobile_money', 'telecom'."
    )
    external_subject_id: str = Field(
        ..., description="The subject identifier in the external system (phone number, account ID, etc.)."
    )
    timestamp: datetime = Field(
        ..., description="When the event occurred in the source system."
    )
    category: DataCategory = Field(
        ..., description="High-level classification of the data point."
    )
    amount: float | None = Field(
        default=None, description="Monetary or numeric value, if applicable."
    )
    currency: str | None = Field(
        default=None, description="ISO 4217 currency code when amount is monetary."
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Adapter-specific extra fields that don't fit into the standard schema.",
    )


class AdapterError(Exception):
    """Raised when an adapter encounters an unrecoverable error."""

    def __init__(self, adapter_name: str, message: str, status_code: int | None = None):
        self.adapter_name = adapter_name
        self.status_code = status_code
        super().__init__(f"[{adapter_name}] {message} (HTTP {status_code})" if status_code else f"[{adapter_name}] {message}")


class CircuitBreakerOpen(AdapterError):
    """Raised when the circuit breaker is open and calls are being rejected."""

    pass


class CircuitBreaker:
    """
    Simple circuit breaker that tracks consecutive failures.

    States:
    - CLOSED   : requests flow through normally.
    - OPEN     : requests are immediately rejected.
    - HALF_OPEN: a single probe request is allowed through.
    """

    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 60.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._failure_count: int = 0
        self._last_failure_time: datetime | None = None
        self._state: str = "CLOSED"

    @property
    def state(self) -> str:
        if self._state == "OPEN" and self._last_failure_time:
            elapsed = (datetime.utcnow() - self._last_failure_time).total_seconds()
            if elapsed >= self.recovery_timeout:
                self._state = "HALF_OPEN"
        return self._state

    def record_success(self) -> None:
        self._failure_count = 0
        self._state = "CLOSED"

    def record_failure(self) -> None:
        self._failure_count += 1
        self._last_failure_time = datetime.utcnow()
        if self._failure_count >= self.failure_threshold:
            self._state = "OPEN"

    def allow_request(self) -> bool:
        state = self.state
        if state == "CLOSED":
            return True
        if state == "HALF_OPEN":
            return True
        return False


class BaseAdapter(ABC):
    """
    Abstract base class that every integration adapter must extend.

    Provides:
    - An httpx.AsyncClient with sensible defaults.
    - A circuit breaker that trips after repeated failures.
    - A tenacity-decorated _request helper for automatic retries.
    """

    ADAPTER_NAME: str = "base"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        timeout: float = 30.0,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout,
        )
        self._client: httpx.AsyncClient | None = None

    # ------------------------------------------------------------------
    # HTTP client lifecycle
    # ------------------------------------------------------------------

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                headers=self._default_headers(),
            )
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    def _default_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    # ------------------------------------------------------------------
    # Retrying HTTP helper
    # ------------------------------------------------------------------

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
        reraise=True,
    )
    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Make an HTTP request through the circuit breaker with automatic retries.
        """
        if not self.circuit_breaker.allow_request():
            raise CircuitBreakerOpen(
                adapter_name=self.ADAPTER_NAME,
                message="Circuit breaker is OPEN — calls are being rejected.",
            )

        client = await self._get_client()
        try:
            response = await client.request(
                method,
                path,
                params=params,
                json=json_body,
            )
            response.raise_for_status()
            self.circuit_breaker.record_success()
            return response.json()
        except httpx.HTTPStatusError as exc:
            self.circuit_breaker.record_failure()
            raise AdapterError(
                adapter_name=self.ADAPTER_NAME,
                message=str(exc),
                status_code=exc.response.status_code,
            ) from exc
        except (httpx.TransportError, httpx.TimeoutException):
            self.circuit_breaker.record_failure()
            raise

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    async def authenticate(self) -> bool:
        """Verify that the configured credentials are valid."""
        ...

    @abstractmethod
    async def fetch_data(
        self,
        external_subject_id: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[NormalizedDataPoint]:
        """Retrieve and normalize data for a given subject and time range."""
        ...

    @abstractmethod
    async def validate_webhook(self, payload: dict, signature: str) -> bool:
        """Verify that an incoming webhook payload is authentic."""
        ...
