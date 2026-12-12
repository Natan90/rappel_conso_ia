# Rapport de l’étape 5 — application web

## Objectif

Rendre les résultats des étapes précédentes consultables dans une application
web fonctionnelle, sans lancer de nouvelle inférence LLM à l’utilisation.

## Réalisation

L’application Streamlit se trouve dans [`app.py`](../app.py). Elle propose
quatre vues accessibles depuis la navigation latérale :

- **Vue d’ensemble** : période observée, nombre de semaines et catégories,
  horizon des prévisions et série historique pour la catégorie choisie.
- **Classification LLM** : consultation des prédictions pré-calculées zéro-shot
  et few-shot en développement, ou des résultats few-shot du test final. La
  fiche, le motif, les références et les réponses sont affichés.
- **Prévisions** : historique et prévision Holt-Winters pour la catégorie
  choisie, métriques par modèle issues du backtesting et rappel des limites.
- **Évaluation et sources** : mesures de classification sur les jeux de
  développement et de test, résultats du backtesting, source et licence des
  données, limites d’interprétation.

Les données sont lues depuis les CSV et rapports JSON déjà produits dans
`data/`. L’application ne déclenche aucun appel à Ollama ni à un autre LLM.
La fusion des résultats de prompts, avec validation des identifiants et des
motifs, est assurée par [`src/dashboard_data.py`](../src/dashboard_data.py).
Les dépendances de l’interface sont déclarées dans
[`requirements.txt`](../requirements.txt).

La navigation Prévisions a révélé, lors d’un essai réel, une référence à une
variable inexistante (`forecast_dates`). Elle a été corrigée en
`future_dates`, nom de la liste de dates définie par la vue ; le graphique et
son repère de début de prévision s’affichent désormais.

## Lancer l’application

Depuis la racine du dépôt :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Ouvrir ensuite `http://localhost:8501` ou l’adresse indiquée par Streamlit.
Les résultats d’expériences et de prévision attendus doivent être présents
dans `data/` avant le démarrage.

## Vérification

La vérification manuelle effectuée dans le navigateur a confirmé :

1. l’affichage de la vue d’ensemble avec 462 semaines, 10 catégories et un
   horizon de 8 semaines ;
2. l’affichage des résultats de classification en développement et le
   basculement vers les résultats few-shot du test final ;
3. l’affichage de la vue Prévisions et le changement de catégorie, qui met à
   jour le titre du graphique ;
4. l’affichage des résultats d’évaluation, des métriques de prévision, des
   sources et des limites, sans exception applicative dans cette vue.

Contrôles automatisés exécutés :

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m py_compile app.py src/dashboard_data.py
git diff --check
```

Résultat : **45 tests réussis**, compilation Python réussie et aucune erreur
de `git diff --check`. Pylance n’a signalé aucune erreur de syntaxe dans
`app.py`.

## Limites connues

- L’application dépend des fichiers de résultats pré-calculés et n’offre pas
  de relance d’expérience ou de génération de prévisions depuis l’interface.
- Les données affichées décrivent les rappels publiés, pas la fréquence réelle
  des incidents sanitaires.
- Les résultats de classification et de prévision gardent les limites
  méthodologiques décrites dans les rapports des étapes 3 et 4 ; en particulier,
  les annotations du test ne sont pas une référence humaine indépendante et
  les prévisions sont exploratoires.
