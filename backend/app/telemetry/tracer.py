"""OpenTelemetry-compatible span & trace collector with optional LangFuse export."""

from __future__ import annotations

import base64
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import ModelTier, ProviderName, StepCategory, settings
from app.schemas import FailoverEvent, TraceSpan


def generate_trace_id() -> str:
    """Return a 32-hex-character OpenTelemetry-compatible trace ID."""
    return uuid.uuid4().hex


def generate_span_id() -> str:
    """Return a 16-hex-character OpenTelemetry-compatible span ID."""
    return uuid.uuid4().hex[:16]


class TelemetryCollector:
    """Collects OTel-shaped spans in memory and optionally exports to LangFuse."""

    def __init__(self, max_spans: int | None = None) -> None:
        self._spans: deque[TraceSpan] = deque(maxlen=max_spans or settings.max_stored_traces)
        self._langfuse_exported_count: int = 0

    @property
    def langfuse_enabled(self) -> bool:
        return bool(settings.langfuse_public_key and settings.langfuse_secret_key)

    def record_span(
        self,
        *,
        trace_id: str,
        span_id: str,
        name: str,
        workflow_id: str,
        provider: ProviderName,
        model_id: str,
        route_tier: ModelTier,
        category: StepCategory,
        complexity_score: float,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        baseline_cost_usd: float,
        latency_ms: float,
        failover_events: list[FailoverEvent] | None = None,
        status: str = "OK",
        parent_span_id: str | None = None,
        attributes: dict[str, Any] | None = None,
        started_at: datetime | None = None,
        ended_at: datetime | None = None,
    ) -> TraceSpan:
        now = datetime.now(timezone.utc)
        events = failover_events or []
        effective_status: str = status
        if status == "OK" and events:
            effective_status = "FAILOVER_RECOVERED"

        span = TraceSpan(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            name=name,
            workflow_id=workflow_id,
            provider=provider,
            model_id=model_id,
            route_tier=route_tier,
            category=category,
            complexity_score=complexity_score,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=round(cost_usd, 8),
            baseline_cost_usd=round(baseline_cost_usd, 8),
            latency_ms=round(latency_ms, 2),
            status=effective_status,  # type: ignore[arg-type]
            failover_events=events,
            attributes={
                "gen_ai.system": provider.value,
                "gen_ai.request.model": model_id,
                "gen_ai.usage.input_tokens": prompt_tokens,
                "gen_ai.usage.output_tokens": completion_tokens,
                "finops.route_tier": route_tier.value,
                "finops.cost_usd": round(cost_usd, 8),
                "finops.savings_usd": round(max(0.0, baseline_cost_usd - cost_usd), 8),
                **(attributes or {}),
            },
            started_at=started_at or now,
            ended_at=ended_at or now,
        )
        self._spans.appendleft(span)
        return span

    async def export_to_langfuse_if_configured(self, span: TraceSpan) -> bool:
        """Fire-and-forget compatible LangFuse ingestion batch call when credentials exist."""
        if not self.langfuse_enabled:
            return False

        raw_auth = f"{settings.langfuse_public_key}:{settings.langfuse_secret_key}".encode("utf-8")
        auth_header = base64.b64encode(raw_auth).decode("ascii")
        payload = {
            "batch": [
                {
                    "id": span.span_id,
                    "type": "generation-create",
                    "timestamp": span.ended_at.isoformat(),
                    "body": {
                        "id": span.span_id,
                        "traceId": span.trace_id,
                        "name": span.name,
                        "model": span.model_id,
                        "startTime": span.started_at.isoformat(),
                        "endTime": span.ended_at.isoformat(),
                        "usage": {
                            "input": span.prompt_tokens,
                            "output": span.completion_tokens,
                            "total": span.prompt_tokens + span.completion_tokens,
                            "totalCost": span.cost_usd,
                        },
                        "metadata": {
                            "provider": span.provider.value,
                            "route_tier": span.route_tier.value,
                            "category": span.category.value,
                            "failover_count": len(span.failover_events),
                            **span.attributes,
                        },
                    },
                }
            ]
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    f"{settings.langfuse_host.rstrip('/')}/api/public/ingestion",
                    json=payload,
                    headers={
                        "Authorization": f"Basic {auth_header}",
                        "Content-Type": "application/json",
                    },
                )
            if resp.status_code < 300:
                self._langfuse_exported_count += 1
                return True
        except httpx.HTTPError:
            return False
        return False

    def list_spans(self, limit: int = 50, workflow_id: str | None = None) -> list[TraceSpan]:
        items = list(self._spans)
        if workflow_id:
            items = [s for s in items if s.workflow_id == workflow_id]
        return items[:limit]

    def summary_stats(self) -> dict[str, Any]:
        spans = list(self._spans)
        if not spans:
            return {
                "total_spans": 0,
                "total_cost_usd": 0.0,
                "total_baseline_cost_usd": 0.0,
                "total_savings_usd": 0.0,
                "failover_recovered_spans": 0,
                "langfuse_enabled": self.langfuse_enabled,
            }
        total_cost = sum(s.cost_usd for s in spans)
        total_base = sum(s.baseline_cost_usd for s in spans)
        return {
            "total_spans": len(spans),
            "total_cost_usd": round(total_cost, 6),
            "total_baseline_cost_usd": round(total_base, 6),
            "total_savings_usd": round(max(0.0, total_base - total_cost), 6),
            "failover_recovered_spans": sum(1 for s in spans if s.status == "FAILOVER_RECOVERED"),
            "langfuse_enabled": self.langfuse_enabled,
        }

    def clear(self) -> None:
        self._spans.clear()
