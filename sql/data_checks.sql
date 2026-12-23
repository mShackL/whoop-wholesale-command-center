-- Automated checks on the raw retailer files. One row per problem found.
WITH dupes AS (
    SELECT partner, week_ending, COUNT(*) AS n FROM (
        SELECT partner_id, week_ending, sku FROM raw_pos GROUP BY ALL HAVING COUNT(*) > 1
    ) JOIN dim_partner USING (partner_id) GROUP BY ALL
),
codes AS (
    SELECT partner, r.sku, MIN(week_ending) AS week_ending, COUNT(*) AS n, ANY_VALUE(a.sku) AS mapped
    FROM raw_pos r JOIN dim_partner USING (partner_id) LEFT JOIN sku_alias a ON a.retailer_code = r.sku
    WHERE r.sku NOT IN (SELECT sku FROM dim_product) GROUP BY partner, r.sku
),
gaps AS (  -- stock was reported but sales were not
    SELECT partner, product, i.week_ending
    FROM raw_inventory i JOIN dim_partner USING (partner_id) JOIN dim_product USING (sku)
    ANTI JOIN stg_pos s ON s.partner_id = i.partner_id AND s.sku = i.sku AND s.week_ending = i.week_ending
),
rolled AS (  -- last week's stock + received - sold should equal this week's stock
    SELECT i.partner_id, i.sku, i.week_ending,
        i.units_on_hand - (LAG(i.units_on_hand) OVER w + i.units_received - s.units_sold) AS diff
    FROM raw_inventory i JOIN stg_pos s USING (partner_id, sku, week_ending)
    WINDOW w AS (PARTITION BY i.partner_id, i.sku ORDER BY i.week_ending)
    QUALIFY LAG(i.week_ending) OVER w = i.week_ending - INTERVAL 7 DAY
),
price AS (
    SELECT partner, product, MIN(week_ending) AS week_ending, COUNT(*) AS n,
        SUM(retail_sales) / SUM(units_sold) AS avg_price, ANY_VALUE(msrp) AS msrp
    FROM stg_pos s JOIN dim_partner USING (partner_id) JOIN dim_product USING (sku)
    WHERE units_sold > 0 AND retail_sales / units_sold < msrp * 0.95
      AND NOT EXISTS (SELECT 1 FROM promo_calendar c WHERE c.partner_id = s.partner_id AND c.sku = s.sku
                      AND s.week_ending BETWEEN c.start_week AND c.end_week)
    GROUP BY ALL
)
SELECT 'Duplicate file' AS check_name, partner, week_ending, 'Fixed automatically' AS status,
       n || ' rows were sent twice; one copy kept' AS detail FROM dupes
UNION ALL
SELECT 'Unknown product code', partner, week_ending,
       CASE WHEN mapped IS NULL THEN 'Needs follow-up' ELSE 'Fixed automatically' END,
       '"' || sku || '" on ' || n || ' rows' || COALESCE('; mapped to ' || mapped, '; not mapped') FROM codes
UNION ALL
SELECT 'Missing sales', partner, week_ending, 'Needs follow-up', product || ' stock was reported but sales were not' FROM gaps
UNION ALL
SELECT 'Stock does not add up', partner, week_ending, 'Needs follow-up',
       product || ' count is off by ' || CAST(diff AS INT) || ' units after sales and deliveries'
FROM rolled JOIN dim_partner USING (partner_id) JOIN dim_product USING (sku) WHERE ABS(diff) > 25
UNION ALL
SELECT 'Unplanned discount', partner, week_ending, 'Needs follow-up',
       product || ' sold at $' || CAST(ROUND(avg_price) AS INT) || ' vs $' || msrp || ' list for ' || n || ' weeks, no promo on the calendar' FROM price
ORDER BY status DESC, week_ending DESC;
