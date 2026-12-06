import csv
import tempfile
import unittest
from pathlib import Path

from src.evaluation import (
    build_stratified_evaluation_csv,
    infer_manual_categories,
)
from src.taxonomy import CATEGORIES


class EvaluationSamplingTests(unittest.TestCase):
    def test_heuristic_annotates_from_motif_only(self):
        categories, ambiguous, note = infer_manual_categories(
            "présence de listeria et erreur d'étiquetage"
        )
        self.assertIn(
            "contamination_microbiologique",
            categories,
        )
        self.assertIn("anomalie_etiquetage", categories)
        self.assertEqual(ambiguous, "non")
        self.assertIn("automatique", note)

    def test_sampling_is_reproducible_and_keeps_splits_separate(self):
        rows = []
        for index in range(100):
            rows.append(
                {
                    "id": str(index),
                    "rappel_guid": f"guid-{index}",
                    "date_publication": "2026-01-01T00:00:00+01:00",
                    "motif_rappel": f"motif unique numero {index}",
                    "risques_encourus": "listeria",
                }
            )

        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.csv"
            second = Path(directory) / "second.csv"
            _, first_report = build_stratified_evaluation_csv(
                rows, first
            )
            _, second_report = build_stratified_evaluation_csv(
                rows, second
            )

            with first.open("r", encoding="utf-8", newline="") as file:
                first_rows = list(csv.DictReader(file))
            with second.open("r", encoding="utf-8", newline="") as file:
                second_rows = list(csv.DictReader(file))

        self.assertEqual(first_report, second_report)
        self.assertEqual(first_rows, second_rows)
        self.assertEqual(
            set(row["split"] for row in first_rows),
            {"development", "test"},
        )
        for category in CATEGORIES:
            coverage = first_report["coverage_per_category"][category]
            self.assertIn(
                coverage["development"],
                range(0, 46),
            )

    def test_csv_contains_annotation_columns(self):
        rows = [
            {
                "id": "1",
                "rappel_guid": "guid-1",
                "date_publication": "2026-01-01T00:00:00+01:00",
                "motif_rappel": "presence de listeria",
                "risques_encourus": "listeria",
            }
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evaluation.csv"
            _, report = build_stratified_evaluation_csv(rows, path)
            with path.open("r", encoding="utf-8", newline="") as file:
                result = list(csv.DictReader(file))

        self.assertEqual(report["selected_total"], len(result))
        self.assertEqual(
            set(result[0].keys()),
            {
                "id",
                "rappel_guid",
                "date_publication",
                "motif_rappel",
                "risques_encourus",
                "official_categories",
                "split",
                "manual_categories",
                "ambiguous",
                "annotation_notes",
            },
        )


if __name__ == "__main__":
    unittest.main()
