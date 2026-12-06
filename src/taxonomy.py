from typing import Iterable, List


CATEGORIES = (
    "contamination_microbiologique",
    "allergene_non_declare",
    "corps_etranger",
    "contaminant_chimique",
    "anomalie_etiquetage",
    "risque_physique",
    "etouffement_asphyxie",
    "incendie_electrique_brulure",
    "defaut_fabrication",
    "autre_indetermine",
)


def normalize_risk_text(value: str) -> str:
    return " ".join(value.lower().replace("|", " ").split())


def map_official_risk(value: str) -> List[str]:
    """Map RappelConso risk text to one or more normalized categories."""
    text = normalize_risk_text(value)
    if not text:
        return []

    categories: List[str] = []

    microbiological_terms = (
        "listeria",
        "listériose",
        "salmonella",
        "salmonelle",
        "escherichia",
        "stec",
        "clostridium",
        "botulisme",
        "bacillus",
        "staphylococcus",
        "norovirus",
        "campylobacter",
        "vibrio",
        "pseudomonas",
        "patuline",
        "parasite",
        "hépatite",
        "hepatite",
        "microbiolog",
        "contaminants biologiques",
        "agent responsable",
        "toxine",
    )
    allergen_terms = (
        "allerg",
        "substance(s) allergisante",
        "gluten",
    )
    foreign_body_terms = (
        "verre",
        "métal",
        "metal",
        "plastique",
        "papier",
        "textile",
        "corps étranger",
        "corps etranger",
        "inertes",
    )
    chemical_terms = (
        "chimique",
        "pesticide",
        "oxyde d'éthylène",
        "oxyde d’ethylene",
        "élément trace",
        "element trace",
        "metaux lourds",
        "métaux lourds",
        "plomb",
        "mercure",
        "additif",
        "arôme",
        "arome",
        "phytosanitaire",
        "substance interdite",
        "substances interdites",
        "intoxication",
        "dépassement de seuils",
        "dépassement de seuil",
        "datura",
        "hydrocarbures",
        "dioxines",
        "résidus de médicaments",
        "medicaments vétérinaires",
    )
    labelling_terms = (
        "étiquetage",
        "etiquetage",
        "dlc",
        "date de durabilité",
        "allergène non déclaré",
        "allergen non declare",
    )
    physical_terms = (
        "blessure",
        "dommages internes",
        "dommages externes",
        "choc",
        "coupure",
        "perforation",
        "risque mécanique",
        "risque physique",
        "projection",
        "dommage à la vue",
        "dommages à la vue",
        "lésion auditive",
        "lesion auditive",
        "coincement",
        "noyade",
        "perturbation électromagnétique",
        "perturbation electromagnetique",
    )
    choking_terms = (
        "étouffement",
        "etouffement",
        "asphyx",
        "arrêt respiratoire",
        "arret respiratoire",
        "suffocation",
        "strangulation",
        "etranglement",
        "étranglement",
    )
    fire_terms = (
        "incendie",
        "électrique",
        "electrique",
        "brûlure",
        "brulure",
    )
    manufacturing_terms = (
        "défaut de fabrication",
        "defaut de fabrication",
        "étanchéité",
        "etancheite",
        "conditionnement",
        "anomalie",
        "dysfonction",
        "non conforme",
        "modifications organoleptiques",
    )

    term_groups = (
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

    for category, terms in term_groups:
        if any(term in text for term in terms):
            categories.append(category)

    if not categories:
        categories.append("autre_indetermine")

    return categories


def map_distinct_risks(values: Iterable[str]) -> dict:
    """Return category mappings and the count of remaining unknown values."""
    mappings = {}
    category_counts = {category: 0 for category in CATEGORIES}
    other_values: List[str] = []

    for value in sorted(set(value.strip() for value in values if value.strip())):
        categories = map_official_risk(value)
        mappings[value] = categories
        for category in categories:
            category_counts[category] += 1
        if categories == ["autre_indetermine"]:
            other_values.append(value)

    return {
        "mappings": mappings,
        "category_distinct_value_counts": category_counts,
        "other_indetermine_values": other_values,
    }
