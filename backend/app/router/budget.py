"""Per-workflow token and USD budget enforcement with strict error or graceful downgrade."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.config import MODEL_CATALOG, ModelTier, ProviderName
from app.providers.simulator import estimate_token_count


class BudgetExceededError(Exception):
    """Raised when a workflow step violates hard USD or token budget caps."""

    def __init__(
        self,
        message: str,
        *,
        spent_usd: float,
        budget_usd: float,
        spent_tokens: int,
        max_tokens: int,
    ) -> None:
        super().__init__(message)
        self.spent_usd = spent_usd
        self.budget_usd = budget_usd
        self.spent_tokens = spent_tokens
        self.max_tokens = max_tokens


@dataclass
class BudgetDecision:
    allowed_tier: ModelTier
    downgraded: bool
    estimated_step_cost_usd: float
    estimated_step_tokens: int
    reason: str


class WorkflowBudgetTracker:
    """Enforces hard per-workflow USD & token caps across multi-step agent runs."""

    def __init__(
        self,
        *,
        budget_usd: float,
        max_tokens: int,
        mode: Literal["strict", "downgrade"] = "downgrade",
    ) -> None:
        self.budget_usd = budget_usd
        self.max_tokens = max_tokens
        self.mode = mode
        self.spent_usd: float = 0.0
        self.spent_tokens: int = 0

    @property
    def remaining_usd(self) -> float:
        return max(0.0, self.budget_usd - self.spent_usd)

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.max_tokens - self.spent_tokens)

    def evaluate_step(
        self,
        *,
        prompt: str,
        expected_output_tokens: int,
        requested_tier: ModelTier,
        primary_provider: ProviderName,
        cheapest_fast_provider: ProviderName = ProviderName.VERTEX,
    ) -> BudgetDecision:
        est_prompt_tokens = estimate_token_count(prompt)
        est_total_tokens = est_prompt_tokens + expected_output_tokens

        if self.spent_tokens + est_total_tokens > self.max_tokens:
            raise BudgetExceededError(
                f"Workflow token budget exceeded: spent {self.spent_tokens} + est {est_total_tokens} "
                f"> cap {self.max_tokens}",
                spent_usd=self.spent_usd,
                budget_usd=self.budget_usd,
                spent_tokens=self.spent_tokens,
                max_tokens=self.max_tokens,
            )

        requested_spec = MODEL_CATALOG[(primary_provider, requested_tier)]
        est_cost = requested_spec.estimate_cost_usd(est_prompt_tokens, expected_output_tokens)

        if self.spent_usd + est_cost <= self.budget_usd:
            return BudgetDecision(
                allowed_tier=requested_tier,
                downgraded=False,
                estimated_step_cost_usd=est_cost,
                estimated_step_tokens=est_total_tokens,
                reason="within_budget",
            )

        # Exceeds budget at requested tier: attempt graceful downgrade if enabled & currently frontier
        if self.mode == "downgrade" and requested_tier == ModelTier.FRONTIER:
            fast_spec = MODEL_CATALOG[(cheapest_fast_provider, ModelTier.FAST)]
            fast_cost = fast_spec.estimate_cost_usd(est_prompt_tokens, expected_output_tokens)
            if self.spent_usd + fast_cost <= self.budget_usd:
                return BudgetDecision(
                    allowed_tier=ModelTier.FAST,
                    downgraded=True,
                    estimated_step_cost_usd=fast_cost,
                    estimated_step_tokens=est_total_tokens,
                    reason=(
                        f"downgraded_frontier_to_fast(est_frontier=${est_cost:.5f}, "
                        f"est_fast=${fast_cost:.5f}, remaining=${self.remaining_usd:.5f})"
                    ),
                )

        raise BudgetExceededError(
            f"Workflow USD budget exceeded: spent ${self.spent_usd:.6f} + est ${est_cost:.6f} "
            f"> cap ${self.budget_usd:.6f} (mode={self.mode})",
            spent_usd=self.spent_usd,
            budget_usd=self.budget_usd,
            spent_tokens=self.spent_tokens,
            max_tokens=self.max_tokens,
        )

    def commit(self, actual_cost_usd: float, actual_tokens: int) -> None:
        self.spent_usd += actual_cost_usd
        self.spent_tokens += actual_tokens
