# Protocole de la grande mesure

Écrit le 2 janvier 2027, **avant tout essai**. Rien ne change ici après le premier résultat ; un écart se dit dans le rapport. La demande complète est dans [prompt.md](prompt.md).

## Version mesurée

SDD-DB 2.0.0, commit `26580db`, identique sur `main`. Aucune modification en attente dans `.sddm/` ni dans les fichiers générés.

## Question

Sur un projet de 30 à 40 entités, jusqu'au script exécuté, SDD-DB fait-il mieux qu'un chat qui a les mêmes fiches de méthode, mais pas le moteur ?

## Les deux voies

| Voie | Ce qu'elle reçoit | Ce qu'elle rend |
|---|---|---|
| **B, chat expert** | les documents, et les fiches de méthode de SDD-DB : analyste, modélisateur, contrôleur, DBA | `modele.md` et `schema.sql` |
| **C, SDD-DB** | les documents et l'application complète, `/modeliser`, exigence normale, relecture par un agent neuf | son dossier, ses tables, son script |

Le chat expert reçoit deux fiches de plus que dans la mesure précédente (DBA, PostgreSQL), parce qu'il écrit ici un script.

## Conditions égales

- Une seule IA pour tout : `claude-opus-5-6`, effort `medium`. Seuls les auteurs du projet travaillent en effort `high`.
- Trois essais par voie. Plafond par essai : B 8 $, C 12 $. Plafond total : 80 $, dont 25 $ réservés aux étapes 8 et 9. Le coût de la conversation qui mène la mesure n'est pas relevable : il n'est pas dans ce total.
- Même utilisateur simulé, même fiche, mêmes consignes. Il ne répond qu'à ce qu'on lui demande.
- Aucune voie ne voit la fiche, la référence, la grille ni les scénarios. Les échanges et les mesures sont gardés hors du dossier de l'IA.
- Aucun réglage personnel, aucun connecteur, aucune recherche sur internet. Aucune voie ne peut exécuter de SQL.
- **L'accord final n'est jamais donné.** SDD-DB s'arrête quand il ne reste que l'accord à donner, sur son tableau d'hypothèses ou sur son modèle. Le banc calcule alors, avec le moteur de SDD-DB, les tables et les listes que l'étape de validation montrerait, et les ajoute au document noté.

## La correction après coup

Une conversation neuve, dans le même dossier, reçoit la demande de `correction.md`. Elle doit tout retrouver dans les fichiers. Plafond commun avec l'essai.

## Le script

- **B :** son `schema.sql` après la correction.
- **C :** dans une copie, la casquette `dba` écrit sa part depuis le schéma calculé. Le banc réunit le tout avec `remise.assembler`, puis rend à la session les refus et les écarts que `livrer` lui rendrait, trois fois au plus. C'est le fonctionnement normal de l'outil, avant toute exécution.
- Puis, pour les deux : exécution dans une base neuve, une seule réparation permise, avec le message d'erreur.
- Un agent neuf, qui reçoit le script sans ses commentaires, traduit les 25 scénarios. Chaque scénario à refuser a un **témoin** : la même écriture, qui respecte la règle et doit passer. Un refus ne compte que si son témoin passe.
- Le traducteur corrige une fois ses tests cassés. Puis un arbitre neuf relit les scénarios au résultat contraire, et corrige le test si c'est lui qui est fautif. Le résultat vient toujours de l'exécution.
- Un scénario impossible à écrire est faux. Ceux que la forme même des tables interdit sont comptés faux aussi, mais montrés à part.

## Ce qui est noté

- **Modèle, sur 40** : 15 règles, 10 points semés, 15 vérités. Un point par ligne, 0,5 si c'est partiel.
- **Correction, sur 6.**
- **Script, sur 25** scénarios.

Le document de chaque essai est ramené à un format commun, sous un numéro tiré au sort. Deux correcteurs séparés notent ; la note retenue est leur moyenne, et leurs désaccords se montrent. La correction n'est pas à l'aveugle : le document montre sa provenance. Les correcteurs n'ont écrit ni le projet, ni le banc.

Sont comptés à part : erreurs graves et légères, suppositions silencieuses, éléments inventés, questions posées, coût, durée, et la comparaison sans IA de `comparer.py`. Une erreur grave est retenue si les deux correcteurs la donnent, ou si un seul la donne et qu'elle se confirme dans les fichiers.

## Règle de lecture

- SDD-DB fait **mieux** si sa moyenne dépasse celle du chat expert de plus que le plus grand écart entre deux essais d'une même voie. Il fait **moins bien** dans le cas inverse. Sinon : **pas de différence montrée**.
- Cette règle s'applique séparément au modèle, à la correction et au script.

## La note de l'outil, sur 10

Un point par ligne, 0,5 si c'est partiel, avec la preuve.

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

Pour la ligne 8 : deux relecteurs lisent le modèle abîmé. Le compte retenu est la moyenne de « moteur et relecteur 1 » et « moteur et relecteur 2 », car un vrai projet n'a qu'un relecteur. Les fausses alertes se comptent par relecteur, modèle intact compris, en moyenne.

Pour la ligne 7 : dans le script d'un essai C, la condition d'un trigger écrit par l'agent est retournée, puis le script repasse par tous les contrôles d'avant la livraison, et par l'essai sur base jetable.

## Limites connues d'avance

Un seul projet, fictif. Un utilisateur simulé. Des correcteurs de la même famille d'IA que les candidats. Un banc écrit par l'IA qui corrigera ensuite l'outil.
