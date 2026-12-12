import csv
import json
from pathlib import Path
from typing import Dict, List

import plotly.graph_objects as go
import requests
import streamlit as st

from src.rappelconso_refresh import refresh_rappelconso_data
from src.taxonomy import CATEGORIES


DATA_DIR = Path("data")
EVALUATION_DIR = DATA_DIR / "evaluation"
FORECAST_DIR = DATA_DIR / "forecasts"
PROCESSED_DIR = DATA_DIR / "processed"
DEV_OUTPUT_DIR = DATA_DIR / "experiments/ollama/development100"
TEST_OUTPUT_DIR = DATA_DIR / "experiments/ollama/final_test25"

CATEGORY_LABELS = {
    "contamination_microbiologique": "Contamination microbiologique",
    "allergene_non_declare": "Allergène non déclaré",
    "corps_etranger": "Corps étranger",
    "contaminant_chimique": "Contaminant chimique",
    "anomalie_etiquetage": "Anomalie d’étiquetage",
    "risque_physique": "Risque physique",
    "etouffement_asphyxie": "Étouffement / asphyxie",
    "incendie_electrique_brulure": "Incendie / électrique / brûlure",
    "defaut_fabrication": "Défaut de fabrication",
    "autre_indetermine": "Autre / indéterminé",
}


@st.cache_data(show_spinner=False)
def read_csv_rows(path_string: str) -> List[Dict[str, str]]:
    path = Path(path_string)
    if not path.is_file():
        raise FileNotFoundError(f"Fichier de données introuvable : {path}")
    with path.open("r", encoding="utf-8", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


@st.cache_data(show_spinner=False)
def read_json_report(path_string: str) -> Dict[str, object]:
    path = Path(path_string)
    if not path.is_file():
        raise FileNotFoundError(f"Rapport introuvable : {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def show_data_error(error: FileNotFoundError | ValueError) -> None:
    st.error(str(error))
    st.stop()


def category_options() -> List[str]:
    return list(CATEGORIES)


def display_categories(value: str) -> str:
    if not value:
        return "Aucune catégorie"
    return ", ".join(
        CATEGORY_LABELS.get(category, category)
        for category in value.split("|")
        if category
    )


def render_overview() -> None:
    st.title("Veille des rappels de produits")
    st.write(
        "Explore les séries hebdomadaires RappelConso, les résultats du "
        "classificateur LLM et les prévisions expérimentales."
    )

    try:
        weekly_rows = read_csv_rows(
            str(PROCESSED_DIR / "weekly_category_counts.csv")
        )
        series_report = read_json_report(
            str(PROCESSED_DIR / "weekly_category_counts_report.json")
        )
        forecast_report = read_json_report(
            str(FORECAST_DIR / "final_forecast_report.json")
        )
    except (FileNotFoundError, ValueError) as error:
        show_data_error(error)
        return

    first, second, third = st.columns(3)
    first.metric("Semaines complètes", str(series_report["week_count"]))
    second.metric("Catégories suivies", str(len(CATEGORIES)))
    third.metric(
        "Horizon de prévision",
        f"{forecast_report['horizon_weeks']} semaines",
    )
    st.caption(
        f"Période observée : {series_report['first_included_week_monday']} "
        f"à {series_report['last_included_week_monday']}. "
        "Les catégories peuvent se chevaucher : leur somme n’est pas le "
        "nombre de rappels distincts."
    )
    if "data_retrieved_at_utc" in series_report:
        st.caption(
            "Dernière récupération via l’API RappelConso (UTC) : "
            f"{series_report['data_retrieved_at_utc']}."
        )

    category = st.selectbox(
        "Catégorie à explorer",
        options=category_options(),
        format_func=lambda value: CATEGORY_LABELS[value],
    )
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=[row["week_start"] for row in weekly_rows],
            y=[int(row[category]) for row in weekly_rows],
            mode="lines",
            name="Rappels observés",
        )
    )
    figure.update_layout(
        title=f"Évolution hebdomadaire — {CATEGORY_LABELS[category]}",
        xaxis_title="Semaine (lundi)",
        yaxis_title="Nombre de rappels catégorisés",
        hovermode="x unified",
    )
    st.plotly_chart(figure, use_container_width=True)
    st.info(
        "Les prévisions décrivent les volumes de publications RappelConso, "
        "pas la fréquence réelle des incidents."
    )


