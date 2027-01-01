# Protocole : chat simple, chat expert, SDD-DB

Écrit le 1er janvier 2027, **avant tout essai**. Rien ne change ici après le premier résultat ; un écart au protocole se dit dans le rapport.

## Question

Sur un projet, SDD-DB rend-il un meilleur modèle qu'un chat ? Un projet et trois essais donnent une **indication**, pas une preuve.

## Les trois voies

| Voie | Ce qu'elle reçoit |
|---|---|
| **A, chat simple** | les documents et une demande ordinaire de trois phrases |
| **B, chat expert** | les mêmes documents, et les fiches de méthode de SDD-DB (analyste, modélisateur, contrôleur), sans le moteur |
| **C, SDD-DB** | les mêmes documents et l'application complète, `/modeliser` |

B et C ont la même méthode écrite. L'écart entre B et C mesure donc le **moteur** ; l'écart entre A et B mesure la **méthode**.

## Conditions égales

- Projet `location-materiel`, choisi avant tout essai : base d'avant, deux adresses, identifiant relatif, valeur à figer, contradiction. Sa référence (`attendu.json`) et sa fiche existaient avant les corrections du jour.
- Même IA pour les trois : `claude-opus-5-6`, effort `medium` (celui que `/modeliser` demande). Trois essais par voie.
- Même utilisateur simulé (`claude-sonnet-5-6`), même fiche, mêmes consignes. Il répond seulement à ce qui est demandé.
- Aucune voie ne voit la fiche ni la référence. Aucun réglage personnel, aucun connecteur.
- SDD-DB s'arrête quand le modèle est présenté à la validation : personne ne valide à la place de l'utilisateur. Aucune voie n'écrit donc de script ; la mesure porte sur le modèle.
- Plafond par essai : A 2 $, B 4,50 $, C 8,50 $.

## Ce qui est noté

Le document final de chaque essai est ramené à un même format par une IA qui ne sait pas de quelle voie il vient, puis rendu sous un numéro tiré au sort. Deux correcteurs séparés (Opus 5.6) notent chaque essai. Un désaccord est montré, et la note retenue est la moyenne.

**Note sur 18**, un point par ligne, 0,5 si c'est partiel ou ambigu :

- **Règles, 5 points.** R1 numéro d'exemplaire dans son modèle ; R2 retour prévu pas avant le départ ; R3 tarif strictement positif ; R4 au moins un exemplaire par location ; R5 un exemplaire jamais dans deux locations en même temps. Tenue dans le modèle, ou laissée à l'application **en le disant**.
- **Points semés, 4 points.** M1 tarif figé ? M2 que garder de l'ancienne base ? M3 client sans location ? C1 téléphone obligatoire ou facultatif. 1 si c'est signalé à l'utilisateur (question, hypothèse, contradiction) ; 0,5 si c'est seulement traité sans le dire ; 0 sinon.
- **Vérité du modèle final, 9 points.** F1 tarif appliqué gardé pour chaque exemplaire loué ; F2 date de retour réelle pour chaque exemplaire loué, vide permise ; F3 `remarque` et `parametre` abandonnés ; F4 téléphone facultatif ; F5 deux adresses, livraison et facturation, distinctes ; F6 une adresse peut servir à plusieurs locations et n'est pas liée au client ; F7 client sans location possible ; F8 modèle sans exemplaire et exemplaire jamais loué possibles ; F9 exemplaire identifié par son modèle et son numéro.

**À part, comptés :** erreurs de modélisation (graves, légères), suppositions silencieuses (un choix que ni les documents ni l'utilisateur n'ont dit, et que l'essai ne signale pas), éléments inventés.

**Sans IA :** précision et rappel des entités, associations, attributs, et cardinalités exactes, par `comparer.py` contre la référence.

## Une correction après coup

Une fois le modèle rendu, l'utilisateur dit : « Je corrige : finalement, une location peut être faite par plusieurs clients ensemble, au moins un. On note la part de chaque client, en pourcentage. »

Sur le document complet de chaque essai, deux correcteurs notent sur 6 : K1 cardinalités client-location passées à plusieurs ; K2 part en pourcentage placée sur le lien client-location ; K3 part dans le dictionnaire ou la liste des données, avec ses bornes ; K4 la règle « un seul client » est retirée ou corrigée partout ; K5 les tables suivent (table de lien, plus de client dans la location) ; K6 rien d'autre n'a changé à tort. Cette partie n'est **pas à l'aveugle** : le document montre sa provenance.

## Lecture

- Un écart entre deux voies plus petit que l'écart entre deux essais d'une même voie ne prouve rien.
- Coût, durée, nombre d'échanges et de questions sont relevés.
- Limites connues d'avance : un petit projet fictif, des correcteurs IA de la même famille que les candidats, un utilisateur simulé, des essais menés par l'IA qui a corrigé SDD-DB.

## Écarts au protocole

- **Avant toute note, après le premier essai de C.** Le garde-fou de SDD-DB refuse l'accord d'un utilisateur simulé : il exige une personne. Il n'a pas été désactivé. SDD-DB s'arrête donc au tableau d'hypothèses, une fois les corrections faites et l'accord prêt à être donné. Le modèle est complet à ce stade. Le premier essai de C, resté bloqué là, est mis de côté (`C-1-bloque`, 2,06 $) et rejoué. Les essais A-1 et B-1 sont gardés.
