-- Last 4 weeks vs the same 4 weeks a year ago, by partner and product.
-- expected_units = what the item would have sold had it grown like every other established item.
WITH latest AS (SELECT MAX(week_ending) AS wk FROM stg_pos),
item AS (
    SELECT
        partner, region, doors, product, category, wholesale_price,
        SUM(units_sold)   FILTER (week_ending >  wk - INTERVAL 28 DAY) AS units_l4w,
        SUM(retail_sales) FILTER (week_ending >  wk - INTERVAL 28 DAY) AS sales_l4w,
        SUM(units_sold)   FILTER (week_ending >  wk - INTERVAL 392 DAY AND week_ending <= wk - INTERVAL 364 DAY) AS units_ly,
        SUM(retail_sales) FILTER (week_ending >  wk - INTERVAL 392 DAY AND week_ending <= wk - INTERVAL 364 DAY) AS sales_ly
    FROM stg_pos
    JOIN dim_partner USING (partner_id)
    JOIN dim_product USING (sku)
    CROSS JOIN latest
    GROUP BY ALL
),
peers AS (  -- growth of everyone else, so an item is never compared with itself
    SELECT a.partner, a.product, SUM(b.units_l4w) / SUM(b.units_ly) - 1 AS peer_growth
    FROM item a
    JOIN item b ON b.units_ly > 0 AND (a.partner, a.product) <> (b.partner, b.product)
    GROUP BY ALL
)
SELECT
    item.*,
    units_l4w / NULLIF(units_ly, 0) - 1          AS unit_growth,
    peer_growth,
    units_ly * (1 + peer_growth)                 AS expected_units
FROM item
JOIN peers USING (partner, product)
WHERE list_contains($partners, partner) AND list_contains($products, product)
ORDER BY partner, product;
