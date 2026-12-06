import csv
import random
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

from src.taxonomy import CATEGORIES, map_official_risk


DEVELOPMENT_PER_CATEGORY = 45
TEST_PER_CATEGORY = 15
RANDOM_SEED = 2026


def build_stratified_evaluation_csv(
    rows: Iterable[Dict[str, str]],
    output_path: Path,
    seed: int = RANDOM_SEED,
) -> Tuple[List[Dict[str, str]], Dict[str, object]]:
    """Create a reproducible 600-case manual annotation file."""
    row_list = list(rows)
    rng = random.Random(seed)

    candidates: Dict[str, List[int]] = {
        category: [] for category in CATEGORIES
    }
    for index, row in enumerate(row_list):
        categories = map_official_risk(
            row.get("risques_encourus", "")
        )
        motif = " ".join(
            row.get("motif_rappel", "").split()
        ).lower()
        if not motif:
            continue
        for category in set(categories):
            candidates[category].append(index)

    selected_indices: set[int] = set()
    selected_motifs: set[str] = set()
    selected_per_category: Counter[str] = Counter()
    split_per_category: Dict[str, Counter[str]] = {
        category: Counter() for category in CATEGORIES
    }
    selected_by_split: Dict[str, List[int]] = {
        "development": [],
        "test": [],
    }

    for split, target_per_category in (
        ("development", DEVELOPMENT_PER_CATEGORY),
        ("test", TEST_PER_CATEGORY),
    ):
        for category in CATEGORIES:
            pool = candidates[category].copy()
            rng.shuffle(pool)
            taken = 0

            for index in pool:
                if index in selected_indices:
                    continue

                row = row_list[index]
                motif = " ".join(
                    row.get("motif_rappel", "").split()
                ).lower()
                if motif in selected_motifs:
                    continue

                selected_indices.add(index)
                selected_motifs.add(motif)
                selected_by_split[split].append(index)
                split_per_category[category][split] += 1
                selected_per_category[category] += 1
                taken += 1
                if taken == target_per_category:
                    break

    fieldnames = [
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
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames,
            delimiter=",",
            extrasaction="ignore",
        )
        writer.writeheader()
        for split in ("development", "test"):
            for index in selected_by_split[split]:
                row = row_list[index]
                writer.writerow(
                    {
                        "id": row.get("id", ""),
                        "rappel_guid": row.get("rappel_guid", ""),
                        "date_publication": row.get(
                            "date_publication", ""
                        ),
                        "motif_rappel": row.get("motif_rappel", ""),
                        "risques_encourus": row.get(
                            "risques_encourus", ""
                        ),
                        "official_categories": "|".join(
                            map_official_risk(
                                row.get("risques_encourus", "")
                            )
                        ),
                        "split": split,
                        "manual_categories": "",
                        "ambiguous": "",
                        "annotation_notes": "",
                    }
                )

    coverage_complete = all(
        split_per_category[category][split]
        == target
        for category in CATEGORIES
        for split, target in (
            ("development", DEVELOPMENT_PER_CATEGORY),
            ("test", TEST_PER_CATEGORY),
        )
    )
    report = {
        "seed": seed,
        "target_development": (
            DEVELOPMENT_PER_CATEGORY * len(CATEGORIES)
        ),
        "target_test": TEST_PER_CATEGORY * len(CATEGORIES),
        "selected_development": len(
            selected_by_split["development"]
        ),
        "selected_test": len(selected_by_split["test"]),
        "selected_total": len(selected_indices),
        "unique_motifs": len(selected_motifs),
        "coverage_complete": coverage_complete,
        "coverage_per_category": {
            category: {
                split: split_per_category[category][split]
                for split in ("development", "test")
            }
            for category in CATEGORIES
        },
    }
    return [
        row_list[index] for index in sorted(selected_indices)
    ], report


def infer_manual_categories(motif: str) -> Tuple[List[str], str, str]:
    """Annotate a motif with transparent keyword rules."""
    text = " ".join(motif.lower().replace("¤", " ").split())
    categories: set[str] = set()

    microbiological_terms = (
        "listeria", "listéria", "salmonell", "e.coli", "stec",
        "staphyloco", "escherichia", "campylobacter", "norovirus",
        "histamine", "aflatoxine", "ochratoxine", "contamination",
        "microbiologique", "toxine", "bactéri", "bacteri",
    )
    allergen_terms = (
        "allergène", "allergene", "arachide", "arachides",
        "gluten", "sulfite", "sulfites", "lait", "moutarde",
        "céleri", "celeri", "soja", "ambroisie",
    )
    foreign_body_terms = (
        "verre", "métal", "metal", "plastique", "fragment",
        "corps étranger", "corps etranger", "objet",
    )
    chemical_terms = (
        "pesticide", "chimique", "oxyde d'éthylène",
        "oxyde d’ethylene", "plomb", "mercure", "dioxine",
        "hydrocarbure", "substance interdite", "médicament vétérinaire",
        "dépassement de seuil", "oxyde", "résidu",
    )
    labelling_terms = (
        "étiquetage", "etiquetage", "dlc", "durabilité",
        "contre-étiquette", "contre etiquette",
    )
    physical_terms = (
        "blessure", "choc", "dommage", "coupure", "coincement",
        "perforation", "projection", "dysfonction",
    )
    choking_terms = (
        "étouffement", "etouffement", "asphyxie", "suffocation",
        "strangulation", "étranglement", "etranglement",
    )
    fire_terms = (
        "incendie", "feu", "électrique", "electrique", "brûlure",
        "brulure", "surchauff",
    )
    manufacturing_terms = (
        "défaut de fabrication", "defaut de fabrication",
        "étanchéité", "etancheite", "mauvais étiquetage",
        "mauvais etiquetage", "procédure incorrecte",
        "non conformité", "non conformite", "défectueux",
        "defectueux", "emballage",
    )

    groups = (
        ("contamination_microbiologique", microbiological_terms),
        ("allergene_non_declare", allergen_terms),
        ("corps_etranger", foreign_body_terms),
        ("contaminant_chimique", chemical_terms),
        ("anomalie_etiquetage", labelling_terms),
        ("risque_physique", physical_terms),
        ("etouffement_asphyxie", choking_terms),
        ("incendie_electrique_brulure", fire_terms),
        ("defaut_fabrication", manufacturing_terms),
    )
    for category, terms in groups:
        if any(term in text for term in terms):
            categories.add(category)

    if not categories:
        categories.add("autre_indetermine")

    ordered = [category for category in CATEGORIES if category in categories]
    ambiguous = "oui" if categories == {"autre_indetermine"} else "non"
    note = (
        "Annotation heuristique automatique basée sur les mots-clés "
        "du motif."
    )
    return ordered, ambiguous, note
