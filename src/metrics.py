from typing import Dict, Iterable, Mapping, Sequence, Set

from src.taxonomy import CATEGORIES


def parse_categories(value: str) -> Set[str]:
    """Parse a pipe-separated category field and reject unknown values."""
    if not value or not value.strip():
        return set()
    return {
        category.strip()
        for category in value.split("|")
        if category.strip()
    }


def validate_category_sets(
    category_sets: Iterable[Mapping[str, Set[str]]],
) -> None:
    allowed = set(CATEGORIES)
    for pair in category_sets:
        for field_name in ("true", "predicted"):
            unknown = pair[field_name] - allowed
            if unknown:
                raise ValueError(
                    "Unknown categories in "
                    f"{field_name}: {sorted(unknown)}"
                )


def evaluate_multi_label(
    true_categories: Sequence[Set[str]],
    predicted_categories: Sequence[Set[str]],
) -> Dict[str, object]:
    """Compute exact-match and per-label/micro/macro metrics."""
    if len(true_categories) != len(predicted_categories):
        raise ValueError(
            "true_categories and predicted_categories "
            "must have the same length"
        )

    pairs = [
        {"true": true, "predicted": predicted}
        for true, predicted in zip(
            true_categories, predicted_categories
        )
    ]
    validate_category_sets(pairs)

    exact_matches = sum(
        true == predicted
        for true, predicted in zip(
            true_categories, predicted_categories
        )
    )

    per_category: Dict[str, Dict[str, float | int]] = {}
    micro_true_positive = 0
    micro_false_positive = 0
    micro_false_negative = 0

    for category in CATEGORIES:
        true_positive = sum(
            category in true and category in predicted
            for true, predicted in zip(
                true_categories, predicted_categories
            )
        )
        false_positive = sum(
            category not in true and category in predicted
            for true, predicted in zip(
                true_categories, predicted_categories
            )
        )
        false_negative = sum(
            category in true and category not in predicted
            for true, predicted in zip(
                true_categories, predicted_categories
            )
        )

        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative
            else 0.0
        )
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
        per_category[category] = {
            "support": (
                true_positive + false_negative
            ),
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
        micro_true_positive += true_positive
        micro_false_positive += false_positive
        micro_false_negative += false_negative

    micro_precision = (
        micro_true_positive
        / (micro_true_positive + micro_false_positive)
        if micro_true_positive + micro_false_positive
        else 0.0
    )
    micro_recall = (
        micro_true_positive
        / (micro_true_positive + micro_false_negative)
        if micro_true_positive + micro_false_negative
        else 0.0
    )
    micro_f1 = (
        2 * micro_precision * micro_recall
        / (micro_precision + micro_recall)
        if micro_precision + micro_recall
        else 0.0
    )

    macro_precision = sum(
        float(metrics["precision"])
        for metrics in per_category.values()
    ) / len(CATEGORIES)
    macro_recall = sum(
        float(metrics["recall"])
        for metrics in per_category.values()
    ) / len(CATEGORIES)
    macro_f1 = sum(
        float(metrics["f1"])
        for metrics in per_category.values()
    ) / len(CATEGORIES)

    return {
        "case_count": len(true_categories),
        "exact_match_accuracy": (
            exact_matches / len(true_categories)
            if true_categories
            else 0.0
        ),
        "micro_precision": micro_precision,
        "micro_recall": micro_recall,
        "micro_f1": micro_f1,
        "macro_precision": macro_precision,
        "macro_recall": macro_recall,
        "macro_f1": macro_f1,
        "per_category": per_category,
    }
