# Chat simple, chat expert, SDD-DB : résultat de la mesure

1er janvier 2027. Projet fictif `location-materiel`, neuf essais, trois par voie, tous avec `claude-opus-5-6`. Règles fixées avant les essais : [protocole.md](protocole.md).

## Réponse

**Sur ce projet, SDD-DB ne fait pas un meilleur modèle qu'un chat.** Les trois voies rendent un bon modèle, sans erreur grave. Le chat expert dépasse SDD-DB dans les trois essais, d'environ un point sur 18. Avec le chat simple, l'écart est trop petit pour prouver quelque chose.

C'est une indication, pas une preuve : un seul petit projet, trop facile pour bien séparer les voies.

## Notes

| Voie | Note sur 18 | Les trois essais | Après coup, sur 6 | Erreurs graves | Coût du modèle | Durée | Échanges |
|---|---|---|---|---|---|---|---|
| **A, chat simple** | 17,3 | 17,25 ; 17,5 ; 17,25 | 5,8 | 0 | 0,64 $ | 2 min 24 | 2 à 3 |
| **B, chat expert**, méthode de SDD-DB sans le moteur | **17,8** | 17,5 ; 18 ; 18 | 5,8 | 0 | 1,07 $ | 3 min 39 | 2 à 3 |
| **C, SDD-DB** | 16,7 | 16,5 ; 16,25 ; 17,25 | 5,9 | 0 | 1,01 $ | 3 min 14 | 4 |
| C, si l'outil avait dit R4 avant la validation (calcul hors protocole) | 17,0 | 17 ; 16,75 ; 17,25 | | | | | |

Suppositions silencieuses, en moyenne par essai : A 2,5 ; B 0,8 ; C 2,2. SDD-DB promet justement de ne pas en faire.

« Après coup » : l'utilisateur change une règle une fois le modèle rendu. Les trois voies reportent presque tout. C'est là qu'un avantage de SDD-DB était le plus attendu ; il n'apparaît pas sur un projet de cette taille.

Les chats rendent aussi un script SQL, que personne n'a exécuté. SDD-DB s'arrête avant le sien.

## Ce qui explique l'écart

| Point perdu par C | Essais | D'où il vient |
|---|---|---|
| R4, au moins un exemplaire par location | C-1, C-2 | **Banc et outil.** Le moteur sait que la base ne le garantit pas. Il ne le dit que dans le rapport final, après la validation ; le document noté ne le montrait donc pas. La dernière ligne du tableau rend ce demi-point ; elle ne change pas le classement. |
| F6, adresse partagée | C-1, C-2 | **Outil, sans doute, et banc.** À une question presque identique, l'utilisateur simulé a dit « une adresse peut servir à plusieurs locations » au chat expert, et « saisies à chaque location » à SDD-DB. SDD-DB propose une réponse toute faite avec tous ses choix conseillés, que l'utilisateur recopie presque telle quelle. Les correcteurs n'ont pas non plus été réguliers : A-2 a le point entier pour la même structure. |
| M3, client sans location | les trois | **Outil.** Le chat simple fait la même faute trois fois, le chat expert une fois. |
| M2, que garder de l'ancienne base | C-2, C-3 | **Outil.** |

Comparaison sans IA avec la référence : B retrouve toutes les entités et toutes les données dans les trois essais ; A et C-1, C-2 n'ont pas d'entité adresse, et C-3 l'a. L'écart a la même cause que F6 pour C ; A, lui, n'a jamais posé la question.

## Points à améliorer dans SDD-DB

Chacun a été vérifié dans les fichiers des essais ou dans le code, pas seulement dit par un correcteur.

### À corriger d'abord

