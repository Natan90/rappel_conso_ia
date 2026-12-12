# Veille RappelConso — projet d’IA

Application Streamlit de démonstration de deux notions d’IA à partir des
rappels de produits publiés en France :

- **classification** des motifs de rappel par LLM ;
- **prévision** des volumes hebdomadaires de rappels par catégorie.

## Lancer l’application

Depuis la racine du dépôt :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Ouvrir l’adresse affichée par Streamlit, par défaut
[`http://localhost:8501`](http://localhost:8501).

## Utiliser l’application

Les quatre vues permettent de parcourir l’aperçu des séries, les prédictions
LLM pré-calculées, les prévisions hebdomadaires et les résultats d’évaluation.
Le tableau de bord ne lance pas de LLM.

Le bouton **Actualiser les données**, dans la barre latérale, télécharge le jeu
complet via l’[API RappelConso](https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/rappelconso-v2-gtin-espaces/exports/csv).
Après validation du téléchargement, l’application met à jour l’instantané
local, les rapports qualité, les séries, le backtesting et les prévisions.
Une erreur laisse les fichiers existants en place. Cette actualisation ne
requiert pas Ollama et ne modifie pas les résultats de classification.

## Organisation des données

| Dossier | Contenu |
| --- | --- |
| `data/source/` | Instantané brut RappelConso |
| `data/evaluation/` | Jeux d’évaluation, annotations et fichiers de verrouillage |
| `data/processed/` | Qualité, taxonomie et séries hebdomadaires |
| `data/forecasts/` | Backtesting et prévisions |
| `data/experiments/ollama/` | Prédictions et métriques des expériences LLM |

## Données et méthode

La source est le jeu [RappelConso](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/),
publié sous **Licence Ouverte**. L’instantané local est
[`data/source/rappelconso-v2-gtin-espaces.csv`](data/source/rappelconso-v2-gtin-espaces.csv).

La classification compare les prompts zéro-shot et few-shot sur 100 cas de
développement, puis évalue le few-shot sur 25 cas test verrouillés. Le jeu
réduit est dérivé de
[`data/evaluation/evaluation_manual.csv`](data/evaluation/evaluation_manual.csv).
Les annotations du test ont été préannotées par heuristique et relues ; elles
ne constituent pas une référence humaine indépendante. Les 100 cas de
développement comprennent 19 annotations manuelles et 81 heuristiques.

Pour les prévisions, trois méthodes sont comparées par validation temporelle
glissante (cinq fenêtres de huit semaines). Holt-Winters additif est ensuite
réajusté pour produire un horizon de huit semaines. Ces prévisions sont
exploratoires : le volume de rappels publiés ne mesure pas directement les
incidents sanitaires.

## Relancer une expérience LLM

Les expériences utilisent Ollama en local. Installer et démarrer un modèle
avant de lancer une expérience de développement, par exemple :

```bash
OLLAMA_MODEL=llama3.2:3b .venv/bin/python -m src.run_experiment \
  --evaluation data/evaluation/evaluation_reduced_100_25.csv \
  --limit 5 \
  --output data/experiments/ollama/development100
```

Le jeu test est distinct et verrouillé ; ne l’utilise pas pour régler le prompt.

## Vérifications

```bash
.venv/bin/python -m unittest discover -s tests -v
```
