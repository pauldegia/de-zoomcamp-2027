import argparse
import time, resource
from pathlib import Path
from urllib.request import urlretrieve
import duckdb

parser = argparse.ArgumentParser(
    description="Ingest NYC Taxi data into DuckDB database."
)
parser.add_argument(
    "--service",
    choices=["green", "yellow"],
    default="green",
)
parser.add_argument(
    "--year", type=int, default=2026, help="Year of the taxi data to ingest."
)
parser.add_argument(
    "--month",
    type=int,
    choices=range(1, 13),
    default=1,
    help="Month of the taxi data to ingest.",
)

args = parser.parse_args()
print(args)
# ---------------


def format_cpu(seconds):
    if seconds < 1:
        return f"{seconds * 1000:.2f} ms"
    return f"{seconds:.2f} s"


# Measure time and Resource usage.
start_usage = resource.getrusage(resource.RUSAGE_SELF)
start_wall = time.perf_counter()

# Directory for raw data
data_dir = Path("data/raw")
data_dir.mkdir(parents=True, exist_ok=True)

# Source address
base_url = "https://d37ci6vzurychx.cloudfront.net"

# 1. Taxi trip records (Green)
trip_filename = f"{args.service}_tripdata_{args.year}-{args.month:02d}.parquet"

print(f"File will be as: {trip_filename}")

urlretrieve(
    f"{base_url}/trip-data/{trip_filename}",
    data_dir / trip_filename,
)

table_name = f"{args.service}_trips_{args.year}_{args.month:02d}"

print(f"File: {trip_filename}")
print(f"Table: {table_name}")

# 2. Taxi zone lookup.
urlretrieve(
    f"{base_url}/misc/taxi_zone_lookup.csv",
    data_dir / "taxi_zone_lookup.csv",
)

print("Annoucment: Finish downloading files.OK!")

# Ingest with Python to DuckDB
db_path = data_dir.parent / "nyc_taxi.duckdb"
trips_path = data_dir / trip_filename  # green_tripdata_2026-01.parquet

# Create database if it doesn't exist.
with duckdb.connect(str(db_path)) as connection:
    # 1. Create table and load data from Parquet. (green-trip). Use table name as trip_filename
    connection.execute(
        f"""
        CREATE OR REPLACE TABLE "{table_name}" AS 
        SELECT *
        FROM read_parquet(?)
    """,
        [str(trips_path)],
    )
    # 2. Create table and load data from CSV. (taxi-zone)
    connection.execute(
        """
        CREATE OR REPLACE TABLE taxi_zones AS
        SELECT *
        FROM read_csv(?, header = true)
    """,
        [str(data_dir / "taxi_zone_lookup.csv")],
    )

    # Check the number of records ingested.
    connection.sql(f"""
        SELECT '{table_name}' AS table_name, COUNT(*) AS total_rows
        FROM {table_name}

        UNION ALL

        SELECT 'taxi_zones' AS table_name, COUNT(*) AS total_rows
        FROM taxi_zones
    """).show()


# end of chechking performance.
end_usage = resource.getrusage(resource.RUSAGE_SELF)
wall_time = time.perf_counter() - start_wall

user_time = end_usage.ru_utime - start_usage.ru_utime
sys_time = end_usage.ru_stime - start_usage.ru_stime
total_cpu_time = user_time + sys_time

print(
    f"CPU times: user {format_cpu(user_time)}, "
    f"sys: {format_cpu(sys_time)}, "
    f"total: {format_cpu(total_cpu_time)}"
)
print(f"Wall time: {wall_time:.3f} s")
