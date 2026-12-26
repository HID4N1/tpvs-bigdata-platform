import unittest

import great_expectations as gx
import pandas as pd

from pipelines.validate_silver import validate_dataframe


def build_expectations():
    return [
        gx.expectations.ExpectColumnValuesToNotBeNull(column="id"),
        gx.expectations.ExpectColumnValuesToBeUnique(column="id"),
        gx.expectations.ExpectColumnValuesToBeBetween(
            column="grand_total", min_value=0
        ),
        gx.expectations.ExpectCompoundColumnsToBeUnique(
            column_list=["transaction_id", "ffs_id"]
        ),
        gx.expectations.ExpectColumnPairValuesAToBeGreaterThanB(
            column_A="service_close", column_B="service_open", or_equal=True
        ),
    ]


class SilverValidationTests(unittest.TestCase):
    def setUp(self):
        self.context = gx.get_context(mode="ephemeral")
        self.data_source = self.context.data_sources.add_pandas(
            name="silver_test_source"
        )

    def validate(self, name, dataframe):
        return validate_dataframe(
            self.context,
            self.data_source,
            name,
            dataframe,
            build_expectations(),
        )

    def sample(self):
        return pd.DataFrame(
            {
                "id": ["a", "b"],
                "grand_total": [0, 3],
                "transaction_id": [1, 2],
                "ffs_id": [3, 4],
                "service_open": [1, 3],
                "service_close": [2, 3],
            }
        )

    def test_valid_rows_pass(self):
        result = self.validate("valid", self.sample())

        self.assertTrue(result.success)

    def test_invalid_key_or_amount_fails(self):
        data = self.sample()
        data.loc[1, "id"] = "a"
        data.loc[1, "grand_total"] = -1

        result = self.validate("invalid", data)

        self.assertFalse(result.success)

    def test_empty_batch_fails(self):
        result = self.validate("empty", self.sample().iloc[0:0])

        self.assertFalse(result.success)


if __name__ == "__main__":
    unittest.main()
