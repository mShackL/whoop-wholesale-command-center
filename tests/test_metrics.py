"""Check the SQL against independent pandas maths and against the simulation's known answers."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
import db
import ulta

con = db.connect()
PARTNERS = [r[0] for r in con.execute("SELECT partner FROM dim_partner").fetchall()]
PRODUCTS = [r[0] for r in con.execute("SELECT product FROM dim_product").fetchall()]
FILTERS = dict(partners=PARTNERS, products=PRODUCTS)
TRUTH = json.loads((ROOT / "data" / "simulation_truth.json").read_text())


def test_scorecard_matches_pandas():
    pos = pd.read_csv(ROOT / "data" / "raw_pos.csv", parse_dates=["week_ending"])
    pos["sku"] = pos.sku.replace({"WHP-PEAK-5.0": "PEAK"})
    pos = pos.drop_duplicates(["week_ending", "partner_id", "sku"])
    recent = pos[pos.week_ending > pos.week_ending.max() - pd.Timedelta(days=28)]
    score = db.run(con, "scorecard", **FILTERS)
    assert score.units_l4w.sum() == recent.units_sold.sum()
    assert score.sales_l4w.sum() == pytest.approx(recent.retail_sales.sum())


def test_promo_method_finds_the_true_lift():
    result = db.run(con, "promo_results", margin=0.6, funding_share=0.5).dropna(subset="lift").set_index("promo_name")
    assert len(result) == len(TRUTH["promos"])
    for p in TRUTH["promos"]:
        assert 1 + result.lift[p["promo_name"]] == pytest.approx(p["true_lift"], abs=0.20)


def test_site_sale_effect_is_recovered():
    assert db.run(con, "site_sale_effect").effect.mean() == pytest.approx(TRUTH["site_sale_effect"], abs=0.04)


def test_every_planted_data_problem_is_caught_once():
    found = db.run(con, "data_checks").check_name.tolist()
    assert sorted(found) == ["Duplicate file", "Missing sales", "Stock does not add up",
                             "Unknown product code", "Unplanned discount"]


def test_more_opening_stock_never_hurts():
    met = [r["demand_met"] for r in ulta.opening_curve(0.75, 2, 10)]
    assert met == sorted(met)
