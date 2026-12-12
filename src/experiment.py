import csv
import json
import os
import random
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from src.classifier import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_MODEL,
    LLMClassification,
    LLMRequestError,
    classify_motif,
    parse_llm_response,
)
from src.metrics import evaluate_multi_label, parse_categories


FEW_SHOT_EXAMPLES: List[Dict[str, object]] = [
    {
        "motif": (
            "Un contrôle de laboratoire détecte la bactérie "
            "Listeria monocytogenes dans un aliment."
        ),
        "categories": ["contamination_microbiologique"],
        "ambiguous": False,
    },
    {
        "motif": (
            "Une recette contient du soja, mais cet allergène est absent "
            "de la liste des ingrédients."
        ),
        "categories": ["allergene_non_declare", "anomalie_etiquetage"],
        "ambiguous": False,
    },
    {
        "motif": "Des fragments de verre sont découverts dans plusieurs unités.",
        "categories": ["corps_etranger"],
        "ambiguous": False,
    },
    {
        "motif": (
            "L'analyse révèle une concentration de pesticide supérieure "
            "à la limite réglementaire."
        ),
        "categories": ["contaminant_chimique"],
        "ambiguous": False,
    },
    {
        "motif": "Le produit est retiré, sans indication du danger rencontré.",
        "categories": ["autre_indetermine"],
        "ambiguous": True,
    },
]


