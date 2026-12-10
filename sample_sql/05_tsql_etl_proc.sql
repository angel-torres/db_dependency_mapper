CREATE OR ALTER PROCEDURE [dbo].[usp_Load_Daily_Sales_Summary]
AS
BEGIN
    SET NOCOUNT ON;

    WITH [CTE_FilteredOrders] AS (
        SELECT [order_id], [customer_id], [order_total]
        FROM [dbo].[raw_orders]
        WHERE [order_total] > 0
    ),
    [CTE_Enriched] AS (
        SELECT f.[order_id], c.[region], f.[order_total]
        FROM [CTE_FilteredOrders] f
        INNER JOIN [dbo].[raw_customers] c ON f.[customer_id] = c.[customer_id]
    )
    INSERT INTO [dbo].[fact_daily_sales] ([order_id], [region], [order_total])
    SELECT [order_id], [region], [order_total]
    FROM [CTE_Enriched];

    MERGE INTO [dbo].[dim_region_totals] AS tgt
    USING [dbo].[fact_daily_sales] AS src
        ON tgt.[region] = src.[region]
    WHEN MATCHED THEN
        UPDATE SET tgt.[total_sales] = src.[order_total];
END
GO