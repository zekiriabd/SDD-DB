---
name: "statut"
description: "Montre où en est un projet, sans rien modifier. À utiliser quand l'utilisateur tape /statut ou $statut."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /statut

Lance `python .sddm/moteur/projet.py statut <nom du projet donné par l'utilisateur>` et résume en trois phrases : l'étape, ce qui bloque, ce que l'utilisateur a à faire. Sans nom, donne la liste des projets. N'exécute pas l'étape.
