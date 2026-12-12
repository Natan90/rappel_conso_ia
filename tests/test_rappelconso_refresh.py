import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.rappelconso_refresh import (
    API_EXPORT_URL,
    _select_best_forecast_model,
    _validate_snapshot,
    refresh_rappelconso_data,
)


class RappelConsoRefreshTests(unittest.TestCase):
    def test_api_export_is_validated_before_existing_data_is_replaced(self):
        response = Mock()
        response.content = b"unexpected_header\nvalue\n"
        session = Mock()
        session.get.return_value = response

        with tempfile.TemporaryDirectory() as temporary_directory:
            data_dir = Path(temporary_directory)
            snapshot = (
                data_dir
                / "source"
                / "rappelconso-v2-gtin-espaces.csv"
            )
            snapshot.parent.mkdir()
            snapshot.write_bytes(b"previous snapshot")
            weekly_counts = (
                data_dir / "processed" / "weekly_category_counts.csv"
            )
            weekly_counts.parent.mkdir()
            weekly_counts.write_bytes(b"previous weekly counts")

            with self.assertRaisesRegex(ValueError, "Missing required columns"):
                refresh_rappelconso_data(data_dir, session=session)

            self.assertEqual(snapshot.read_bytes(), b"previous snapshot")
            self.assertEqual(
                weekly_counts.read_bytes(),
                b"previous weekly counts",
            )

        session.get.assert_called_once_with(
            API_EXPORT_URL,
            params={"delimiter": ";"},
            timeout=(10, 120),
        )
        response.raise_for_status.assert_called_once_with()

    def test_selects_model_with_lowest_global_mae(self):
        backtest = {
            "models": {
                "naive_last_value": {"global": {"mae": 4.1}},
                "seasonal_naive_52": {"global": {"mae": 5.2}},
                "holt_winters_additive": {"global": {"mae": 3.8}},
            }
        }

        self.assertEqual(
            _select_best_forecast_model(backtest),
            "holt_winters_additive",
        )

    def test_snapshot_rejects_duplicate_record_identifiers(self):
        row = {
            "date_publication": "2026-01-05T12:00:00+01:00",
            "motif_rappel": "motif",
            "risques_encourus": "listeria",
            "rappel_guid": "same-guid",
            "id": "123",
        }

        with self.assertRaisesRegex(ValueError, "identifiants de fiche"):
            _validate_snapshot([row, row.copy()])

    def test_snapshot_rejects_invalid_publication_dates(self):
        row = {
            "date_publication": "not-a-date",
            "motif_rappel": "motif",
            "risques_encourus": "listeria",
            "rappel_guid": "guid",
            "id": "123",
        }

        with self.assertRaisesRegex(ValueError, "dates de publication"):
            _validate_snapshot([row])


if __name__ == "__main__":
    unittest.main()
