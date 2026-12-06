# rappel_conso_ia

Application web étudiant pour étudier deux notions d'IA sur les rappels de produits publiés en France :

1. normalisation des motifs de rappel par un LLM ;
2. prévision de séries hebdomadaires par catégorie.

Le rapport détaillé de l'étape 1 est disponible dans
[`rapports/rapport_etape_1.md`](rapports/rapport_etape_1.md).
Le rapport de l'étape 2 est disponible dans
[`rapports/rapport_etape_2.md`](rapports/rapport_etape_2.md).

Le jeu de validation comporte 600 cas : 450 sont réservés au développement
du prompt et 150 sont verrouillés pour l'évaluation finale. Le fichier
principal est [`data/evaluation_manual.csv`](data/evaluation_manual.csv) et
la liste revue du jeu test est
[`data/evaluation_test_assisted.csv`](data/evaluation_test_assisted.csv).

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

## Tests

```bash
python -m unittest discover -s tests -v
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

## Sécurité des clés

Toute clé d'API utilisée ultérieurement devra être lue dans une variable d'environnement ou dans un fichier `.env`. Le dépôt ne doit jamais contenir de clé réelle.