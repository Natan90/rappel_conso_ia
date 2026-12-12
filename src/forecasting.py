import csv
import warnings
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import fsum, isfinite
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from src.taxonomy import CATEGORIES, map_official_risk


@dataclass(frozen=True)
class WeeklySeries:
    weeks: List[date]
    counts: Dict[str, List[int]]
    metadata: Dict[str, object]


@dataclass(frozen=True)
class ForecastFold:
    train_end: int
    test_start: int
    test_end: int


@dataclass(frozen=True)
class FutureForecast:
    weeks: List[date]
    predictions: Dict[str, List[float]]
    model_name: str


def _week_monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def aggregate_weekly_counts(
    rows: Iterable[Dict[str, str]],
) -> WeeklySeries:
    dated_rows = []
    missing_motif_count = 0
    for row in rows:
        raw_date = row.get("date_publication", "").strip()
        if not raw_date:
            raise ValueError(
                f"Missing publication date for record {row.get('id', '')}"
            )
        try:
            publication_date = datetime.fromisoformat(raw_date).date()
        except ValueError as exc:
            raise ValueError(
                "Invalid publication date "
                f"{raw_date!r} for record {row.get('id', '')}"
            ) from exc
        dated_rows.append((publication_date, row))
        if not row.get("motif_rappel", "").strip():
            missing_motif_count += 1

    if not dated_rows:
        raise ValueError("No dated RappelConso rows were provided")

    first_observed = min(day for day, _ in dated_rows)
    last_observed = max(day for day, _ in dated_rows)
    first_partial_monday = _week_monday(first_observed)
    last_partial_monday = _week_monday(last_observed)
    first_included_monday = first_partial_monday + timedelta(days=7)
    last_included_monday = last_partial_monday - timedelta(days=7)
    if first_included_monday > last_included_monday:
        raise ValueError(
            "Not enough data to form a complete week after excluding "
            "the first and last observed weeks"
        )

    weeks: List[date] = []
    current_week = first_included_monday
    while current_week <= last_included_monday:
        weeks.append(current_week)
        current_week += timedelta(days=7)

    weekly_counts: Dict[str, Counter[date]] = {
        category: Counter() for category in CATEGORIES
    }
    included_row_count = 0
    unclassified_row_count = 0
    excluded_boundary_row_count = 0
    for publication_date, row in dated_rows:
        week = _week_monday(publication_date)
        if week < first_included_monday or week > last_included_monday:
            excluded_boundary_row_count += 1
            continue

        included_row_count += 1
        categories = map_official_risk(row.get("risques_encourus", ""))
        if not categories:
            unclassified_row_count += 1
            continue
        for category in categories:
            weekly_counts[category][week] += 1

    counts = {
        category: [weekly_counts[category][week] for week in weeks]
        for category in CATEGORIES
    }
    metadata: Dict[str, object] = {
        "source_row_count": len(dated_rows),
        "included_row_count": included_row_count,
        "excluded_boundary_row_count": excluded_boundary_row_count,
        "missing_motif_row_count": missing_motif_count,
        "unclassified_included_row_count": unclassified_row_count,
        "first_observed_date": first_observed.isoformat(),
        "last_observed_date": last_observed.isoformat(),
        "excluded_first_partial_week_monday":
            first_partial_monday.isoformat(),
        "excluded_last_partial_week_monday":
            last_partial_monday.isoformat(),
        "first_included_week_monday": first_included_monday.isoformat(),
        "last_included_week_monday": last_included_monday.isoformat(),
        "week_count": len(weeks),
        "week_start": "Monday",
        "category_counts": {
            category: sum(values)
            for category, values in counts.items()
        },
    }
    return WeeklySeries(weeks, counts, metadata)


def write_weekly_counts_csv(
    series: WeeklySeries,
    output_path: Path,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["week_start", *CATEGORIES]
    with output_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames,
            lineterminator="\n",
        )
        writer.writeheader()
        for index, week in enumerate(series.weeks):
            writer.writerow(
                {
                    "week_start": week.isoformat(),
                    **{
                        category: series.counts[category][index]
                        for category in CATEGORIES
                    },
                }
            )


def load_weekly_counts_csv(path: Path) -> WeeklySeries:
    with path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        expected_fields = ["week_start", *CATEGORIES]
        if reader.fieldnames != expected_fields:
            raise ValueError(
                "Weekly CSV columns must be exactly: "
                + ", ".join(expected_fields)
            )

        weeks: List[date] = []
        counts: Dict[str, List[int]] = {
            category: [] for category in CATEGORIES
        }
        for line_number, row in enumerate(reader, start=2):
            try:
                week = date.fromisoformat(row["week_start"])
                values = {
                    category: int(row[category])
                    for category in CATEGORIES
                }
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid weekly data on CSV line {line_number}"
                ) from exc
            if week.weekday() != 0:
                raise ValueError(
                    f"Week start on line {line_number} is not a Monday"
                )
            if any(value < 0 for value in values.values()):
                raise ValueError(
                    f"Negative category count on CSV line {line_number}"
                )
            if weeks and week - weeks[-1] != timedelta(days=7):
                raise ValueError(
                    f"Weekly dates are not consecutive on CSV line "
                    f"{line_number}"
                )
            weeks.append(week)
            for category, value in values.items():
                counts[category].append(value)

    if not weeks:
        raise ValueError("Weekly CSV contains no observations")
    return WeeklySeries(weeks, counts, {"week_count": len(weeks)})


