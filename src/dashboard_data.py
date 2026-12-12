from typing import Dict, List, Sequence


def merge_prompt_predictions(
    zero_shot_rows: Sequence[Dict[str, str]],
    few_shot_rows: Sequence[Dict[str, str]],
) -> List[Dict[str, str]]:
    zero_by_id = {row["id"]: row for row in zero_shot_rows}
    few_by_id = {row["id"]: row for row in few_shot_rows}
    if len(zero_by_id) != len(zero_shot_rows):
        raise ValueError("Zero-shot predictions contain duplicate IDs")
    if len(few_by_id) != len(few_shot_rows):
        raise ValueError("Few-shot predictions contain duplicate IDs")
    if set(zero_by_id) != set(few_by_id):
        raise ValueError(
            "Zero-shot and few-shot predictions must have identical IDs"
        )

    merged: List[Dict[str, str]] = []
    for row in zero_shot_rows:
        few = few_by_id[row["id"]]
        if row["motif_rappel"] != few["motif_rappel"]:
            raise ValueError(
                f"Prompt outputs disagree on the motif for ID {row['id']}"
            )
        merged.append(
            {
                **row,
                "few_shot_predicted_categories":
                    few["predicted_categories"],
                "few_shot_valid": few["valid"],
                "few_shot_ambiguous": few["ambiguous"],
                "few_shot_error": few["error"],
            }
        )
    return merged
