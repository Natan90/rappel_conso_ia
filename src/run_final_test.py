import argparse
import os
from pathlib import Path
from typing import Dict

from src.experiment import run_final_test_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run the locked final test once with the selected few-shot prompt."
        )
    )
    parser.add_argument(
        "--evaluation",
        type=Path,
        default=Path("data/evaluation_reduced_100_25.csv"),
    )
    parser.add_argument(
        "--lock",
        type=Path,
        default=Path("data/evaluation_reduced_100_25_test.lock.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/experiments/ollama/final_test25"),
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=15.0,
        help="Seconds between model requests; default: 15.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Timeout in seconds for each model request; default: 120.",
    )
    parser.add_argument(
        "--attempts",
        type=int,
        default=1,
        help="Maximum attempts per test case; default: 1.",
    )
    args = parser.parse_args()

    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    if provider == "gemini" and not os.getenv("GEMINI_API_KEY"):
        parser.error(
            "GEMINI_API_KEY is missing from this terminal environment."
        )

    result = run_final_test_evaluation(
        args.evaluation,
        args.lock,
        args.output,
        request_delay=args.delay,
        request_timeout=args.timeout,
        request_attempts=args.attempts,
    )
    print(f"Rapport : {result['report_file']}")
    print(
        f"Fournisseur : {result['provider']} | "
        f"modèle : {result['model']} | cas : {result['case_count']} | "
        f"réponses invalides : {result['invalid_responses']}"
    )
    official = result["official_reference"]
    assert isinstance(official, dict)
    print(
        "Référence officielle — exact-match "
        f"{official['exact_match_accuracy']:.3f}, "
        f"micro-F1 {official['micro_f1']:.3f}"
    )
    reviewed = result["user_reviewed_assisted_annotation_reference"]
    assert isinstance(reviewed, dict)
    print(
        "Annotations relues et assistées — exact-match "
        f"{reviewed['exact_match_accuracy']:.3f}, "
        f"micro-F1 {reviewed['micro_f1']:.3f}"
    )


if __name__ == "__main__":
    main()
