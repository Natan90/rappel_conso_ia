import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

import requests

from src.data import (
    build_quality_report,
    load_rappelconso_csv,
    prepare_rappelconso,
    write_json_report,
)
from src.forecasting import (
    aggregate_weekly_counts,
    evaluate_forecast_models,
    forecast_future,
    FutureForecast,
    WeeklySeries,
    write_future_forecast_csv,
    write_weekly_counts_csv,
)
from src.taxonomy import map_distinct_risks


SOURCE_URL = (
    "https://data.economie.gouv.fr/explore/dataset/"
    "rappelconso-v2-gtin-espaces/"
)
API_EXPORT_URL = (
    "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
    "rappelconso-v2-gtin-espaces/exports/csv"
)
API_TIMEOUT = (10, 120)
HORIZON_WEEKS = 8
FOLD_COUNT = 5
SEASON_LENGTH_WEEKS = 52
SELECTED_MODEL = "holt_winters_additive"
SNAPSHOT_PATH = Path("source/rappelconso-v2-gtin-espaces.csv")
QUALITY_REPORT_PATH = Path("processed/quality_report.json")
TAXONOMY_MAPPING_PATH = Path("processed/taxonomy_mapping.json")
WEEKLY_COUNTS_PATH = Path("processed/weekly_category_counts.csv")
WEEKLY_REPORT_PATH = Path("processed/weekly_category_counts_report.json")
BACKTEST_REPORT_PATH = Path("forecasts/forecast_backtest_report.json")
FUTURE_FORECAST_PATH = Path("forecasts/future_forecasts.csv")
FINAL_FORECAST_REPORT_PATH = Path("forecasts/final_forecast_report.json")
OUTPUT_PATHS = (
    SNAPSHOT_PATH,
    QUALITY_REPORT_PATH,
    TAXONOMY_MAPPING_PATH,
    WEEKLY_COUNTS_PATH,
    WEEKLY_REPORT_PATH,
    BACKTEST_REPORT_PATH,
    FUTURE_FORECAST_PATH,
    FINAL_FORECAST_REPORT_PATH,
)


def _validate_snapshot(rows: list[Dict[str, str]]) -> Dict[str, object]:
    if not rows:
        raise ValueError("L’API RappelConso n’a renvoyé aucune fiche.")

    report = build_quality_report(rows)
    missing = report["missing_required_fields"]
    assert isinstance(missing, dict)
    required_fields = (
        "date_publication",
        "risques_encourus",
        "rappel_guid",
        "id",
    )
    for field in required_fields:
        if missing[field]:
            raise ValueError(
                f"Le jeu API contient {missing[field]} fiche(s) sans "
                f"la colonne obligatoire « {field} »."
            )
    if report["invalid_publication_dates"]:
        raise ValueError(
            "Le jeu API contient des dates de publication invalides."
        )
    if report["duplicate_guid_rows"] or report["duplicate_id_rows"]:
        raise ValueError(
            "Le jeu API contient des identifiants de fiche dupliqués."
        )
    return report


def _build_forecast_report(
    series: WeeklySeries,
    forecast: FutureForecast,
    output_path: str,
    retrieved_at: str,
) -> Dict[str, object]:
    return {
        "model": forecast.model_name,
        "horizon_weeks": HORIZON_WEEKS,
        "season_length_weeks": SEASON_LENGTH_WEEKS,
        "training_week_count": len(series.weeks),
        "training_start_week": series.weeks[0].isoformat(),
        "training_end_week": series.weeks[-1].isoformat(),
        "forecast_start_week": forecast.weeks[0].isoformat(),
        "forecast_end_week": forecast.weeks[-1].isoformat(),
        "prediction_intervals": None,
        "prediction_intervals_note": (
            "No calibrated prediction intervals are produced by this "
            "prototype."
        ),
        "forecast_csv": output_path,
        "source_api_endpoint": API_EXPORT_URL,
        "data_retrieved_at_utc": retrieved_at,
        "predictions": {
            category: [
                {
                    "week_start": week.isoformat(),
                    "predicted_count": forecast.predictions[category][index],
                }
                for index, week in enumerate(forecast.weeks)
            ]
            for category in forecast.predictions
        },
    }


def _select_best_forecast_model(backtest: Dict[str, object]) -> str:
    models = backtest.get("models")
    if not isinstance(models, dict):
        return "naive_last_value"

    candidates = []
    for model_name, model_metrics in models.items():
        if not isinstance(model_metrics, dict):
            continue
        global_metrics = model_metrics.get("global")
        if not isinstance(global_metrics, dict):
            continue
        mae = global_metrics.get("mae")
        if isinstance(mae, (int, float)):
            candidates.append((float(mae), str(model_name)))

    if not candidates:
        return "naive_last_value"
    candidates.sort()
    return candidates[0][1]


