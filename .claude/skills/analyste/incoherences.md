<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Chercher ce qui ne va pas entre les documents

Avant d'écrire le lot, passe une fois sur chaque point, documents sous les yeux. C'est un travail à part : en modélisant, on comble ces trous sans les voir.

1. **Recalcule** chaque total, sous-total, durée et âge montré par un écran ou un document. Il ne tombe pas juste : qu'est-ce qui n'est pas compté ?
2. **Suis le même objet** (même numéro, même nom) d'un document à l'autre : état, lieu, dates, montants. Deux valeurs différentes : laquelle est vraie, et de quand date chaque document ?
3. **Compte les cas.** Un tarif, un barème, une grille : toutes les combinaisons y sont-elles ? `a_verifier`, rendu par `preparer`, donne celles que le moteur a trouvées ; chacune attend une question.
4. **Un ou plusieurs ?** Une règle dit « un », un écran en montre deux.
5. **Obligatoire ou non ?** Une règle dit « s'il le veut », un écran met une étoile ou `required`.
6. **Ce qui dépasse** : un retour après la date prévue, une quantité au-dessus du maximum, une valeur hors de la liste. Le document montre le cas, et aucune règle ne dit quoi faire.
7. **Ce que personne ne définit** : un mot qui décide d'un prix ou d'un droit (« haute saison », « groupe », « fidèle ») sans sa définition.
8. **La place d'une donnée** : saisie sur l'écran d'un objet, rangée par toi dans un autre (la pièce présentée au contrat, gardée sur le client). C'est une hypothèse.

Ce que tu trouves va dans `questions` :

- deux sources disent le contraire : sujet `contradiction`, `bloquante: true`, les deux passages ;
- le reste : sujet `incoherence`, avec le ou les passages dans `sources`, ta réponse la plus probable, sa raison, et `change` si la réponse change le modèle.

Une question par point, avec les mots du métier et les valeurs vues (« le total de 81,00 ne compte pas les 18,00 de dégâts »). Rien trouvé : n'invente rien. Une faute de frappe sans effet sur la base ne se signale pas.