def _select_development_rows(
    rows: List[Dict[str, str]],
    limit: Optional[int],
    seed: int,
) -> List[Dict[str, str]]:
    if limit is None or limit >= len(rows):
        return rows
    if limit <= 0:
        raise ValueError("limit must be greater than zero")

    categories = sorted(
        {
            category
            for row in rows
            for category in parse_categories(
                row["official_categories"]
            )
        }
    )
    rng = random.Random(seed)
    candidates: Dict[str, List[Dict[str, str]]] = {
        category: [] for category in categories
    }
    for row in rows:
        for category in parse_categories(row["official_categories"]):
            candidates[category].append(row)
    for category_rows in candidates.values():
        rng.shuffle(category_rows)

    selected: List[Dict[str, str]] = []
    selected_ids: set[str] = set()
    target_per_category = max(1, limit // max(1, len(categories)))
    for category in categories:
        taken = 0
        for row in candidates[category]:
            if row["id"] in selected_ids:
                continue
            selected.append(row)
            selected_ids.add(row["id"])
            taken += 1
            if len(selected) == limit or taken >= target_per_category:
                break
        if len(selected) == limit:
            break

    if len(selected) < limit:
        for row in rows:
            if row["id"] in selected_ids:
                continue
            selected.append(row)
            selected_ids.add(row["id"])
            if len(selected) == limit:
                break
    return selected


def _human_reference_metrics(
    rows: List[Dict[str, str]],
    predicted: List[set[str]],
) -> Optional[Dict[str, object]]:
    human_pairs = [
        (row, categories)
        for row, categories in zip(rows, predicted)
        if not row["annotation_notes"].startswith(
            "Annotation heuristique automatique"
        )
    ]
    if not human_pairs:
        return None
    return evaluate_multi_label(
        [
            parse_categories(row["manual_categories"])
            for row, _ in human_pairs
        ],
        [categories for _, categories in human_pairs],
    )


def run_prompt_experiment(
    evaluation_csv: Path,
    output_dir: Path,
    limit: int | None = None,
    seed: int = 2026,
    request_delay: float = 5.0,
    request_timeout: float = 120.0,
    request_attempts: int = 5,
    retry_invalid: bool = False,
) -> Dict[str, object]:
    if request_delay < 0:
        raise ValueError("request_delay must be non-negative")
    if request_timeout <= 0:
        raise ValueError("request_timeout must be greater than zero")
    if request_attempts <= 0:
        raise ValueError("request_attempts must be greater than zero")

    with evaluation_csv.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as csv_file:
        rows = [
            row
            for row in csv.DictReader(csv_file)
            if row["split"] == "development"
        ]
    rows = _select_development_rows(rows, limit, seed)

    if not rows:
        raise ValueError("No development rows found")

    prompt_styles = (
        ("zero_shot", None),
        ("few_shot", FEW_SHOT_EXAMPLES),
    )
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    if provider == "ollama":
        model = os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
    else:
        model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)

    results: Dict[str, object] = {
        "case_count": len(rows),
        "split": "development",
        "provider": provider,
        "model": model,
        "temperature": 0,
        "sampling": (
            "stratified"
            if limit is not None
            else "all_development"
        ),
        "seed": seed,
        "prompt_styles": {},
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    requests_made = 0

    for style_name, examples in prompt_styles:
        predictions = []
        invalid_responses = 0
        errors: List[str] = []

        true_official = [
            parse_categories(row["official_categories"])
            for row in rows
        ]
        manually_annotated_rows = [
            row
            for row in rows
            if not row["annotation_notes"].startswith(
                "Annotation heuristique automatique"
            )
        ]
        predicted: List[set[str]] = []

        detail_path = output_dir / f"{style_name}_development.csv"
        detail_cache: Dict[str, Dict[str, str]] = {}
        if detail_path.exists():
            with detail_path.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as csv_file:
                detail_cache = {
                    cached["id"]: cached
                    for cached in csv.DictReader(csv_file)
                }

        detail_rows: List[Dict[str, str]] = []
        detail_fieldnames = [
            "id",
            "motif_rappel",
            "official_categories",
            "manual_categories",
            "predicted_categories",
            "valid",
            "ambiguous",
            "raw_response",
            "error",
        ]
        needs_header = (
            not detail_path.exists() or detail_path.stat().st_size == 0
        )
        with detail_path.open(
            "a",
            encoding="utf-8",
            newline="",
        ) as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=detail_fieldnames,
            )
            if needs_header:
                writer.writeheader()
                csv_file.flush()

            for row in rows:
                cached = detail_cache.get(row["id"])
                if cached is not None:
                    result = parse_llm_response(
                        cached["raw_response"]
                    )
                    if not result.valid and cached.get("valid") == "True":
                        result = parse_llm_response(
                            json.dumps(
                                {
                                    "categories":
                                        cached[
                                            "predicted_categories"
                                        ].split("|")
                                        if cached[
                                            "predicted_categories"
                                        ]
                                        else [],
                                    "ambiguous":
                                        cached["ambiguous"] == "True",
                                }
                            )
                        )
                    if retry_invalid and not result.valid:
                        cached = None

                if cached is None:
                    if requests_made:
                        time.sleep(request_delay)
                    try:
                        result = classify_motif(
                            row["motif_rappel"],
                            examples=examples,
                            timeout=request_timeout,
                            max_attempts=request_attempts,
                        )
                    except LLMRequestError as exc:
                        result = LLMClassification(
                            categories=[],
                            ambiguous=True,
                            raw_response="",
                            valid=False,
                            error=str(exc),
                        )
                    requests_made += 1
                if result.valid:
                    predicted_set = set(result.categories)
                else:
                    predicted_set = set()
                    invalid_responses += 1
                    errors.append(
                        f"{row['id']}: {result.error}"
                    )
                predicted.append(predicted_set)
                detail_row = {
                    "id": row["id"],
                    "motif_rappel": row["motif_rappel"],
                    "official_categories":
                        row["official_categories"],
                    "manual_categories": row["manual_categories"],
                    "predicted_categories": "|".join(
                        sorted(predicted_set)
                    ),
                    "valid": str(result.valid),
                    "ambiguous": str(result.ambiguous),
                    "raw_response": result.raw_response,
                    "error": result.error or "",
                }
                detail_rows.append(detail_row)
                if cached is None:
                    writer.writerow(detail_row)
                    csv_file.flush()

        with detail_path.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=detail_fieldnames,
            )
            writer.writeheader()
            writer.writerows(detail_rows)

        result_object = results["prompt_styles"]
        assert isinstance(result_object, dict)
        result_object[style_name] = {
            "official_reference": evaluate_multi_label(
                true_official,
                predicted,
            ),
            "manual_reference": _human_reference_metrics(
                rows,
                predicted,
            ),
            "human_annotation_case_count": len(
                manually_annotated_rows
            ),
            "invalid_responses": invalid_responses,
            "detail_file": str(detail_path),
            "errors": errors[:20],
        }

    report_path = output_dir / "prompt_comparison.json"
    report_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    results["report_file"] = str(report_path)
    return results


