import argparse
import os
from pathlib import Path
from typing import Dict

from src.classifier import DEFAULT_GEMINI_MODEL
from src.experiment import run_prompt_experiment


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Compare zero-shot and few-shot prompts on development "
            "cases only."
        )
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Number of stratified development cases; default: 20.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=2026,
        help="Seed used for the stratified pilot sample.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=5.0,
        help="Seconds between API calls; default: 5.",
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
        default=5,
        help="Maximum attempts per model request; default: 5.",
    )
    parser.add_argument(
        "--retry-invalid",
        action="store_true",
        help="Retry cached invalid responses instead of preserving them.",
    )
    parser.add_argument(
        "--evaluation",
        type=Path,
        default=Path("data/evaluation_manual.csv"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/experiments/gemini/pilot20"),
    )
    args = parser.parse_args()

    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    if provider == "gemini" and not os.getenv("GEMINI_API_KEY"):
        parser.error(
            "GEMINI_API_KEY is missing from this terminal environment."
        )

    result = run_prompt_experiment(
        args.evaluation,
        args.output,
        limit=args.limit,
        seed=args.seed,
        request_delay=args.delay,
        request_timeout=args.timeout,
        request_attempts=args.attempts,
        retry_invalid=args.retry_invalid,
    )
    print(f"Rapport : {result['report_file']}")
    print(
        f"Fournisseur : {result['provider']} | "
        f"modèle : {result['model']} | cas : {result['case_count']}"
    )
    prompt_styles = result["prompt_styles"]
    assert isinstance(prompt_styles, dict)
    for style_name, raw_metrics in prompt_styles.items():
        metrics = raw_metrics
        assert isinstance(metrics, dict)
        official = metrics["official_reference"]
        manual = metrics["manual_reference"]
        print(f"\n{style_name}")
        print(
            "  référence officielle — exact-match "
            f"{official['exact_match_accuracy']:.3f}, "
            f"micro-F1 {official['micro_f1']:.3f}"
        )
        print(
            "  annotations humaines comparables : "
            f"{metrics['human_annotation_case_count']}"
        )
        if manual is not None:
            print(
                "  référence humaine — exact-match "
                f"{manual['exact_match_accuracy']:.3f}, "
                f"micro-F1 {manual['micro_f1']:.3f}"
            )
        print(
            f"  réponses invalides : {metrics['invalid_responses']}"
        )


if __name__ == "__main__":
    main()
