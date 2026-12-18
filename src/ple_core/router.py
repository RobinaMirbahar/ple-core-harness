"""Single-model compute & thinking-level modulator for PLE-Core.

Strictly compliant with PLE Stage 2's single-model constraint: never routes
across different model endpoints. Instead, modulates `thinking_level`
(`low` | `medium` | `high` | `xhigh`) and `max_tokens` on the single
configured `model_api` based on task phase, complexity, verification
failures, and remaining cost/step budget.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Literal

ThinkingLevel = Literal["low", "medium", "high", "xhigh"]
ComputeMode = Literal["fast", "balanced", "deep"]

_THINKING_ORDER: tuple[ThinkingLevel, ...] = ("low", "medium", "high", "xhigh")

_MAX_TOKENS_BY_LEVEL: dict[ThinkingLevel, int] = {
    "low": 1024,
    "medium": 2048,
    "high": 4096,
    "xhigh": 8192,
}


@dataclass
class ComputeBudget:
    """Tracks per-task dollar and step budgets for Pareto control."""

    max_usd: float = 10.0
    spent_usd: float = 0.0
    max_steps: int = 120
    steps_used: int = 0

    @property
    def remaining_usd(self) -> float:
        return max(0.0, self.max_usd - self.spent_usd)

    @property
    def remaining_fraction(self) -> float:
        if self.max_usd <= 0:
            return 0.0
        return max(0.0, min(1.0, self.remaining_usd / self.max_usd))

    @property
    def exhausted(self) -> bool:
        return self.spent_usd >= self.max_usd or self.steps_used >= self.max_steps


@dataclass
class RoutingDecision:
    """Single-model compute modulation decision for the next LLM turn."""

    thinking_level: ThinkingLevel
    max_tokens: int
    mode: ComputeMode
    reason: str
    should_early_exit: bool = False


class ComputeRouter:
    """Adaptive single-model thinking-level modulator + stall detector."""

    def __init__(self, stall_window: int = 2) -> None:
        self._stall_window = max(2, stall_window)
        self._recent_failures: deque[str] = deque(maxlen=self._stall_window)

    def record_step(
        self,
        budget: ComputeBudget,
        cost_usd: float = 0.0,
        tool_signature: str | None = None,
        failed: bool = False,
    ) -> None:
        budget.spent_usd += max(0.0, cost_usd)
        budget.steps_used += 1
        if failed and tool_signature:
            self._recent_failures.append(tool_signature)
        elif not failed:
            self._recent_failures.clear()

    def is_stalled(self) -> bool:
        if len(self._recent_failures) < self._stall_window:
            return False
        first = self._recent_failures[0]
        return all(sig == first for sig in self._recent_failures)

    def select_compute(
        self,
        phase: str,
        complexity: str = "medium",
        consecutive_failures: int = 0,
        uncertain: bool = False,
        budget: ComputeBudget | None = None,
        all_checks_passed: bool = False,
    ) -> RoutingDecision:
        """Choose thinking_level and max_tokens for the next single-model turn."""
        if all_checks_passed:
            return RoutingDecision(
                thinking_level="low",
                max_tokens=_MAX_TOKENS_BY_LEVEL["low"],
                mode="fast",
                reason="All deterministic verification checks passed; early-exit.",
                should_early_exit=True,
            )

        if budget is not None and budget.exhausted:
            return RoutingDecision(
                thinking_level="low",
                max_tokens=_MAX_TOKENS_BY_LEVEL["low"],
                mode="fast",
                reason="Task cost/step budget exhausted; finalize immediately.",
                should_early_exit=True,
            )

        # Base level from phase & complexity
        phase_norm = phase.strip().lower()
        comp_norm = complexity.strip().lower()

        if phase_norm in {"plan", "planning", "decompose", "audit"}:
            idx = 2 if comp_norm != "low" else 1  # high or medium
            reason = f"Phase '{phase_norm}' with complexity='{comp_norm}'"
        elif phase_norm in {"extract", "triage", "format", "summarize"}:
            idx = 0  # low
            reason = f"Lightweight phase '{phase_norm}'"
        else:
            idx = {"low": 0, "medium": 1, "high": 2}.get(comp_norm, 1)
            reason = f"Execution phase '{phase_norm}' with complexity='{comp_norm}'"

        # Escalate on failures, stall, or explicit uncertainty
        if self.is_stalled() or consecutive_failures >= 2:
            idx = min(3, idx + 1)
            if consecutive_failures >= 3:
                idx = 3  # xhigh
            reason += f"; escalated (failures={consecutive_failures}, stalled={self.is_stalled()})"
        elif uncertain:
            idx = min(3, max(idx, 2))
            reason += "; escalated (explicit uncertainty)"

        # Budget guard: cap thinking_level when <20% budget remains
        if budget is not None and budget.remaining_fraction < 0.20 and idx > 1:
            idx = 1
            reason += "; capped to medium (<20% budget remaining)"

        level = _THINKING_ORDER[idx]
        mode: ComputeMode = (
            "fast" if level == "low" else ("balanced" if level == "medium" else "deep")
        )
        return RoutingDecision(
            thinking_level=level,
            max_tokens=_MAX_TOKENS_BY_LEVEL[level],
            mode=mode,
            reason=reason,
            should_early_exit=False,
        )
