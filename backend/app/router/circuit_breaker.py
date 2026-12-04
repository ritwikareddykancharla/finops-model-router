"""Per-provider circuit breaker & exponential backoff for 429/529 burst resilience."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Literal

from app.config import ProviderName, settings


@dataclass
class CircuitState:
    state: Literal["closed", "open", "half_open"] = "closed"
    consecutive_failures: int = 0
    opened_at: float | None = None
    total_trips: int = 0


class CircuitBreakerRegistry:
    """Manages independent circuit breakers per cloud LLM provider."""

    def __init__(
        self,
        failure_threshold: int | None = None,
        recovery_seconds: float | None = None,
    ) -> None:
        self.failure_threshold = (
            failure_threshold
            if failure_threshold is not None
            else settings.circuit_breaker_failure_threshold
        )
        self.recovery_seconds = (
            recovery_seconds
            if recovery_seconds is not None
            else settings.circuit_breaker_recovery_seconds
        )
        self._circuits: dict[ProviderName, CircuitState] = {
            prov: CircuitState() for prov in ProviderName
        }

    def can_attempt(self, provider: ProviderName) -> bool:
        circuit = self._circuits[provider]
        if circuit.state == "closed":
            return True
        if circuit.state == "open":
            if circuit.opened_at is not None and (
                time.monotonic() - circuit.opened_at >= self.recovery_seconds
            ):
                circuit.state = "half_open"
                return True
            return False
        # half_open allows a probe request
        return True

    def record_success(self, provider: ProviderName) -> None:
        circuit = self._circuits[provider]
        circuit.state = "closed"
        circuit.consecutive_failures = 0
        circuit.opened_at = None

    def record_failure(self, provider: ProviderName) -> bool:
        """Record a 429/529 or transient failure; return True if this tripped the circuit open."""
        circuit = self._circuits[provider]
        circuit.consecutive_failures += 1
        if circuit.state == "half_open" or circuit.consecutive_failures >= self.failure_threshold:
            already_open = circuit.state == "open"
            circuit.state = "open"
            circuit.opened_at = time.monotonic()
            if not already_open:
                circuit.total_trips += 1
                return True
        return False

    def get_state(self, provider: ProviderName) -> CircuitState:
        # Refresh open -> half_open transition lazily
        self.can_attempt(provider)
        return self._circuits[provider]

    def reset(self, provider: ProviderName | None = None) -> None:
        if provider is None:
            for prov in ProviderName:
                self._circuits[prov] = CircuitState()
        else:
            self._circuits[provider] = CircuitState()


def compute_backoff_ms(attempt: int, base_ms: float | None = None) -> float:
    """Deterministic decorrelated exponential backoff (fast in simulation, bounded in prod)."""
    base = base_ms if base_ms is not None else settings.base_backoff_ms
    # Deterministic jitter factor avoids thundering herd while keeping tests/benchmarks reproducible
    jitter_multiplier = 1.0 + ((attempt * 37) % 25) / 100.0
    return round(min(2000.0, base * (2 ** max(0, attempt - 1)) * jitter_multiplier), 2)
