---
name: "statut"
description: "Montre où en est un projet, sans changer le modèle. À utiliser quand l'utilisateur tape /statut ou $statut."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /statut

1. Lance `python .sddm/moteur/projet.py statut`, sans nom : il rend la liste des projets. Sans nom demandé, donne-la et arrête-toi.
2. Le nom demandé n'y est pas : dis-le et arrête-toi. Le demander au moteur créerait le projet.
3. Sinon, lance `python .sddm/moteur/projet.py statut <nom du projet donné par l'utilisateur>` et résume en trois phrases : l'étape, ce qui bloque, ce que l'utilisateur a à faire. N'exécute pas l'étape.
