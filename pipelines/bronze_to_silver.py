from pathlib import Path
from pyspark.sql import SparkSession, functions as F
from delta import configure_spark_with_delta_pip

SEED_DIR = Path("data/seed_historical")
SILVER_DIR = Path("data/lakehouse/silver")


def build_spark() -> SparkSession:
    builder = (
        SparkSession.builder
        .appName("TPVS-Bronze-To-Silver")
        .master("local[2]")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.hadoop.fs.file.impl", "org.apache.hadoop.fs.RawLocalFileSystem")
        .config("spark.sql.shuffle.partitions", "2")
    )
    return configure_spark_with_delta_pip(builder).getOrCreate()


def read_csv(spark: SparkSession, filename: str):
    return (
        spark.read
        .option("header", "true")
        .option("multiLine", "true")
        .option("escape", '"')
        .csv(str(SEED_DIR / filename))
    )


def main():
    spark = build_spark()
    SILVER_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Machines
    machines = read_csv(spark, "sample_machines.csv").select(
        "id", "serial_number", "status", "agent_id", "created_at", "updated_at"
    )
    machines.write.format("delta").mode("overwrite").save(str(SILVER_DIR / "machines"))

    # 2. Missions
    missions = read_csv(spark, "sample_missions.csv").withColumn(
        "mission_date", F.to_date("mission_date")
    )
    missions.write.format("delta").mode("overwrite").save(str(SILVER_DIR / "missions"))

    # 3. FFS (clean + data quality flags from data dictionary)
    ffs = (
        read_csv(spark, "sample_ffs.csv")
        .withColumn("service_number", F.col("service_number").cast("string"))
        .withColumn("mission_date", F.to_date("mission_date"))
        .withColumn("effective_service_date", F.to_date("effective_service_date"))
        .withColumn("service_open", F.to_timestamp("service_open"))
        .withColumn("service_close", F.to_timestamp("service_close"))
        .withColumn("grand_total", F.col("grand_total").cast("decimal(12,2)"))
        .withColumn(
            "duration_hours",
            (F.unix_timestamp("service_close") - F.unix_timestamp("service_open")) / 3600.0,
        )
        .withColumn(
            "dq_invalid_duration",
            F.when(
                F.col("duration_hours").isNotNull()
                & ((F.col("duration_hours") < 0) | (F.col("duration_hours") > 24)),
                F.lit(True),
            ).otherwise(F.lit(False)),
        )
        .withColumn(
            "dq_date_anomaly",
            F.when(
                F.col("effective_service_date").isNotNull()
                & (
                    (F.col("effective_service_date") > F.col("mission_date"))
                    | (F.datediff("mission_date", "effective_service_date") > 30)
                ),
                F.lit(True),
            ).otherwise(F.lit(False)),
        )
        .withColumn("is_deleted", F.col("status") == F.lit("deleted"))
    )
    ffs.write.format("delta").mode("overwrite").save(str(SILVER_DIR / "ffs"))

    # 4. Transactions (RGPD: drop sensitive free-text columns)
    sensitive_cols = [
        "notes",
        "rejection_reason",
        "admin_confirmation_reason",
        "manual_override_reason",
        "financial_effect_reversal_reason",
    ]
    transactions = (
        read_csv(spark, "sample_transactions.csv")
        .drop(*sensitive_cols)
        .withColumn("amount", F.col("amount").cast("decimal(12,2)"))
        .withColumn("ffs_total_amount", F.col("ffs_total_amount").cast("decimal(12,2)"))
        .withColumn("difference", F.col("difference").cast("decimal(12,2)"))
        .withColumn("unexplained_difference", F.col("unexplained_difference").cast("decimal(12,2)"))
        .withColumn("is_overpaid", F.col("difference") > 0)
        .withColumn("is_underpaid", F.col("difference") < 0)
    )
    transactions.write.format("delta").mode("overwrite").save(str(SILVER_DIR / "transactions"))

    # 5. Transaction–FFS Links (aggregated helper ready for Gold joins)
    links = (
        read_csv(spark, "sample_transaction_ffs_links.csv")
        .withColumn("allocated_amount", F.col("allocated_amount").cast("decimal(12,2)"))
        .withColumn("is_active", F.col("is_active") == F.lit("True"))
        .withColumn("is_active_settlement", F.col("is_active_settlement") == F.lit("True"))
    )
    links.write.format("delta").mode("overwrite").save(str(SILVER_DIR / "transaction_ffs_links"))

    # Summary output
    print("Silver Delta tables written to:", SILVER_DIR.resolve())
    for name, df in [
        ("machines", machines),
        ("missions", missions),
        ("ffs", ffs),
        ("transactions", transactions),
        ("transaction_ffs_links", links),
    ]:
        print(f"  - {name}: {df.count()} rows")

    print("  - ffs dq_invalid_duration:", ffs.filter("dq_invalid_duration").count())
    print("  - ffs dq_date_anomaly:", ffs.filter("dq_date_anomaly").count())
    print("  - ffs is_deleted:", ffs.filter("is_deleted").count())
    spark.stop()


if __name__ == "__main__":
    main()
