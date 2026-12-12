import argparse
import json
from pathlib import Path
from typing import Dict

from src.forecasting import (
    evaluate_forecast_models,
    forecast_future,
    load_weekly_counts_csv,
    write_future_forecast_csv,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Compare weekly recall forecasting models with rolling "
            "time-based validation."
        )
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/processed/weekly_category_counts.csv"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/forecasts/forecast_backtest_report.json"),
    )
    parser.add_argument(
        "--forecast-output",
        type=Path,
        default=Path("data/forecasts/future_forecasts.csv"),
    )
    parser.add_argument(
        "--forecast-report",
        type=Path,
        default=Path("data/forecasts/final_forecast_report.json"),
    )
    parser.add_argument("--horizon", type=int, default=8)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--season-length", type=int, default=52)
    parser.add_argument(
        "--selected-model",
        choices=(
            "naive_last_value",
            "seasonal_naive_52",
            "holt_winters_additive",
        ),
        default="holt_winters_additive",
    )
    args = parser.parse_args()

    series = load_weekly_counts_csv(args.input)
    report = evaluate_forecast_models(
        series,
        horizon=args.horizon,
        fold_count=args.folds,
        season_length=args.season_length,
    )
    report["source_weekly_csv"] = str(args.input)
    report["source_start_week"] = series.weeks[0].isoformat()
    report["source_end_week"] = series.weeks[-1].isoformat()
    report["source_week_count"] = len(series.weeks)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    forecast = forecast_future(
        series,
        model_name=args.selected_model,
        horizon=args.horizon,
        season_length=args.season_length,
    )
    write_future_forecast_csv(forecast, args.forecast_output)
    future_report: Dict[str, object] = {
        "model": forecast.model_name,
        "horizon_weeks": args.horizon,
        "season_length_weeks": args.season_length,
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
        "forecast_csv": str(args.forecast_output),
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
    args.forecast_report.parent.mkdir(parents=True, exist_ok=True)
    args.forecast_report.write_text(
        json.dumps(future_report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Rapport de backtesting : {args.output}")
    print(f"Prévisions futures : {args.forecast_output}")
    print(f"Rapport de prévision : {args.forecast_report}")
    print(
        f"Modèle final : {args.selected_model} | "
        f"{future_report['forecast_start_week']} à "
        f"{future_report['forecast_end_week']}"
    )
    models = report["models"]
    assert isinstance(models, dict)
    for model_name, raw_metrics in models.items():
        metrics = raw_metrics
        assert isinstance(metrics, dict)
        global_metrics = metrics["global"]
        print(
            f"{model_name}: MAE {global_metrics['mae']:.3f}, "
            f"MASE {global_metrics['mase']:.3f}"
        )


if __name__ == "__main__":
    main()