def naive_last_value_forecast(
    history: Sequence[int],
    horizon: int,
) -> List[float]:
    if not history:
        raise ValueError("history must not be empty")
    if horizon <= 0:
        raise ValueError("horizon must be greater than zero")
    return [float(history[-1])] * horizon


def seasonal_naive_forecast(
    history: Sequence[int],
    horizon: int,
    season_length: int = 52,
) -> List[float]:
    if season_length <= 0:
        raise ValueError("season_length must be greater than zero")
    if len(history) < season_length:
        raise ValueError(
            f"history must contain at least {season_length} observations"
        )
    if horizon <= 0:
        raise ValueError("horizon must be greater than zero")
    last_season = history[-season_length:]
    return [
        float(last_season[step % season_length])
        for step in range(horizon)
    ]


def holt_winters_additive_forecast(
    history: Sequence[int],
    horizon: int,
    season_length: int = 52,
) -> List[float]:
    if season_length <= 0:
        raise ValueError("season_length must be greater than zero")
    if len(history) < 2 * season_length:
        raise ValueError(
            "history must contain at least two full seasonal cycles"
        )
    if horizon <= 0:
        raise ValueError("horizon must be greater than zero")

    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    configurations = (
        {"trend": "add", "damped_trend": True, "seasonal": "add"},
        {"trend": "add", "damped_trend": False, "seasonal": "add"},
        {"trend": None, "damped_trend": False, "seasonal": "add"},
        {"trend": None, "damped_trend": False, "seasonal": None},
    )

    for configuration in configurations:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fitted = ExponentialSmoothing(
                    list(history),
                    trend=configuration["trend"],
                    damped_trend=configuration["damped_trend"],
                    seasonal=configuration["seasonal"],
                    seasonal_periods=(
                        season_length
                        if configuration["seasonal"] is not None
                        else None
                    ),
                    initialization_method="estimated",
                ).fit(
                    optimized=True,
                    use_brute=True,
                    minimize_kwargs={"options": {"maxiter": 3000}},
                )
                forecast = [
                    max(0.0, float(value))
                    for value in fitted.forecast(horizon)
                ]
                if all(isfinite(value) and value >= 0.0 for value in forecast):
                    return forecast
        except (RuntimeError, ValueError, FloatingPointError):
            continue

    # Repli robuste : ne bloque jamais l’actualisation si l’optimiseur échoue.
    return naive_last_value_forecast(history, horizon)


def rolling_origin_folds(
    week_count: int,
    horizon: int = 8,
    fold_count: int = 5,
    min_train_weeks: int = 104,
) -> List[ForecastFold]:
    if horizon <= 0:
        raise ValueError("horizon must be greater than zero")
    if fold_count <= 0:
        raise ValueError("fold_count must be greater than zero")
    if min_train_weeks < 1:
        raise ValueError("min_train_weeks must be greater than zero")

    first_test_start = week_count - horizon * fold_count
    if first_test_start < min_train_weeks:
        raise ValueError(
            "Not enough observations for the requested rolling folds "
            "and minimum training history"
        )
    return [
        ForecastFold(
            train_end=first_test_start + fold * horizon,
            test_start=first_test_start + fold * horizon,
            test_end=first_test_start + (fold + 1) * horizon,
        )
        for fold in range(fold_count)
    ]


def seasonal_mase_scale(
    history: Sequence[int],
    season_length: int = 52,
) -> Optional[float]:
    if season_length <= 0:
        raise ValueError("season_length must be greater than zero")
    if len(history) <= season_length:
        raise ValueError(
            "history must be longer than one seasonal cycle to scale MASE"
        )
    differences = [
        abs(history[index] - history[index - season_length])
        for index in range(season_length, len(history))
    ]
    scale = fsum(differences) / len(differences)
    return scale if scale > 0 else None


