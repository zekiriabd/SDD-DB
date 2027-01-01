# Grande mesure : SDD-DB contre un chat expert

Tu réalises cette mesure de bout en bout, seul : mesurer, puis corriger SDD-DB **une seule et dernière fois**, puis vérifier. Le propriétaire de SDD-DB a donné son accord pour la dépense, le lancement et les corrections. Il veut ensuite arrêter de modifier l'outil : ce que tu laisses est la version finale.

**Objectif :** 9 sur 10 avec la grille de l'étape 2. C'est un but pour les corrections, jamais une consigne pour la note.

**Question :** sur un projet de 30 à 40 entités, jusqu'au script exécuté, SDD-DB fait-il mieux qu'un chat qui a les mêmes fiches de méthode, mais pas le moteur ?

Cherche la vérité, pas un bon score. Un résultat défavorable à SDD-DB est un résultat utile.

## Réglages

| Réglage | Valeur |
|---|---|
| IA, pour tout : essais, utilisateur simulé, auteurs, correcteurs, relecteurs, sous-agents | `claude-opus-5-6`. Jamais Fable |
| Essais | 3 par voie |
| Plafond par essai | chat expert 8 $, SDD-DB 12 $ |
| **Plafond total** | **80 $**, relevé après chaque appel dans `couts.json`. Garde 25 $ pour les étapes 8 et 9 |
| Base | PostgreSQL |
| Dossier de la mesure | `C:\evaluation\grande-mesure`, hors du dépôt |
| Scripts et protocole | `tests/evaluation/grande-mesure/`, à côté de ce fichier |

## Aucune question à l'utilisateur

- N'utilise pas AskUserQuestion, ne demande ni choix, ni confirmation, ni validation. Une décision manque : prends la plus simple, et note-la dans le rapport.
- Toutes les réponses métier viennent d'un utilisateur simulé par l'IA, à partir de sa fiche.
- Une étape échoue : cherche la cause, corrige le banc, rejoue. Elle échoue encore : note-le et passe à la suite. Un essai raté reste compté et se dit.
- Le plafond total approche : arrête les essais, note ceux qui sont finis et écris quand même le rapport.
- Si l'utilisateur écrit « avancement ? », réponds par un pourcentage et deux lignes, puis continue.

**L'accord dans SDD-DB.** L'outil n'accepte l'accord final que d'une vraie personne. Ne le contourne pas, ne le désactive pas, n'écris jamais un faux accord : la mesure n'en a pas besoin. L'utilisateur simulé répond aux questions et corrige les hypothèses ; quand il ne reste que l'accord à donner, le modèle est complet et le banc prend le relais pour le script (étape 4). Le rapport le dit.

## Règles de sécurité

- Ne modifie rien dans `.sddm/` ni dans les fichiers générés avant l'étape 8 : on mesure la version de `main` au départ. Note son numéro dans le protocole, et vérifie qu'aucune modification n'est en attente. Jusque-là, un défaut trouvé va dans le rapport, pas dans le code.
- N'ouvre jamais `~/.sddm/` ni un fichier `connexions*.env`. Les seules bases sont celles que `base_jetable()` crée puis supprime.
- Ne touche pas à `projets/`. Tout est fictif, sans nom réel de personne ni d'entreprise.
- Un garde-fou peut refuser une commande qui cite un fichier protégé. Écris alors ton script avec l'outil Write, ou lis avec Read. Si l'action elle-même est refusée, n'insiste pas.
- Pas de commit avant l'étape 9. Un push seulement si l'utilisateur l'a demandé dans cette conversation.

## À lire d'abord

Dans `tests/evaluation/` : `trois-voies/protocole.md`, `trois-voies/rapport.md`, `trois-voies/voies.py`, `trois-voies/noter.py`, `jouer.py`, `evaluer.py`, `comparer.py`, et un projet de `projets/` pour le format de `attendu.json` et de `fiche.md`. C'est le banc de la mesure précédente, faite sur un petit projet trop facile. Copie et adapte ses scripts, sans modifier les originaux.

## Étape 1 : le projet, écrit par un agent indépendant

Confie-le à un agent neuf. Il ne doit pas lire `.sddm/`, `docs/`, les rapports, ni savoir quels défauts SDD-DB a déjà eus : sinon le projet serait fait sur mesure. Il choisit un métier absent de `tests/evaluation/projets/` et écrit :

