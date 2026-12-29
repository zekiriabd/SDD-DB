---
name: "modeliser"
description: "Crée ou reprend la modélisation d'une base de données, étape par étape. À utiliser quand l'utilisateur tape /modeliser ou $modeliser."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# /modeliser

Projet : <nom du projet donné par l'utilisateur>

1. Sans nom de projet, demande-le : lettres minuscules, chiffres et tirets.
2. Lance `python .sddm/moteur/projet.py creer <projet>`, sans effet si le projet existe déjà.
3. Lance `python .sddm/moteur/projet.py statut <projet>` et exécute **uniquement** l'étape rendue. Dans une session qui n'a pas encore travaillé sur ce projet, et si l'étape vient après `extraire`, lance d'abord, une seule fois, `python .sddm/moteur/projet.py reprise <projet>` : il remplace la lecture des fichiers de `modele/`. S'il finit par « SUITE À LIRE », lance aussi la commande donnée. Pour un détail, cherche un identifiant ; n'ouvre en entier que `phrases.json`, et `ecrans.json` pour écrire les lectures. Ensuite :
   - `type: skill` : charge et suis la skill nommée ;
   - `type: agent` : lance l'agent nommé avec le seul nom du projet, la phase donnée dans `message` et, pour le relecteur, les lignes de `problemes` recopiées telles quelles, sans résumé ni avis de ta part, puis la commande `sceller`. La liste « à relire » reste affichée tant que `sceller` n'est pas lancé : ne relance pas l'agent pour autant. Ne scelle jamais une relecture ou des phrases qui n'ont pas été écrites par l'agent ;
   - `type: script` : lance la commande donnée dans `message` ;
   - `type: utilisateur` : présente ce qui est à valider en phrases simples, donne le lien du dossier (`dossier`), celui du dessin SVG s'il y en a un, l'`impact` s'il est présent et la commande à taper, puis arrête-toi ;
   - `type: fin` : donne le lien du dossier et résume `sortie/rapport.md` s'il existe. Dis « testé » seulement si le statut le dit ; sinon explique pourquoi, et comment rendre la base de test disponible.
   Si `phrases_sans_essai` est présent, montre ces phrases avec ce qui est à valider : l'application seule les tiendra.
   Si `avertissements` est présent, montre-les à l'utilisateur **avant** de générer : il peut encore changer une décision.
   Si le message parle d'une **réserve**, ne dis jamais « script testé » sans elle : donne le nombre de cas non essayés, et la liste `sans_preuve`, ce qu'aucun cas ne prouve. Propose un cas concret pour chacun.
4. Si `problemes` n'est pas vide, corrige-les avec la skill rendue.
5. **Session neuve.** Si `sceller` ou `enregistrer` rend `pause`, arrête-toi là, même si l'étape suivante est claire : dis en une ou deux phrases où en est le projet et pourquoi c'est le bon moment, puis donne à l'utilisateur les deux lignes à taper, `/clear` (`/new` dans Codex) puis `/modeliser <projet>`. Vérifie avant que tout ce qu'il t'a dit est enregistré : la session neuve ne le saura pas autrement. Ne pose aucune question dans ce message. Depuis `/analyser` ou `/generer`, donne cette commande à la place de `/modeliser`. S'il préfère continuer ici, continue. Après une validation (`type: utilisateur`), donne les mêmes deux lignes pour la suite.
6. Relance `statut` et continue jusqu'à une étape `utilisateur` ou `fin`.

Après chaque étape, dis en une ou deux phrases ce qui a été trouvé et ce qui suit.
