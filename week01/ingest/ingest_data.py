import click
import pandas as pd
from sqlalchemy import create_engine
from tqdm.auto import tqdm

# 1. Column types (same as the notebook)
dtype = {
    "VendorID": "Int64",
    "passenger_count": "Int64",
    "trip_distance": "float64",
    "RatecodeID": "Int64",
    "store_and_fwd_flag": "string",
    "PULocationID": "Int64",
    "DOLocationID": "Int64",
    "payment_type": "Int64",
    "fare_amount": "float64",
    "extra": "float64",
    "mta_tax": "float64",
    "tip_amount": "float64",
    "tolls_amount": "float64",
    "improvement_surcharge": "float64",
    "total_amount": "float64",
    "congestion_surcharge": "float64",
}

parse_dates = ["tpep_pickup_datetime", "tpep_dropoff_datetime"]


# 2. Settings you can change when running the script
@click.command()
@click.option("--pg-user", default="root", help="PostgreSQL user")
@click.option("--pg-pass", default="root", help="PostgreSQL password")
@click.option("--pg-host", default="localhost", help="PostgreSQL host")
@click.option("--pg-port", default=5432, type=int, help="PostgreSQL port")
@click.option("--pg-db", default="ny_taxi", help="Database name")
@click.option("--target-table", default="yellow_taxi_data", help="Table to load into")
@click.option("--url", default="yellow_tripdata_2021-01.csv.gz", help="CSV file path or URL")
@click.option("--chunksize", default=100000, type=int, help="Rows per chunk")
def run(pg_user, pg_pass, pg_host, pg_port, pg_db, target_table, url, chunksize):
    # 3. Connect to the database
    engine = create_engine(
        f"postgresql+psycopg://{pg_user}:{pg_pass}@{pg_host}:{pg_port}/{pg_db}"
    )

    # 4. Read the file in chunks
    df_iter = pd.read_csv(
        url,
        dtype=dtype,
        parse_dates=parse_dates,
        iterator=True,
        chunksize=chunksize,
    )

    # 5. Load each chunk
    first = True
    total_rows = 0
    for df_chunk in tqdm(df_iter):
        if first:
            df_chunk.head(0).to_sql(name=target_table, con=engine, if_exists="replace")
            first = False
        df_chunk.to_sql(name=target_table, con=engine, if_exists="append")
        total_rows += len(df_chunk)

    print(f"Done: {total_rows} rows loaded into {target_table}")


# 6. Run the command when the file is executed
if __name__ == "__main__":
    run()
