"""Tests for the ingestion settings in ingest/ingest_data.py.

They check that the column types the pipeline relies on are applied
correctly when a taxi CSV is read. No database or data file is needed:
a tiny sample CSV is defined below.
"""

import io
import sys
from pathlib import Path

import pandas as pd

# Make the ingest/ folder importable from tests/
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingest"))

from ingest_data import dtype, parse_dates  # noqa: E402

# Two trips in the same layout as the NYC yellow taxi file.
# The second trip has an empty passenger_count on purpose.
SAMPLE_CSV = """VendorID,tpep_pickup_datetime,tpep_dropoff_datetime,passenger_count,trip_distance,RatecodeID,store_and_fwd_flag,PULocationID,DOLocationID,payment_type,fare_amount,extra,mta_tax,tip_amount,tolls_amount,improvement_surcharge,total_amount,congestion_surcharge
1,2021-01-01 00:30:10,2021-01-01 00:36:12,1,2.10,1,N,142,43,2,8.0,3.0,0.5,0.0,0.0,0.3,11.8,2.5
2,2021-01-01 00:51:20,2021-01-01 00:52:19,,0.20,1,N,238,151,2,3.0,0.5,0.5,0.0,0.0,0.3,4.3,0.0
"""


def read_sample():
    return pd.read_csv(io.StringIO(SAMPLE_CSV), dtype=dtype, parse_dates=parse_dates)


def test_every_column_has_a_type():
    # Every column in the file is covered by either dtype or parse_dates,
    # so pandas never has to guess a type.
    df = read_sample()
    typed_columns = set(dtype) | set(parse_dates)
    assert set(df.columns) == typed_columns


def test_datetime_columns_are_parsed():
    df = read_sample()
    for col in parse_dates:
        assert pd.api.types.is_datetime64_any_dtype(df[col]), col


def test_missing_passenger_count_stays_null():
    # Int64 (capital I) allows missing values, so the blank stays NULL
    # instead of failing or turning into a float.
    df = read_sample()
    assert df["passenger_count"].isna().sum() == 1
    assert str(df["passenger_count"].dtype) == "Int64"


def test_amounts_are_numeric():
    df = read_sample()
    for col in ["fare_amount", "tip_amount", "total_amount"]:
        assert pd.api.types.is_float_dtype(df[col]), col
