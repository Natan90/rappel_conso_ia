import unittest

from src.dashboard_data import merge_prompt_predictions


class DashboardDataTests(unittest.TestCase):
    def test_merges_two_prompt_results_for_identical_ids(self):
        zero_shot = [
            {
                "id": "1",
                "motif_rappel": "présence de listeria",
                "predicted_categories": "contamination_microbiologique",
                "valid": "True",
                "ambiguous": "False",
                "error": "",
            }
        ]
        few_shot = [
            {
                "id": "1",
                "motif_rappel": "présence de listeria",
                "predicted_categories": "contamination_microbiologique",
                "valid": "True",
                "ambiguous": "False",
                "error": "",
            }
        ]

        result = merge_prompt_predictions(zero_shot, few_shot)

        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0]["few_shot_predicted_categories"],
            "contamination_microbiologique",
        )

    def test_rejects_prompt_outputs_with_different_ids(self):
        with self.assertRaisesRegex(ValueError, "identical IDs"):
            merge_prompt_predictions(
                [{"id": "1", "motif_rappel": "motif"}],
                [{"id": "2", "motif_rappel": "motif"}],
            )

    def test_rejects_duplicate_ids(self):
        with self.assertRaisesRegex(ValueError, "duplicate IDs"):
            merge_prompt_predictions(
                [
                    {"id": "1", "motif_rappel": "motif"},
                    {"id": "1", "motif_rappel": "motif"},
                ],
                [{"id": "1", "motif_rappel": "motif"}],
            )


if __name__ == "__main__":
    unittest.main()
