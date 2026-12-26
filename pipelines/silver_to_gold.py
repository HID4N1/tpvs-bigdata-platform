from pathlib import Path
from pyspark.sql import SparkSession, functions as F
from delta import configure_spark_with_delta_pip

SILVER_DIR = Path("data/lakehouse/silver")
GOLD_DIR = Path("data/lakehouse/gold")


def build_spark() -> SparkSession:
    builder = (
        SparkSession.builder
        .appName("TPVS-Silver-To-Gold")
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


def read_silver(spark: SparkSession, name: str):
    return spark.read.format("delta").load(str(SILVER_DIR / name))


def main():
    spark = build_spark()
    GOLD_DIR.mkdir(parents=True, exist_ok=True)

    machines = read_silver(spark, "machines")
    missions = read_silver(spark, "missions")
    ffs = read_silver(spark, "ffs")
    links = read_silver(spark, "transaction_ffs_links")

    # Non-deleted FFS for business metrics
    ffs_active = ffs.filter(~F.col("is_deleted"))

    # 1. Pre-aggregate active settlement links per ffs_id (prevents double-counting grand_total)
    ffs_links_agg = (
        links.filter(F.col("is_active_settlement"))
        .groupBy("ffs_id")
        .agg(
            F.sum("allocated_amount").cast("decimal(12,2)").alias("total_settled_amount"),
            F.count("*").alias("settlement_link_count"),
        )
    )

    # 2. Gold Table: ffs_settlement
    gold_ffs_settlement = (
        ffs_active.filter(F.col("status") == "approved")
        .join(ffs_links_agg, ffs_active.id == ffs_links_agg.ffs_id, "left")
        .drop(ffs_links_agg.ffs_id)
        .withColumn("total_settled_amount", F.coalesce(F.col("total_settled_amount"), F.lit(0).cast("decimal(12,2)")))
        .withColumn("outstanding_amount", (F.col("grand_total") - F.col("total_settled_amount")).cast("decimal(12,2)"))
        .withColumn(
            "settlement_status",
            F.when(F.col("total_settled_amount") == 0, "unpaid")
            .when(F.col("outstanding_amount") > 0, "partial")
            .otherwise("settled"),
        )
        .select(
            "id",
            "mission_id",
            "mission_date",
            "effective_service_date",
            "tpvs_machine_id",
            "tpvs_machine__serial_number",
            "agent_id",
            "agent__badge_number",
            "grand_total",
            "total_settled_amount",
            "outstanding_amount",
            "settlement_status",
            "settlement_link_count",
            "dq_invalid_duration",
            "dq_date_anomaly",
        )
    )
    gold_ffs_settlement.write.format("delta").mode("overwrite").save(str(GOLD_DIR / "ffs_settlement"))

    # 3. Gold Table: daily_zone_kpis
    gold_daily_zone_kpis = (
        missions.alias("m")
        .join(ffs_active.alias("f"), F.col("m.id") == F.col("f.mission_id"), "left")
        .groupBy(F.col("m.mission_date"), F.col("m.zone"), F.col("m.station"))
        .agg(
            F.countDistinct("m.id").alias("mission_count"),
            F.count("f.id").alias("ffs_count"),
            F.sum(F.coalesce(F.col("f.grand_total"), F.lit(0))).cast("decimal(14,2)").alias("total_revenue_mad"),
            F.avg(
                F.when(~F.col("f.dq_invalid_duration"), F.col("f.duration_hours"))
            ).alias("avg_service_duration_hours"),
            F.sum(F.when(F.col("f.dq_date_anomaly"), 1).otherwise(0)).alias("date_anomaly_count"),
        )
    )
    gold_daily_zone_kpis.write.format("delta").mode("overwrite").save(str(GOLD_DIR / "daily_zone_kpis"))

    # 4. Gold Table: machine_health
    gold_machine_health = (
        machines.alias("mc")
        .join(ffs.alias("f"), F.col("mc.id") == F.col("f.tpvs_machine_id"), "left")
        .groupBy(
            F.col("mc.id").alias("machine_id"),
            F.col("mc.serial_number"),
            F.col("mc.status"),
        )
        .agg(
            F.count("f.id").alias("total_ffs_uploaded"),
            F.sum(F.when(F.col("f.is_deleted"), 1).otherwise(0)).alias("deleted_ffs_count"),
            F.sum(F.when(~F.col("f.is_deleted"), F.coalesce(F.col("f.grand_total"), F.lit(0))).otherwise(0))
            .cast("decimal(14,2)")
            .alias("total_revenue_mad"),
            F.sum(F.when(F.col("f.dq_invalid_duration"), 1).otherwise(0)).alias("invalid_duration_count"),
        )
    )
    gold_machine_health.write.format("delta").mode("overwrite").save(str(GOLD_DIR / "machine_health"))

    print("Gold Delta tables written to:", GOLD_DIR.resolve())
    for name, df in [
        ("ffs_settlement", gold_ffs_settlement),
        ("daily_zone_kpis", gold_daily_zone_kpis),
        ("machine_health", gold_machine_health),
    ]:
        print(f"  - {name}: {df.count()} rows")

    spark.stop()


if __name__ == "__main__":
    main()
