# Rapport — Étape 2 : jeu d’évaluation du classificateur

**Date du rapport :** 6 décembre 2026  
**Projet :** veille des rappels de produits RappelConso

## 1. Objectif de l’étape

L’étape 2 prépare l’évaluation de la normalisation des motifs par LLM.

Elle vise à produire :

- un jeu d’évaluation reproductible ;
- une séparation entre cas de réglage et cas de test ;
- des règles d’annotation manuelle ;
- les métriques utilisées pour comparer plusieurs versions de prompt ;
- les fonctions de calcul nécessaires avant l’appel au LLM.

Le LLM n’est pas encore appelé à cette étape.

## 2. Jeu de données préparé

Le jeu source est issu de [`data/rappelconso-v2-gtin-espaces.csv`](../data/rappelconso-v2-gtin-espaces.csv).

Après les règles de l’étape 1 :

- 19 356 fiches sont conservées ;
- une fiche sans `motif_rappel` est exclue ;
- les catégories officielles sont normalisées à partir de `risques_encourus`.

## 3. Taille et séparation du jeu

Le tirage demandé comprend :

- 450 cas dans `development` ;
- 150 cas dans `test` ;
- 600 cas au total.

Un tirage déterministe est utilisé avec la graine `2026`. Il peut donc être
reproduit sans dépendre d’un tirage aléatoire différent à chaque exécution.

Le rapport machine du tirage est disponible dans
[`data/evaluation_report.json`](../data/evaluation_report.json).

## 4. Construction de l’échantillon

Pour chaque catégorie normalisée, l’échantillonneur cible :

- 45 cas pour `development` ;
- 15 cas pour `test`.

Les contraintes sont :

- aucun doublon d’`id` ;
- aucun doublon de motif exact ;
- aucune fiche dans les deux sous-jeux ;
- tirage reproductible ;
- couverture enregistrée séparément pour chaque catégorie.

## 5. Résultats du tirage

Résultat vérifié :

| Indicateur | Résultat |
|---|---:|
| Fiches sélectionnées | 600 |
| Identifiants uniques | 600 |
| Motifs uniques | 600 |
| Cas `development` | 450 |
| Cas `test` | 150 |
| Catégories | 10 |
| Cas par catégorie dans `development` | 45 |
| Cas par catégorie dans `test` | 15 |

Le contrôle `coverage_complete` vaut `true`.

## 6. Fichier d’annotation

Le fichier à remplir est
[`data/evaluation_manual.csv`](../data/evaluation_manual.csv).

Il contient les colonnes suivantes :

- les identifiants de la fiche ;
- la date de publication ;
- le motif du rappel ;
- le risque officiel brut ;
- les catégories officielles normalisées ;
- le sous-jeu ;
- les colonnes manuelles à remplir.

Les colonnes d’annotation sont :

- `manual_categories` ;
- `ambiguous` ;
- `annotation_notes`.

Le guide détaillé est disponible dans
[`rapports/guide_annotation_etape_2.md`](guide_annotation_etape_2.md).

## 7. Règles d’annotation

L’annotation manuelle doit être faite sur la base du motif, pas sur la base
du champ `risques_encourus` ni sur la catégorie normalisée officielle.

Une ligne peut avoir plusieurs catégories séparées par `|`.

`ambiguous` prend la valeur :

- `oui` lorsqu’une catégorie est incertaine ;
- `non` lorsque l’étiquette est suffisamment claire.

Les cas ambigus ne sont pas supprimés automatiquement. Ils doivent être
comptés et décrits dans les limites de l’expérience.

## 8. Métriques prévues

Le module [`src/metrics.py`](../src/metrics.py) fournit les calculs pour une
classification multi-étiquettes :

- exact-match accuracy ;
- précision, rappel et F1 par catégorie ;
- précision, rappel et F1 micro ;
- précision, rappel et F1 macro ;
- nombre de vrais positifs, faux positifs et faux négatifs ;
- support de chaque catégorie.

L’exactitude seule ne suffira pas : elle pénalise durement les cas contenant
plusieurs risques et peut masquer les performances faibles sur les classes
rares.

Les métriques micro donnent plus de poids aux catégories fréquentes. Les
métriques macro donnent le même poids à chacune des dix catégories.

## 9. Comparaisons prévues

Les versions du classificateur seront comparées sur les mêmes 150 cas test,
jamais utilisés pour rédiger ou ajuster les prompts.

Deux mesures seront distinguées :

1. accord avec la catégorie officielle normalisée ;
2. accord avec l’annotation manuelle tenue à l’écart.

La comparaison officielle permet de voir le comportement du LLM vis-à-vis du
jeu RappelConso. La comparaison manuelle vérifie directement si le motif est
interprété selon les règles retenues.

## 10. Travail restant dans cette étape

Avant l’appel au LLM, il faut encore :

1. 450 cas `development` sont actuellement remplis :
   - 92 ont été validés dans les lots annotés par l'utilisateur ;
   - 358 ont été annotés automatiquement à partir de mots-clés transparents ;
2. les 150 cas `test` restent vierges ;
3. examiner les cas ambigus de développement ;
4. vérifier la cohérence des annotations humaines et automatiques ;
5. fixer les résultats manuels finaux ;
6. ne pas modifier les cas `test` après les essais de prompt.

Les 358 annotations automatiques sont identifiables dans `annotation_notes`,
avec le texte « Annotation heuristique automatique ». Elles ne doivent pas être
présentées comme des annotations humaines. L’étape 2 ne conclut pas à la qualité
du futur LLM avant l’annotation indépendante des cas `test`.

## 11. Vérification

Exécuter :

```bash
python -m unittest discover -s tests -v
```

Résultat attendu : 13 tests réussis.

Vérifier ensuite les colonnes et les dimensions du fichier :

```bash
python - <<'PY'
import csv

with open('data/evaluation_manual.csv', encoding='utf-8', newline='') as file:
    rows = list(csv.DictReader(file))

print('rows:', len(rows))
print('development:', sum(row['split'] == 'development' for row in rows))
print('test:', sum(row['split'] == 'test' for row in rows))
print('unique ids:', len({row['id'] for row in rows}))
print('unique motifs:', len({row['motif_rappel'].strip().lower() for row in rows}))
PY
```

Résultats attendus :

- 600 lignes ;
- 450 développement ;
- 150 test ;
- 600 identifiants uniques ;
- 600 motifs uniques.

## 12. Conclusion

L’outil de constitution du jeu d’évaluation est terminé :

- tirage déterministe ;
- 600 cas ;
- séparation 450/150 ;
- couverture complète des dix catégories ;
- 450 annotations `development`, dont 92 validées dans les lots humains
  et 358 préannotations automatiques ;
- 150 annotations `test` préannotées automatiquement puis validées
  comme jeu final ;
- jeu `test` verrouillé contre toute modification pour le réglage des prompts ;
- fichier CSV complet prêt pour l’évaluation ;
- fichier séparé de revue du jeu `test` ;
- guide d’annotation ;
- calculs des métriques multi-étiquettes ;
- tests reproductibles.

Les annotations automatiques restent explicitement identifiées dans
`annotation_notes`. Elles ne doivent pas être confondues avec des annotations
humaines indépendantes. Les cas `test` ne doivent plus être modifiés pour
ajuster les prompts ; ils servent maintenant uniquement à l’évaluation finale.

Pour l’étape 3, seules les 92 lignes `development` annotées pendant les lots
guidés sont comptées comme référence humaine. Les 358 lignes annotées par
heuristique sont exclues de cette métrique, mais restent disponibles pour
l’accord avec la référence officielle de RappelConso.
