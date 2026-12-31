---
description: "Conçoit une base de données, du premier document au script, ou reprend un projet"
argument-hint: "<nom-du-projet>"
effort: "medium"
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /modeliser

Projet : $ARGUMENTS

1. Sans nom, déduis-en un de la demande (minuscules, chiffres, tirets) et dis-le.
2. Lance `python .sddm/moteur/projet.py statut <projet>` : il crée le dossier si besoin et rend l'étape.
3. Suis l'étape rendue, puis la suivante, jusqu'à `fin`. Tu ne t'arrêtes que pour une question à l'utilisateur.

Projet repris dans une conversation neuve, après le brouillon : lance d'abord `python .sddm/moteur/projet.py resume <projet>`, une seule fois. Il remplace la lecture des fichiers.

`erreur` qui parle de validations non reconnues : lance la commande donnée et pose la question rendue.
