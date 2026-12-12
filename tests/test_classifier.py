import unittest
from unittest.mock import patch

from src.classifier import (
    DEFAULT_GEMINI_MODEL,
    build_prompt,
    classify_motif,
    parse_llm_response,
)


class ClassifierTests(unittest.TestCase):
    def test_valid_json_is_parsed_and_deduplicated(self):
        result = parse_llm_response(
            '{"categories":["corps_etranger","corps_etranger"],'
            '"ambiguous":false}'
        )
        self.assertTrue(result.valid)
        self.assertEqual(result.categories, ["corps_etranger"])
        self.assertFalse(result.ambiguous)

    def test_unknown_category_is_rejected(self):
        result = parse_llm_response(
            '{"categories":["danger_inconnu"],"ambiguous":false}'
        )
        self.assertFalse(result.valid)
        self.assertIn("Unknown categories", result.error)

    def test_invalid_json_is_rejected(self):
        result = parse_llm_response("contamination_microbiologique")
        self.assertFalse(result.valid)
        self.assertIn("Invalid JSON", result.error)

    def test_prompt_without_examples_has_no_example_content(self):
        messages = build_prompt("présence de listeria")
        prompt = " ".join(message["content"] for message in messages)
        self.assertNotIn("Exemples à reproduire", prompt)

    def test_prompt_with_examples_contains_examples(self):
        messages = build_prompt(
            "présence de verre",
            [
                {
                    "motif": "fragment métallique",
                    "categories": ["corps_etranger"],
                    "ambiguous": False,
                }
            ],
        )
        prompt = " ".join(message["content"] for message in messages)
        self.assertIn("Exemples à reproduire", prompt)
        self.assertIn("fragment métallique", prompt)

    def test_gemini_request_uses_structured_output_and_secret_header(self):
        response = unittest.mock.Mock()
        response.status_code = 200
        response.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": (
                                    '{"categories":'
                                    '["corps_etranger"],'
                                    '"ambiguous":false}'
                                )
                            }
                        ]
                    }
                }
            ]
        }
        with patch.dict(
            "os.environ",
            {"GEMINI_API_KEY": "test-key"},
            clear=True,
        ):
            with patch(
                "src.classifier.requests.post",
                return_value=response,
            ) as post:
                result = classify_motif("présence de verre")

        self.assertTrue(result.valid)
        self.assertEqual(result.categories, ["corps_etranger"])
        args, kwargs = post.call_args
        self.assertIn(DEFAULT_GEMINI_MODEL, args[0])
        self.assertEqual(
            kwargs["headers"]["x-goog-api-key"],
            "test-key",
        )
        self.assertEqual(
            kwargs["json"]["generationConfig"][
                "responseMimeType"
            ],
            "application/json",
        )
        self.assertEqual(
            kwargs["json"]["generationConfig"]["temperature"],
            0,
        )

    def test_gemini_requires_api_key(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(
                RuntimeError,
                "GEMINI_API_KEY is not set",
            ):
                classify_motif("présence de listeria")

    def test_rate_limit_error_includes_api_details(self):
        response = unittest.mock.Mock()
        response.status_code = 429
        response.headers = {}
        response.text = '{"error":{"message":"quota exceeded"}}'
        with patch.dict(
            "os.environ",
            {"GEMINI_API_KEY": "test-key"},
            clear=True,
        ):
            with patch(
                "src.classifier.requests.post",
                return_value=response,
            ) as post:
                with patch("src.classifier.time.sleep"):
                    with self.assertRaisesRegex(
                        RuntimeError,
                        'HTTP 429: .*"quota exceeded"',
                    ):
                        classify_motif("présence de listeria")

        self.assertEqual(post.call_count, 5)


if __name__ == "__main__":
    unittest.main()
