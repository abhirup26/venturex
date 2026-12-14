"""
Pure calculation helpers shared by the analytics modules.

Keeping the maths in one place means every endpoint uses the same accounting
definitions (and the same null-handling when a denominator is zero).
"""

from statistics import median as _median
from typing import Any, Iterable, Optional


def to_float(value: Any, default: float = 0.0) -> float:
    """Coerce SQL aggregates (float/Decimal/None) to ``float``."""
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def round_money(value: Optional[float], digits: int = 2) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def round_rate(value: Optional[float], digits: int = 2) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def safe_div(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    """Division that returns ``None`` instead of inventing a value."""
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def safe_pct(part: Optional[float], whole: Optional[float]) -> Optional[float]:
    ratio = safe_div(part, whole)
    return None if ratio is None else ratio * 100.0


def percent_change(current: Optional[float], previous: Optional[float]) -> Optional[float]:
    """Growth in percent. ``None`` when there is no prior value to compare."""
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / abs(previous) * 100.0


def gross_profit(revenue: float, cogs: float) -> float:
    return revenue - cogs


def gross_margin_pct(profit: Optional[float], revenue: Optional[float]) -> Optional[float]:
    return safe_pct(profit, revenue)


def contribution_profit(gross: float, variable_costs: float) -> float:
    return gross - variable_costs


def roi_pct(gain: float, cost: float) -> Optional[float]:
    """ROI = (gain - cost) / cost * 100, ``None`` when cost is zero."""
    value = safe_div(gain - cost, cost)
    return None if value is None else value * 100.0


def return_on_spend_pct(revenue: float, spend: float) -> Optional[float]:
    value = safe_div(revenue, spend)
    return None if value is None else value * 100.0


def median(values: Iterable[float]) -> Optional[float]:
    items = [value for value in values if value is not None]
    if not items:
        return None
    return float(_median(items))


def count_rate_pct(part: int, whole: int) -> Optional[float]:
    return safe_pct(float(part), float(whole))
