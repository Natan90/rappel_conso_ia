import csv
import math
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.forecasting import (
    WeeklySeries,
    aggregate_weekly_counts,
    forecast_future,
    holt_winters_additive_forecast,
    load_weekly_counts_csv,
    naive_last_value_forecast,
    rolling_origin_folds,
    seasonal_mase_scale,
    seasonal_naive_forecast,
    write_weekly_counts_csv,
)
from src.taxonomy import CATEGORIES


class WeeklyAggregationTests(unittest.TestCase):
    def test_builds_dense_monday_weeks_and_excludes_partial_boundaries(self):
        rows = [
            {
                "id": "first-partial",
                "date_publication": "2018-01-19T10:00:00+01:00",
                "motif_rappel": "listeria",
                "risques_encourus": "listeria",
            },
            {
                "id": "included-first",
                "date_publication": "2018-01-24T10:00:00+01:00",
                "motif_rappel": "",
                "risques_encourus": "listeria",
            },
            {
                "id": "included-later",
                "date_publication": "2018-02-05T10:00:00+01:00",
                "motif_rappel": "risque électrique",
                "risques_encourus": "blessures|incendie",
            },
            {
                "id": "last-partial",
                "date_publication": "2018-03-12T10:00:00+01:00",
                "motif_rappel": "listeria",
                "risques_encourus": "listeria",
            },
        ]

        result = aggregate_weekly_counts(rows)

        self.assertEqual(len(result.weeks), 7)
        self.assertEqual(result.weeks[0], date(2018, 1, 22))
        self.assertEqual(result.weeks[-1], date(2018, 3, 5))
        self.assertEqual(
            result.counts["contamination_microbiologique"],
            [1, 0, 0, 0, 0, 0, 0],
        )
        self.assertEqual(result.counts["risque_physique"][2], 1)
        self.assertEqual(result.counts["incendie_electrique_brulure"][2], 1)
        self.assertEqual(result.metadata["excluded_boundary_row_count"], 2)
        self.assertEqual(result.metadata["missing_motif_row_count"], 1)

    def test_empty_official_risk_is_reported_as_unclassified(self):
        rows = [
            {
                "id": "1",
                "date_publication": "2021-01-04T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
            {
                "id": "2",
                "date_publication": "2021-01-11T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "",
            },
            {
                "id": "3",
                "date_publication": "2021-01-12T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
            {
                "id": "4",
                "date_publication": "2021-01-18T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
        ]

        result = aggregate_weekly_counts(rows)

        self.assertEqual(result.metadata["unclassified_included_row_count"], 1)
        self.assertEqual(
            result.counts["contamination_microbiologique"],
            [1],
        )

    def test_missing_or_invalid_dates_fail_explicitly(self):
        with self.assertRaisesRegex(ValueError, "Missing publication date"):
            aggregate_weekly_counts(
                [{"id": "x", "date_publication": ""}]
            )
        with self.assertRaisesRegex(ValueError, "Invalid publication date"):
            aggregate_weekly_counts(
                [{"id": "x", "date_publication": "not-a-date"}]
            )

    def test_weekly_csv_has_one_row_per_week_and_all_categories(self):
        rows = [
            {
                "id": "1",
                "date_publication": "2021-01-04T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
            {
                "id": "2",
                "date_publication": "2021-01-11T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
            {
                "id": "3",
                "date_publication": "2021-01-18T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
        ]

        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "weekly.csv"
            write_weekly_counts_csv(
                aggregate_weekly_counts(rows),
                output_path,
            )
            with output_path.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as csv_file:
                reader = csv.DictReader(csv_file)
                result = list(reader)
                fieldnames = reader.fieldnames

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["week_start"], "2021-01-11")
        self.assertEqual(result[0]["contamination_microbiologique"], "1")
        self.assertEqual(
            set(fieldnames or []) - {"week_start"},
            set(CATEGORIES),
        )

    def test_weekly_csv_round_trips_into_forecasting_series(self):
        source_rows = [
            {
                "id": "1",
                "date_publication": "2021-01-04T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
            {
                "id": "2",
                "date_publication": "2021-01-11T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
            {
                "id": "3",
                "date_publication": "2021-01-18T10:00:00+01:00",
                "motif_rappel": "motif",
                "risques_encourus": "listeria",
            },
        ]
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "weekly.csv"
            write_weekly_counts_csv(
                aggregate_weekly_counts(source_rows),
                output_path,
            )

            loaded = load_weekly_counts_csv(output_path)

        self.assertEqual(loaded.weeks, [date(2021, 1, 11)])
        self.assertEqual(
            loaded.counts["contamination_microbiologique"],
            [1],
        )

    def test_naive_forecasts_and_rolling_folds_use_expected_windows(self):
        self.assertEqual(
            naive_last_value_forecast([2, 4, 3], 3),
            [3.0, 3.0, 3.0],
        )
        self.assertEqual(
            seasonal_naive_forecast(list(range(52)), 3),
            [0.0, 1.0, 2.0],
        )
        folds = rolling_origin_folds(
            462,
            horizon=8,
            fold_count=5,
            min_train_weeks=104,
        )
        self.assertEqual(
            [(fold.train_end, fold.test_start, fold.test_end) for fold in folds],
            [
                (422, 422, 430),
                (430, 430, 438),
                (438, 438, 446),
                (446, 446, 454),
                (454, 454, 462),
            ],
        )

    def test_seasonal_mase_scale_reports_zero_scale_as_none(self):
        self.assertIsNone(seasonal_mase_scale([1, 2, 1, 2], 2))
        self.assertAlmostEqual(
            seasonal_mase_scale([1, 2, 2, 4, 3], 2) or 0,
            4 / 3,
        )

    def test_holt_winters_forecast_is_non_negative(self):
        history = [
            round(
                20
                + 0.03 * index
                + 4 * math.sin(2 * math.pi * index / 52)
            )
            for index in range(156)
        ]

        forecast = holt_winters_additive_forecast(history, 8)

        self.assertEqual(len(forecast), 8)
        self.assertTrue(all(math.isfinite(value) for value in forecast))
        self.assertTrue(all(value >= 0 for value in forecast))

    def test_future_forecast_starts_after_last_observed_week(self):
        series = WeeklySeries(
            weeks=[date(2026, 11, 16), date(2026, 11, 23)],
            counts={"contamination_microbiologique": [8, 11]},
            metadata={},
        )

        forecast = forecast_future(
            series,
            model_name="naive_last_value",
            horizon=2,
        )

        self.assertEqual(forecast.weeks, [date(2026, 11, 30), date(2026, 12, 7)])
        self.assertEqual(
            forecast.predictions["contamination_microbiologique"],
            [11.0, 11.0],
        )


if __name__ == "__main__":
    unittest.main()
