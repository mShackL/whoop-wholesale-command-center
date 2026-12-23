-- Did each promo create new sales, or just move them earlier?
-- Compares the promoted item with the SAME product at retailers not running a promo
-- (difference-in-differences). Windows: 4 weeks before, the promo, 3 weeks after.
WITH promo AS (
    SELECT *,
        start_week - INTERVAL 28 DAY AS pre_start,
        end_week   + INTERVAL 21 DAY AS post_end,
        date_diff('week', start_week, end_week) + 1 AS n_weeks
    FROM promo_calendar
),
controls AS (  -- retailers that make a fair comparison for each promo
    SELECT p.promo_id, c.partner_id
    FROM promo p
    JOIN dim_partner c
      ON c.partner_id <> p.partner_id
     AND c.launch_week <= p.pre_start - INTERVAL 56 DAY      -- past its launch ramp
    WHERE NOT EXISTS (                                       -- not running its own promo nearby
        SELECT 1 FROM promo x
        WHERE x.partner_id = c.partner_id AND x.sku = p.sku
          AND x.start_week <= p.post_end AND x.post_end >= p.pre_start)
),
tagged AS (
    SELECT p.promo_id, s.partner_id = p.partner_id AS treated, s.units_sold,
        CASE WHEN s.week_ending < p.start_week THEN 'pre'
             WHEN s.week_ending <= p.end_week  THEN 'promo'
             ELSE 'post' END AS period
    FROM promo p
    JOIN stg_pos s ON s.sku = p.sku AND s.week_ending BETWEEN p.pre_start AND p.post_end
    WHERE s.partner_id = p.partner_id
       OR (p.promo_id, s.partner_id) IN (SELECT (promo_id, partner_id) FROM controls)
),
sums AS (
    SELECT promo_id,
        SUM(units_sold) FILTER (treated AND period = 'pre')   / 4.0 AS t_pre,
        SUM(units_sold) FILTER (treated AND period = 'promo')       AS promo_units,
        SUM(units_sold) FILTER (treated AND period = 'post')        AS post_units,
        SUM(units_sold) FILTER (NOT treated AND period = 'pre')   / 4.0 AS c_pre,
        SUM(units_sold) FILTER (NOT treated AND period = 'promo')       AS c_promo,
        SUM(units_sold) FILTER (NOT treated AND period = 'post')        AS c_post
    FROM tagged GROUP BY promo_id
),
effect AS (
    SELECT p.*, s.promo_units,
        t_pre * c_promo / c_pre               AS baseline_units,   -- expected with no promo
        promo_units - t_pre * c_promo / c_pre AS extra_during,
        post_units  - t_pre * c_post  / c_pre AS change_after      -- negative = pulled forward
    FROM promo p JOIN sums s USING (promo_id)
)
SELECT
    promo_name, partner, product, start_week, discount, promo_units, baseline_units,
    promo_units / baseline_units - 1  AS lift,
    extra_during, change_after,
    extra_during + change_after       AS net_new_units,
    (extra_during + change_after) * wholesale_price * $margin        AS profit_from_new_units,
    promo_units * msrp * discount * $funding_share                   AS promo_cost,
    (extra_during + change_after) * wholesale_price * $margin
        - promo_units * msrp * discount * $funding_share             AS net_profit
FROM effect
JOIN dim_partner USING (partner_id)
JOIN dim_product USING (sku)
ORDER BY start_week, partner, product;
