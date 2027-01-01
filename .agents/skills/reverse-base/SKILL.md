---
name: "reverse-base"
description: "Lit une base de données existante, dessine son modèle et en tire des user stories. À utiliser quand l'utilisateur tape /reverse-base ou $reverse-base."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /reverse-base

Connexion : <nom du projet donné par l'utilisateur>

La base est lue, jamais modifiée. Le parcours rend son modèle conceptuel, puis une user story par objet qui contient du code.

1. **Connexion.** Sans nom, lance `python .sddm/reverse/reverse_base.py connexions` et demande laquelle. Aucune : l'utilisateur crée lui-même `.sddm/connexions.env` dans son **dossier personnel** (`C:\Users\<nom>\.sddm\connexions.env` sous Windows), hors du projet, avec une ligne `NOM = <chaîne de connexion>` sur le modèle de `connexions.exemple.env`. **N'ouvre jamais ce fichier, ni un ancien `connexions.local.env`.** Transmets un avertissement sur cet ancien fichier. Une chaîne avec mot de passe collée dans la conversation ne se répète pas et n'entre dans aucune commande : l'utilisateur l'écrit dans ce fichier, et change ce mot de passe. Une chaîne **sans** mot de passe (authentification Windows) peut aller dans `lire --connexion "<chaîne>"`.
2. **Lecture.** Lance `python .sddm/reverse/reverse_base.py lire <nom>`. Donne d'abord le lien de `modele.fiche` : le MCD de la base, tiré du catalogue sans IA, avec ce qui est `a_regarder`. Annonce ensuite les tables, les objets, le nombre de user stories prévues et chaque avertissement, sans demander de confirmation. L'utilisateur ne voulait que le modèle : arrête-toi là. Au-delà de 100 objets, dis que ce sera long, et que `--schema`, `--inclure`, `--exclure` et `--limite` réduisent le travail. Lecture refusée parce que la plupart des objets ont disparu : montre le message et arrête-toi ; `--accepter-disparitions` seulement si l'utilisateur le demande.
3. **Parcours.** Lance `python .sddm/reverse/reverse_base.py avancer <base>`, avec le nom rendu par la lecture, et fais l'étape rendue, encore et encore :
   - `type: skill` : charge la casquette `reverse` une seule fois, puis traite chaque bloc de `a_faire` avec sa `fiche`. Écris tous les fichiers du lot dans le même tour, puis relance `avancer` ;
   - `a_corriger` ou `problemes` : corrige seulement ce qui est listé ;
   - `type: arret` : montre les `problemes` à l'utilisateur et attends sa décision ;
   - `type: fin` : va à l'étape 4.
   Tu ne modifies rien d'autre dans `.sys/`. Une interruption ne fait rien perdre : relance `avancer`.
4. **Bilan.** Le lien de `modele` et de `projets/<base>/us/`, le nombre de user stories, combien sont analysées et combien écrites sans IA, puis `a_relire`, `packs_tronques`, `sans_resume`, `fichiers_en_trop` (l'utilisateur dit s'il les garde), les risques, les questions ouvertes et les `problemes` restants. Rappelle qu'elles décrivent ce que la base **fait**, pas ce qu'elle devrait faire : le métier doit les relire, et les règles vues seulement dans l'application n'y sont pas.

Base qui a changé : relance `lire` puis `avancer`. Seuls les objets modifiés sont refaits, et l'ancienne user story est gardée dans `.sys/anciennes-us/`. Montre `mis_de_cote` en entier : une user story corrigée à la main porte des corrections à reporter.
