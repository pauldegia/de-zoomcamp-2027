""" 
SQL Joins, Aggregations, and Window Functions
Overview:
Once raw 2026 NYC Taxi data is loaded into DuckDB, you use analytical SQL to combine trip records with zone metadata, summarize metrics, and compute rankings and rolling calculations.

Topics Covered:
1. Joining trip records with taxi_zone_lookup to enrich pickup and dropoff locations
2. Grouping and aggregating trip counts, distances, and revenue by zone and time
3. Structuring readable multi-step queries with Common Table Expressions (CTEs)
4. Applying window functions (ROW_NUMBER, RANK, SUM() OVER, LAG) for per-zone and time-series analysis
"""

-- I.JOIN: Mở rộng dữ liệu chuyến đi với thông tin khu vực pickup & dropoff
SELECT
    t.lpep_pickup_datetime AS pickup_time,
    pickup.Zone AS pickup_zone,
    dropoff.Zone AS dropoff_zone,
    t.trip_distance,
    t.total_amount
FROM green_trips_2026_01 AS t

LEFT JOIN taxi_zones AS pickup
    ON t.PULocationID = pickup.LocationID

LEFT JOIN taxi_zones AS dropoff
    ON t.DOLocationID = dropoff.LocationID

LIMIT 10;

-- II. GROUPING & AGGREGATING:
-- trip counts, distances, and revenue by pickup zone and hour of day

-- 10 khu vuc pickup co chuyen di nhieu nhat(trip_count)
SELECT
    z.LocationID,
    z.Zone,
    COUNT(*) AS trip_count,
    AVG(t.trip_distance) AS avg_distance,
    SUM(t.total_amount) AS total_amount
FROM green_trips_2026_01 AS t
LEFT JOIN taxi_zones AS z
    ON t.PULocationID = z.LocationID
GROUP BY
    z.LocationID,
    z.Zone
ORDER BY trip_count DESC
LIMIT 10;

--doanh thu theo ngay,gio pickup
SELECT
    DATE_TRUNC('hour', lpep_pickup_datetime) AS pickup_hour,
    SUM(total_amount) AS revenue
FROM green_trips_2026_01
GROUP BY pickup_hour
ORDER BY pickup_hour;
--doanh thu theo gio pickup(trong ngay). lam tron %.2f revenue.
SELECT
    EXTRACT(HOUR FROM lpep_pickup_datetime) AS pickup_hour,
    ROUND(SUM(total_amount), 2) AS revenue
FROM green_trips_2026_01
GROUP BY pickup_hour
ORDER BY pickup_hour;

III. CTEs: Structuring multi-step queries with Common Table Expressions
-- Counting short trips (< 1 mile)
WITH 
january_trips AS (
    SELECT trip_distance
    FROM green_trips_2026_01
    WHERE lpep_pickup_datetime >= TIMESTAMP '2026-01-01'
      AND lpep_pickup_datetime < TIMESTAMP '2026-02-01'
),

trip_counts AS (
    SELECT
        COUNT(*) AS total_trips,
        COUNT(*) FILTER (
            WHERE trip_distance <= 1
        ) AS short_trips
    FROM january_trips
)

SELECT
    total_trips, short_trips
FROM trip_counts;

-- count short trips by pickup day. USE CTEs, LAG()
WITH daily_short_trips AS (
    SELECT
        CAST(lpep_pickup_datetime AS DATE) AS pickup_day,
        COUNT(*) AS short_trips
    FROM green_trips_2026_01
    WHERE trip_distance <= 1
    GROUP BY pickup_day
)

SELECT
    pickup_day,
    short_trips,
    short_trips - LAG(short_trips) OVER (
        ORDER BY pickup_day
    ) AS change,
    SUM(short_trips) OVER (
        ORDER BY pickup_day
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS cumulative_short_trips
FROM daily_short_trips
ORDER BY pickup_day;

-- pickup day with the longest trip distance. Use CTEs, RANK()
WITH daily_longest AS (
    SELECT
        CAST(lpep_pickup_datetime AS DATE) AS pickup_day,
        MAX(trip_distance) AS longest_distance
    FROM green_trips_2026_01
    WHERE trip_distance < 100
    GROUP BY pickup_day
),
ranked_days AS (
    SELECT
        *,
        RANK() OVER (
            ORDER BY longest_distance DESC
        ) AS distance_rank
    FROM daily_longest
)

SELECT pickup_day, longest_distance
FROM ranked_days
WHERE distance_rank = 1;

-- 15/1/2026: Top 3 pickup zones by revenue. Use CTEs, ROW_NUMBER()
WITH zone_revenue AS (
    SELECT
        z.Borough,
        z.LocationID,
        z.Zone,
        SUM(t.total_amount) AS revenue
    FROM green_trips_2026_01 AS t
    LEFT JOIN taxi_zones AS z
        ON t.PULocationID = z.LocationID
    WHERE t.lpep_pickup_datetime >= TIMESTAMP '2026-01-15'
      AND t.lpep_pickup_datetime < TIMESTAMP '2026-01-16'
    GROUP BY z.Borough, z.LocationID, z.Zone
),
ranked_zones AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY Borough
            ORDER BY revenue DESC, LocationID
        ) AS position
    FROM zone_revenue
)

SELECT
    Borough,
    Zone,
    ROUND(revenue, 2) AS revenue,
    position
FROM ranked_zones
WHERE position <= 3
ORDER BY Borough, position;

-- if pickup zone is 'East Harlem North', which dropoff zone with the largest tip amount. Use CTEs, RANK()
WITH zone_tips AS (
    SELECT
        dropoff.LocationID,
        dropoff.Zone AS dropoff_zone,
        MAX(t.tip_amount) AS largest_tip
    FROM green_trips_2026_01 AS t
    JOIN taxi_zones AS pickup
        ON t.PULocationID = pickup.LocationID
    JOIN taxi_zones AS dropoff
        ON t.DOLocationID = dropoff.LocationID
    WHERE pickup.Zone = 'East Harlem North'
    GROUP BY dropoff.LocationID, dropoff.Zone
),
ranked_tips AS (
    SELECT
        *,
        RANK() OVER (
            ORDER BY largest_tip DESC
        ) AS tip_rank
    FROM zone_tips
)

SELECT dropoff_zone, largest_tip
FROM ranked_tips
WHERE tip_rank = 1;