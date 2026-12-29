---
name: "cadrer"
description: "Cadrage d'un projet de modélisation. À utiliser quand le statut rend l'étape « cadrer » - objectif, Merise ou UML, base relationnelle ou NoSQL, inventaire des sources et anonymisation."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Cadrer

Écris `modele/cadrage.json` (format : `python .sddm/moteur/projet.py format cadrage`).

0. **Première question : sur quoi se base-t-on ?** « Avez-vous des documents (Word, Excel, PDF, textes, captures d'écran), ou préférez-vous une discussion, questions et réponses ? » Les deux sont possibles.
   - **Documents** : l'utilisateur dépose tout dans `entrees/`, rangé par nature : `regles`, `documents` (y compris un cahier des charges ou des livrables d'architecture), `ecrans-cibles`, `ecrans-legacy`, `bases-legacy` (script SQL d'une base existante, **structure seule**). N'ouvre aucun fichier avant la réponse sur l'anonymisation. Un fichier « non classé » : demande ce que c'est, puis déplace-le.
   - **Discussion** : pose les questions de départ (à quoi sert l'application, quels objets on gère, ce qui les relie, ce qui est interdit). Écris questions et réponses **mot pour mot** dans `entrees/regles/entretien.md`, fais relire ce texte, puis ne le modifie plus : les réponses suivantes vont dans `questions.json`.
1. Lance `python .sddm/moteur/projet.py inventaire <projet>` : il liste les fichiers déposés, leur nature et leur empreinte.
2. **S'il manque des sources**, demande ce que l'utilisateur peut fournir : règles de gestion, documents imprimés (facture, bon), maquettes souhaitées, captures d'une application existante. Il dépose les fichiers dans `entrees/`, ou dicte ses règles : écris-les alors mot pour mot dans `entrees/regles/regles-dictees.md`.
3. Pose ces questions, une à la fois, sauf si la réponse a déjà été donnée :
   - **Objectif** : à quoi sert l'application, et qu'est-ce qui est hors périmètre ?
   - **Méthode** : Merise ou UML ? Conseille celle que l'équipe connaît déjà. Le résultat est le même et le choix peut changer à tout moment. Enregistre `merise` ou `uml` dans `methode`.
   - **Type de base** : relationnelle, NoSQL, ou « conseillez-moi ». Dans ce dernier cas, demande si les données sont très liées entre elles, si leur structure varie, et si l'application doit fonctionner hors ligne. Ajoute ces trois questions : « La base doit-elle refuser elle-même les erreurs (doublons, états interdits, liens vers un élément qui n'existe pas) ? », « Plusieurs éléments doivent-ils être modifiés ensemble, tout ou rien ? », « Faudra-t-il des listes et des totaux qu'on ne connaît pas encore ? ». Trois « oui » : conseille le relationnel, avec cette raison. Recommande, puis fais confirmer.
   - **Famille**, seulement si la réponse est NoSQL. Les bases ne sont citées que comme exemples, pour aider à se reconnaître. Enregistre la réponse dans `famille` :
     1. `document` : des fiches complètes, lues en une fois (exemples : MongoDB, Firestore). Conseillé si rien n'oriente autrement ;
     2. `cle_valeur` : des éléments retrouvés par leur clé, à très fort débit, avec des accès connus d'avance (exemple : DynamoDB) ;
     3. `recherche` : une recherche par mots sur des données tenues ailleurs (exemple : Elasticsearch) ;
     4. `autre` : graphe, séries temporelles, cache…

     Pour `document` et `cle_valeur`, dis ce qui sera livré : un plan des documents contrôlé et expliqué, et les fichiers de la base choisie (MongoDB, Firestore ou DynamoDB). Ils ne sont essayés que si une base d'essai est installée ; sinon, le rapport dit « non testé ». Pour `recherche` et `autre` : « Je ne sais pas encore produire de modèle physique pour cette famille. Je peux mener l'étude jusqu'au modèle validé et au dossier. Voulez-vous continuer ainsi, ou choisir une autre famille ? » Si l'utilisateur nomme une base, note-la dans `moteur_evoque`, déduis-en la famille et fais-la confirmer.
   - **Anonymisation** : les documents contiennent-ils de vraies données de clients ? Si oui, arrête : il faut les masquer avant que tu les lises.
4. **Ne demande pas le moteur** (SQL Server, MongoDB…) : il se choisit à la fin. S'il est donné spontanément, note-le dans `moteur_evoque`.
5. Si `statut` signale un document impossible à lire (ancien format, mot de passe), donne le remède indiqué : c'est l'utilisateur qui remplace le fichier. Relance ensuite l'inventaire.
6. Recopie les sources de l'inventaire sans modifier ni l'empreinte ni la nature.
7. **Base existante** : pour chaque script de `bases-legacy`, demande quel moteur l'a produit et note-le dans `moteur` de cette source (`sqlserver`, `postgresql`, `mysql` ou `oracle`). C'est l'ancien moteur, pas le choix du nouveau. Aucune connexion à la vraie base, jamais : seul le script déposé est lu. S'il est refusé (données, vues, procédures, suppressions), donne le remède affiché ; l'utilisateur remplace le fichier. Sans base jetable disponible, il peut ranger le script dans `documents` : il sera lu comme un texte.

`mode` : demande-le avec les questions de cadrage, sauf si l'utilisateur l'a déjà dit. `rapide` : une seule validation, après le modèle ; conseillé pour moins de 10 entités. `complet` : le dictionnaire se valide aussi, avant le modèle.
