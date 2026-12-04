"""Deterministic calibrated simulation engine with injectable 429/529 burst faults."""

from __future__ import annotations

import asyncio
import hashlib
import math
import random
from collections import defaultdict

from app.config import ModelSpec, ProviderName, StepCategory, settings
from app.providers.base import ProviderRequest, ProviderResponse, RateLimitError


class FaultInjectionController:
    """Thread/async-safe per-provider fault injection queue for 429/529 burst testing."""

    def __init__(self) -> None:
        self._remaining_429: dict[ProviderName, int] = defaultdict(int)
        self._status_code: dict[ProviderName, int] = defaultdict(lambda: 429)

    def inject_burst(self, provider: ProviderName, count: int, status_code: int = 429) -> None:
        if count > 0:
            self._remaining_429[provider] += count
            self._status_code[provider] = status_code

    def clear(self, provider: ProviderName | None = None) -> None:
        if provider is None:
            self._remaining_429.clear()
            self._status_code.clear()
        else:
            self._remaining_429[provider] = 0

    def remaining(self, provider: ProviderName) -> int:
        return self._remaining_429.get(provider, 0)

    def maybe_consume_fault(self, provider: ProviderName) -> int | None:
        rem = self._remaining_429.get(provider, 0)
        if rem > 0:
            self._remaining_429[provider] = rem - 1
            return self._status_code.get(provider, 429)
        return None


def estimate_token_count(text: str) -> int:
    """Deterministic subword-approximated token estimator (~1.33 tokens/word + system framing)."""
    words = len(text.split())
    chars_est = math.ceil(len(text) / 3.8)
    word_est = math.ceil(words * 1.32)
    # Include typical enterprise system/schema prompt overhead (140 tokens)
    return max(160, int((chars_est + word_est) / 2) + 140)


def _seeded_rng(seed_material: str) -> random.Random:
    digest = hashlib.sha256(seed_material.encode("utf-8")).digest()
    seed_int = int.from_bytes(digest[:8], "big")
    return random.Random(seed_int)


def _synthesize_enterprise_output(
    request: ProviderRequest,
    spec: ModelSpec,
    quality_score: float,
) -> str:
    """Produce structured, domain-appropriate enterprise output grounded in the prompt."""
    keywords = request.ground_truth_keywords
    if keywords:
        # Higher quality outputs preserve more required semantic keywords
        keep_count = max(1, min(len(keywords), math.ceil(len(keywords) * quality_score)))
        selected_terms = ", ".join(keywords[:keep_count])
    else:
        selected_terms = "policy_alignment, audit_trail, SLA_compliance"

    category = request.category
    if category == StepCategory.EXTRACTION:
        return (
            f'{{"status": "extracted", "provider": "{spec.provider.value}", '
            f'"model": "{spec.model_id}", "entities": [{", ".join(repr(k) for k in (keywords[:4] or ["entity_id", "amount", "date"]))}], '
            f'"confidence": {quality_score:.3f}}}'
        )
    if category == StepCategory.FORMATTING:
        return (
            f'{{"formatted_payload": true, "schema_version": "2.1", '
            f'"normalized_fields": "{selected_terms}", "validator_score": {quality_score:.3f}}}'
        )
    if category == StepCategory.INTENT_TRIAGE:
        return (
            f"Triage Classification [{spec.display_name}]: Primary intent identified with "
            f"key indicators ({selected_terms}); routing priority assigned with {quality_score:.1%} confidence."
        )
    if category == StepCategory.POLICY_SYNTHESIS:
        return (
            f"Enterprise Policy Synthesis ({spec.display_name}): Evaluated regulatory constraints, "
            f"cross-referenced controls ({selected_terms}), and produced auditable remediation guidance "
            f"(rubric alignment {quality_score:.1%})."
        )
    return (
        f"Multi-Step Reasoning Trace ({spec.display_name}): Decomposed dependencies across "
        f"financial, operational, and risk signals ({selected_terms}); synthesized executive recommendation "
        f"(verification score {quality_score:.1%})."
    )


class DeterministicSimulator:
    """Calibrated offline simulation backend mirroring cloud latency, pricing, and accuracy."""

    def __init__(self, fault_controller: FaultInjectionController) -> None:
        self.fault_controller = fault_controller

    async def execute(self, request: ProviderRequest, spec: ModelSpec) -> ProviderResponse:
        fault_code = self.fault_controller.maybe_consume_fault(spec.provider)
        if fault_code is not None:
            raise RateLimitError(
                provider=spec.provider,
                message=(
                    f"Simulated HTTP {fault_code} capacity burst on {spec.provider.value} "
                    f"({spec.model_id})"
                ),
                status_code=fault_code,
                retry_after_ms=60.0,
            )

        rng = _seeded_rng(
            f"{spec.provider.value}:{spec.model_id}:{request.workflow_id}:{request.step_id}:{request.prompt}"
        )

        prompt_tokens = estimate_token_count(request.prompt)
        # Output tokens vary slightly around expected output tokens based on category
        jitter_factor = rng.uniform(0.88, 1.14)
        completion_tokens = max(
            48,
            min(request.max_tokens, int(request.expected_output_tokens * jitter_factor)),
        )

        # Realistic right-skewed latency distribution calibrated to p50 & std
        # Add modest token-proportional generation overhead
        token_overhead_ms = (completion_tokens / 100.0) * (
            48.0 if spec.tier.value == "frontier" else 14.0
        )
        z = rng.gauss(0.0, 1.0)
        # Positive skew mimics cloud tail latency (p95)
        skewed_delta = z * spec.latency_std_ms + (max(0.0, z) ** 2) * (spec.latency_std_ms * 0.16)
        latency_ms = max(95.0, round(spec.p50_latency_ms + token_overhead_ms + skewed_delta, 2))

        if settings.simulation_sleep:
            await asyncio.sleep(min(latency_ms / 1000.0, 0.25))

        # Calibrated quality / accuracy score based on model tier vs step complexity band
        base_acc = spec.accuracy_by_complexity.get(request.complexity_band, 0.88)
        quality_jitter = rng.uniform(-0.025, 0.025)
        quality_score = round(max(0.50, min(0.995, base_acc + quality_jitter)), 4)

        cost_usd = round(spec.estimate_cost_usd(prompt_tokens, completion_tokens), 8)
        output_text = _synthesize_enterprise_output(request, spec, quality_score)

        return ProviderResponse(
            provider=spec.provider,
            model_id=spec.model_id,
            model_display_name=spec.display_name,
            tier=spec.tier,
            output_text=output_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            quality_score=quality_score,
            simulated=True,
        )
