---
name: "statut"
description: "Montre l'avancement d'un projet de modélisation, sans changer le modèle. À utiliser quand l'utilisateur tape /statut ou $statut."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /statut

Lance `python .sddm/moteur/projet.py statut <nom du projet donné par l'utilisateur>` et résume : étape actuelle, ce qui bloque, prochaine action de l'utilisateur. Sans nom de projet, le script liste les projets. Ne modifie rien toi-même. Le script peut seulement remettre à jour le dossier lisible, dans `sortie/`.
