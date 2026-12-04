"""AWS Bedrock async provider adapter (Claude 3.7 Sonnet & Claude 3.5 Haiku)."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from botocore.config import Config as BotocoreConfig
from botocore.exceptions import ClientError

from app.config import MODEL_CATALOG, ModelTier, ProviderName, settings
from app.providers.base import (
    BaseProvider,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    RateLimitError,
)
from app.providers.simulator import DeterministicSimulator


class BedrockProvider(BaseProvider):
    """Production AWS Bedrock Runtime adapter using the Converse API with simulation fallback."""

    provider_name = ProviderName.BEDROCK

    def __init__(self, simulator: DeterministicSimulator) -> None:
        super().__init__(
            fast_spec=MODEL_CATALOG[(ProviderName.BEDROCK, ModelTier.FAST)],
            frontier_spec=MODEL_CATALOG[(ProviderName.BEDROCK, ModelTier.FRONTIER)],
        )
        self._simulator = simulator
        self._client: Any | None = None

    @property
    def is_live_configured(self) -> bool:
        if settings.simulation_mode:
            return False
        return bool(settings.aws_access_key_id and settings.aws_secret_access_key)

    def _get_client(self) -> Any:
        if self._client is None:
            import boto3

            session = boto3.Session(
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
                aws_session_token=settings.aws_session_token,
                region_name=settings.aws_region,
            )
            # Disable internal SDK retries so the FinOps router controls cross-provider failover
            self._client = session.client(
                "bedrock-runtime",
                config=BotocoreConfig(
                    region_name=settings.aws_region,
                    connect_timeout=5,
                    read_timeout=30,
                    retries={"max_attempts": 1, "mode": "standard"},
                ),
            )
        return self._client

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

        start = time.perf_counter()
        try:
            client = self._get_client()
            response = await asyncio.to_thread(
                client.converse,
                modelId=spec.model_id,
                messages=[{"role": "user", "content": [{"text": request.prompt}]}],
                inferenceConfig={
                    "maxTokens": request.max_tokens,
                    "temperature": request.temperature,
                },
            )
        except ClientError as exc:
            err_code = exc.response.get("Error", {}).get("Code", "UnknownError")
            http_status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 500)
            self.last_error = f"{err_code}: {exc}"
            if err_code in {"ThrottlingException", "ServiceQuotaExceededException"} or http_status in {429, 529}:
                self.total_429_errors += 1
                raise RateLimitError(
                    provider=self.provider_name,
                    message=f"Bedrock throttled ({err_code})",
                    status_code=429 if http_status == 429 else 529,
                ) from exc
            raise ProviderError(
                provider=self.provider_name,
                message=f"Bedrock API error ({err_code})",
                status_code=http_status,
                retryable=http_status >= 500,
            ) from exc

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        usage = response.get("usage", {})
        prompt_tokens = int(usage.get("inputTokens", 0))
        completion_tokens = int(usage.get("outputTokens", 0))
        content_blocks = response.get("output", {}).get("message", {}).get("content", [])
        output_text = "\n".join(b.get("text", "") for b in content_blocks if "text" in b)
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


def _score_live_output(
    output_text: str,
    keywords: list[str],
    spec: Any,
    complexity_band: str,
) -> float:
    if not keywords:
        return spec.accuracy_by_complexity.get(complexity_band, 0.90)
    lowered = output_text.lower()
    hits = sum(1 for kw in keywords if kw.lower() in lowered)
    return round(min(0.99, 0.65 + 0.34 * (hits / len(keywords))), 4)
