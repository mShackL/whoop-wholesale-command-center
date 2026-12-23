-- Will each item run out before a new order could arrive, or is there too much?
-- December sales overstate January demand, so the last 4 weeks are scaled by how
-- sales moved over the same stretch last year (accounts live in both periods).
WITH latest AS (SELECT MAX(week_ending) AS wk FROM stg_pos),
season AS (
    SELECT
        (SUM(units_sold) FILTER (week_ending > wk - INTERVAL 364 DAY AND week_ending <= wk - INTERVAL 322 DAY) / 6.0)
      / (SUM(units_sold) FILTER (week_ending > wk - INTERVAL 392 DAY AND week_ending <= wk - INTERVAL 364 DAY) / 4.0) AS factor
    FROM stg_pos CROSS JOIN latest
),
demand AS (
    SELECT partner_id, sku, SUM(units_sold) / 4.0 AS avg_l4w
    FROM stg_pos CROSS JOIN latest
    WHERE week_ending > wk - INTERVAL 28 DAY
    GROUP BY ALL
),
position AS (
    SELECT
        partner, product, wholesale_price, units_on_hand, units_on_order, avg_l4w,
        avg_l4w * factor               AS weekly_demand,
        units_on_hand + units_on_order AS total_position
    FROM raw_inventory
    JOIN latest ON week_ending = wk
    JOIN demand USING (partner_id, sku)
    JOIN dim_partner USING (partner_id)
    JOIN dim_product USING (sku)
    CROSS JOIN season
)
SELECT
    *,
    units_on_hand  / avg_l4w                                                            AS weeks_on_hand_simple,
    units_on_hand  / weekly_demand                                                      AS weeks_on_hand,
    total_position / weekly_demand                                                      AS weeks_total,
    GREATEST(0, weekly_demand * $lead_time - total_position)                            AS units_short,
    GREATEST(0, weekly_demand * ($lead_time + $target_weeks) - total_position)          AS suggested_order,
    GREATEST(0, total_position - weekly_demand * ($lead_time + $target_weeks))          AS excess_units,
    CASE
        WHEN total_position / weekly_demand < $lead_time      THEN 'Stockout risk'
        WHEN total_position / weekly_demand > $overstock_weeks THEN 'Overstocked'
        ELSE 'Healthy'
    END AS status
FROM position
WHERE list_contains($partners, partner) AND list_contains($products, product)
ORDER BY weeks_total;