def render_classification() -> None:
    st.title("Classification des motifs par LLM")
    st.write(
        "Parcours les sorties pré-calculées des deux prompts sur les mêmes "
        "cas de développement, puis les sorties few-shot du test final. "
        "Aucun appel au LLM n’est lancé depuis cette application."
    )
    dataset = st.radio(
        "Jeu de cas",
        ("Développement — comparaison des prompts", "Test final — few-shot"),
        horizontal=True,
    )

    try:
        if dataset.startswith("Développement"):
            zero_rows = read_csv_rows(
                str(DEV_OUTPUT_DIR / "zero_shot_development.csv")
            )
            few_rows = read_csv_rows(
                str(DEV_OUTPUT_DIR / "few_shot_development.csv")
            )
            from src.dashboard_data import merge_prompt_predictions

            rows = merge_prompt_predictions(zero_rows, few_rows)
            annotations = {
                row["id"]: row
                for row in read_csv_rows(
                    str(EVALUATION_DIR / "evaluation_reduced_100_25.csv")
                )
            }
        else:
            rows = read_csv_rows(
                str(TEST_OUTPUT_DIR / "final_test_few_shot.csv")
            )
            annotations = {
                row["id"]: row
                for row in read_csv_rows(
                    str(EVALUATION_DIR / "evaluation_reduced_100_25.csv")
                )
            }
    except (FileNotFoundError, ValueError) as error:
        show_data_error(error)
        return

    rows_by_id = {row["id"]: row for row in rows}

    def format_case(record_id: str) -> str:
        motif = rows_by_id[record_id]["motif_rappel"].replace("\n", " ")
        preview = motif[:100] + ("…" if len(motif) > 100 else "")
        return f"#{record_id} — {preview}"

    record_id = st.selectbox(
        "Fiche de rappel",
        options=list(rows_by_id),
        format_func=format_case,
    )
    selected = rows_by_id[record_id]
    annotation = annotations.get(record_id, {})
    st.subheader("Motif")
    st.write(selected["motif_rappel"])

    official = selected.get("official_categories", "")
    manual = selected.get("manual_categories", "")
    st.write(f"**Référence officielle :** {display_categories(official)}")
    if manual:
        st.write(f"**Annotation relue :** {display_categories(manual)}")
    notes = annotation.get("annotation_notes", selected.get("annotation_notes", ""))
    if notes:
        st.caption(f"Provenance de l’annotation : {notes}")

    if dataset.startswith("Développement"):
        zero_column, few_column = st.columns(2)
        with zero_column:
            st.subheader("Prompt zéro-shot")
            st.write(
                display_categories(selected["predicted_categories"])
            )
            st.caption(
                "Valide"
                if selected["valid"] == "True"
                else f"Invalide : {selected['error']}"
            )
            st.caption(f"Ambiguïté déclarée : {selected['ambiguous']}")
        with few_column:
            st.subheader("Prompt few-shot")
            st.write(
                display_categories(
                    selected["few_shot_predicted_categories"]
                )
            )
            st.caption(
                "Valide"
                if selected["few_shot_valid"] == "True"
                else f"Invalide : {selected['few_shot_error']}"
            )
            st.caption(
                "Ambiguïté déclarée : "
                f"{selected['few_shot_ambiguous']}"
            )
    else:
        st.subheader("Prompt few-shot — test final")
        st.write(display_categories(selected["predicted_categories"]))
        st.caption(
            "Valide"
            if selected["valid"] == "True"
            else f"Invalide : {selected['error']}"
        )
        st.caption(f"Ambiguïté déclarée : {selected['ambiguous']}")
        st.warning(
            "Les annotations du test ont été préannotées par heuristique "
            "puis validées par l’utilisateur ; elles ne sont pas une "
            "référence humaine indépendante."
        )


