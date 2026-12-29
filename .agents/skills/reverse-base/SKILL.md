---
name: "reverse-base"
description: "Lit une base de données existante et en tire des user stories. À utiliser quand l'utilisateur tape /reverse-base ou $reverse-base."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /reverse-base

Connexion : <nom du projet donné par l'utilisateur>

La base est lue, jamais modifiée. Le parcours s'arrête aux user stories.

1. **Connexion.** Sans nom, lance `python .sddm/reverse/reverse_base.py connexions` et demande laquelle. Si aucune n'existe, explique à l'utilisateur comment l'ajouter lui-même : créer le fichier `.sddm/connexions.env` dans son **dossier personnel** (`C:\Users\<nom>\.sddm\connexions.env` sous Windows), hors du projet, puis y écrire une ligne `NOM = <chaîne de connexion>` sur le modèle de `connexions.exemple.env`. **N'ouvre jamais ce fichier, ni un ancien `connexions.local.env`.** Si un avertissement signale un ancien `connexions.local.env` dans le projet, transmets-le : l'utilisateur déplace ses lignes lui-même. Si l'utilisateur colle dans la conversation une chaîne avec un mot de passe, ne la répète pas et ne la mets dans aucune commande : demande-lui de l'écrire dans ce fichier, et conseille de changer ce mot de passe. Une chaîne **sans** mot de passe (authentification Windows) peut aller dans `lire --connexion "<chaîne>"`.
2. **Lecture.** Lance `python .sddm/reverse/reverse_base.py lire <nom>`. Annonce les tables, les objets et le nombre de user stories prévues, puis chaque avertissement. Ne demande pas de confirmation. Au-delà de 100 objets, signale que le travail sera long, et que `--schema`, `--inclure`, `--exclure` et `--limite` le réduisent. Si la lecture est refusée parce que la plupart des objets ont disparu, montre le message et arrête-toi : `--accepter-disparitions` ne s'ajoute que si l'utilisateur le demande.
3. **Parcours.** Lance `python .sddm/reverse/reverse_base.py avancer <base>`, avec le nom de base rendu par la lecture, et fais **uniquement** l'étape rendue :
   - `type: agent` : lance en parallèle les agents de la liste `agents`, chacun avec son bloc recopié tel quel, sans résumé ni avis de ta part, et le modèle indiqué dans `modele` si le harness le permet. Quand tous ont fini, relance `avancer` ;
   - `a_corriger` ou `problemes` : le même agent corrige son fichier ;
   - `type: arret` : le même fichier a été refusé trois fois. Arrête-toi, montre les `problemes` à l'utilisateur et attends sa décision ;
   - `type: fin` : va à l'étape 4.
   Tu n'écris jamais une user story toi-même, et tu ne modifies rien dans `.sys/`. Une interruption ne fait rien perdre : relance `avancer`.
4. **Bilan.** Donne le lien du dossier `projets/<base>/us/`, le nombre de user stories, combien sont analysées et combien écrites sans IA, puis `a_relire`, `packs_tronques`, `sans_resume`, `fichiers_en_trop` (fichiers de `us/` qui ne correspondent à aucun objet : l'utilisateur dit s'il les garde), les risques, les questions ouvertes et les `problemes` restants. Rappelle que ces user stories décrivent ce que la base **fait**, pas ce qu'elle devrait faire : le métier doit les relire.

Pour relire une base qui a changé, relance `lire` puis `avancer` : seuls les objets modifiés sont refaits, et leur ancienne user story est gardée dans `.sys/anciennes-us/`. Montre `mis_de_cote` en entier : une user story « corrigée à la main » porte des corrections que l'utilisateur doit reporter dans la nouvelle.
