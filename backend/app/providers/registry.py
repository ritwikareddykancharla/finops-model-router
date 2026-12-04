"""Unified ProviderRegistry managing Bedrock, Vertex AI, OpenAI/vLLM, and fault injection."""

from __future__ import annotations

from app.config import ModelTier, ProviderName
from app.providers.base import BaseProvider
from app.providers.bedrock import BedrockProvider
from app.providers.openai_compat import OpenAICompatProvider
from app.providers.simulator import DeterministicSimulator, FaultInjectionController
from app.providers.vertex import VertexAIProvider


class ProviderRegistry:
    """Registry holding all cloud provider adapters and shared simulation fault controller."""

    def __init__(self) -> None:
        self.fault_controller = FaultInjectionController()
        self.simulator = DeterministicSimulator(self.fault_controller)
        self._providers: dict[ProviderName, BaseProvider] = {
            ProviderName.BEDROCK: BedrockProvider(self.simulator),
            ProviderName.VERTEX: VertexAIProvider(self.simulator),
            ProviderName.OPENAI: OpenAICompatProvider(self.simulator),
        }

    def get(self, name: ProviderName) -> BaseProvider:
        return self._providers[name]

    def all_providers(self) -> list[BaseProvider]:
        return list(self._providers.values())

    def inject_429_burst(self, provider: ProviderName, count: int, status_code: int = 429) -> None:
        self.fault_controller.inject_burst(provider, count, status_code=status_code)

    def clear_faults(self, provider: ProviderName | None = None) -> None:
        self.fault_controller.clear(provider)

    def reset_metrics(self) -> None:
        for prov in self._providers.values():
            prov.total_requests = 0
            prov.total_429_errors = 0
            prov.last_error = None

    def model_summary(self, provider: ProviderName) -> dict[str, str]:
        prov = self._providers[provider]
        return {
            "fast": prov.get_model_spec(ModelTier.FAST).model_id,
            "frontier": prov.get_model_spec(ModelTier.FRONTIER).model_id,
        }