1. **Dire avant la validation ce que la base ne garantira pas.** Pour une base SQL, l'étape de validation montre les avertissements mais pas la liste « laissé à l'application » (`.sddm/moteur/projet.py`, `_presenter` : elle n'est donnée que pour le NoSQL). L'utilisateur valide donc sans le savoir. Vu dans les trois essais.
2. **« Au moins un » n'est pas tenu par la base.** C-1 et C-2 classent la règle en simple cardinalité : aucune protection n'est prévue. Les six essais de chat l'ont tous protégée par un trigger. Dans C-3, l'outil se contredit : il prévoit le trigger, et sa liste dit en même temps que la base ne le garantit pas.
3. **Un minimum 0 posé en silence.** « Un client peut n'avoir aucune location » est choisi sans le dire, dans les trois essais. Le modèle cite pour preuve la règle « une location est faite par un seul client », qui n'en parle pas, et le moteur l'accepte. C'est une supposition silencieuse, que le contrôle ajouté aujourd'hui ne voit pas.
4. **Mauvais conseil sur le prix.** C-1 et C-2 conseillent de **ne pas** garder le tarif appliqué. L'utilisateur simulé a corrigé ; un vrai utilisateur qui suit le conseil perdrait ses anciens prix. Le chat expert, avec les mêmes fiches, a conseillé l'inverse trois fois sur trois. SDD-DB propose en plus une réponse toute faite, du type « 1 facultatif, 2 à chaque location, 3 non, 4 non » : elle pousse à accepter sans lire.

### Ensuite

5. **Un choix caché dans la reformulation d'une règle.** C-2 décide seul qu'un exemplaire en retard redevient libre à la date prévue. C'est écrit dans `compris` (RG-011), sans question ni hypothèse. Un matériel peut alors être reloué alors qu'il est encore dehors. Vu dans un seul essai, et jugé léger par les correcteurs.
6. **Une table abandonnée sans le dire dans la conversation.** SDD-DB demande pour la colonne `remarque`, mais écarte la table `parametre` seulement dans le dossier, trois fois sur trois. Les six chats l'ont dit ou demandé.
7. **Des questions de peu d'intérêt**, pendant que des points importants passent en silence. C-3 demande si les deux adresses sont distinctes, alors que les règles le disent ; C-1 demande si un numéro est un nombre.

### Détails

8. Le dossier affiche « Base de données : schéma neutre, non précisée » alors que l'utilisateur a choisi PostgreSQL.
9. Corriger une seule ligne du tableau d'hypothèses oblige à tout valider de nouveau (vu dans l'essai mis de côté).

## Ce que SDD-DB a bien fait

- La contradiction sur le téléphone a été montrée avec ses deux passages, et jamais tranchée seule, dans les trois essais.
- La correction après coup a été reportée dans le modèle, les règles, le dictionnaire et les tables.
- Le prix n'est plus un défaut : autant que le chat expert sur ce projet.
- Le garde-fou a refusé l'accord d'un utilisateur simulé, comme il le doit.

## Ce que cette mesure ne dit pas

- **Rien sur un gros projet.** Les notes sont presque au maximum partout : le projet est trop facile.
- Rien sur le script, sa qualité ou son exécution.
- Rien sur la trace des décisions, la reprise après plusieurs jours, l'historique ou le travail à plusieurs. Ce sont les usages où un moteur devrait servir le plus. Ce n'est pas mesuré.
- Correcteurs et candidats sont la même IA. La correction après coup n'était pas notée à l'aveugle. Le banc a été écrit par l'IA qui a corrigé SDD-DB.
- Le chat expert utilise les fiches de SDD-DB. Son bon résultat est donc aussi celui de la méthode ; ce que l'essai ne montre pas, c'est un apport du **moteur** à la qualité du modèle.

## Coût réel

| Poste | Coût |
|---|---|
| Neuf essais et utilisateur simulé | 10,88 $ |
| Premier essai de SDD-DB, mis de côté (2,06 $) et son utilisateur simulé | 2,27 $ |
| Notation | 7,33 $ |
| **Total** | **20,48 $**, hors relecture finale |

Essais et notes détaillées : `C:\evaluation\trois-voies-2027-01-01`.

## Relecture

Fable a relu ce rapport une fois. Ses remarques ont changé la phrase sur l'écart avec le chat expert, la ligne « si l'outil avait dit R4 », la cause de F6, l'ordre des points 4 et 5, et fait ajouter les suppositions silencieuses.

**L'expérience suivante qu'il conseille** : chat expert contre SDD-DB seulement, cinq essais, sur un projet de 30 à 40 entités, jusqu'au script exécuté, puis une correction dans une nouvelle conversation. C'est là que le moteur devrait servir, et ce n'est pas encore montré.
