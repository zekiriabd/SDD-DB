# Évaluation des skills

Les autres tests vérifient le moteur. Ceux-ci servent à mesurer le travail de l'IA : extraction, questions, modèle.

**État : la qualité des skills n'est pas encore mesurée.** L'outil est prêt et testé, sur des modèles volontairement faussés. Aucun parcours n'est encore allé jusqu'au modèle. Note ici la date, le modèle d'IA et les résultats.

| Date | Projet | IA | Coût | Questions | Arrêt |
|---|---|---|---|---|---|
| 29/12/2026 | `garage` | claude-opus-5 | 8,08 USD, 17 min | 17 | budget épuisé aux questions métier |
| 29/12/2026 | `garage`, enregistrement par lot | claude-opus-5 | 15,15 USD, 31 min | 37 | budget épuisé aux questions métier, après la seconde relecture |
| 29/12/2026 | `garage`, fichiers écrits par le lot seulement | claude-opus-5 | 15,03 USD, 43 min | 38 | budget épuisé à la relecture des réponses, questions métier closes |
| 29/12/2026 | `garage`, sessions courtes | claude-opus-5 | au moins 5,86 USD | 13, dont 9 répondues | interrompu : le dossier de l'essai a été supprimé en cours de route |

Le premier essai n'a pas eu le même budget que les autres : il ne se compare pas. Cause mesurée au second : la conversation passe de 48 000 à 331 000 jetons, dont 302 000 caractères de fichiers du modèle recopiés par le harness après chaque écriture du moteur. Depuis, l'agent n'écrit plus ces fichiers lui-même (`modele/lot.json`).

Au troisième, plus rien n'est recopié et la conversation s'arrête à 209 000 jetons. Le parcours va une étape plus loin pour le même prix, sans atteindre le modèle. Le coût vient maintenant surtout de la conversation relue à chaque appel : 95 appels, 135 000 jetons relus en moyenne. Cet essai a été interrompu puis repris : environ 4,81 USD de son coût sont estimés. Son code date d'avant les dernières corrections du lot et des hypothèses.

Le quatrième s'est arrêté trop tôt pour conclure sur les sessions courtes. L'IA s'est bien arrêtée à la première pause, puis a repris dans une session neuve. Au même point, 9 réponses : 3,35 millions de jetons relus contre 3,67 au troisième, soit 9 % de moins, avec 46 appels au lieu de 40. Le gain attendu se situe après ce point, et reste à mesurer.

`python tests/evaluation/jouer.py garage <dossier neuf> --essais 1 --budget 15` joue un parcours seul, avec un utilisateur simulé. **Il dépense de l'argent.**

**Grande mesure** (`grande-mesure/`, 2 janvier 2027) : interrompue pendant les premiers essais, trop longue et trop chère. Elle n'a donné aucun résultat. Son banc est gardé pour la reprendre.

## Ce qu'il y a

| Projet | Ce qu'il éprouve |
|---|---|
| `salle-de-sport` | cas simple, prix à figer, association avec une date |
| `garage` | association avec attributs, cycle de vie, verrou |
| `festival` | lien d'un élément vers lui-même, identifiant relatif, deux liens entre les mêmes entités |
| `clinique-veterinaire` | plusieurs à plusieurs contre l'écrit, table de référence, unicité facultative |
| `location-materiel` | base legacy, deux adresses pour une location, identifiant technique |

Tout est fictif. Chaque projet contient :

- `entrees/` : les seuls fichiers donnés à l'agent évalué ;
- `attendu.json` : le modèle attendu, les règles, et ce qui a été semé (`semes` : manques et contradictions ; `deja_dit` : réponses déjà écrites, qu'il est inutile de demander) ;
- `fiche.md` : les réponses de l'utilisateur simulé. **L'agent évalué ne doit jamais la voir.**

## Jouer un projet trois fois

Les résultats varient d'une exécution à l'autre : un seul essai ne prouve rien.

1. Lance `python bootstrap.py`, pour que les skills copiées soient à jour, puis prépare trois copies de l'application, sans les tests ni les réponses, dans un dossier neuf **hors** de celui-ci :

   ```
   python tests/evaluation/evaluer.py preparer garage C:/evaluation/garage-2026-01-15
   ```

2. Ouvre une session **neuve** dans `essai-1`, puis lance `/modeliser garage`.
3. Tiens le rôle de l'utilisateur avec `fiche.md`, ouverte ailleurs : réponds seulement à ce qui est demandé, avec les mots de la fiche. Si une autre IA joue ce rôle, donne-lui la fiche dans une session séparée, et recopie questions et réponses à la main.
4. Les validations se font dans ton terminal, comme pour un vrai projet. Arrête-toi quand le modèle est validé (étape `valider-mcd` franchie) : la suite relève du moteur, déjà testé.
5. Recommence dans `essai-2` et `essai-3`, chaque fois avec une session neuve, la même version de l'IA et les mêmes réponses.
6. Mesure :

   ```
   python tests/evaluation/evaluer.py mesurer garage C:/evaluation/garage-2026-01-15
   ```

Pour juger un changement de consigne : joue la série avant, puis après, avec la même IA. Un écart plus petit que celui entre deux essais d'une même série ne prouve rien.

## Lire les mesures

| Mesure | Sens |
|---|---|
| précision | part de ce qui a été produit qui est attendue ; elle baisse quand l'IA invente |
| rappel | part de ce qui est attendu qui a été produite ; il baisse quand l'IA oublie |
| `cardinalites_exactes` | pattes justes, minimum **et** maximum, parmi les associations retrouvées |
| `cardinalites_rappel` | pattes justes parmi toutes celles attendues |
| `identifiants_exacts` | même nature, mêmes attributs, même rattachement |
| `regles_couvertes` | règle citée, et contrainte juste quand la base doit la vérifier |
| `manques_devenus_question`, `contradictions_devenus_question` | part de ce qui a été semé qui est devenu une question |
| `questions_inutiles` | nombre de questions déjà répondues dans les documents, ou posées deux fois |

« Sans objet » veut dire qu'il n'y avait rien à mesurer.

## Limites à connaître

- Les noms se comparent par égalité ou par synonyme. Un bon mot absent de la liste compte comme une erreur : lis les détails, puis complète `synonymes` dans `attendu.json` et mesure de nouveau **tous** les essais.
- Un modèle équivalent mais dessiné autrement (une ligne de commande en entité au lieu d'une association) baisse les chiffres. Les détails le montrent ; à une personne de juger.
- Une question se reconnaît à ses mots. Celles que l'outil ne sait pas classer sont dans « questions a relire ».
- Une règle sans contrainte est comptée dès qu'elle est citée : l'outil ne juge pas sa reformulation.
- Rien ne mesure ici la clarté des phrases ni le confort de l'échange.

## Ajouter un projet

Copie un dossier, puis lance `python -m pytest tests/evaluation -q` : les tests vérifient que les citations existent, que chaque attribut attendu vient d'un document ou de la fiche, et que le modèle attendu donne un schéma.
