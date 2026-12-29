---
name: "demarrer"
description: "Point de départ, demande quoi faire (créer une base, comprendre une base existante, reprendre un projet) et lance le bon parcours. À utiliser quand l'utilisateur tape /demarrer ou $demarrer."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /demarrer

Déjà dit par l'utilisateur : <nom du projet donné par l'utilisateur>

1. Lance `python .sddm/moteur/projet.py statut`, sans nom : il rend `projets` et `bases_reprises`, s'il y en a.
2. Si ce que l'utilisateur a déjà dit désigne clairement un des choix, ne pose pas la question : annonce le parcours choisi et passe à l'étape 3. Une phrase comme « ma base ventes » ne suffit pas : elle peut vouloir dire créer ou comprendre. Sinon, pose **une seule** question, avec l'outil de question du harness s'il existe :

   > Que voulez-vous faire ?
   > 1. **Créer une nouvelle base** : à partir de vos règles, documents ou écrans. Le script d'une ancienne base peut servir de source.
   > 2. **Comprendre une base existante** : l'outil la lit, sans rien y changer, et en tire des user stories. Il ne produit ni modèle, ni script.
   > 3. **Reprendre un projet** déjà commencé.

   Ne propose le troisième choix que si l'étape 1 a rendu un projet ou une base reprise. Aucun choix n'est « conseillé » : seul l'utilisateur sait ce qu'il veut.
3. Suis ensuite la commande choisie, du début, sans rien demander de plus que ce qu'elle demande :
   - **créer** : `.sddm/commands/modeliser.md` ;
   - **comprendre** : `.sddm/commands/reverse-base.md` ;
   - **reprendre** : fais choisir dans la liste. Un nom de `projets` suit `.sddm/commands/modeliser.md` ; un nom de `bases_reprises` suit l'étape 3 de `.sddm/commands/reverse-base.md`, sans relire la base.

À la fin, rappelle la commande directe du parcours choisi, pour la prochaine fois.
