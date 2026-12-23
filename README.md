# Wholesale Command Center for WHOOP

**Which retail partners need attention this week, and what should we do?**

A Streamlit dashboard built for my application to the Business Analyst II, Commercial Analytics (Wholesale) role at WHOOP. Independent portfolio project, not affiliated with WHOOP.

![Dashboard](docs/screenshot.png)

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

## What's inside

| Tab | Question it answers |
|---|---|
| This week | What are the most important things to act on, and how is each retailer doing? |
| Inventory | Who will run out before a new order arrives, and who has too much? |
| Promotions | Did discounts create new sales, or just move them earlier? |
| Ulta launch | How many units should each store open with? |
| Data quality | Can we trust the numbers, and how is each metric defined? |

`sql/site_sale_effect.sql` is an extra analysis (do WHOOP.com sales take customers from retailers?) that isn't shown in the app.

## About the data

**Real:** retailer names, product names, US device prices, Coolblue's 20 stores, and the March 2027 Ulta launch.
**Made up:** everything else, including sales, inventory, promotions, other store counts, band prices and wholesale prices.

`generate_data.py` creates the data, including five deliberate errors in the retailer files for the data checks to catch.

## Three choices worth explaining

1. **January demand, not December demand.** Dividing stock by recent sales in December makes everything look short. Expected demand is scaled by how sales moved over the same weeks last year.
2. **Promotions are compared with a control group.** Each promoted product is measured against the same product at retailers with no promo. Black Friday is reported as unmeasurable, because every retailer ran it at once.
3. **The method is tested against known answers.** The data is simulated, so the true effect of each promo is known. The tests check that the SQL recovers it (`tests/test_metrics.py`).

## Limits

- Expected demand uses one seasonal factor for all products and retailers. With more history, each should have its own.
- "Too close to call" is a simple 10% cutoff, not a statistical test.
- Promo profit leaves out membership renewals, so it is a low estimate.
- Ulta store count and demand are assumptions, not forecasts.

## How it's built

`sql/` holds every metric as plain SQL, run by DuckDB. `db.py` loads the data, `ulta.py` is the launch model and `app.py` is the interface. In a company setting, the SQL would become warehouse models, with Sigma (or similar) on top.

Run the tests with `pip install pytest && python -m pytest`.