def _publish_outputs(
    staged_dir: Path,
    data_dir: Path,
    output_paths: tuple[Path, ...],
) -> None:
    backup_dir = staged_dir / "backups"
    backup_dir.mkdir()
    existing_files: Dict[Path, Path] = {}
    for output_path in output_paths:
        destination = data_dir / output_path
        if destination.exists():
            backup = backup_dir / output_path
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destination, backup)
            existing_files[output_path] = backup

    published: list[Path] = []
    try:
        for output_path in output_paths:
            destination = data_dir / output_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged_dir / output_path, destination)
            published.append(output_path)
    except OSError:
        for output_path in reversed(published):
            destination = data_dir / output_path
            backup = existing_files.get(output_path)
            if backup is not None:
                os.replace(backup, destination)
            else:
                destination.unlink(missing_ok=True)
        raise


def refresh_rappelconso_data(
    data_dir: Path,
    session: Optional[requests.Session] = None,
) -> Dict[str, object]:
    """Fetch the complete API export and rebuild all data-derived outputs."""
    data_dir.mkdir(parents=True, exist_ok=True)
    client = session if session is not None else requests.Session()
    close_client = session is None
    try:
        response = client.get(
            API_EXPORT_URL,
            params={"delimiter": ";"},
            timeout=API_TIMEOUT,
        )
        response.raise_for_status()
        csv_content = response.content.replace(b"\r\n", b"\n")
    finally:
        if close_client:
            client.close()

    if not csv_content:
        raise ValueError("L’API RappelConso a renvoyé un fichier vide.")

    retrieved_at = datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(
        prefix=".rappelconso-refresh-",
        dir=data_dir,
    ) as temporary_directory:
        staged_dir = Path(temporary_directory)
        staged_snapshot = staged_dir / SNAPSHOT_PATH
        staged_snapshot.parent.mkdir(parents=True, exist_ok=True)
        staged_snapshot.write_bytes(csv_content)

        rows, _ = load_rappelconso_csv(staged_snapshot)
        api_quality = _validate_snapshot(rows)
        prepared_rows, quality_report = prepare_rappelconso(staged_snapshot)
        quality_report.update(
            {
                "source_url": SOURCE_URL,
                "source_api_endpoint": API_EXPORT_URL,
                "source_file": str(Path("data") / SNAPSHOT_PATH),
                "data_retrieved_at_utc": retrieved_at,
                "api_record_count": api_quality["row_count"],
                "license": "Licence Ouverte",
            }
        )

        risk_mapping = map_distinct_risks(
            row.get("risques_encourus", "") for row in prepared_rows
        )
        quality_report["distinct_official_risk_values"] = len(
            risk_mapping["mappings"]
        )
        quality_report["taxonomies_with_no_keyword_match"] = len(
            risk_mapping["other_indetermine_values"]
        )
        quality_report["category_distinct_value_counts"] = (
            risk_mapping["category_distinct_value_counts"]
        )

        weekly_series = aggregate_weekly_counts(rows)
        weekly_report: Dict[str, object] = {
            **weekly_series.metadata,
            "source_file": str(Path("data") / SNAPSHOT_PATH),
            "source_url": SOURCE_URL,
            "source_api_endpoint": API_EXPORT_URL,
            "data_retrieved_at_utc": retrieved_at,
            "api_record_count": api_quality["row_count"],
            "license": "Licence Ouverte",
        }
        backtest = evaluate_forecast_models(
            weekly_series,
            horizon=HORIZON_WEEKS,
            fold_count=FOLD_COUNT,
            season_length=SEASON_LENGTH_WEEKS,
        )
        backtest.update(
            {
                "source_api_endpoint": API_EXPORT_URL,
                "data_retrieved_at_utc": retrieved_at,
                "source_start_week": weekly_series.weeks[0].isoformat(),
                "source_end_week": weekly_series.weeks[-1].isoformat(),
                "source_week_count": len(weekly_series.weeks),
            }
        )
        selected_model = _select_best_forecast_model(backtest)
        forecast = forecast_future(
            weekly_series,
            model_name=selected_model,
            horizon=HORIZON_WEEKS,
            season_length=SEASON_LENGTH_WEEKS,
        )
        forecast_report = _build_forecast_report(
            weekly_series,
            forecast,
            str(Path("data") / FUTURE_FORECAST_PATH),
            retrieved_at,
        )

        write_json_report(
            quality_report,
            staged_dir / QUALITY_REPORT_PATH,
        )
        write_json_report(
            risk_mapping,
            staged_dir / TAXONOMY_MAPPING_PATH,
        )
        write_weekly_counts_csv(
            weekly_series,
            staged_dir / WEEKLY_COUNTS_PATH,
        )
        write_json_report(
            weekly_report,
            staged_dir / WEEKLY_REPORT_PATH,
        )
        write_json_report(
            backtest,
            staged_dir / BACKTEST_REPORT_PATH,
        )
        write_future_forecast_csv(
            forecast,
            staged_dir / FUTURE_FORECAST_PATH,
        )
        write_json_report(
            forecast_report,
            staged_dir / FINAL_FORECAST_REPORT_PATH,
        )

        _publish_outputs(staged_dir, data_dir, OUTPUT_PATHS)

    return {
        "api_record_count": api_quality["row_count"],
        "week_count": weekly_report["week_count"],
        "data_retrieved_at_utc": retrieved_at,
    }
