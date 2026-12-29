---
name: "generer"
description: "Construit le modèle, puis génère et teste le script SQL et les diagrammes. À utiliser quand l'utilisateur tape /generer ou $generer."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /generer

Projet : <nom du projet donné par l'utilisateur>

1. Lance `python .sddm/moteur/projet.py statut <projet>`. Si `phase` vaut `analyse`, dis ce qui manque et propose `/analyser` : on ne génère rien sur une analyse inachevée.
2. Sinon, suis la procédure de `.sddm/commands/modeliser.md` jusqu'à une étape `utilisateur` ou `fin`.
3. À la fin, donne les liens : script SQL, dessins, rapport. Pour une base NoSQL, il n'y a pas de dessin du plan : donne les fichiers de la base écrits dans `sortie/`, le rapport et le dossier, et répète le verdict du rapport (« non testé » si aucune base d'essai n'est installée).

Avance seul entre deux étapes, sans demander la permission de continuer, sauf quand le moteur rend `pause`. Ne saute jamais une contradiction, une question bloquante ni une validation.