def evaluate_forecast_models(
    series: WeeklySeries,
    horizon: int = 8,
    fold_count: int = 5,
    season_length: int = 52,
) -> Dict[str, object]:
    if season_length <= 0:
        raise ValueError("season_length must be greater than zero")
    folds = rolling_origin_folds(
        len(series.weeks),
        horizon=horizon,
        fold_count=fold_count,
        min_train_weeks=2 * season_length,
    )
    forecast_functions = {
        "naive_last_value": naive_last_value_forecast,
        "seasonal_naive_52": lambda history, steps: seasonal_naive_forecast(
            history,
            steps,
            season_length=season_length,
        ),
        "holt_winters_additive": lambda history, steps:
            holt_winters_additive_forecast(
                history,
                steps,
                season_length=season_length,
            ),
    }

    category_errors: Dict[str, Dict[str, List[float]]] = {
        model_name: {
            category: []
            for category in series.counts
        }
        for model_name in forecast_functions
    }
    category_scaled_errors: Dict[str, Dict[str, List[float]]] = {
        model_name: {
            category: []
            for category in series.counts
        }
        for model_name in forecast_functions
    }
    zero_scale_fold_count: Dict[str, Dict[str, int]] = {
        model_name: {
            category: 0
            for category in series.counts
        }
        for model_name in forecast_functions
    }
    fold_reports: List[Dict[str, object]] = []

    for fold_number, fold in enumerate(folds, start=1):
        fold_report: Dict[str, object] = {
            "fold": fold_number,
            "train_end_week": series.weeks[fold.train_end - 1].isoformat(),
            "test_start_week": series.weeks[fold.test_start].isoformat(),
            "test_end_week": series.weeks[fold.test_end - 1].isoformat(),
            "train_week_count": fold.train_end,
            "test_week_count": fold.test_end - fold.test_start,
        }
        for category, values in series.counts.items():
            history = values[:fold.train_end]
            actual = values[fold.test_start:fold.test_end]
            scale = seasonal_mase_scale(history, season_length)
            for model_name, forecast_function in forecast_functions.items():
                forecast = forecast_function(history, horizon)
                absolute_errors = [
                    abs(float(observed) - predicted)
                    for observed, predicted in zip(actual, forecast)
                ]
                category_errors[model_name][category].extend(
                    absolute_errors
                )
                if scale is None:
                    zero_scale_fold_count[model_name][category] += 1
                else:
                    category_scaled_errors[model_name][category].extend(
                        error / scale for error in absolute_errors
                    )
        fold_reports.append(fold_report)

    model_reports: Dict[str, object] = {}
    for model_name in forecast_functions:
        per_category: Dict[str, object] = {}
        all_errors: List[float] = []
        all_scaled_errors: List[float] = []
        for category in series.counts:
            errors = category_errors[model_name][category]
            scaled_errors = category_scaled_errors[model_name][category]
            all_errors.extend(errors)
            all_scaled_errors.extend(scaled_errors)
            per_category[category] = {
                "mae": fsum(errors) / len(errors) if errors else None,
                "mase": (
                    fsum(scaled_errors) / len(scaled_errors)
                    if scaled_errors
                    else None
                ),
                "forecast_count": len(errors),
                "mase_count": len(scaled_errors),
                "mase_zero_scale_folds":
                    zero_scale_fold_count[model_name][category],
            }
        model_reports[model_name] = {
            "global": {
                "mae": (
                    fsum(all_errors) / len(all_errors)
                    if all_errors
                    else None
                ),
                "mase": (
                    fsum(all_scaled_errors) / len(all_scaled_errors)
                    if all_scaled_errors
                    else None
                ),
                "forecast_count": len(all_errors),
                "mase_count": len(all_scaled_errors),
            },
            "per_category": per_category,
        }

    return {
        "evaluation": {
            "method": "expanding_window_rolling_origin",
            "horizon_weeks": horizon,
            "fold_count": fold_count,
            "season_length_weeks": season_length,
            "mase_scale": "mean absolute seasonal difference at lag 52",
            "mase_zero_scale": "reported as null and excluded from averages",
            "folds": fold_reports,
        },
        "models": model_reports,
    }


def forecast_future(
    series: WeeklySeries,
    model_name: str = "holt_winters_additive",
    horizon: int = 8,
    season_length: int = 52,
) -> FutureForecast:
    forecast_functions = {
        "naive_last_value": naive_last_value_forecast,
        "seasonal_naive_52": lambda history, steps: seasonal_naive_forecast(
            history,
            steps,
            season_length=season_length,
        ),
        "holt_winters_additive": lambda history, steps:
            holt_winters_additive_forecast(
                history,
                steps,
                season_length=season_length,
            ),
    }
    if model_name not in forecast_functions:
        raise ValueError(f"Unknown forecast model: {model_name}")
    if horizon <= 0:
        raise ValueError("horizon must be greater than zero")
    if not series.weeks:
        raise ValueError("series must contain at least one week")

    predictions = {
        category: forecast_functions[model_name](values, horizon)
        for category, values in series.counts.items()
    }
    first_forecast_week = series.weeks[-1] + timedelta(days=7)
    forecast_weeks = [
        first_forecast_week + timedelta(days=7 * step)
        for step in range(horizon)
    ]
    return FutureForecast(forecast_weeks, predictions, model_name)


def write_future_forecast_csv(
    forecast: FutureForecast,
    output_path: Path,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["week_start", *CATEGORIES]
    with output_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames,
            lineterminator="\n",
        )
        writer.writeheader()
        for index, week in enumerate(forecast.weeks):
            writer.writerow(
                {
                    "week_start": week.isoformat(),
                    **{
                        category: forecast.predictions[category][index]
                        for category in CATEGORIES
                    },
                }
            )
