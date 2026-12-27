"""M5-06: Deterministic group cost & hard budget calculations."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.enums import CostBasis, PriceLevel


@dataclass(frozen=True)
class StopPricing:
    """Explicit pricing metadata for a candidate stop."""

    price_per_person_vnd: int | None = 0
    price_per_group_vnd: int = 0
    fixed_fee_vnd: int = 0
    price_max_per_person_vnd: int | None = None
    price_max_per_group_vnd: int | None = None
    is_free_verified: bool = False
    basis: CostBasis = "listed"
    level: PriceLevel | None = None


@dataclass(frozen=True)
class CostEvaluation:
    cost_vnd: int
    is_unknown: bool
    used_upper_bound: bool
    reason: str | None = None
    basis: CostBasis = "listed"


def compute_stop_cost(pricing: StopPricing, group_size: int, *, strict_budget: bool = True) -> CostEvaluation:
    """Compute group cost C = per_person * g + per_group + fixed_fee.

    - Never coerces an unknown price (`price_per_person_vnd is None` when not free-verified) to 0.
    - Uses upper bound (`price_max_*`) when a price range exists under hard budget checks.
    """
    if group_size < 1:
        raise ValueError("group_size must be >= 1")

    if pricing.is_free_verified or pricing.basis == "free":
        return CostEvaluation(cost_vnd=0, is_unknown=False, used_upper_bound=False, basis="free")

    no_price = pricing.price_per_person_vnd is None and pricing.price_per_group_vnd == 0 and pricing.fixed_fee_vnd == 0
    if pricing.basis == "unknown" or no_price:
        return CostEvaluation(
            cost_vnd=0,
            is_unknown=True,
            used_upper_bound=False,
            reason="PRICE_UNKNOWN",
            basis="unknown",
        )

    per_person = pricing.price_per_person_vnd or 0
    per_group = pricing.price_per_group_vnd or 0
    used_upper = False

    if strict_budget:
        if pricing.price_max_per_person_vnd is not None and pricing.price_max_per_person_vnd > per_person:
            per_person = pricing.price_max_per_person_vnd
            used_upper = True
        if pricing.price_max_per_group_vnd is not None and pricing.price_max_per_group_vnd > per_group:
            per_group = pricing.price_max_per_group_vnd
            used_upper = True

    total = max(0, int(per_person) * int(group_size) + int(per_group) + int(pricing.fixed_fee_vnd))
    return CostEvaluation(cost_vnd=total, is_unknown=False, used_upper_bound=used_upper, basis=pricing.basis)


def reaches_budget(total: int, budget: int) -> bool:
    """Positive group limits are exclusive. A free-only trip may cost exactly zero."""
    return total >= budget if budget > 0 else total > 0


def check_budget_feasibility(
    accumulated_cost_vnd: int,
    candidate_eval: CostEvaluation,
    budget_vnd: int,
    *,
    transport_cost_vnd: int = 0,
    allow_unknown_price: bool = False,
) -> tuple[bool, str | None]:
    """Validate C < B for positive budgets. B == 0 allows only stops whose basis is "free"."""
    if candidate_eval.is_unknown and not allow_unknown_price:
        return False, "PRICE_UNKNOWN"

    total = accumulated_cost_vnd + candidate_eval.cost_vnd + max(0, transport_cost_vnd)
    if budget_vnd == 0 and (candidate_eval.basis != "free" or total > 0):
        return False, "ZERO_BUDGET_REQUIRES_FREE"
    if reaches_budget(total, budget_vnd):
        return False, "BUDGET_EXCEEDED"
    return True, None