def render_forecasts() -> None:
    st.title("Prévisions hebdomadaires")
    try:
        weekly_rows = read_csv_rows(
            str(PROCESSED_DIR / "weekly_category_counts.csv")
        )
        forecast_rows = read_csv_rows(
            str(FORECAST_DIR / "future_forecasts.csv")
        )
        backtest = read_json_report(
            str(FORECAST_DIR / "forecast_backtest_report.json")
        )
        forecast_report = read_json_report(
            str(FORECAST_DIR / "final_forecast_report.json")
        )
    except (FileNotFoundError, ValueError) as error:
        show_data_error(error)
        return

    category = st.selectbox(
        "Catégorie à prévoir",
        options=category_options(),
        format_func=lambda value: CATEGORY_LABELS[value],
        key="forecast_category",
    )
    observed_dates = [row["week_start"] for row in weekly_rows]
    observed_values = [int(row[category]) for row in weekly_rows]
    future_dates = [row["week_start"] for row in forecast_rows]
    future_values = [float(row[category]) for row in forecast_rows]

    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=observed_dates,
            y=observed_values,
            mode="lines",
            name="Observé",
        )
    )
    model_labels = {
        "naive_last_value": "Naïve — dernière valeur",
        "seasonal_naive_52": "Naïve saisonnière — 52 semaines",
        "holt_winters_additive": "Holt-Winters additif",
    }
    forecast_model_label = model_labels.get(
        forecast_report["model"],
        str(forecast_report["model"]),
    )
    figure.add_trace(
        go.Scatter(
            x=[observed_dates[-1], *future_dates],
            y=[observed_values[-1], *future_values],
            mode="lines+markers",
            line={"dash": "dash"},
            name=f"Prévision — {forecast_model_label}",
        )
    )
    figure.add_vline(
        x=future_dates[0],
        line_dash="dot",
        annotation_text="Début des prévisions",
    )
    figure.update_layout(
        title=f"Historique et prévision — {CATEGORY_LABELS[category]}",
        xaxis_title="Semaine (lundi)",
        yaxis_title="Nombre de rappels (prévision décimale)",
        hovermode="x unified",
    )
    st.plotly_chart(figure, use_container_width=True)

    selected_metrics = {
        model_name: metrics["per_category"][category]
        for model_name, metrics in backtest["models"].items()
    }
    st.subheader("Backtesting glissant — catégorie sélectionnée")
    st.dataframe(
        [
            {
                "Modèle": model_name,
                "MAE": round(metrics["mae"], 3),
                "MASE": (
                    round(metrics["mase"], 3)
                    if metrics["mase"] is not None
                    else None
                ),
            }
            for model_name, metrics in selected_metrics.items()
        ],
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        f"Modèle final : {forecast_report['model']} ; entraîné sur "
        f"{forecast_report['training_week_count']} semaines. "
        "Les prévisions sont exploratoires et aucun intervalle calibré "
        "n’est disponible."
    )


