# Rapport — Étape 3 : classification des motifs par LLM

**Date :** 10 décembre 2026  
**Modèle évalué :** Ollama `llama3.2:3b`, température 0  
**Source :** motifs publics RappelConso, sous Licence Ouverte

## 1. Objectif et protocole

L’expérience évalue la transformation d’un motif libre de rappel en une ou
plusieurs catégories de la taxonomie du projet. Les sorties sont comparées en
priorité à la catégorie normalisée depuis `risques_encourus`. Les catégories
produites à partir du texte seul et les métriques multi-étiquettes sont
calculées par le programme.

Le jeu d’évaluation dérivé contient 100 cas `development` et 25 cas `test`.
Le jeu original de 600 cas n’a pas été modifié. Les 25 cas de test sont issus
du jeu test déjà verrouillé et leurs identifiants sont vérifiés par
[`data/evaluation_reduced_100_25_test.lock.json`](../data/evaluation_reduced_100_25_test.lock.json).

Deux prompts ont été comparés sur les mêmes cas de développement :

- zéro-shot, sans exemples ;
- few-shot, avec cinq exemples synthétiques de la taxonomie.

Le prompt few-shot a ensuite été utilisé une seule fois sur les 25 cas test.
Le test n’a pas servi à choisir ou modifier le prompt.

## 2. Développement — 100 cas

Les résultats complets sont dans
[`data/experiments/ollama/development100/prompt_comparison.json`](../data/experiments/ollama/development100/prompt_comparison.json).

| Prompt | Référence | Exact-match | Micro-F1 | Réponses invalides |
|---|---|---:|---:|---:|
| Zéro-shot | `risques_encourus` normalisé | 0,190 | 0,369 | 9/100 |
| Few-shot | `risques_encourus` normalisé | 0,230 | 0,489 | 3/100 |
| Zéro-shot | Annotations de développement validées par l’utilisateur | 0,579 | 0,769 | 9/100 |
| Few-shot | Annotations de développement validées par l’utilisateur | 0,474 | 0,741 | 3/100 |

Seuls 19 des 100 cas de développement disposent d’une annotation réellement
validée par l’utilisateur ; les annotations heuristiques sont exclues de ces
deux lignes de métriques. Les références officielle et utilisateur ne
donnent donc pas le même classement des prompts. Le few-shot a été retenu
provisoirement pour l’évaluation finale, car l’accord avec la référence
officielle est l’indicateur principal prévu par le projet.

Les sorties invalides de développement sont conservées dans les fichiers de
détail zéro-shot et few-shot ; elles ne sont pas corrigées silencieusement.

## 3. Test final — 25 cas verrouillés

La prédiction finale few-shot est enregistrée dans
[`data/experiments/ollama/final_test25/final_test_few_shot.csv`](../data/experiments/ollama/final_test25/final_test_few_shot.csv)
et le rapport de métriques dans
[`data/experiments/ollama/final_test25/final_test_report.json`](../data/experiments/ollama/final_test25/final_test_report.json).

Contrôles vérifiés :

- les 25 identifiants correspondent exactement au verrou ;
- les 25 réponses sont des JSON valides et utilisent la taxonomie ;
- aucune erreur de requête ou réponse invalide ;
- le split test n’a été évalué qu’avec le prompt few-shot sélectionné.

| Référence | Exact-match | Micro-F1 | Macro-F1 |
|---|---:|---:|---:|
| `risques_encourus` normalisé (principale) | 0,240 | 0,480 | 0,519 |
| Annotations relues et assistées | 0,280 | 0,535 | 0,556 |

Les 25 annotations de test avaient été préannotées par heuristique puis
validées par l’utilisateur. La deuxième ligne est donc un accord avec des
annotations relues et assistées, et non une vérité terrain indépendante à
l’aveugle. La référence officielle reste la comparaison principale.

Un échantillon de 25 cas est petit : ces métriques décrivent uniquement ce jeu
test et ne garantissent pas les performances sur l’ensemble des rappels.

## 4. Fichiers de sortie et reproductibilité

- [`data/evaluation_reduced_100_25.csv`](../data/evaluation_reduced_100_25.csv) :
  jeu dérivé 100/25 ;
- [`data/evaluation_reduced_100_25_report.json`](../data/evaluation_reduced_100_25_report.json) :
  paramètres et couverture du tirage ;
- [`data/evaluation_reduced_100_25_test.lock.json`](../data/evaluation_reduced_100_25_test.lock.json) :
  identifiants test verrouillés ;
- [`data/experiments/ollama/development100/`](../data/experiments/ollama/development100/) :
  sorties des deux prompts sur `development` ;
- [`data/experiments/ollama/final_test25/`](../data/experiments/ollama/final_test25/) :
  sorties few-shot sur le test final.

Le programme final est
[`src/run_final_test.py`](../src/run_final_test.py). Il refuse un jeu dont les
identifiants ne correspondent pas au verrou, n’évalue que le prompt few-shot,
conserve les erreurs et reprend les cas manquants sans relancer les réponses
déjà sauvegardées.

## 5. Conclusion et limites

L’étape 3 est terminée : le pipeline LLM a été expérimenté localement, les
prompts ont été comparés sur `development`, puis le prompt few-shot a été
évalué une fois sur `test`. Le test final donne un micro-F1 officiel de 0,480
et 25 sorties valides sur 25.

Le sous-échantillon de développement indique un avantage few-shot sur la
référence officielle, mais un léger avantage zéro-shot sur les 19 annotations
utilisateur disponibles. Les échantillons sont limités et les annotations
utilisateur de test sont assistées. Ces limites doivent accompagner toute
présentation des résultats.

La suite du projet peut maintenant intégrer les catégories et résultats
pré-calculés dans l’application, puis poursuivre la partie prévision
hebdomadaire. Une intégration Ollama en direct sollicitera le matériel local ;
la démonstration peut aussi s’appuyer sur les prédictions déjà calculées.
