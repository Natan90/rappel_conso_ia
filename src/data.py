import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


REQUIRED_COLUMNS = (
    "date_publication",
    "motif_rappel",
    "risques_encourus",
    "rappel_guid",
    "id",
)


def load_rappelconso_csv(path: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    """Load the RappelConso CSV and normalize BOM and column whitespace."""
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file, delimiter=";")
        if reader.fieldnames is None:
            raise ValueError("The CSV file has no header.")

        fieldnames = [
            name.lstrip("\ufeff").strip()
            if name is not None
            else ""
            for name in reader.fieldnames
        ]

        missing_columns = [
            name for name in REQUIRED_COLUMNS if name not in fieldnames
        ]
        if missing_columns:
            raise ValueError(
                "Missing required columns: " + ", ".join(missing_columns)
            )

        rows: List[Dict[str, str]] = []
        for raw_row in reader:
            row = {
                fieldname.lstrip("\ufeff").strip(): (
                    value.strip() if value is not None else ""
                )
                for fieldname, value in raw_row.items()
                if fieldname is not None
            }
            rows.append(row)

    return rows, fieldnames


def parse_publication_date(value: str) -> date:
    return datetime.fromisoformat(value).date()


def build_quality_report(
    rows: Iterable[Dict[str, str]],
) -> Dict[str, object]:
    """Build factual statistics used to validate and document the dataset."""
    row_list = list(rows)
    missing: Dict[str, int] = {
        name: 0 for name in REQUIRED_COLUMNS
    }
    publication_dates: List[date] = []
    invalid_dates: List[str] = []
    guid_counts: Dict[str, int] = {}
    id_counts: Dict[str, int] = {}
    multiple_risk_rows = 0

    for row in row_list:
        for name in REQUIRED_COLUMNS:
            if not row.get(name, "").strip():
                missing[name] += 1

        publication = row.get("date_publication", "").strip()
        if publication:
            try:
                publication_dates.append(parse_publication_date(publication))
            except ValueError:
                invalid_dates.append(publication)

        guid = row.get("rappel_guid", "").strip()
        if guid:
            guid_counts[guid] = guid_counts.get(guid, 0) + 1

        record_id = row.get("id", "").strip()
        if record_id:
            id_counts[record_id] = id_counts.get(record_id, 0) + 1

        if "|" in row.get("risques_encourus", ""):
            multiple_risk_rows += 1

    duplicate_guid_count = sum(
        count - 1 for count in guid_counts.values() if count > 1
    )
    duplicate_id_count = sum(
        count - 1 for count in id_counts.values() if count > 1
    )

    return {
        "row_count": len(row_list),
        "missing_required_fields": missing,
        "invalid_publication_dates": len(invalid_dates),
        "date_min": (
            min(publication_dates).isoformat()
            if publication_dates
            else None
        ),
        "date_max": (
            max(publication_dates).isoformat()
            if publication_dates
            else None
        ),
        "duplicate_guid_rows": duplicate_guid_count,
        "duplicate_id_rows": duplicate_id_count,
        "multiple_risk_rows": multiple_risk_rows,
    }


def prepare_rappelconso(
    path: Path,
) -> Tuple[List[Dict[str, str]], Dict[str, object]]:
    """Apply the validated data rules before model experiments."""
    rows, fieldnames = load_rappelconso_csv(path)
    raw_report = build_quality_report(rows)

    prepared_rows = [
        row
        for row in rows
        if row.get("motif_rappel", "").strip()
    ]
    prepared_report = build_quality_report(prepared_rows)
    excluded_empty_motif = len(rows) - len(prepared_rows)

    prepared_report["raw_row_count"] = raw_report["row_count"]
    prepared_report["excluded_empty_motif"] = excluded_empty_motif
    prepared_report["csv_columns"] = len(fieldnames)
    return prepared_rows, prepared_report


def write_json_report(report: Dict[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
