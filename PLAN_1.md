# Plan du projet — Veille des rappels de produits

## 1. Objectif

Construire une application web qui permet de :

1. classer le motif textuel d'un rappel dans une taxonomie lisible ;
2. comparer ce classement à la catégorie de risque publiée dans RappelConso ;
3. suivre l'évolution hebdomadaire des rappels par catégorie et prévoir les semaines suivantes ;
4. mesurer les deux expériences sur des données séparées de celles utilisées pour les réglages.

Le dépôt contient déjà un export RappelConso de 19 357 fiches, couvrant 2018 à 2026. Le fichier fait environ 25 Mo et contient notamment `date_publication`, `motif_rappel` et `risques_encourus`. On s'appuiera d'abord sur cet export pour développer et tester l'application, puis on pourra ajouter le téléchargement depuis l'API.

## 2. Choix proposés et raisons

### Application : Python, Streamlit et Plotly

- **Streamlit** permet de produire rapidement une application interactive en Python, sans développer séparément un serveur et un client web. C'est adapté à un projet pédagogique et aux bibliothèques de traitement des données.
- **Pandas** servira au chargement, au nettoyage et à l'agrégation des fiches.
- **Plotly** affichera les séries temporelles et les prévisions avec une interaction suffisante pour explorer les catégories.
- Cette combinaison limite le code d'interface afin de consacrer le temps du projet aux notions d'IA et à leur évaluation. L'esthétique n'étant pas notée, une interface simple est préférable.

### Classification : LLM sur le motif, catégories normalisées

