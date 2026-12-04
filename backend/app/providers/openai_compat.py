"""OpenAI & Open-Weight (vLLM OpenAI-compatible) async provider adapter."""

from __future__ import annotations

import time

import httpx

from app.config import MODEL_CATALOG, ModelTier, ProviderName, settings
from app.providers.base import (
    BaseProvider,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    RateLimitError,
)
from app.providers.bedrock import _score_live_output
from app.providers.simulator import DeterministicSimulator


class OpenAICompatProvider(BaseProvider):
    """Production OpenAI & vLLM OpenAI-compatible adapter with simulation fallback."""

    provider_name = ProviderName.OPENAI

    def __init__(self, simulator: DeterministicSimulator) -> None:
        super().__init__(
            fast_spec=MODEL_CATALOG[(ProviderName.OPENAI, ModelTier.FAST)],
            frontier_spec=MODEL_CATALOG[(ProviderName.OPENAI, ModelTier.FRONTIER)],
        )
        self._simulator = simulator

    @property
    def is_live_configured(self) -> bool:
        if settings.simulation_mode:
            return False
        return bool(settings.openai_api_key)

    async def invoke(self, request: ProviderRequest) -> ProviderResponse:
        spec = self.get_model_spec(request.tier)
        self.total_requests += 1

        if not self.is_live_configured:
            try:
                return await self._simulator.execute(request, spec)
            except RateLimitError as exc:
                self.total_429_errors += 1
                self.last_error = exc.message
                raise

        url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": spec.model_id,
            "messages": [{"role": "user", "content": request.prompt}],
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
        }
        headers = {
            "Authorization": f"Bearer {settings.openai_api_key}",
            "Content-Type": "application/json",
        }

        start = time.perf_counter()
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload, headers=headers)

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        if resp.status_code in {429, 529}:
            self.total_429_errors += 1
            self.last_error = f"OpenAI HTTP {resp.status_code}: {resp.text[:200]}"
            raise RateLimitError(
                provider=self.provider_name,
                message=f"OpenAI/vLLM rate limited (HTTP {resp.status_code})",
                status_code=resp.status_code,
            )
        if resp.status_code >= 400:
            self.last_error = f"OpenAI HTTP {resp.status_code}: {resp.text[:200]}"
            raise ProviderError(
                provider=self.provider_name,
                message=f"OpenAI/vLLM error HTTP {resp.status_code}",
                status_code=resp.status_code,
                retryable=resp.status_code >= 500,
            )

        data = resp.json()
        choices = data.get("choices", [])
        output_text = choices[0].get("message", {}).get("content", "") if choices else ""
        usage = data.get("usage", {})
        prompt_tokens = int(usage.get("prompt_tokens", 0))
        completion_tokens = int(usage.get("completion_tokens", 0))
        cost_usd = round(spec.estimate_cost_usd(prompt_tokens, completion_tokens), 8)
        quality_score = _score_live_output(output_text, request.ground_truth_keywords, spec, request.complexity_band)

        return ProviderResponse(
            provider=self.provider_name,
            model_id=spec.model_id,
            model_display_name=spec.display_name,
            tier=spec.tier,
            output_text=output_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            quality_score=quality_score,
            simulated=False,
        )