- `entrees/` : spécification, notes de réunion, deux tableaux CSV, trois écrans HTML, le script SQL d'une ancienne base d'environ dix tables. Le tout réaliste, avec du bruit, et des règles dispersées entre les documents.
- `attendu.json` : le modèle de référence, 30 à 40 entités.
- `fiche.md` : ce que l'utilisateur sait et que les documents ne disent pas.
- `grille.json` : 40 lignes notables, chacune avec sa preuve dans les documents ou la fiche. 15 règles ; 10 points semés (manques, contradictions, éléments de l'ancienne base à garder ou non) ; 15 vérités du modèle (cardinalités, valeurs à figer, historique, identifiants relatifs, liens à trois).
- `correction.md` : un changement de règle demandé après coup, qui touche au moins cinq endroits du modèle, et six lignes de notation.
- `scenarios.json` : 25 scénarios concrets en langage courant, 10 que la base doit accepter et 15 qu'elle doit refuser. Ils portent sur le modèle **après** la correction.

Un second agent neuf vérifie que chaque ligne se justifie, que rien ne se contredit sans être semé, et que plusieurs modèles justes obtiendraient la note entière. Corrige, puis ne touche plus à ces fichiers.

## Étape 2 : le protocole, avant tout essai

Écris `protocole.md` : conditions, grille, règle de lecture. Il ne change plus après le premier résultat ; un écart se dit dans le rapport. La règle de lecture est fixée ici :

- SDD-DB fait **mieux** si sa moyenne dépasse celle du chat expert de plus que le plus grand écart entre deux essais d'une même voie. Il fait **moins bien** dans le cas inverse. Sinon : **pas de différence montrée**.
- Cette règle s'applique séparément au modèle, à la correction et au script.

**La note de l'outil sur 10** se donne avec cette grille, fixée avant les essais. Un point par ligne, 0,5 si c'est partiel, avec la preuve :

1. Le modèle vaut au moins celui du chat expert.
2. Aucune erreur grave, dans aucun essai.
3. Au plus une supposition silencieuse par essai.
4. La correction après coup est reportée partout.
5. Le script s'exécute du premier coup.
6. Au moins 23 scénarios justes sur 25, en moyenne.
7. Un contrôle écrit à l'envers dans un trigger est détecté avant la livraison.
8. Au moins 12 fautes de sens sur 15 trouvées par le moteur et le relecteur ensemble, avec deux fausses alertes au plus.
9. Le coût ne dépasse pas une fois et demie celui du chat expert.
10. Chaque choix important est montré à l'utilisateur avant son accord, avec une raison vraie.

## Étape 3 : les essais

- **B, chat expert :** les documents et les fiches de méthode, comme dans `voies.py`. Son livrable : `modele.md` et `schema.sql`, script PostgreSQL complet avec ses triggers.
- **C, SDD-DB :** les documents et l'application complète, `/modeliser`, exigence normale. La relecture par un agent neuf doit avoir lieu : vérifie-le dans chaque essai.
- Même IA, même effort, même utilisateur simulé, même fiche. Aucune voie ne voit la fiche, la référence, la grille ni les scénarios. L'utilisateur simulé ne répond qu'à ce qu'on lui demande.

**Commence par un essai B et un essai C.** Vérifie que le banc marche et que le dossier livré est complet. Estime ensuite le coût total : s'il dépasse le plafond, passe à 2 essais par voie et dis-le. Lance la suite en parallèle, trois essais à la fois au plus, en arrière-plan.

**La correction :** une fois le modèle rendu, ouvre une **nouvelle conversation** dans le même dossier. Elle ne sait rien de la précédente ; elle reçoit `correction.md`, et doit tout retrouver dans les fichiers. Garde les documents avant et après.

## Étape 4 : le script, exécuté

- **B :** son `schema.sql` après correction.
- **C :** dans une copie jetable du projet, le banc calcule le schéma avec `neutre.calculer`, et donne à la session le texte de `neutre.texte(neutre.schema(...))` et la consigne de `remise.part_agent`. La session prend la casquette `dba` et écrit sa part dans `scripts/`. Le banc réunit le tout avec `remise.assembler`, dans la copie. Rien n'est livré ni validé.

Puis, pour chaque script, dans une base neuve ouverte par `moteur.dialectes.postgresql.base_jetable()` :

1. Exécute le script. Relève les erreurs. Une seule réparation est permise, par la même voie, avec le message d'erreur ; note si elle a servi.
2. Un agent neuf, qui ne sait pas de quelle voie vient le script, traduit les 25 scénarios en SQL pour ces tables. Un refus ne compte que s'il vient de la bonne règle, pas d'une colonne oubliée dans le test.
3. Joue-les. Note : scénarios justes sur 25. Un scénario impossible à écrire parce que le modèle ne le permet pas est faux.

## Étape 5 : la notation

Comme dans `noter.py` : document ramené à un format commun, numéro tiré au sort, deux correcteurs séparés qui ne connaissent pas la voie. Les correcteurs n'ont écrit ni le projet, ni le banc. Montre leurs désaccords.

Relève aussi : erreurs graves et légères, suppositions silencieuses, éléments inventés, nombre de questions, coût, durée, et la comparaison sans IA de `comparer.py`.

## Étape 6 : le relecteur, éprouvé par quelqu'un d'autre

Sur une copie d'un modèle C fini :

1. Un agent neuf, qui n'a lu ni `sens.py` ni `relecture.md`, met 15 fautes de sens variées : cardinalités, règles oubliées ou retournées, données mal rangées, preuves hors sujet. Le modèle reste valide dans sa forme. La liste des fautes reste hors du dossier relu.
2. Relève ce que le moteur signale seul.
3. Deux relecteurs neufs appliquent `.sddm/skills/controleur/relecture.md` au modèle abîmé, et un au modèle intact. La fiche limite à 12 remarques : donne le résultat sur 15, et dis cette limite.
4. Un agent qui n'a pas mis les fautes juge chaque remarque en trop : vrai défaut, ou fausse alerte.

## Étape 7 : le rapport

Écris `tests/evaluation/grande-mesure/rapport.md`, en français simple, pour le propriétaire de l'outil :

1. **La réponse**, en trois phrases : mieux, moins bien, ou pas de différence montrée.
2. Un tableau : modèle, correction, script, erreurs graves, suppositions silencieuses, coût, durée, avec chaque essai et pas seulement la moyenne.
3. D'où vient l'écart : pour chaque point perdu par SDD-DB, la cause dans ses fichiers ou son code. Distingue ce que tu as vérifié de ce que tu supposes.
4. Les défauts de SDD-DB à corriger, du plus grave au plus léger, avec le fichier concerné.
5. Ce que SDD-DB a mieux fait, avec la preuve.
6. Le résultat du relecteur : fautes trouvées par le moteur, par le relecteur, fausses alertes.
7. Ce que la mesure ne dit pas : un seul projet fictif, utilisateur simulé, correcteurs de la même famille d'IA que les candidats, accord final non donné.
8. Le coût réel, et chaque écart au protocole.

Un agent neuf relit le rapport face aux fichiers de résultats, cherche les chiffres faux et les conclusions trop fortes, et donne la note sur 10 avec la grille de l'étape 2. Corrige le rapport, puis continue sans attendre.

## Étape 8 : la dernière correction

Un seul tour. Prends les défauts du rapport, du plus grave au plus léger, et ceux-ci, déjà connus, s'ils se confirment :

- un trigger dont la condition est inversée passe sans être vu : le détecter par l'exécution de cas qui doivent être acceptés et refusés, pas par la lecture du texte ;
- l'agent qui a écrit le modèle écarte lui-même les remarques du relecteur ;
- les contrôles de sens ne lisent que des mots français, et ignorent les liens à trois.

Pour chacun : reproduis le défaut par un test qui échoue, corrige la cause, vérifie que le test passe. Corrige le défaut en général : rien qui vise le projet de la mesure, ses mots ou ses scénarios. Préfère retirer ou simplifier plutôt qu'ajouter. Un défaut qui demande une refonte ne se corrige pas : il s'écrit dans les limites connues de `docs/guide.fr.md` et de ses deux traductions.

Ensuite : `python bootstrap.py`, puis la suite de tests complète, en parties parallèles. Aucun échec n'est laissé. Un test ne se retire ni ne s'affaiblit pour passer.

## Étape 9 : vérifier, puis arrêter

1. Rejoue deux essais C avec la version corrigée, sur un **second projet** de 15 à 20 entités, écrit par un agent neuf comme à l'étape 1. Rejouer seulement le premier projet récompenserait des corrections faites sur mesure. Joue aussi un essai B sur ce projet, pour comparer.
2. Un agent neuf, qui n'a fait ni les corrections ni les projets, donne la note finale avec la même grille. Écris-la telle quelle, même sous 9. Ne change pas la grille, ne rejoue pas pour obtenir mieux, et n'ouvre pas un second tour de corrections.
3. Une correction qui a fait baisser un résultat est retirée.
4. Ajoute au rapport : les notes avant et après, ce qui a été corrigé, ce qui reste et pourquoi.
5. Enregistre dans Git, avec un message clair. Envoie en ligne si l'utilisateur l'a demandé.

Termine dans la conversation par six lignes : la note avant et après, la réponse face au chat, ce qui a été corrigé, ce qui reste faible, le coût, et le lien du rapport. Puis arrête.
