import argparse
from pathlib import Path
from typing import Dict

from src.data import load_rappelconso_csv, write_json_report
from src.forecasting import aggregate_weekly_counts, write_weekly_counts_csv


SOURCE_URL = (
    "https://data.economie.gouv.fr/explore/dataset/"
    "rappelconso-v2-gtin-espaces/"
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build dense weekly recall counts by normalized risk."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/source/rappelconso-v2-gtin-espaces.csv"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/processed/weekly_category_counts.csv"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("data/processed/weekly_category_counts_report.json"),
    )
    args = parser.parse_args()

    rows, _ = load_rappelconso_csv(args.input)
    series = aggregate_weekly_counts(rows)
    write_weekly_counts_csv(series, args.output)

    report: Dict[str, object] = {
        **series.metadata,
        "source_file": str(args.input),
        "source_url": SOURCE_URL,
        "license": "Licence Ouverte",
    }
    write_json_report(report, args.report)
    print(f"Séries hebdomadaires : {args.output}")
    print(f"Rapport de préparation : {args.report}")
    print(
        f"Semaines complètes : {report['week_count']} "
        f"({report['first_included_week_monday']} à "
        f"{report['last_included_week_monday']})"
    )
    print(
        f"Lignes incluses : {report['included_row_count']} | "
        f"lignes exclues aux bornes partielles : "
        f"{report['excluded_boundary_row_count']}"
    )


if __name__ == "__main__":
    main()
