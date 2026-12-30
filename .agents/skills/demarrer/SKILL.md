---
name: "demarrer"
description: "Point de départ - créer une base, comprendre une base existante, ou reprendre un projet. À utiliser quand l'utilisateur tape /demarrer ou $demarrer."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /demarrer

Déjà dit : <nom du projet donné par l'utilisateur>

1. Lance `python .sddm/moteur/projet.py statut` : il rend `projets` et `bases_reprises`.
2. Si la demande dit clairement quoi faire, annonce-le et passe au point 3. « Ma base ventes » ne suffit pas. Sinon, une seule question :
   - **Créer une nouvelle base**, à partir de règles, de documents, d'écrans, ou du script d'une ancienne base ;
   - **Comprendre une base existante** : l'outil la lit, sans rien changer, et en tire des user stories ;
   - **Reprendre un projet**, seulement s'il y en a.
3. Suis `.sddm/commands/modeliser.md` pour créer ou reprendre, `.sddm/commands/reverse-base.md` pour comprendre. Une base de `bases_reprises` reprend à son étape « Parcours », sans être relue.
