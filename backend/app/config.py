"""Configuration, provider pricing catalog, and routing policies."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class ProviderName(str, Enum):
    BEDROCK = "bedrock"
    VERTEX = "vertex"
    OPENAI = "openai"


class ModelTier(str, Enum):
    FAST = "fast"
    FRONTIER = "frontier"


class StepCategory(str, Enum):
    EXTRACTION = "extraction"
    FORMATTING = "formatting"
    INTENT_TRIAGE = "intent_triage"
    MULTI_STEP_REASONING = "multi_step_reasoning"
    POLICY_SYNTHESIS = "policy_synthesis"


@dataclass(frozen=True)
class ModelSpec:
    provider: ProviderName
    model_id: str
    display_name: str
    tier: ModelTier
    input_cost_per_1m: float
    output_cost_per_1m: float
    p50_latency_ms: float
    latency_std_ms: float
    accuracy_by_complexity: dict[str, float]  # low, medium, high
    max_context_tokens: int = 128_000

    def estimate_cost_usd(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (
            (prompt_tokens / 1_000_000.0) * self.input_cost_per_1m
            + (completion_tokens / 1_000_000.0) * self.output_cost_per_1m
        )


MODEL_CATALOG: dict[tuple[ProviderName, ModelTier], ModelSpec] = {
    (ProviderName.BEDROCK, ModelTier.FRONTIER): ModelSpec(
        provider=ProviderName.BEDROCK,
        model_id="anthropic.claude-3-7-sonnet-20250219-v1:0",
        display_name="Claude 3.7 Sonnet (Bedrock)",
        tier=ModelTier.FRONTIER,
        input_cost_per_1m=3.00,
        output_cost_per_1m=15.00,
        p50_latency_ms=1260.0,
        latency_std_ms=260.0,
        accuracy_by_complexity={"low": 0.97, "medium": 0.95, "high": 0.94},
        max_context_tokens=200_000,
    ),
    (ProviderName.BEDROCK, ModelTier.FAST): ModelSpec(
        provider=ProviderName.BEDROCK,
        model_id="anthropic.claude-3-5-haiku-20241022-v1:0",
        display_name="Claude 3.5 Haiku (Bedrock)",
        tier=ModelTier.FAST,
        input_cost_per_1m=0.80,
        output_cost_per_1m=4.00,
        p50_latency_ms=390.0,
        latency_std_ms=80.0,
        accuracy_by_complexity={"low": 0.95, "medium": 0.89, "high": 0.74},
        max_context_tokens=200_000,
    ),
    (ProviderName.VERTEX, ModelTier.FRONTIER): ModelSpec(
        provider=ProviderName.VERTEX,
        model_id="gemini-2.5-pro",
        display_name="Gemini 2.5 Pro (Vertex AI)",
        tier=ModelTier.FRONTIER,
        input_cost_per_1m=2.50,
        output_cost_per_1m=10.00,
        p50_latency_ms=1140.0,
        latency_std_ms=230.0,
        accuracy_by_complexity={"low": 0.96, "medium": 0.94, "high": 0.93},
        max_context_tokens=1_000_000,
    ),
    (ProviderName.VERTEX, ModelTier.FAST): ModelSpec(
        provider=ProviderName.VERTEX,
        model_id="gemini-2.5-flash",
        display_name="Gemini 2.5 Flash (Vertex AI)",
        tier=ModelTier.FAST,
        input_cost_per_1m=0.15,
        output_cost_per_1m=0.60,
        p50_latency_ms=285.0,
        latency_std_ms=60.0,
        accuracy_by_complexity={"low": 0.95, "medium": 0.90, "high": 0.75},
        max_context_tokens=1_000_000,
    ),
    (ProviderName.OPENAI, ModelTier.FRONTIER): ModelSpec(
        provider=ProviderName.OPENAI,
        model_id="gpt-4o",
        display_name="GPT-4o (OpenAI / vLLM)",
        tier=ModelTier.FRONTIER,
        input_cost_per_1m=2.50,
        output_cost_per_1m=10.00,
        p50_latency_ms=1090.0,
        latency_std_ms=220.0,
        accuracy_by_complexity={"low": 0.96, "medium": 0.93, "high": 0.92},
        max_context_tokens=128_000,
    ),
    (ProviderName.OPENAI, ModelTier.FAST): ModelSpec(
        provider=ProviderName.OPENAI,
        model_id="gpt-4o-mini",
        display_name="GPT-4o-mini (OpenAI / vLLM)",
        tier=ModelTier.FAST,
        input_cost_per_1m=0.15,
        output_cost_per_1m=0.60,
        p50_latency_ms=310.0,
        latency_std_ms=68.0,
        accuracy_by_complexity={"low": 0.94, "medium": 0.88, "high": 0.72},
        max_context_tokens=128_000,
    ),
}

# Default ordered provider preferences by tier for FinOps cost-efficiency & quality
DEFAULT_TIER_PROVIDER_ORDER: dict[ModelTier, list[ProviderName]] = {
    ModelTier.FAST: [ProviderName.VERTEX, ProviderName.OPENAI, ProviderName.BEDROCK],
    ModelTier.FRONTIER: [ProviderName.BEDROCK, ProviderName.VERTEX, ProviderName.OPENAI],
}


def resolve_repo_root() -> Path:
    """Resolve the repository root directory cleanly in dev, pytest, and Docker."""
    here = Path(__file__).resolve()
    for parent in [here.parent.parent.parent, here.parent.parent, Path.cwd()]:
        if (parent / "eval").exists() or (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "FinOps Multi-Provider Model Router"
    environment: Literal["development", "staging", "production"] = "development"
    simulation_mode: bool = True
    simulation_sleep: bool = False  # Keep fast by default; simulated latencies recorded realistically

    # AWS Bedrock credentials / config
    aws_region: str = "us-east-1"
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_session_token: str | None = None
    bedrock_frontier_model: str = "anthropic.claude-3-7-sonnet-20250219-v1:0"
    bedrock_fast_model: str = "anthropic.claude-3-5-haiku-20241022-v1:0"

    # Google Vertex AI credentials / config
    gcp_project_id: str | None = None
    gcp_location: str = "us-central1"
    vertex_access_token: str | None = None
    vertex_frontier_model: str = "gemini-2.5-pro"
    vertex_fast_model: str = "gemini-2.5-flash"

    # OpenAI / vLLM OpenAI-compatible config
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_frontier_model: str = "gpt-4o"
    openai_fast_model: str = "gpt-4o-mini"

    # FinOps Router defaults
    default_workflow_budget_usd: float = 0.05
    default_workflow_token_cap: int = 25_000
    complexity_frontier_threshold: float = 0.58
    circuit_breaker_failure_threshold: int = 2
    circuit_breaker_recovery_seconds: float = 30.0
    max_retries_per_provider: int = 2
    base_backoff_ms: float = 40.0

    # Telemetry / LangFuse optional export
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"
    max_stored_traces: int = 500


settings = Settings()
