-- When WHOOP.com runs a US sale, do US retailers sell less?
-- Compares each US retailer's change with retailers outside the US, which the sale can't touch.
WITH dev AS (
    SELECT e.sale_name, d.partner, d.is_us, s.week_ending >= e.start_week AS during, s.units_sold
    FROM site_sales e
    JOIN stg_pos s ON s.week_ending BETWEEN e.start_week - INTERVAL 28 DAY AND e.end_week
    JOIN dim_partner d USING (partner_id)
    JOIN dim_product p USING (sku)
    WHERE p.category = 'Device'
      AND d.launch_week <= e.start_week - INTERVAL 84 DAY
      AND NOT EXISTS (   -- skip items affected by their own promo
          SELECT 1 FROM promo_calendar x
          WHERE x.partner_id = s.partner_id AND x.sku = s.sku
            AND x.start_week <= e.end_week AND x.end_week + INTERVAL 21 DAY >= e.start_week - INTERVAL 28 DAY)
),
change AS (
    SELECT sale_name, partner, is_us,
        (SUM(units_sold) FILTER (during) / 2.0) / (SUM(units_sold) FILTER (NOT during) / 4.0) AS ratio
    FROM dev GROUP BY ALL
),
control AS (
    SELECT sale_name,
        (SUM(units_sold) FILTER (during) / 2.0) / (SUM(units_sold) FILTER (NOT during) / 4.0) AS ratio
    FROM dev WHERE NOT is_us GROUP BY ALL
)
SELECT c.sale_name, c.partner, c.ratio / k.ratio - 1 AS effect
FROM change c JOIN control k USING (sale_name)
WHERE c.is_us
ORDER BY sale_name, partner;
