# Rapport — Étape 4 : séries hebdomadaires et prévisions

**Date :** 10 décembre 2026  
**Source :** export RappelConso publié sur data.economie.gouv.fr, Licence Ouverte

## 1. Objectif

Cette étape construit les séries hebdomadaires par catégorie de risque,
compare trois méthodes de prévision sans mélange aléatoire du temps, puis
réajuste la méthode retenue pour produire les huit semaines suivantes.

Les prévisions portent sur le nombre de fiches RappelConso, pas sur la
fréquence réelle des incidents ni sur un risque sanitaire.

## 2. Agrégation et période retenue

Le CSV source contient 19 357 fiches avec une date de publication valide.
Une fiche n’a pas de motif, mais elle est conservée pour compter les rappels :
l’agrégation s’appuie sur `risques_encourus`, pas sur le motif destiné au
classificateur.

Les semaines commencent le lundi. La première semaine observée et la dernière
semaine observée sont exclues par prudence, car la couverture de l’export ne
permet pas de confirmer que ces semaines de bord sont complètes :

- première semaine exclue : 15 janvier 2018 ;
- dernière semaine exclue : 30 novembre 2026 ;
- période agrégée : 22 janvier 2018 au 23 novembre 2026 inclus ;
- 462 semaines continues ;
- 19 345 rappels inclus, 12 rappels dans les semaines de bord exclus.

Chaque semaine est présente, y compris avec un compte nul. Les catégories
officielles multiples sont comptées dans chacune de leurs catégories
normalisées ; la somme des volumes par catégorie peut donc dépasser le nombre
de fiches. Aucun risque officiel inclus n’est resté sans catégorie.

La série générée est
[`data/weekly_category_counts.csv`](../data/weekly_category_counts.csv) ;
ses paramètres et volumes sont dans
[`data/weekly_category_counts_report.json`](../data/weekly_category_counts_report.json).

## 3. Modèles et protocole temporel

Les trois méthodes ont été comparées sur les mêmes cinq fenêtres glissantes,
chacune avec un horizon de huit semaines et un historique croissant. Chaque
fenêtre utilise uniquement les semaines antérieures à sa période de test :

| Fenêtre | Semaines de test |
|---:|---|
| 1 | 23 février – 19 avril 2026 |
| 2 | 20 avril – 14 juin 2026 |
| 3 | 15 juin – 9 août 2026 |
| 4 | 10 août – 4 octobre 2026 |
| 5 | 5 octobre – 29 novembre 2026 |

Les modèles comparés sont :

1. `naive_last_value` : répète le dernier compte connu ;
2. `seasonal_naive_52` : reprend les comptes décalés de 52 semaines ;
3. `holt_winters_additive` : tendance additive amortie et saisonnalité
   additive de 52 semaines. Les prévisions négatives sont ramenées à zéro.

La MAE est la moyenne des erreurs absolues. La MASE divise ces erreurs par
l’erreur absolue moyenne d’une référence saisonnière à 52 semaines calculée
sur l’historique d’entraînement correspondant. Les métriques globales
regroupent les 10 catégories et les 40 points test par catégorie ; les
métriques détaillées par catégorie sont conservées dans le JSON du rapport.

## 4. Résultats du backtesting

Chaque modèle produit 400 prévisions évaluées (10 catégories × 5 fenêtres ×
8 semaines).

| Modèle | MAE globale | MASE globale |
|---|---:|---:|
| Dernière valeur | 4,668 | 1,412 |
| Naïf saisonnier 52 semaines | 5,515 | 1,694 |
| Holt-Winters additif | **4,622** | **1,223** |

Holt-Winters obtient les meilleurs scores agrégés ; il est retenu pour la
prévision finale globale. Son avantage sur la MAE par rapport à la dernière
valeur est faible, tandis que son MASE est meilleur. Les résultats varient
toutefois selon la catégorie : pour `contaminant_chimique`, la MASE de la
dernière valeur (0,304) est plus basse que celle de Holt-Winters (0,543).
Des pics isolés dans certaines catégories peuvent être difficiles à prévoir.

Les trois modèles ont une MASE globale supérieure à 1. Le modèle retenu est
le meilleur de cette comparaison, mais ces résultats ne démontrent pas une
forte capacité prédictive. Ils doivent être présentés comme exploratoires.

Le détail par fenêtre et par catégorie est dans
[`data/forecast_backtest_report.json`](../data/forecast_backtest_report.json).

## 5. Prévision future retenue

Holt-Winters a été réajusté sur les 462 semaines complètes, pour huit semaines
allant du 30 novembre 2026 au 24 janvier 2027 (la dernière semaine commence
le 18 janvier). Les valeurs sont continues et non négatives ; elles
représentent des comptes prévus, pas des comptes observés.

- [`data/future_forecasts.csv`](../data/future_forecasts.csv) : une ligne par
  semaine, une colonne par catégorie ;
- [`data/final_forecast_report.json`](../data/final_forecast_report.json) :
  modèle, dates, horizon, entraînement et prédictions.

Aucun intervalle de prédiction calibré n’est fourni dans cette version.

## 6. Reproduction et vérification

Les dépendances directes sont déclarées dans
[`requirements.txt`](../requirements.txt). Sous Linux, créer l’environnement
et régénérer les données et rapports avec :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m src.prepare_forecast_data
.venv/bin/python -m src.run_forecast_backtest
.venv/bin/python -m unittest discover -s tests -v
```

Le programme d’agrégation valide les dates, exclut les semaines de bord,
construit une grille hebdomadaire dense et signale les risques non classés.
Le backtest valide le nombre de semaines disponibles, vérifie la convergence
de Holt-Winters et ne remplace pas silencieusement un échec par un autre modèle.

## 7. Suite

L’étape 4 fournit les séries, les résultats comparatifs et la prévision
réajustée. L’étape 5 pourra afficher les observations, les fenêtres de test et
les prévisions dans l’application web, avec les métriques et les limites
visibles.
