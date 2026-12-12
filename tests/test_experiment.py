import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.classifier import LLMClassification
from src.classifier import LLMRequestError
from src.experiment import (
    FEW_SHOT_EXAMPLES,
    _human_reference_metrics,
    _select_development_rows,
    run_final_test_evaluation,
    run_prompt_experiment,
)


class ExperimentTests(unittest.TestCase):
    def test_limited_sample_is_stratified_and_reproducible(self):
        rows = []
        for index in range(50):
            category = (
                "contamination_microbiologique"
                if index < 25
                else "corps_etranger"
            )
            rows.append(
                {
                    "id": str(index),
                    "official_categories": category,
                }
            )
        selected = _select_development_rows(rows, 10, 7)
        repeated = _select_development_rows(rows, 10, 7)

        self.assertEqual(selected, repeated)
        self.assertEqual(len(selected), 10)
        counts = {
            category: sum(
                row["official_categories"] == category
                for row in selected
            )
            for category in (
                "contamination_microbiologique",
                "corps_etranger",
            )
        }
        self.assertEqual(counts, {
            "contamination_microbiologique": 5,
            "corps_etranger": 5,
        })

    def test_few_shot_example_does_not_repeat_pilot_motif(self):
        self.assertNotIn(
            "retrait",
            [str(example["motif"]) for example in FEW_SHOT_EXAMPLES],
        )

    def test_manual_metrics_exclude_heuristic_annotations(self):
        rows = [
            {
                "manual_categories":
                    "contamination_microbiologique",
                "annotation_notes": "Annotation humaine.",
            },
            {
                "manual_categories": "autre_indetermine",
                "annotation_notes":
                    "Annotation heuristique automatique basée sur les mots-clés.",
            },
        ]
        result = _human_reference_metrics(
            rows,
            [
                {"contamination_microbiologique"},
                {"autre_indetermine"},
            ],
        )

        self.assertIsNotNone(result)
        self.assertEqual(result["case_count"], 1)
        self.assertEqual(result["exact_match_accuracy"], 1.0)

    def test_development_lock_is_not_accepted_for_test_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            evaluation = directory_path / "evaluation.csv"
            with evaluation.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "id",
                        "split",
                        "motif_rappel",
                        "official_categories",
                        "manual_categories",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "1",
                        "split": "test",
                        "motif_rappel": "listeria",
                        "official_categories":
                            "contamination_microbiologique",
                        "manual_categories":
                            "contamination_microbiologique",
                    }
                )

            with self.assertRaises(ValueError):
                run_prompt_experiment(
                    evaluation,
                    directory_path / "output",
                )

    def test_api_calls_are_spaced_across_prompt_styles(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            evaluation = directory_path / "evaluation.csv"
            with evaluation.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "id",
                        "split",
                        "motif_rappel",
                        "official_categories",
                        "manual_categories",
                        "annotation_notes",
                    ],
                )
                writer.writeheader()
                for index in range(2):
                    writer.writerow(
                        {
                            "id": str(index),
                            "split": "development",
                            "motif_rappel": "présence de listeria",
                            "official_categories":
                                "contamination_microbiologique",
                            "manual_categories":
                                "contamination_microbiologique",
                            "annotation_notes": "Annotation humaine.",
                        }
                    )

            classification = LLMClassification(
                categories=["contamination_microbiologique"],
                ambiguous=False,
                raw_response=(
                    '{"categories":'
                    '["contamination_microbiologique"],'
                    '"ambiguous":false}'
                ),
                valid=True,
            )
            with patch(
                "src.experiment.classify_motif",
                return_value=classification,
            ) as classify, patch("src.experiment.time.sleep") as sleep:
                run_prompt_experiment(
                    evaluation,
                    directory_path / "output",
                    limit=2,
                    request_delay=5,
                    request_timeout=300,
                    request_attempts=2,
                )

        self.assertEqual(classify.call_count, 4)
        self.assertEqual(sleep.call_count, 3)
        sleep.assert_called_with(5)
        self.assertTrue(
            all(
                call.kwargs["timeout"] == 300
                and call.kwargs["max_attempts"] == 2
                for call in classify.call_args_list
            )
        )

    def test_invalid_cached_prediction_is_preserved_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            evaluation = directory_path / "evaluation.csv"
            with evaluation.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "id",
                        "split",
                        "motif_rappel",
                        "official_categories",
                        "manual_categories",
                        "annotation_notes",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "1",
                        "split": "development",
                        "motif_rappel": "erreur d'étiquetage",
                        "official_categories": "anomalie_etiquetage",
                        "manual_categories": "anomalie_etiquetage",
                        "annotation_notes": "Annotation humaine.",
                    }
                )

            output = directory_path / "output"
            output.mkdir()
            cached_path = output / "zero_shot_development.csv"
            with cached_path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "id",
                        "motif_rappel",
                        "official_categories",
                        "manual_categories",
                        "predicted_categories",
                        "valid",
                        "ambiguous",
                        "raw_response",
                        "error",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "1",
                        "motif_rappel": "erreur d'étiquetage",
                        "official_categories": "anomalie_etiquetage",
                        "manual_categories": "anomalie_etiquetage",
                        "predicted_categories": "",
                        "valid": "False",
                        "ambiguous": "True",
                        "raw_response": (
                            '{"categories":["erreur_d_etiquetage"],'
                            '"ambiguous":false}'
                        ),
                        "error": "Unknown categories: erreur_d_etiquetage",
                    }
                )

            classification = LLMClassification(
                categories=["anomalie_etiquetage"],
                ambiguous=False,
                raw_response=(
                    '{"categories":["anomalie_etiquetage"],'
                    '"ambiguous":false}'
                ),
                valid=True,
            )
            with patch.dict(
                "os.environ",
                {"LLM_PROVIDER": "ollama", "OLLAMA_MODEL": "llama3.2:3b"},
                clear=True,
            ), patch(
                "src.experiment.classify_motif",
                return_value=classification,
            ) as classify:
                run_prompt_experiment(
                    evaluation,
                    output,
                    limit=1,
                    request_delay=0,
                    request_timeout=300,
                )

            with cached_path.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as file:
                zero_shot_rows = list(csv.DictReader(file))

        self.assertEqual(classify.call_count, 1)
        self.assertEqual(zero_shot_rows[0]["valid"], "False")
        self.assertEqual(zero_shot_rows[0]["predicted_categories"], "")
        self.assertEqual(
            zero_shot_rows[0]["error"],
            "Unknown categories: erreur_d_etiquetage",
        )

    def test_request_timeout_is_saved_and_other_prompt_continues(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            evaluation = directory_path / "evaluation.csv"
            with evaluation.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                file,
                fieldnames=[
                    "id",
                    "split",
                    "motif_rappel",
                    "official_categories",
                    "manual_categories",
                    "annotation_notes",
                ],
                )
                writer.writeheader()
                writer.writerow(
                {
                    "id": "1",
                    "split": "development",
                    "motif_rappel": "présence de listeria",
                    "official_categories":
                        "contamination_microbiologique",
                    "manual_categories":
                        "contamination_microbiologique",
                    "annotation_notes": "Annotation humaine.",
                }
                )

            classification = LLMClassification(
                categories=["contamination_microbiologique"],
                ambiguous=False,
                raw_response=(
                '{"categories":'
                '["contamination_microbiologique"],'
                '"ambiguous":false}'
                ),
                valid=True,
            )
            with patch.dict(
                "os.environ",
                {"LLM_PROVIDER": "ollama", "OLLAMA_MODEL": "llama3.2:3b"},
                clear=True,
            ), patch(
                "src.experiment.classify_motif",
                side_effect=[
                LLMRequestError("ReadTimeout after 120 seconds"),
                classification,
                ],
            ):
                result = run_prompt_experiment(
                evaluation,
                directory_path / "output",
                limit=1,
                request_delay=0,
                request_timeout=120,
                request_attempts=1,
                )

            zero_shot_path = (
                directory_path / "output" / "zero_shot_development.csv"
            )
            with zero_shot_path.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as file:
                zero_shot = next(csv.DictReader(file))

        zero_shot_metrics = result["prompt_styles"]["zero_shot"]
        self.assertEqual(zero_shot_metrics["invalid_responses"], 1)
        self.assertFalse(zero_shot["valid"] == "True")
        self.assertIn("ReadTimeout", zero_shot["error"])

    def test_ollama_report_uses_ollama_model_name(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            evaluation = directory_path / "evaluation.csv"
            with evaluation.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "id",
                        "split",
                        "motif_rappel",
                        "official_categories",
                        "manual_categories",
                        "annotation_notes",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "1",
                        "split": "development",
                        "motif_rappel": "présence de listeria",
                        "official_categories":
                            "contamination_microbiologique",
                        "manual_categories":
                            "contamination_microbiologique",
                        "annotation_notes": "Annotation humaine.",
                    }
                )

            classification = LLMClassification(
                categories=["contamination_microbiologique"],
                ambiguous=False,
                raw_response=(
                    '{"categories":'
                    '["contamination_microbiologique"],'
                    '"ambiguous":false}'
                ),
                valid=True,
            )
            with patch.dict(
                "os.environ",
                {"LLM_PROVIDER": "ollama", "OLLAMA_MODEL": "llama3.2:3b"},
                clear=True,
            ), patch(
                "src.experiment.classify_motif",
                return_value=classification,
            ):
                result = run_prompt_experiment(
                    evaluation,
                    directory_path / "output",
                    limit=1,
                    request_delay=0,
                )

        self.assertEqual(result["provider"], "ollama")
        self.assertEqual(result["model"], "llama3.2:3b")

    def test_final_test_uses_locked_rows_and_only_few_shot_prompt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evaluation = root / "evaluation.csv"
            lock_path = root / "test.lock.json"
            fieldnames = [
                "id",
                "split",
                "motif_rappel",
                "official_categories",
                "manual_categories",
                "annotation_notes",
            ]
            with evaluation.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "dev",
                        "split": "development",
                        "motif_rappel": "dev motif",
                        "official_categories": "corps_etranger",
                        "manual_categories": "corps_etranger",
                        "annotation_notes": "Annotation humaine.",
                    }
                )
                for test_id in ("t1", "t2"):
                    writer.writerow(
                        {
                            "id": test_id,
                            "split": "test",
                            "motif_rappel": "présence de listeria",
                            "official_categories":
                                "contamination_microbiologique",
                            "manual_categories":
                                "contamination_microbiologique",
                            "annotation_notes":
                                "Validée par l’utilisateur ; "
                                "préannotation assistée automatique.",
                        }
                    )
            lock_path.write_text(
                '{"locked":true,"split":"test","case_count":2,'
                '"ids":["t1","t2"]}',
                encoding="utf-8",
            )
            classification = LLMClassification(
                categories=["contamination_microbiologique"],
                ambiguous=False,
                raw_response=(
                    '{"categories":'
                    '["contamination_microbiologique"],'
                    '"ambiguous":false}'
                ),
                valid=True,
            )
            with patch.dict(
                "os.environ",
                {"LLM_PROVIDER": "ollama", "OLLAMA_MODEL": "llama3.2:3b"},
                clear=True,
            ), patch(
                "src.experiment.classify_motif",
                return_value=classification,
            ) as classify, patch("src.experiment.time.sleep"):
                result = run_final_test_evaluation(
                    evaluation,
                    lock_path,
                    root / "output",
                    request_delay=0,
                )

        self.assertEqual(result["case_count"], 2)
        self.assertEqual(result["valid_responses"], 2)
        self.assertEqual(result["invalid_responses"], 0)
        self.assertEqual(classify.call_count, 2)
        self.assertTrue(
            all(
                call.kwargs["examples"] == FEW_SHOT_EXAMPLES
                for call in classify.call_args_list
            )
        )
        self.assertEqual(
            result["official_reference"]["exact_match_accuracy"],
            1.0,
        )
        self.assertIn("heuristics", result["annotation_provenance"])

    def test_final_test_refuses_rows_that_do_not_match_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evaluation = root / "evaluation.csv"
            with evaluation.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "id",
                        "split",
                        "motif_rappel",
                        "official_categories",
                        "manual_categories",
                        "annotation_notes",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "wrong",
                        "split": "test",
                        "motif_rappel": "présence de listeria",
                        "official_categories":
                            "contamination_microbiologique",
                        "manual_categories":
                            "contamination_microbiologique",
                        "annotation_notes": "Relu.",
                    }
                )
            lock_path = root / "test.lock.json"
            lock_path.write_text(
                '{"locked":true,"split":"test","case_count":1,'
                '"ids":["locked"]}',
                encoding="utf-8",
            )
            with patch(
                "src.experiment.classify_motif"
            ) as classify, self.assertRaisesRegex(
                ValueError,
                "exactly match",
            ):
                run_final_test_evaluation(
                    evaluation,
                    lock_path,
                    root / "output",
                )

        classify.assert_not_called()

    def test_final_test_records_request_errors_and_resumes_without_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evaluation = root / "evaluation.csv"
            with evaluation.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "id",
                        "split",
                        "motif_rappel",
                        "official_categories",
                        "manual_categories",
                        "annotation_notes",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "t1",
                        "split": "test",
                        "motif_rappel": "présence de listeria",
                        "official_categories":
                            "contamination_microbiologique",
                        "manual_categories":
                            "contamination_microbiologique",
                        "annotation_notes": "Relu.",
                    }
                )
            lock_path = root / "test.lock.json"
            lock_path.write_text(
                '{"locked":true,"split":"test","case_count":1,'
                '"ids":["t1"]}',
                encoding="utf-8",
            )
            output = root / "output"
            with patch.dict(
                "os.environ",
                {"LLM_PROVIDER": "ollama", "OLLAMA_MODEL": "llama3.2:3b"},
                clear=True,
            ), patch(
                "src.experiment.classify_motif",
                side_effect=LLMRequestError("ReadTimeout"),
            ) as classify:
                first_result = run_final_test_evaluation(
                    evaluation,
                    lock_path,
                    output,
                    request_delay=0,
                )
            self.assertEqual(classify.call_count, 1)
            self.assertEqual(first_result["invalid_responses"], 1)

            with patch.dict(
                "os.environ",
                {"LLM_PROVIDER": "ollama", "OLLAMA_MODEL": "llama3.2:3b"},
                clear=True,
            ), patch("src.experiment.classify_motif") as retry:
                second_result = run_final_test_evaluation(
                    evaluation,
                    lock_path,
                    output,
                    request_delay=0,
                )

        retry.assert_not_called()
        self.assertEqual(second_result["invalid_responses"], 1)


if __name__ == "__main__":
    unittest.main()
