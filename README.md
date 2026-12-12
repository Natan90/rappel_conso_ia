# rappel_conso_ia

Application web étudiant pour étudier deux notions d'IA sur les rappels de produits publiés en France :

1. normalisation des motifs de rappel par un LLM ;
2. prévision de séries hebdomadaires par catégorie.

Le rapport détaillé de l'étape 1 est disponible dans
[`rapports/rapport_etape_1.md`](rapports/rapport_etape_1.md).
Le rapport de l'étape 2 est disponible dans
[`rapports/rapport_etape_2.md`](rapports/rapport_etape_2.md).
Le rapport de l'étape 3 est disponible dans
[`rapports/rapport_etape_3.md`](rapports/rapport_etape_3.md).
Le rapport de l'étape 4 est disponible dans
[`rapports/rapport_etape_4.md`](rapports/rapport_etape_4.md).
Le rapport de l'étape 5 est disponible dans
[`rapports/rapport_etape_5.md`](rapports/rapport_etape_5.md).

Le jeu de validation comporte 600 cas : 450 sont réservés au développement
du prompt et 150 sont verrouillés pour l'évaluation finale. Le fichier
principal est [`data/evaluation_manual.csv`](data/evaluation_manual.csv) et
la liste revue du jeu test est
[`data/evaluation_test_assisted.csv`](data/evaluation_test_assisted.csv).

Pour reprendre l'expérience locale sans remplacer ce jeu, un échantillon
dérivé de 125 cas est disponible dans
[`data/evaluation_reduced_100_25.csv`](data/evaluation_reduced_100_25.csv) :
100 `development` et 25 `test`. Les 25 cas test proviennent du jeu test
verrouillé d'origine et sont verrouillés séparément dans
[`data/evaluation_reduced_100_25_test.lock.json`](data/evaluation_reduced_100_25_test.lock.json).
Le rapport du tirage et ses graines sont dans
[`data/evaluation_reduced_100_25_report.json`](data/evaluation_reduced_100_25_report.json).
Le sous-échantillon `development` contient 19 annotations réellement
manuelles et 81 annotations heuristiques ; les métriques manuelles doivent
exclure ces dernières.
L'expérience LLM complète, y compris les résultats few-shot sur les 25 cas
test verrouillés, est décrite dans
[`rapports/rapport_etape_3.md`](rapports/rapport_etape_3.md).

Avec Ollama, commencer par un pilote de cinq cas. La commande suivante fait
jusqu'à dix inférences, avec dix secondes de pause entre elles :

```bash
LLM_PROVIDER=ollama OLLAMA_MODEL=llama3.2:3b \
python -m src.run_experiment \
  --evaluation data/evaluation_reduced_100_25.csv \
  --limit 5 \
  --seed 2026 \
  --delay 10 \
  --timeout 120 \
  --attempts 1 \
  --output data/experiments/ollama/development100
```

Surveiller le temps d'exécution et la température du PC. La pause ralentit les
appels, mais ne garantit pas à elle seule une température sûre. Si le pilote
se passe bien, relancer la même commande avec `--limit 100` et le même dossier
de sortie : les prédictions déjà sauvegardées seront réutilisées. Le programme
ne sélectionne que `development` pour comparer les prompts ; le jeu `test`
reste à part jusqu'au choix du prompt final. Une réponse invalide ou un timeout
est conservé avec son erreur et n'empêche pas les autres cas de s'exécuter.
Pour retenter explicitement les réponses invalides en cache, ajouter
`--retry-invalid`.

## Données

La source principale est le jeu RappelConso publié sur
[data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/),
sous Licence Ouverte.

Le fichier utilisé localement est :

```text
data/rappelconso-v2-gtin-espaces.csv
```

Date de vérification des données : 6 décembre 2026.

Les champs principaux sont :

- `date_publication` : date utilisée pour les séries temporelles ;
- `motif_rappel` : texte analysé par le classificateur futur ;
- `risques_encourus` : catégorie officielle utilisée comme référence ;
- `rappel_guid` et `id` : identifiants contrôlés pour éviter les doublons.

## Première préparation des données

Le module [`src/data.py`](src/data.py) charge le CSV en UTF-8 avec séparateur `;`, normalise le BOM de l'en-tête, vérifie les colonnes obligatoires et exclut les fiches sans `motif_rappel`. Les rapports sont produits dans :

- `data/quality_report.json` ;
- `data/taxonomy_mapping.json`.

La correspondance des risques officiels vers une taxonomie normalisée se trouve dans [`src/taxonomy.py`](src/taxonomy.py). Elle produit une ou plusieurs catégories parmi dix catégories documentées.

## Séries et prévisions hebdomadaires

Les scripts de l'étape 4 génèrent les séries hebdomadaires et évaluent trois
méthodes par validation temporelle glissante. Les données, rapports et choix
de méthode sont décrits dans
[`rapports/rapport_etape_4.md`](rapports/rapport_etape_4.md).

Après installation dans un environnement virtuel :

```bash
.venv/bin/python -m src.prepare_forecast_data
.venv/bin/python -m src.run_forecast_backtest
```

Les prévisions finales sont écrites dans `data/future_forecasts.csv`.

## Application web

L'interface Streamlit présente quatre vues : aperçu des rappels, comparaison
des classifications LLM pré-calculées, séries et prévisions, puis résultats
d'évaluation et sources. Elle ne lance pas Ollama et n'effectue aucun appel
LLM : les résultats sont chargés depuis les fichiers déjà présents dans
`data/`.

Depuis la racine du dépôt, installer les dépendances puis démarrer l'interface :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Ouvrir l'adresse locale indiquée par Streamlit (par défaut
`http://localhost:8501`). Les sorties d'expérience et les rapports de
prévision doivent avoir été générés avant le lancement ; en leur absence,
l'application affiche une erreur identifiant le fichier manquant.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Régénération des rapports

```bash
python - <<'PY'
from pathlib import Path

from src.data import prepare_rappelconso, write_json_report
from src.taxonomy import map_distinct_risks

rows, report = prepare_rappelconso(
    Path("data/rappelconso-v2-gtin-espaces.csv")
)
risk_mapping = map_distinct_risks(
    row.get("risques_encourus", "") for row in rows
)
report["distinct_official_risk_values"] = len(risk_mapping["mappings"])
report["taxonomies_with_no_keyword_match"] = len(
    risk_mapping["other_indetermine_values"]
)
report["category_distinct_value_counts"] = (
    risk_mapping["category_distinct_value_counts"]
)

write_json_report(report, Path("data/quality_report.json"))
write_json_report(risk_mapping, Path("data/taxonomy_mapping.json"))
PY
```

## Ollama local

Le projet utilise exclusivement Ollama en local. Aucun secret ou clé d'API n'est nécessaire. Le modèle peut être choisi avec `OLLAMA_MODEL` ; la valeur locale par défaut est `llama3.2:3b`.

```bash
OLLAMA_MODEL=llama3.2:3b python -m src.run_experiment --evaluation data/evaluation_reduced_100_25.csv --limit 5
```

Ollama doit être démarré avec le modèle installé avant les expériences :

```bash
ollama run llama3.2:3b
```

La troisième commande nécessite qu'Ollama soit démarré et que le modèle demandé soit installé. Pour les sorties finales, les limites et les jeux verrouillés décrits dans les rapports doivent être conservés afin de ne pas mélanger développement et test.