def render_evaluation_and_sources() -> None:
    st.title("Évaluation et sources")
    try:
        development = read_json_report(
            str(DEV_OUTPUT_DIR / "prompt_comparison.json")
        )
        final_test = read_json_report(
            str(TEST_OUTPUT_DIR / "final_test_report.json")
        )
        backtest = read_json_report(
            str(FORECAST_DIR / "forecast_backtest_report.json")
        )
        series_report = read_json_report(
            str(PROCESSED_DIR / "weekly_category_counts_report.json")
        )
    except (FileNotFoundError, ValueError) as error:
        show_data_error(error)
        return

    st.subheader("Classification — développement")
    dev_metrics = development["prompt_styles"]
    classification_rows = []
    for style_name, metrics in dev_metrics.items():
        official = metrics["official_reference"]
        manual = metrics["manual_reference"]
        classification_rows.append(
            {
                "Prompt": style_name,
                "Exact-match officiel": round(
                    official["exact_match_accuracy"], 3
                ),
                "Micro-F1 officiel": round(official["micro_f1"], 3),
                "Exact-match annoté": (
                    round(manual["exact_match_accuracy"], 3)
                    if manual
                    else None
                ),
                "Micro-F1 annoté": (
                    round(manual["micro_f1"], 3)
                    if manual
                    else None
                ),
                "Sorties invalides": metrics["invalid_responses"],
            }
        )
    st.dataframe(
        classification_rows,
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        "Les métriques annotées en développement excluent les lignes "
        "étiquetées uniquement par heuristique."
    )

    st.subheader("Classification — test final few-shot")
    test_official = final_test["official_reference"]
    test_reviewed = final_test[
        "user_reviewed_assisted_annotation_reference"
    ]
    st.dataframe(
        [
            {
                "Référence": "risques_encourus normalisé",
                "Exact-match": round(
                    test_official["exact_match_accuracy"], 3
                ),
                "Micro-F1": round(test_official["micro_f1"], 3),
                "Réponses invalides": final_test["invalid_responses"],
            },
            {
                "Référence": "annotations relues et assistées",
                "Exact-match": round(
                    test_reviewed["exact_match_accuracy"], 3
                ),
                "Micro-F1": round(test_reviewed["micro_f1"], 3),
                "Réponses invalides": final_test["invalid_responses"],
            },
        ],
        hide_index=True,
        use_container_width=True,
    )
    st.warning(final_test["annotation_provenance"])

    st.subheader("Prévisions — backtesting")
    forecast_rows = []
    for model_name, metrics in backtest["models"].items():
        forecast_rows.append(
            {
                "Modèle": model_name,
                "MAE globale": round(metrics["global"]["mae"], 3),
                "MASE globale": round(metrics["global"]["mase"], 3),
            }
        )
    st.dataframe(
        forecast_rows,
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        f"Validation glissante : {backtest['evaluation']['fold_count']} "
        f"fenêtres de {backtest['evaluation']['horizon_weeks']} semaines. "
        "Les MASE globales dépassent 1 ; les performances restent "
        "exploratoires."
    )

    st.subheader("Données et limites")
    st.markdown(
        f"""
        - Source : [RappelConso — data.economie.gouv.fr]({series_report['source_url']}).
        - API : {series_report.get('source_api_endpoint', 'non renseignée')}.
        - Dernière récupération (UTC) : {series_report.get('data_retrieved_at_utc', 'non renseignée')}.
        - Licence : {series_report['license']}.
        - Séries hebdomadaires : {series_report['week_count']} semaines
          complètes, du {series_report['first_included_week_monday']} au
          {series_report['last_included_week_monday']}.
        - Les catégories de risque peuvent se chevaucher.
        - Le volume de rappels publiés ne mesure pas directement les incidents.
        - Les annotations de test sont assistées et relues, pas indépendantes.
        - Les prévisions n’ont pas d’intervalles calibrés et ne sont pas des
          alertes sanitaires.
        """
    )


def main() -> None:
    st.set_page_config(
        page_title="Veille RappelConso",
        page_icon="📊",
        layout="wide",
    )
    if st.sidebar.button(
        "Actualiser les données",
        type="primary",
        help=(
            "Télécharge le jeu complet depuis l’API RappelConso, vérifie "
            "les fiches et recalcule les séries et prévisions, sans LLM."
        ),
    ):
        try:
            with st.spinner(
                "Récupération des données RappelConso et recalcul des "
                "prévisions…"
            ):
                refresh_report = refresh_rappelconso_data(DATA_DIR)
            read_csv_rows.clear()
            read_json_report.clear()
        except (
            csv.Error,
            OSError,
            requests.RequestException,
            RuntimeError,
            ValueError,
        ) as error:
            st.sidebar.error(
                "Actualisation échouée ; les données précédentes sont "
                f"conservées : {error}"
            )
        else:
            st.sidebar.success(
                f"Jeu actualisé : {refresh_report['api_record_count']} fiches, "
                f"{refresh_report['week_count']} semaines."
            )

    view = st.sidebar.radio(
        "Navigation",
        (
            "Vue d’ensemble",
            "Classification LLM",
            "Prévisions",
            "Évaluation et sources",
        ),
    )
    renderers = {
        "Vue d’ensemble": render_overview,
        "Classification LLM": render_classification,
        "Prévisions": render_forecasts,
        "Évaluation et sources": render_evaluation_and_sources,
    }
    renderers[view]()


if __name__ == "__main__":
    main()
