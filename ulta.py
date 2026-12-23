"""Ulta launch model: how many units should each store open with?

Every store gets an opening order. Shoppers buy a random number each week, and stores
reorder weekly back up to the opening level, with a delay before the reorder arrives.
"""
import numpy as np

WEEKS = 13
LAUNCH_CURVE = np.array([1.5, 1.4, 1.25, 1.1] + [1.0] * (WEEKS - 4))  # opening buzz, then steady
STORE_SAMPLE = 8_000  # simulated stores; results are averages per store


def simulate(units_per_week, opening_units, reorder_weeks, seed=7):
    """Return average per-store results over the first 13 weeks for one product."""
    rng = np.random.default_rng(seed)
    # Stores differ: some sell well above average, some well below
    store_rate = units_per_week * rng.gamma(shape=2.0, scale=0.5, size=STORE_SAMPLE)
    on_hand = np.full(STORE_SAMPLE, opening_units)
    arriving = np.zeros((WEEKS + reorder_weeks + 1, STORE_SAMPLE), dtype=int)
    wanted_total = sold_total = 0
    for w in range(WEEKS):
        on_hand = on_hand + arriving[w]
        wanted = rng.poisson(store_rate * LAUNCH_CURVE[w])
        sold = np.minimum(wanted, on_hand)
        on_hand = on_hand - sold
        wanted_total += wanted.sum()
        sold_total += sold.sum()
        on_order = arriving[w + 1 :].sum(axis=0)
        arriving[w + reorder_weeks] += opening_units - on_hand - on_order
    return {
        "opening_units": opening_units,
        "demand_met": sold_total / wanted_total if wanted_total else 1.0,
        "sold_per_store": sold_total / STORE_SAMPLE,
        "missed_per_store": (wanted_total - sold_total) / STORE_SAMPLE,
        "left_per_store": on_hand.mean(),
    }


def opening_curve(units_per_week, reorder_weeks, max_units=20):
    """Results for every opening order from 1 to max_units."""
    return [simulate(units_per_week, s, reorder_weeks) for s in range(1, max_units + 1)]


def smallest_order(curve, target):
    """The smallest opening order that meets the target, or None if none does."""
    return next((r["opening_units"] for r in curve if r["demand_met"] >= target), None)
