from pathlib import Path
from pyspark.sql import SparkSession, functions as F
from pyspark.ml.feature import VectorAssembler, StandardScaler
from pyspark.ml.clustering import KMeans
from pyspark.ml.functions import vector_to_array
from delta import configure_spark_with_delta_pip

GOLD_DIR = Path("data/lakehouse/gold")


def build_spark() -> SparkSession:
    builder = (
        SparkSession.builder
        .appName("TPVS-MLlib-Anomaly-Detection")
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


def main():
    spark = build_spark()

    df = spark.read.format("delta").load(str(GOLD_DIR / "ffs_settlement")).fillna(
        {"grand_total": 0.0, "total_settled_amount": 0.0, "outstanding_amount": 0.0, "settlement_link_count": 0}
    )

    # Convert decimals to double for MLlib
    df = (
        df.withColumn("grand_total_d", F.col("grand_total").cast("double"))
        .withColumn("settled_d", F.col("total_settled_amount").cast("double"))
        .withColumn("outstanding_d", F.col("outstanding_amount").cast("double"))
        .withColumn("is_unpaid_d", F.when(F.col("settlement_status") == "unpaid", 1.0).otherwise(0.0))
    )

    feature_cols = ["grand_total_d", "settled_d", "outstanding_d", "is_unpaid_d"]
    assembler = VectorAssembler(inputCols=feature_cols, outputCol="raw_features")
    scaler = StandardScaler(inputCol="raw_features", outputCol="features", withStd=True, withMean=True)

    assembled = assembler.transform(df)
    scaled = scaler.fit(assembled).transform(assembled)

    # Train K-Means (k=4 clusters)
    kmeans = KMeans(k=4, seed=42, featuresCol="features", predictionCol="cluster")
    model = kmeans.fit(scaled)
    centers = model.clusterCenters()

    # Compute Euclidean distance from each point to its assigned cluster center
    center_vectors = F.array(
        *[
            F.array(*[F.lit(float(value)) for value in center])
            for center in centers
        ]
    )
    scored = model.transform(scaled).withColumn(
        "_feature_array", vector_to_array("features")
    )
    assigned_center = F.element_at(
        center_vectors, F.col("cluster") + F.lit(1)
    )
    squared_distance = F.lit(0.0)
    for index in range(len(feature_cols)):
        squared_distance = squared_distance + F.pow(
            F.col("_feature_array").getItem(index)
            - assigned_center.getItem(index),
            2.0,
        )
    scored = scored.withColumn(
        "anomaly_score", F.sqrt(squared_distance)
    ).drop("_feature_array")

    # Flag top 5% highest distances as anomalies
    threshold = scored.approxQuantile("anomaly_score", [0.95], 0.01)[0]
    result = (
        scored.withColumn("is_anomaly", F.col("anomaly_score") >= F.lit(threshold))
        .select(
            "id",
            "mission_id",
            "mission_date",
            "tpvs_machine__serial_number",
            "agent__badge_number",
            "grand_total",
            "total_settled_amount",
            "outstanding_amount",
            "settlement_status",
            "cluster",
            "anomaly_score",
            "is_anomaly",
        )
    )

    out_path = GOLD_DIR / "ffs_anomalies"
    result.write.format("delta").mode("overwrite").save(str(out_path))

    print(f"Anomaly detection saved to: {out_path.resolve()}")
    print(f"  - Total scored rows: {result.count()}")
    print(f"  - 95th percentile threshold: {threshold:.4f}")
    print(f"  - Flagged anomalies: {result.filter('is_anomaly').count()}")
    print("\nTop 5 anomalies:")
    result.orderBy(F.col("anomaly_score").desc()).show(5, truncate=False)

    spark.stop()


if __name__ == "__main__":
    main()
