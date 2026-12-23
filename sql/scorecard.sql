-- One row per retail partner: sales, growth, sell-through rate, sales per door
WITH latest AS (SELECT MAX(week_ending) AS wk FROM stg_pos),
sales AS (
    SELECT
        partner_id,
        SUM(units_sold)   FILTER (week_ending > wk - INTERVAL 28 DAY) AS units_l4w,
        SUM(retail_sales) FILTER (week_ending > wk - INTERVAL 28 DAY) AS sales_l4w,
        SUM(retail_sales) FILTER (week_ending > wk - INTERVAL 392 DAY AND week_ending <= wk - INTERVAL 364 DAY) AS sales_ly
    FROM stg_pos JOIN dim_product USING (sku) CROSS JOIN latest
    WHERE list_contains($products, product)
    GROUP BY partner_id
),
stock AS (
    SELECT partner_id, SUM(units_on_hand) AS on_hand
    FROM raw_inventory JOIN dim_product USING (sku) CROSS JOIN latest
    WHERE week_ending = wk AND list_contains($products, product)
    GROUP BY partner_id
)
SELECT
    partner, region,
    sales_l4w,
    sales_l4w / NULLIF(sales_ly, 0) - 1       AS sales_growth,
    units_l4w,
    units_l4w / (units_l4w + on_hand)         AS sell_through_rate,
    units_l4w / 4.0 / doors                   AS units_per_door_per_week,
    on_hand
FROM sales
JOIN stock USING (partner_id)
JOIN dim_partner USING (partner_id)
WHERE list_contains($partners, partner)
ORDER BY sales_l4w DESC;
