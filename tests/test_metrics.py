import unittest

from src.metrics import evaluate_multi_label, parse_categories


class MetricsTests(unittest.TestCase):
    def test_category_parser(self):
        self.assertEqual(
            parse_categories(
                "contamination_microbiologique|"
                "corps_etranger"
            ),
            {
                "contamination_microbiologique",
                "corps_etranger",
            },
        )

    def test_perfect_predictions(self):
        true = [
            {"contamination_microbiologique"},
            {
                "corps_etranger",
                "risque_physique",
            },
        ]
        result = evaluate_multi_label(true, true)

        self.assertEqual(
            result["exact_match_accuracy"], 1.0
        )
        self.assertEqual(result["micro_precision"], 1.0)
        self.assertEqual(result["micro_recall"], 1.0)
        self.assertEqual(result["micro_f1"], 1.0)

    def test_missed_category_reduces_recall_not_precision(self):
        true = [{"contamination_microbiologique"}]
        predicted = [set()]
        result = evaluate_multi_label(true, predicted)

        microbiology = result["per_category"][
            "contamination_microbiologique"
        ]
        self.assertEqual(microbiology["recall"], 0.0)
        self.assertEqual(microbiology["precision"], 0.0)
        self.assertEqual(result["micro_recall"], 0.0)


if __name__ == "__main__":
    unittest.main()
