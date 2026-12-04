"""Unified async provider interface and standardized error contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.config import ModelSpec, ModelTier, ProviderName, StepCategory


class ProviderError(Exception):
    """Base error raised by LLM provider adapters."""

    def __init__(
        self,
        provider: ProviderName,
        message: str,
        status_code: int = 500,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


class RateLimitError(ProviderError):
    """Raised on HTTP 429 Too Many Requests or HTTP 529 Service Overloaded."""

    def __init__(
        self,
        provider: ProviderName,
        message: str = "Rate limit / capacity burst exceeded",
        status_code: int = 429,
        retry_after_ms: float | None = None,
    ) -> None:
        super().__init__(provider=provider, message=message, status_code=status_code, retryable=True)
        self.retry_after_ms = retry_after_ms


@dataclass
class ProviderRequest:
    prompt: str
    tier: ModelTier
    category: StepCategory
    complexity_band: str  # "low" | "medium" | "high"
    expected_output_tokens: int = 320
    max_tokens: int = 1024
    temperature: float = 0.2
    workflow_id: str = "wf-default"
    step_id: str = "step-1"
    ground_truth_keywords: list[str] = field(default_factory=list)


@dataclass
class ProviderResponse:
    provider: ProviderName
    model_id: str
    model_display_name: str
    tier: ModelTier
    output_text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    cost_usd: float
    quality_score: float
    simulated: bool


class BaseProvider(ABC):
    """Abstract base class implemented by all cloud and simulated LLM providers."""

    provider_name: ProviderName

    def __init__(self, fast_spec: ModelSpec, frontier_spec: ModelSpec) -> None:
        self._specs: dict[ModelTier, ModelSpec] = {
            ModelTier.FAST: fast_spec,
            ModelTier.FRONTIER: frontier_spec,
        }
        self.total_requests: int = 0
        self.total_429_errors: int = 0
        self.last_error: str | None = None

    def get_model_spec(self, tier: ModelTier) -> ModelSpec:
        return self._specs[tier]

    @property
    @abstractmethod
    def is_live_configured(self) -> bool:
        """Return True when real cloud credentials are configured and simulation is off."""

    @abstractmethod
    async def invoke(self, request: ProviderRequest) -> ProviderResponse:
        """Execute an asynchronous model completion call."""
