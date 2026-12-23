-- Weekly units bought by shoppers (sell-through) and shipped by WHOOP (sell-in)
WITH sold AS (
    SELECT week_ending, partner_id, SUM(units_sold) AS units_sold, SUM(retail_sales) AS retail_sales
    FROM stg_pos JOIN dim_product USING (sku)
    WHERE list_contains($products, product)
    GROUP BY ALL
),
shipped AS (
    SELECT week_ending, partner_id, SUM(units_shipped) AS units_shipped
    FROM raw_shipments JOIN dim_product USING (sku)
    WHERE list_contains($products, product)
    GROUP BY ALL
)
SELECT s.week_ending, p.partner, s.units_sold, s.retail_sales, COALESCE(h.units_shipped, 0) AS units_shipped
FROM sold s
JOIN dim_partner p USING (partner_id)
LEFT JOIN shipped h USING (week_ending, partner_id)
WHERE list_contains($partners, p.partner)
ORDER BY s.week_ending, p.partner;
