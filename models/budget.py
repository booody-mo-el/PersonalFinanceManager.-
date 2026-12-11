"""Budget domain model and the status levels used for smart notifications."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from services.money import ZERO

LEVEL_NORMAL = "normal"
LEVEL_WARNING = "warning"      # >= 75 %
LEVEL_CRITICAL = "critical"    # >= 90 %
LEVEL_EXCEEDED = "exceeded"    # > 100 %

LEVEL_LABELS = {
    LEVEL_NORMAL: "Normal",
    LEVEL_WARNING: "Warning",
    LEVEL_CRITICAL: "Critical",
    LEVEL_EXCEEDED: "Exceeded",
}


def budget_level(spent: Decimal, limit: Decimal) -> str:
    """Classify utilisation into one of the four notification levels."""
    if limit <= 0:
        return LEVEL_NORMAL
    if spent > limit:
        return LEVEL_EXCEEDED
    ratio = spent / limit
    if ratio >= Decimal("0.90"):
        return LEVEL_CRITICAL
    if ratio >= Decimal("0.75"):
        return LEVEL_WARNING
    return LEVEL_NORMAL


@dataclass
class Budget:
    id: int | None
    month: str                    # YYYY-MM
    category_id: int | None       # None = overall monthly limit
    limit: Decimal
    category_name: str = "Overall Monthly Budget"
    category_color: str = "#22D3EE"


@dataclass
class BudgetStatus:
    budget: Budget
    spent: Decimal

    @property
    def remaining(self) -> Decimal:
        return self.budget.limit - self.spent

    @property
    def percent(self) -> Decimal:
        if self.budget.limit <= 0:
            return ZERO
        return (self.spent / self.budget.limit * 100).quantize(Decimal("0.1"))

    @property
    def level(self) -> str:
        return budget_level(self.spent, self.budget.limit)

    @property
    def label(self) -> str:
        return self.budget.category_name
