# Guide — Utiliser Gemini gratuitement pour des essais privés

## Contexte et limite importante

Ce guide concerne uniquement les essais privés du classificateur pendant le
développement.

Les conditions Gemini API datées du 23 mars 2026 indiquent que les services
gratuits ne peuvent pas alimenter une API client mise à disposition
d’utilisateurs dans l’Espace économique européen. La France étant dans l’EEE,
ne branche pas cette clé gratuite sur l’application présentée à d’autres
utilisateurs. Pour une démonstration destinée à un public en France, utiliser
un service payant conforme, ou afficher des prédictions pré-calculées sans
appeler le service gratuit en direct.

Sources officielles consultées le 7 décembre 2026 :

- [Conditions supplémentaires Gemini API](https://ai.google.dev/gemini-api/docs/terms)
- [Tarifs Gemini API](https://ai.google.dev/gemini-api/docs/pricing)
- [Modèle Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)
- [Sorties structurées JSON](https://ai.google.dev/gemini-api/docs/structured-output)
- [Créer et gérer une clé API](https://ai.google.dev/gemini-api/docs/api-key)

Les services gratuits peuvent utiliser les entrées et sorties pour améliorer
les produits Google, et des réviseurs humains peuvent les examiner. Ne soumets
aucune donnée personnelle, confidentielle ou sensible. Dans ce projet, envoie
uniquement le champ public `motif_rappel`, jamais les contacts ou d’autres
champs qui ne sont pas nécessaires.

Les conditions Gemini API exigent également que les utilisateurs aient au
moins 18 ans.

## Modèle retenu

Le défaut du projet est `gemini-3.5-flash-lite`, modèle rapide et léger qui
prend en charge les sorties structurées. La documentation consultée affiche
un tarif gratuit pour les entrées et sorties standard. Les quotas dépendent du
projet et du modèle ; ils sont visibles dans Google AI Studio et peuvent
changer. Une offre gratuite n’est pas illimitée ni garantie pour un volume
donné.

## Créer une clé API

1. Ouvre [Google AI Studio — API keys](https://aistudio.google.com/apikey).
2. Crée ou sélectionne un projet et génère une clé Gemini.
3. Ne colle jamais la clé dans le dépôt, un fichier suivi par Git, un notebook
   partagé ou une conversation.
4. Configure-la uniquement dans l’environnement local de ton terminal ou de
   ton éditeur. Dans Bash, cette commande la demande sans l’afficher ni
   l’enregistrer dans l’historique :

   ```bash
   read -s -p "Clé Gemini : " GEMINI_API_KEY
   export GEMINI_API_KEY
   echo
   ```

La variable reste active dans ce terminal. Pour une nouvelle session,
recommence la commande ou configure un secret local dans l’environnement
d’exécution. Le code ne charge pas automatiquement un fichier `.env`.

## Variables disponibles

- `GEMINI_API_KEY` : obligatoire pour les appels à Gemini ;
- `LLM_PROVIDER=gemini` : sélectionne le fournisseur Gemini ;
- `GEMINI_MODEL=gemini-3.5-flash-lite` : modèle utilisé.

Pour revenir à Ollama local dans un terminal :

```bash
export LLM_PROVIDER=ollama
export OLLAMA_MODEL=llama3.2:3b
```

Cette option locale fait travailler le CPU/GPU du PC et peut donc le faire
chauffer.

## Lancer un test individuel

Après avoir configuré la clé dans l’environnement :

```bash
python - <<'PY'
from src.classifier import classify_motif

result = classify_motif("présence de listeria monocytogenes")
print(result)
PY
```

Le résultat contient les catégories normalisées, un indicateur d’ambiguïté,
la réponse brute et l’état de validation JSON. Une sortie invalide n’est pas
convertie silencieusement en prédiction valide.

## Lancer l’expérience sur development uniquement

Depuis la racine du dépôt et dans le même terminal où `GEMINI_API_KEY` est
configurée, lance d’abord un pilote de 20 cas stratifiés :

```bash
LLM_PROVIDER=gemini python -m src.run_experiment \
  --limit 20 \
  --seed 2026 \
  --delay 5 \
  --output data/experiments/gemini/pilot20
```

Le pilote compare le prompt zéro-exemple au prompt avec exemples. Il lit
uniquement des lignes `development`, réparties de manière stratifiée selon la
référence officielle, et sauvegarde chaque prédiction pour pouvoir reprendre
après une interruption. `--delay 5` espace les appels API de cinq secondes ;
ajuste cette valeur si les quotas affichés dans AI Studio l'exigent. Si
l'API répond encore avec une erreur 429, son message est affiché par le
programme : consulte le quota correspondant dans AI Studio avant de réessayer.
Relancer la même commande reprend les prédictions déjà sauvegardées. Le dossier
`data/experiments/gemini/pilot20` est distinct des anciens résultats Ollama.

Après vérification du pilote, la mesure complète peut être lancée dans un
autre dossier :

```bash
LLM_PROVIDER=gemini python -m src.run_experiment \
  --limit 450 \
  --seed 2026 \
  --output data/experiments/gemini/development450
```

Les métriques « officielles » couvrent tous les cas exécutés. Les métriques
comparées aux annotations humaines ne couvrent que les cas saisis/validés par
l’utilisateur ; les lignes étiquetées automatiquement par heuristique sont
exclues de cette comparaison.

Le split `test` reste réservé à l’évaluation finale et ne doit pas servir à
ajuster les prompts.

Les 450 labels `development` ne sont pas tous des annotations humaines
indépendantes : le rapport de l’étape 2 indique séparément les annotations
validées par l’utilisateur et les annotations heuristiques. Interprète donc la
comparaison à la référence dite manuelle avec prudence.

Les résultats historiques dans `data/experiments/` proviennent d’un pilote
Ollama non stratifié et ne doivent pas être comparés directement aux nouvelles
mesures Gemini. Le prompt few-shot de ce pilote reprenait aussi l’un des motifs
évalués ; les nouvelles expériences utilisent une formulation sans ce doublon.