- Le LLM recevra le texte de `motif_rappel` et devra produire une ou plusieurs catégories appartenant à une liste fermée, par exemple : contamination microbiologique, allergène non déclaré, corps étranger, contaminant chimique, défaut d'étiquetage, risque physique ou autre/non déterminé.
- Une sortie structurée (catégorie(s), justification courte et éventuel niveau d'incertitude) facilitera l'affichage et les contrôles. Les valeurs hors taxonomie seront rejetées ou signalées comme non conformes, jamais transformées silencieusement.
- Une taxonomie explicite est nécessaire car les 334 valeurs non vides distinctes de `risques_encourus` sont plus détaillées et parfois multiples (séparées par `|`). Une table de correspondance documentée permettra de les rapprocher des catégories communes.
- `risques_encourus` servira de référence publiée pour l'évaluation, pas d'entrée du LLM : le lui fournir créerait une fuite de la réponse.
- Les risques officiels ne sont pas forcément des annotations parfaites du motif. Pour mesurer la qualité au-delà de cette référence, un petit échantillon stratifié sera annoté manuellement avec des règles écrites à l'avance. Les cas ambigus pourront recevoir plusieurs étiquettes ou être exclus de la mesure principale, avec leur nombre rapporté.
- Le fournisseur de LLM sera choisi lors de l'implémentation. Une clé éventuelle sera lue depuis une variable d'environnement ou un fichier `.env` ignoré par Git. Aucun secret ne sera codé en dur ni ajouté au dépôt. Le coût, les limites d'utilisation et la confidentialité des données envoyées seront vérifiés avant de sélectionner un service.

### Prévision : séries hebdomadaires et comparaison de références

- Les fiches seront comptées par semaine de publication et par catégorie normalisée. Les semaines sans rappel pour une catégorie seront conservées avec un compte nul, afin que les séries aient une fréquence régulière.
- La prévision portera sur un horizon explicite (proposition : 8 semaines), avec des valeurs négatives ramenées à zéro si le modèle en produit.
- Une prévision naïve (dernière valeur observée) et une prévision saisonnière naïve (même semaine l'année précédente) donneront des références faciles à expliquer. Elles seront comparées à un modèle de lissage exponentiel avec tendance/saisonnalité, seulement si les données permettent de l'ajuster correctement.
- Les évaluations respecteront l'ordre du temps : entraînement sur le passé et test sur les semaines les plus récentes, sans mélanger aléatoirement les semaines. La MAE sera la métrique principale, complétée par une métrique relative robuste aux semaines à zéro, telle que la MASE. Les résultats seront calculés par catégorie et globalement.
- La période la plus récente peut être incomplète. Elle sera exclue ou marquée comme partielle pour ne pas sous-estimer artificiellement les comptes.

## 3. Étapes de réalisation

### Étape 1 — Vérifier les données et définir les règles

1. Confirmer l'encodage, le séparateur, les dates, les doublons et les valeurs manquantes de l'export.
2. Examiner `motif_rappel` et `risques_encourus`, y compris les valeurs multiples, les champs vides et les fiches non alimentaires.
3. Écrire la taxonomie retenue et une correspondance des valeurs officielles vers cette taxonomie.
4. Fixer la règle de période hebdomadaire et la gestion des semaines partielles.

**Pourquoi commencer ici :** les choix de taxonomie et de nettoyage déterminent à la fois les étiquettes de classification et les séries à prévoir. Ils doivent donc être décidés avant de comparer des modèles.

**Livrable / vérification :** une préparation reproductible qui produit un tableau propre et un rapport de qualité des données (comptes de lignes exclues, valeurs inconnues, doublons et périodes couvertes).

### Étape 2 — Établir l'évaluation de la classification

1. Créer un jeu de cas de référence par correspondance entre `risques_encourus` et la taxonomie.
2. Tirer un échantillon stratifié par catégorie et faire annoter manuellement les motifs, sans exposer aux annotateurs la sortie du LLM.
3. Séparer les cas utilisés pour ajuster le prompt de ceux réservés à l'évaluation finale.
4. Définir les métriques avant les essais : précision, rappel et F1 macro, plus exactitude de l'ensemble des étiquettes si plusieurs catégories sont possibles. Rapporter aussi les résultats par catégorie.
5. Mesurer l'accord entre le LLM et la catégorie officielle, puis séparément son accord avec l'échantillon annoté à la main.

**Pourquoi :** le déséquilibre des classes rend une exactitude globale seule trompeuse ; et comparer uniquement à `risques_encourus` ne vérifie pas que ce champ décrit toujours correctement le motif.

**Livrable / vérification :** un jeu d'évaluation versionné, des règles d'annotation et un tableau de résultats reproductible.

### Étape 3 — Implémenter et tester le classificateur LLM

1. Construire un prompt en français qui limite les réponses à la taxonomie et traite explicitement les motifs vagues ou ambigus.
2. Valider le format de sortie, les catégories autorisées et le comportement en cas d'erreur ou de réponse invalide.
3. Comparer au minimum deux configurations : par exemple prompt sans exemples et prompt avec quelques exemples représentatifs. Garder les mêmes cas de test.
4. Enregistrer pour chaque essai le modèle/version, le prompt, les paramètres, les métriques et les erreurs. Éviter de conserver des données sensibles inutiles.

**Livrable / vérification :** une expérience reproductible qui produit des prédictions et permet de comparer les configurations sur le jeu tenu à l'écart.

### Étape 4 — Construire et évaluer les prévisions

1. Agréger les rappels en séries hebdomadaires, pour les catégories normalisées retenues.
2. Créer une séparation temporelle : les semaines de test sont postérieures aux semaines d'entraînement. Si possible, effectuer plusieurs fenêtres de validation glissante pour limiter la dépendance à une seule période.
3. Comparer les modèles de référence à un modèle de lissage exponentiel avec la même période de test et le même horizon.
4. Afficher la MAE et la MASE par catégorie, ainsi que l'erreur des prévisions et les intervalles disponibles.
5. Réajuster le modèle retenu sur toutes les données disponibles uniquement après l'évaluation, puis produire la prévision future affichée dans l'application.

**Livrable / vérification :** un tableau comparatif des modèles et un graphique permettant de distinguer observations, période de test et prévisions.

### Étape 5 — Réaliser l'application web

Proposition de vues simples :

- **Vue d'ensemble :** filtres de dates et de catégories, nombre de rappels et évolution hebdomadaire.
- **Classification :** sélection d'une fiche, affichage du motif, de la catégorie officielle et de la sortie du LLM.
- **Prévisions :** choix d'une catégorie, affichage des modèles comparés et de la prévision future.
- **Évaluation :** métriques, période de test, taille de l'échantillon manuel et limites connues.
- **Sources :** lien vers le jeu de données RappelConso, mention de data.economie.gouv.fr et de la Licence Ouverte.

L'interface signalera les erreurs d'accès au modèle et ne présentera pas une prédiction fictive comme un résultat réussi. Une option de démonstration utilisant des prédictions déjà calculées pourra être ajoutée si l'usage de l'API n'est pas disponible, à condition de l'indiquer clairement.

### Étape 6 — Ajouter l'actualisation et finaliser

1. Une fois la version locale stable, ajouter une récupération de l'API RappelConso ou une procédure d'import d'un export récent.
2. Rendre l'import tolérant aux nouvelles fiches et aux modifications de schéma, avec des erreurs explicites si les champs nécessaires manquent.
3. Documenter l'installation, le lancement, la configuration de la clé éventuelle, la provenance/licence des données et la reproduction des expériences.
4. Vérifier l'application sur un lancement propre et exécuter les tests automatisés.

**Pourquoi différer l'API :** commencer avec l'export présent dans le dépôt évite de faire dépendre le premier prototype de la disponibilité du réseau et simplifie la reproduction de l'évaluation.

## 4. Organisation de code envisagée

La structure finale pourra rester légère :

```text
app.py                  # interface Streamlit
src/
  data.py               # chargement, validation et préparation
  taxonomy.py           # catégories et correspondance des risques officiels
  classifier.py         # appel LLM, validation de la sortie et évaluation
  forecasting.py        # agrégation hebdomadaire, modèles et métriques
tests/
  test_data.py
  test_taxonomy.py
  test_forecasting.py
data/
  rappelconso-v2-gtin-espaces.csv
```

Cette organisation sépare les traitements testables de l'interface sans imposer une architecture lourde. Les résultats d'expérience pourront être exportés en CSV ou JSON plutôt que recopiés manuellement dans l'application.

## 5. Données, reproductibilité et limites à documenter

- **Source :** jeu RappelConso publié sur data.economie.gouv.fr, Licence Ouverte, conformément aux consignes du projet. Conserver dans l'application et la documentation le lien de la source, la date de récupération et les informations de licence.
- **Variables initiales :** `date_publication` pour le temps, `motif_rappel` pour l'entrée du classificateur, `risques_encourus` pour la comparaison ; les champs d'identification pourront aider à repérer les doublons sans servir de cible.
- **Biais possibles :** toutes les fiches n'ont pas un motif clair, les catégories officielles sont fines et parfois multiples, et le nombre de rappels publiés ne mesure pas directement la fréquence réelle des incidents.
- **Prévisions :** les rappels sont des événements peu fréquents et potentiellement soumis à des tendances, changements de déclaration et saisonnalité. Il faudra présenter les prévisions comme exploratoires, pas comme une alerte sanitaire.
- **Coût et disponibilité du LLM :** documenter le modèle utilisé, ses paramètres, les limites d'appel et les erreurs. Ne pas mettre de clé dans Git ; fournir plutôt un `.env.example` sans valeur secrète si une configuration est nécessaire.

## 6. Ordre de travail pour avancer ensemble

Nous avancerons une étape à la fois. La première sera la **validation du CSV et la définition de la taxonomie**, car ces décisions conditionnent les deux expériences. À chaque étape, nous garderons un livrable exécutable et vérifierons le résultat avant de passer à la suivante.
