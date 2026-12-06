# Guide d’annotation — Étape 2

## Objectif

Ce guide permet d’annoter à la main les motifs de rappel contenus dans
[`data/evaluation_manual.csv`](../data/evaluation_manual.csv). Ces annotations
seront utilisées ultérieurement pour vérifier la qualité du classificateur LLM,
indépendamment des catégories officielles de RappelConso.

Ne change pas les colonnes `id`, `rappel_guid`, `date_publication`,
`motif_rappel`, `risques_encourus`, `official_categories` et `split`.

## Décisions à enregistrer

Remplis uniquement les trois dernières colonnes :

### `manual_categories`

Écris une ou plusieurs catégories normalisées séparées par `|`.

Catégories autorisées :

1. `contamination_microbiologique`
2. `allergene_non_declare`
3. `corps_etranger`
4. `contaminant_chimique`
5. `anomalie_etiquetage`
6. `risque_physique`
7. `etouffement_asphyxie`
8. `incendie_electrique_brulure`
9. `defaut_fabrication`
10. `autre_indetermine`

Exemple pour un motif mentionnant simultanément une blessure et un incendie :

```text
risque_physique|incendie_electrique_brulure
```

Utilise plusieurs catégories seulement si le motif décrit clairement plusieurs
dangers. Ne remplis pas automatiquement toutes les catégories qui pourraient
exister dans un contexte imaginaire : base-toi sur le motif affiché.

### `ambiguous`

Valeurs autorisées :

- `non` ;
- `oui`.

Utilise `oui` lorsqu’il faut lire le cas plusieurs fois, que les catégories
sont difficiles à départager ou que le texte est trop incomplet pour être
classé avec confiance.

### `annotation_notes`

Ce champ est facultatif. Il permet d’expliquer brièvement :

- une catégorie retenue ;
- une catégorie exclue ;
- une ambiguïté ;
- une formulation difficile.

Exemple :

```text
Le motif concerne uniquement une allégation allergique absente de l’étiquette.
```

## Règles générales

1. Lis uniquement `motif_rappel` et les éventuelles informations nécessaires
   déjà présentes dans cette ligne.
2. N’utilise pas `risques_encourus` pour décider l’étiquette manuelle. Cette
   colonne sert uniquement à comparer ta décision avec la référence officielle.
3. N’utilise pas `official_categories` comme suggestion pendant l’annotation.
   Il doit permettre une comparaison future.
4. Si le motif est clair mais évoque plusieurs risques, choisis plusieurs
   catégories.
5. Si le motif ne permet pas de choisir une catégorie connue, utilise
   `autre_indetermine`, mais indique `oui` dans `ambiguous` lorsqu’il manque
   véritablement une information essentielle.
6. Ne devine pas de catégorie uniquement à partir de la marque, du produit ou
   du lien fourni.
7. Ne remplis pas la partie `test` pour ajuster la règle d’annotation tant que
   le jeu `development` n’est pas complètement annoté.

## Jeux de travail

Le fichier contient deux sous-jeux :

- `development` : 450 cas utilisés pour écrire les règles du prompt ;
- `test` : 150 cas réservés à l’évaluation finale.

Les deux colonnes `split` doivent rester inchangées.

## Fichiers à modifier

- Modifier : `data/evaluation_manual.csv`
- Conserver intact : `data/evaluation_report.json`
- Conserver intact : `data/taxonomy_mapping.json`

## Contrôle avant utilisation

Pour vérifier que le fichier est complet :

```bash
python - <<'PY'
import csv
from src.metrics import parse_categories
from src.taxonomy import CATEGORIES

path = 'data/evaluation_manual.csv'
allowed = set(CATEGORIES)

with open(path, encoding='utf-8', newline='') as file:
    rows = list(csv.DictReader(file))

missing = []
invalid = []
ambiguous = []

for number, row in enumerate(rows, start=2):
    categories = parse_categories(row['manual_categories'])
    if not categories:
        missing.append(number)
    unknown = categories - allowed
    if unknown:
        invalid.append((number, sorted(unknown)))
    if row['ambiguous'].strip().lower() not in ('', 'oui', 'non'):
        ambiguous.append(number)

print('rows:', len(rows))
print('missing annotations:', len(missing))
print('invalid category rows:', invalid)
print('invalid ambiguous rows:', ambiguous)
PY
```

Avant l’évaluation finale, aucun code ne doit modifier automatiquement
`manual_categories`. Une annotation doit être réalisée par une personne à partir
du motif uniquement.
