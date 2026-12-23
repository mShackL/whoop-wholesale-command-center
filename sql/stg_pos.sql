-- Clean retailer sales data before anything else uses it.
-- 1) translate retailer product codes to ours  2) drop files that were sent twice
CREATE OR REPLACE VIEW stg_pos AS
WITH mapped AS (
    SELECT r.week_ending, r.partner_id, COALESCE(a.sku, r.sku) AS sku, r.units_sold, r.retail_sales
    FROM raw_pos r
    LEFT JOIN sku_alias a ON a.retailer_code = r.sku
)
SELECT *
FROM mapped
QUALIFY ROW_NUMBER() OVER (PARTITION BY week_ending, partner_id, sku ORDER BY units_sold DESC) = 1;
