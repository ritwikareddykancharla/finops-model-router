"""Google Vertex AI async provider adapter (Gemini 2.5 Pro & Gemini 2.5 Flash)."""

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


class VertexAIProvider(BaseProvider):
    """Production Google Vertex AI REST adapter with deterministic simulation fallback."""

    provider_name = ProviderName.VERTEX

    def __init__(self, simulator: DeterministicSimulator) -> None:
        super().__init__(
            fast_spec=MODEL_CATALOG[(ProviderName.VERTEX, ModelTier.FAST)],
            frontier_spec=MODEL_CATALOG[(ProviderName.VERTEX, ModelTier.FRONTIER)],
        )
        self._simulator = simulator

    @property
    def is_live_configured(self) -> bool:
        if settings.simulation_mode:
            return False
        return bool(settings.gcp_project_id and settings.vertex_access_token)

    def _endpoint_url(self, model_id: str) -> str:
        loc = settings.gcp_location
        proj = settings.gcp_project_id
        return (
            f"https://{loc}-aiplatform.googleapis.com/v1/projects/{proj}"
            f"/locations/{loc}/publishers/google/models/{model_id}:generateContent"
        )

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

        payload = {
            "contents": [{"role": "user", "parts": [{"text": request.prompt}]}],
            "generationConfig": {
                "maxOutputTokens": request.max_tokens,
                "temperature": request.temperature,
            },
        }
        headers = {
            "Authorization": f"Bearer {settings.vertex_access_token}",
            "Content-Type": "application/json",
        }

        start = time.perf_counter()
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(self._endpoint_url(spec.model_id), json=payload, headers=headers)

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        if resp.status_code in {429, 529}:
            self.total_429_errors += 1
            self.last_error = f"Vertex AI HTTP {resp.status_code}: {resp.text[:200]}"
            raise RateLimitError(
                provider=self.provider_name,
                message=f"Vertex AI rate limited (HTTP {resp.status_code})",
                status_code=resp.status_code,
            )
        if resp.status_code >= 400:
            self.last_error = f"Vertex AI HTTP {resp.status_code}: {resp.text[:200]}"
            raise ProviderError(
                provider=self.provider_name,
                message=f"Vertex AI error HTTP {resp.status_code}",
                status_code=resp.status_code,
                retryable=resp.status_code >= 500,
            )

        data = resp.json()
        candidates = data.get("candidates", [])
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        output_text = "\n".join(p.get("text", "") for p in parts if "text" in p)
        usage = data.get("usageMetadata", {})
        prompt_tokens = int(usage.get("promptTokenCount", 0))
        completion_tokens = int(usage.get("candidatesTokenCount", 0))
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