def run_final_test_evaluation(
    evaluation_csv: Path,
    lock_file: Path,
    output_dir: Path,
    request_delay: float = 15.0,
    request_timeout: float = 120.0,
    request_attempts: int = 1,
) -> Dict[str, object]:
    if request_delay < 0:
        raise ValueError("request_delay must be non-negative")
    if request_timeout <= 0:
        raise ValueError("request_timeout must be greater than zero")
    if request_attempts <= 0:
        raise ValueError("request_attempts must be greater than zero")

    lock = json.loads(lock_file.read_text(encoding="utf-8"))
    if lock.get("locked") is not True or lock.get("split") != "test":
        raise ValueError("Final evaluation requires a locked test split")
    test_ids = lock.get("ids")
    case_count = lock.get("case_count")
    if (
        not isinstance(test_ids, list)
        or not all(isinstance(test_id, str) for test_id in test_ids)
        or len(set(test_ids)) != len(test_ids)
        or case_count != len(test_ids)
    ):
        raise ValueError("Test lock has an invalid ID list or case count")

    with evaluation_csv.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as csv_file:
        all_rows = list(csv.DictReader(csv_file))
    test_rows = [
        row for row in all_rows if row.get("split") == "test"
    ]
    rows_by_id = {row["id"]: row for row in test_rows}
    if len(rows_by_id) != len(test_rows) or set(rows_by_id) != set(test_ids):
        raise ValueError(
            "Test rows must exactly match the locked test IDs"
        )
    rows = [rows_by_id[test_id] for test_id in test_ids]
    if any(not row.get("motif_rappel", "").strip() for row in rows):
        raise ValueError("Locked test rows must have non-empty motifs")

    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    if provider == "ollama":
        model = os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
    else:
        model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)

    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = {
        "provider": provider,
        "model": model,
        "prompt_style": "few_shot",
        "temperature": 0,
        "split": "test",
        "lock_file": str(lock_file),
        "test_ids": test_ids,
    }
    metadata_path = output_dir / "final_test_metadata.json"
    if metadata_path.exists():
        existing_metadata = json.loads(
            metadata_path.read_text(encoding="utf-8")
        )
        if existing_metadata != metadata:
            raise ValueError(
                "Existing final test output uses different run metadata"
            )
    else:
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    detail_path = output_dir / "final_test_few_shot.csv"
    fieldnames = [
        "id",
        "motif_rappel",
        "official_categories",
        "manual_categories",
        "annotation_notes",
        "predicted_categories",
        "valid",
        "ambiguous",
        "raw_response",
        "error",
    ]
    cached_rows: Dict[str, Dict[str, str]] = {}
    if detail_path.exists():
        with detail_path.open(
            "r",
            encoding="utf-8",
            newline="",
        ) as csv_file:
            cached_rows = {
                row["id"]: row for row in csv.DictReader(csv_file)
            }
        if not set(cached_rows) <= set(test_ids):
            raise ValueError(
                "Final test cache contains IDs outside the locked test set"
            )

    completed_rows: List[Dict[str, str]] = []
    predictions: List[set[str]] = []
    errors: List[str] = []
    with detail_path.open(
        "a",
        encoding="utf-8",
        newline="",
    ) as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        if not cached_rows:
            writer.writeheader()
            csv_file.flush()

        requests_made = 0
        for row in rows:
            cached = cached_rows.get(row["id"])
            if cached is not None:
                result = parse_llm_response(cached["raw_response"])
                if not result.valid and cached.get("valid") == "True":
                    result = parse_llm_response(
                        json.dumps(
                            {
                                "categories": (
                                    cached["predicted_categories"].split("|")
                                    if cached["predicted_categories"]
                                    else []
                                ),
                                "ambiguous": cached["ambiguous"] == "True",
                            }
                        )
                    )
            else:
                if requests_made:
                    time.sleep(request_delay)
                try:
                    result = classify_motif(
                        row["motif_rappel"],
                        examples=FEW_SHOT_EXAMPLES,
                        timeout=request_timeout,
                        max_attempts=request_attempts,
                    )
                except LLMRequestError as exc:
                    result = LLMClassification(
                        categories=[],
                        ambiguous=True,
                        raw_response="",
                        valid=False,
                        error=str(exc),
                    )
                requests_made += 1

            predicted_set = set(result.categories) if result.valid else set()
            if not result.valid:
                errors.append(f"{row['id']}: {result.error}")
            predictions.append(predicted_set)
            detail_row = {
                "id": row["id"],
                "motif_rappel": row["motif_rappel"],
                "official_categories": row["official_categories"],
                "manual_categories": row["manual_categories"],
                "annotation_notes": row["annotation_notes"],
                "predicted_categories": "|".join(sorted(predicted_set)),
                "valid": str(result.valid),
                "ambiguous": str(result.ambiguous),
                "raw_response": result.raw_response,
                "error": result.error or "",
            }
            completed_rows.append(detail_row)
            if cached is None:
                writer.writerow(detail_row)
                csv_file.flush()

    with detail_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(completed_rows)

    official_metrics = evaluate_multi_label(
        [
            parse_categories(row["official_categories"])
            for row in rows
        ],
        predictions,
    )
    reviewed_annotation_metrics = evaluate_multi_label(
        [
            parse_categories(row["manual_categories"])
            for row in rows
        ],
        predictions,
    )
    results: Dict[str, object] = {
        **metadata,
        "case_count": len(rows),
        "valid_responses": len(rows) - len(errors),
        "invalid_responses": len(errors),
        "official_reference": official_metrics,
        "user_reviewed_assisted_annotation_reference":
            reviewed_annotation_metrics,
        "annotation_provenance": (
            "Test labels were pre-annotated with heuristics and then "
            "reviewed by the user; they are not independent blind labels."
        ),
        "invalid_predictions_counted_as_empty_categories": True,
        "errors": errors,
        "detail_file": str(detail_path),
    }
    report_path = output_dir / "final_test_report.json"
    report_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    results["report_file"] = str(report_path)
    return results
