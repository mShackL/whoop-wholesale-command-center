"""Create the simulated wholesale dataset used by the dashboard.

Retailer names, product names and device prices are public. Every sales, inventory,
door-count (except Coolblue) and promo figure below is INVENTED for this demo.

Run:  python generate_data.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"
rng = np.random.default_rng(42)

WEEKS = pd.date_range("2025-06-07", "2026-12-19", freq="7D")  # week-ending Saturdays
LEAD_TIME = 3        # weeks between WHOOP shipping and the retailer receiving
TARGET_POSITION = 9  # weeks of demand retailers aim to have on hand + on order

# ---------------------------------------------------------------- dimensions
partners = pd.DataFrame(
    [
        # id,   partner,            region,          is_us, doors, launch_week
        ("BBY", "Best Buy",         "North America", True,  650,   "2025-06-07"),
        ("DKS", "DICK'S",           "North America", True,  700,   "2025-06-07"),
        ("AMU", "Amazon US",        "North America", True,  None,  "2025-06-07"),
        ("AUK", "Amazon UK",        "UK",            False, None,  "2025-06-07"),
        ("CBL", "Coolblue",         "EU",            False, 20,    "2026-06-20"),
        ("VMG", "Virgin Megastore", "Middle East",   False, 40,    "2025-06-07"),
    ],
    columns=["partner_id", "partner", "region", "is_us", "doors", "launch_week"],
)
partners["doors"] = partners["doors"].astype("Int64")

products = pd.DataFrame(
    [
        # sku,   product,      category,      msrp, wholesale (assumed)
        ("ONE",  "WHOOP One",  "Device",      199, 149),
        ("PEAK", "WHOOP Peak", "Device",      239, 179),
        ("LIFE", "WHOOP Life", "Device",      359, 269),
        ("BAND", "Bands",      "Accessories", 49,  27),
    ],
    columns=["sku", "product", "category", "msrp", "wholesale_price"],
)

# Average units per week in a normal week: One, Peak, Life, Bands
BASE = {
    "BBY": (420, 650, 260, 380),
    "DKS": (300, 420, 150, 300),
    "AMU": (700, 900, 350, 650),
    "AUK": (160, 230, 100, 150),
    "CBL": (20, 35, 15, 18),
    "VMG": (45, 80, 50, 40),
}
# Yearly growth rate built into each account
GROWTH = {"BBY": 0.22, "DKS": 0.10, "AMU": 0.28, "AUK": 0.18, "CBL": 0.60, "VMG": 0.25}

# ---------------------------------------------------------------- promotions
# partner, sku, first week, last week, discount, true lift, true dip in the 3 weeks after
PROMOS = [
    ("Presidents Day", "BBY", "PEAK", "2026-02-14", "2026-02-21", 0.15, 1.75, 0.08),
    ("Spring Fitness", "DKS", "ONE",  "2026-03-28", "2026-04-04", 0.20, 1.25, 0.15),
    ("July Deal Event", "AMU", "PEAK", "2026-07-11", "2026-07-18", 0.20, 2.10, 0.12),
    ("Back to School", "BBY", "LIFE", "2026-08-08", "2026-08-15", 0.10, 1.40, 0.05),
    ("Fall Reset",     "VMG", "PEAK", "2026-09-05", "2026-09-12", 0.15, 1.50, 0.10),
]
for year, first, last in [(2025, "2025-11-29", "2025-12-06"), (2026, "2026-11-28", "2026-12-05")]:
    for pid, launch in zip(partners.partner_id, partners.launch_week):
        if launch <= first:
            for sku in ("ONE", "PEAK", "LIFE"):
                PROMOS.append((f"Black Friday {year}", pid, sku, first, last, 0.15, 1.45, 0.05))
promos = pd.DataFrame(
    PROMOS,
    columns=["promo_name", "partner_id", "sku", "start_week", "end_week", "discount", "true_lift", "true_dip"],
)
promos.insert(0, "promo_id", range(1, len(promos) + 1))

# US-only sales on WHOOP.com, and how much they take from US retailers
SITE_SALES = [("Memorial Day site sale", "2026-05-30", "2026-06-06"),
              ("October site sale", "2026-10-10", "2026-10-17")]
SITE_SALE_EFFECT = -0.12


def season(week):
    """Demand multiplier for the time of year."""
    m, d = week.month, week.day
    if m == 12 and d <= 26:
        return 1.75
    if m == 11 and d >= 21:
        return 1.45
    if m == 1:
        return 1.25          # New Year's resolutions
    if m == 2:
        return 1.05
    if m in (7, 8):
        return 0.92
    return 1.0


def expected_demand(pid, i_sku, sku, w):
    """Average demand before random noise, including promo and site-sale effects."""
    week = WEEKS[w]
    launch = pd.Timestamp(partners.set_index("partner_id").launch_week[pid])
    if week < launch:
        return 0.0
    d = BASE[pid][i_sku] * season(week) * (1 + GROWTH[pid]) ** (w / 52)
    weeks_live = (week - launch).days / 7
    if pid == "CBL":
        d *= min(1.0, 0.6 + 0.1 * weeks_live)          # new account ramps up
    for p in promos[(promos.partner_id == pid) & (promos.sku == sku)].itertuples():
        start, end = pd.Timestamp(p.start_week), pd.Timestamp(p.end_week)
        if start <= week <= end:
            d *= p.true_lift
        elif end < week <= end + pd.Timedelta(weeks=3):
            d *= 1 - p.true_dip
    if partners.set_index("partner_id").is_us[pid] and sku != "BAND":
        if any(pd.Timestamp(a) <= week <= pd.Timestamp(b) for _, a, b in SITE_SALES):
            d *= 1 + SITE_SALE_EFFECT
    # Story: Amazon UK's Peak sales have been sliding since late October
    if pid == "AUK" and sku == "PEAK" and week >= pd.Timestamp("2026-10-31"):
        d *= 0.93 ** ((week - pd.Timestamp("2026-10-24")).days / 7)
    return d


# ------------------------------------------------ weekly sales + inventory
pos, inv, ship = [], [], []
for pid in partners.partner_id:
    for i_sku, prod in enumerate(products.itertuples()):
        sku = prod.sku
        demand = np.array([expected_demand(pid, i_sku, sku, w) for w in range(len(WEEKS))])
        if not demand.any():
            continue
        first = int(np.argmax(demand > 0))
        on_hand = int(demand[first] * 7)
        pipeline = {}
        for w in range(first, len(WEEKS)):
            week = WEEKS[w]
            received = pipeline.pop(w, 0)
            wanted = rng.poisson(demand[w] * rng.normal(1, 0.04))
            sold = min(wanted, on_hand + received)
            on_hand = on_hand + received - sold

            # Retailers order against the demand they expect over the coming weeks
            future = demand[w + 1 : w + 1 + TARGET_POSITION]
            if len(future) < TARGET_POSITION:            # runs past the data: assume January levels
                pad = demand[w] / season(week) * 1.15
                future = np.append(future, [pad] * (TARGET_POSITION - len(future)))
            order = max(0, int(future.sum() * rng.normal(1, 0.05)) - on_hand - sum(pipeline.values()))
            # Stories: Best Buy under-ordered Peak, DICK'S over-ordered Life, Coolblue under-ordered Life
            cut_from = {("BBY", "PEAK"): "2026-10-24", ("CBL", "LIFE"): "2026-10-31"}.get((pid, sku))
            if cut_from and week >= pd.Timestamp(cut_from):
                order = int(order * 0.04)
            if (pid, sku) == ("DKS", "LIFE") and pd.Timestamp("2026-11-07") <= week <= pd.Timestamp("2026-12-05"):
                order += 560
            if order:
                pipeline[w + LEAD_TIME] = order
                ship.append((week, pid, sku, order, order * prod.wholesale_price))

            active = promos[(promos.partner_id == pid) & (promos.sku == sku)
                            & (pd.to_datetime(promos.start_week) <= week) & (pd.to_datetime(promos.end_week) >= week)]
            price = prod.msrp * (1 - (active.discount.iloc[0] if len(active) else 0))
            # Data issue: DICK'S marks down One with no promo on the calendar
            if (pid, sku) == ("DKS", "ONE") and week >= pd.Timestamp("2026-12-12"):
                price = 169
            pos.append((week, pid, sku, sold, round(sold * price, 2)))
            inv.append((week, pid, sku, received, on_hand, sum(pipeline.values())))

pos = pd.DataFrame(pos, columns=["week_ending", "partner_id", "sku", "units_sold", "retail_sales"])
inv = pd.DataFrame(inv, columns=["week_ending", "partner_id", "sku", "units_received", "units_on_hand", "units_on_order"])
ship = pd.DataFrame(ship, columns=["week_ending", "partner_id", "sku", "units_shipped", "wholesale_revenue"])

# ------------------------------------------ plant realistic data problems
# 1. Best Buy's file for one week arrives twice
pos = pd.concat([pos, pos[(pos.partner_id == "BBY") & (pos.week_ending == "2026-12-12")]], ignore_index=True)
# 2. Virgin Megastore switches to its own product code
pos.loc[(pos.partner_id == "VMG") & (pos.sku == "PEAK") & (pos.week_ending >= "2026-11-14"), "sku"] = "WHP-PEAK-5.0"
# 3. Amazon UK never sent one week of Life sales
pos = pos[~((pos.partner_id == "AUK") & (pos.sku == "LIFE") & (pos.week_ending == "2026-10-24"))]
# 4. 180 units of Peak vanish from DICK'S stock count with no sale behind them
inv.loc[(inv.partner_id == "DKS") & (inv.sku == "PEAK") & (inv.week_ending >= "2026-12-05"), "units_on_hand"] -= 180

aliases = pd.DataFrame([("WHP-PEAK-5.0", "PEAK")], columns=["retailer_code", "sku"])
site_sales = pd.DataFrame(SITE_SALES, columns=["sale_name", "start_week", "end_week"])

DATA.mkdir(exist_ok=True)
for name, df in {
    "dim_partner": partners, "dim_product": products, "sku_alias": aliases,
    "promo_calendar": promos.drop(columns=["true_lift", "true_dip"]), "site_sales": site_sales,
    "raw_pos": pos, "raw_inventory": inv, "raw_shipments": ship,
}.items():
    df.to_csv(DATA / f"{name}.csv", index=False)

# Kept apart from the data so the promo method can be graded against the right answers
truth = {"site_sale_effect": SITE_SALE_EFFECT,
         "promos": promos.head(5)[["promo_name", "true_lift", "true_dip"]].to_dict("records")}
(DATA / "simulation_truth.json").write_text(json.dumps(truth, indent=2))
print(f"{len(pos):,} sales rows, {len(inv):,} inventory rows, {len(ship):,} shipment rows")
