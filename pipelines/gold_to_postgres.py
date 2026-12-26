import os
from contextlib import closing
from pathlib import Path

import psycopg2
from pyspark.sql import SparkSession
from delta import configure_spark_with_delta_pip

GOLD_DIR = Path("data/lakehouse/gold")

PG_HOST = os.getenv("PG_HOST", "localhost")
PG_PORT = os.getenv("PG_PORT", "15432")
PG_DB = os.getenv("PG_DB", "tpvs_replica")
PG_USER = os.getenv("PG_USER", "tpvs_user")
PG_PASSWORD = os.getenv("PG_PASSWORD", "tpvs_password")
JDBC_URL = f"jdbc:postgresql://{PG_HOST}:{PG_PORT}/{PG_DB}"

GOLD_TABLES = [
    "ffs_settlement",
    "daily_zone_kpis",
    "machine_health",
    "ffs_anomalies",
]


def build_spark() -> SparkSession:
    builder = (
        SparkSession.builder
        .appName("TPVS-Gold-To-Postgres")
        .master("local[2]")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.hadoop.fs.file.impl", "org.apache.hadoop.fs.RawLocalFileSystem")
        .config("spark.sql.shuffle.partitions", "2")
    )
    return configure_spark_with_delta_pip(
        builder,
        extra_packages=["org.postgresql:postgresql:42.7.3"],
    ).getOrCreate()


def ensure_gold_schema() -> None:
    with closing(
        psycopg2.connect(
            host=PG_HOST,
            port=PG_PORT,
            dbname=PG_DB,
            user=PG_USER,
            password=PG_PASSWORD,
        )
    ) as connection:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute("CREATE SCHEMA IF NOT EXISTS gold")


def main():
    ensure_gold_schema()
    spark = build_spark()

    props = {
        "user": PG_USER,
        "password": PG_PASSWORD,
        "driver": "org.postgresql.Driver",
    }

    for table in GOLD_TABLES:
        path = GOLD_DIR / table
        df = spark.read.format("delta").load(str(path))
        target = f"gold.{table}"
        (
            df.write
            .mode("overwrite")
            .option("truncate", "true")
            .jdbc(url=JDBC_URL, table=target, properties=props)
        )
        print(f"  - Loaded {target}: {df.count()} rows")

    spark.stop()


if __name__ == "__main__":
    main()
