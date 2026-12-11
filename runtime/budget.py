"""Control estricto de presupuesto (pasos y coste USD) para evitar bucles infinitos."""

from __future__ import annotations

from dataclasses import dataclass


class AgentBudgetExceeded(RuntimeError):
    """Se lanza cuando el agente supera max_steps o budget_usd."""


@dataclass
class BudgetTracker:
    max_steps: int = 25
    budget_usd: float = 1.00
    steps_taken: int = 0
    total_cost_usd: float = 0.0
    total_input_tokens: int = 0
    total_output_tokens: int = 0

    # Tarifas aproximadas por 1M tokens (ajustables según modelo Anthropic)
    input_price_per_m: float = 3.0
    output_price_per_m: float = 15.0

    def record_usage(self, input_tokens: int, output_tokens: int) -> float:
        self.steps_taken += 1
        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens
        step_cost = (
            (input_tokens / 1_000_000) * self.input_price_per_m
            + (output_tokens / 1_000_000) * self.output_price_per_m
        )
        self.total_cost_usd += step_cost
        self.check_limits()
        return step_cost

    def check_limits(self) -> None:
        if self.total_cost_usd > self.budget_usd:
            raise AgentBudgetExceeded(
                f"Presupuesto excedido: ${self.total_cost_usd:.4f} > ${self.budget_usd:.2f}"
            )
        if self.steps_taken >= self.max_steps:
            raise AgentBudgetExceeded(
                f"Límite de pasos alcanzado: {self.steps_taken}/{self.max_steps}"
            )
