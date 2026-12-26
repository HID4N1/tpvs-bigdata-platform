import json
import os
from pathlib import Path

from delta import configure_spark_with_delta_pip
from pyspark.sql import SparkSession, functions as F

BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC_PATTERN = os.getenv("CDC_TOPIC_PATTERN", r"tpvs\.public\..*")
STARTING_OFFSETS = os.getenv("CDC_STARTING_OFFSETS", "earliest")
MAX_OFFSETS_PER_TRIGGER = os.getenv("CDC_MAX_OFFSETS_PER_TRIGGER", "1000")
BRONZE_DIR = Path("data/lakehouse/bronze/cdc_events")
CHECKPOINT_DIR = Path(
    os.getenv("CDC_CHECKPOINT_DIR", "data/lakehouse/checkpoints/cdc_events")
)
KAFKA_PACKAGE = "org.apache.spark:spark-sql-kafka-0-10_2.13:4.3.0"
SENSITIVE_FIELDS = {
    "admin_confirmation_reason",
    "financial_effect_reversal_reason",
    "manual_override_reason",
    "metadata",
    "notes",
    "rejection_reason",
}
SENSITIVE_KEY_PATTERN = r'"(?:' + "|".join(sorted(SENSITIVE_FIELDS)) + r')"\s*:'


def redact_sensitive_fields(value):
    if isinstance(value, dict):
        return {
            key: redact_sensitive_fields(item)
            for key, item in value.items()
            if key not in SENSITIVE_FIELDS
        }
    if isinstance(value, list):
        return [redact_sensitive_fields(item) for item in value]
    return value


def redact_event(event_json: str) -> str:
    event = json.loads(event_json)
    return json.dumps(redact_sensitive_fields(event), separators=(",", ":"))


def redact_payload(column):
    scalar_value = r'(?:\"(?:\\.|[^\"\\])*\"|null|true|false|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)'
    for field in sorted(SENSITIVE_FIELDS):
        pair = rf'"{field}"\s*:\s*{scalar_value}'
        column = F.regexp_replace(column, pair + r"\s*,", "")
        column = F.regexp_replace(
            column, r",\s*" + pair + r"(?=\s*[}\]])", ""
        )
        column = F.regexp_replace(column, pair + r"(?=\s*[}\]])", "")
    return F.when(column.rlike(SENSITIVE_KEY_PATTERN), F.lit("{}")).otherwise(
        column
    )


def build_spark() -> SparkSession:
    builder = (
        SparkSession.builder
        .appName("TPVS-Kafka-CDC-To-Delta")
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
        builder, extra_packages=[KAFKA_PACKAGE]
    ).getOrCreate()


def main() -> None:
    spark = build_spark()
    try:
        stream = (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", BOOTSTRAP_SERVERS)
            .option("subscribePattern", TOPIC_PATTERN)
            .option("startingOffsets", STARTING_OFFSETS)
            .option("maxOffsetsPerTrigger", MAX_OFFSETS_PER_TRIGGER)
            .load()
        )

        stream = stream.where(F.col("value").isNotNull()).withColumn(
            "raw_payload", F.col("value").cast("string")
        )
        stream = stream.withColumn(
            "redacted_payload", redact_payload(F.col("raw_payload"))
        )
        payload = F.col("redacted_payload")
        events = stream.select(
            F.concat_ws(
                ":", F.col("topic"), F.col("partition"), F.col("offset")
            ).alias("event_id"),
            F.col("topic").alias("kafka_topic"),
            F.col("partition").alias("kafka_partition"),
            F.col("offset").alias("kafka_offset"),
            F.col("timestamp").alias("kafka_timestamp"),
            F.col("key").cast("string").alias("record_key"),
            F.get_json_object("raw_payload", "$.payload.source.schema").alias(
                "source_schema"
            ),
            F.get_json_object("raw_payload", "$.payload.source.table").alias(
                "source_table"
            ),
            F.get_json_object("raw_payload", "$.payload.op").alias("operation"),
            F.get_json_object("raw_payload", "$.payload.ts_ms")
            .cast("long")
            .alias("source_timestamp_ms"),
            payload.alias("redacted_event"),
        )

        CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
        query = (
            events.writeStream.format("delta")
            .outputMode("append")
            .option("checkpointLocation", str(CHECKPOINT_DIR))
            .trigger(processingTime="5 seconds")
            .start(str(BRONZE_DIR))
        )
        print(
            f"Streaming {TOPIC_PATTERN} from {BOOTSTRAP_SERVERS} "
            f"to {BRONZE_DIR.resolve()} (Ctrl+C to stop)."
        )
        query.awaitTermination()
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
