from pathlib import Path

import great_expectations as gx
from pyspark.sql import DataFrame, SparkSession, functions as F
from delta import configure_spark_with_delta_pip

SILVER_DIR = Path("data/lakehouse/silver")


def build_spark() -> SparkSession:
    builder = (
        SparkSession.builder
        .appName("TPVS-Silver-Data-Quality")
        .master("local[2]")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.hadoop.fs.file.impl", "org.apache.hadoop.fs.RawLocalFileSystem")
        .config("spark.sql.shuffle.partitions", "4")
    )
    return configure_spark_with_delta_pip(builder).getOrCreate()


def read_silver(spark: SparkSession, name: str) -> DataFrame:
    return spark.read.format("delta").load(str(SILVER_DIR / name))


def key_expectations(*columns: str) -> list:
    expectations = []
    for column in columns:
        expectations.extend(
            [
                gx.expectations.ExpectColumnValuesToNotBeNull(column=column),
                gx.expectations.ExpectColumnValuesToBeUnique(column=column),
            ]
        )
    return expectations


def validation_inputs(spark: SparkSession) -> list[tuple[str, DataFrame, list]]:
    machines = read_silver(spark, "machines")
    missions = read_silver(spark, "missions")
    ffs = read_silver(spark, "ffs")
    transactions = read_silver(spark, "transactions")
    links = read_silver(spark, "transaction_ffs_links")

    return [
        (
            "machines",
            machines,
            key_expectations("id", "serial_number")
            + [
                gx.expectations.ExpectColumnValuesToNotBeNull(column="status"),
            ],
        ),
        (
            "missions",
            missions,
            key_expectations("id")
            + [
                gx.expectations.ExpectColumnValuesToNotBeNull(column=column)
                for column in (
                    "agent_id",
                    "mission_date",
                    "assigned_tpvs_id",
                    "confirmed_tpvs_id",
                )
            ],
        ),
        (
            "ffs",
            ffs,
            key_expectations("id", "mission_id", "tpvs_service_id")
            + [
                gx.expectations.ExpectColumnValuesToNotBeNull(column=column)
                for column in ("mission_date", "agent_id", "tpvs_machine_id")
            ],
        ),
        (
            "ffs_non_deleted_amounts",
            ffs.filter(F.col("status") != "deleted"),
            [
                gx.expectations.ExpectColumnValuesToNotBeNull(column="grand_total"),
                gx.expectations.ExpectColumnValuesToBeBetween(
                    column="grand_total", min_value=0
                ),
            ],
        ),
        (
            "ffs_valid_durations",
            ffs.filter(~F.col("dq_invalid_duration")),
            [
                gx.expectations.ExpectColumnPairValuesAToBeGreaterThanB(
                    column_A="service_close",
                    column_B="service_open",
                    or_equal=True,
                ),
            ],
        ),
        (
            "transactions",
            transactions,
            key_expectations("id")
            + [
                gx.expectations.ExpectColumnValuesToNotBeNull(column=column)
                for column in (
                    "agent_id",
                    "ffs_total_amount",
                    "difference",
                    "status",
                    "submitted_at",
                )
            ],
        ),
        (
            "transaction_ffs_links",
            links,
            key_expectations("id")
            + [
                gx.expectations.ExpectColumnValuesToNotBeNull(column=column)
                for column in ("transaction_id", "ffs_id")
            ]
            + [
                gx.expectations.ExpectCompoundColumnsToBeUnique(
                    column_list=["transaction_id", "ffs_id"]
                ),
            ],
        ),
    ]


def validate_dataframe(
    context,
    data_source,
    name: str,
    dataframe: DataFrame,
    expectations: list,
):
    suite = gx.ExpectationSuite(name=f"silver_{name}_suite")
    suite_expectations = [
        gx.expectations.ExpectTableRowCountToBeBetween(min_value=1),
        *expectations,
    ]
    for expectation in suite_expectations:
        suite.add_expectation(expectation)
    suite = context.suites.add(suite)

    asset = data_source.add_dataframe_asset(name=f"silver_{name}")
    batch_definition = asset.add_batch_definition_whole_dataframe(
        name=f"silver_{name}_batch"
    )
    validation_definition = gx.ValidationDefinition(
        data=batch_definition,
        suite=suite,
        name=f"silver_{name}_validation",
    )
    validation_definition = context.validation_definitions.add(validation_definition)
    return validation_definition.run(batch_parameters={"dataframe": dataframe})


def main() -> int:
    spark = build_spark()
    try:
        context = gx.get_context(mode="ephemeral")
        data_source = context.data_sources.add_spark(name="tpvs_silver_spark")
        results = []

        for name, dataframe, expectations in validation_inputs(spark):
            validation_result = validate_dataframe(
                context, data_source, name, dataframe, expectations
            )
            results.append((name, validation_result))
            status = "PASS" if validation_result.success else "FAIL"
            statistics = validation_result.statistics
            print(
                f"{status} {name}: "
                f"{statistics['successful_expectations']}/"
                f"{statistics['evaluated_expectations']} expectations passed"
            )
            for result in validation_result.results:
                if not result.success:
                    expectation_type = result.expectation_config.type
                    print(f"  - {expectation_type}: {result.result}")

        failed = [name for name, result in results if not result.success]
        if failed:
            print("Silver data quality validation failed for: " + ", ".join(failed))
            return 1

        print("All Silver data quality validations passed.")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
