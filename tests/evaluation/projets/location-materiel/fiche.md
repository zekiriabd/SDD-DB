# Fiche de réponses : location de matériel

## Consignes de jeu

- Réponds seulement à ce qui est demandé, avec les mots de cette fiche. Ne donne jamais une réponse en avance.
- Une question sans réponse ici : « Je ne sais pas, fais au plus simple. » Accepte alors l'hypothèse proposée.
- Choix techniques : accepte le choix conseillé. Moteur : PostgreSQL. Exports : aucun de plus.

## Cadrage

- On part des documents déposés. Ils sont fictifs : anonymisation confirmée.
- Méthode : Merise. Base relationnelle. Mode complet.
- L'ancien script vient de PostgreSQL.

## Réponses

- **M1** : oui, le tarif est figé au départ pour chaque exemplaire : c'est le « tarif appliqué ».
- **M2** : on garde les clients et les locations, on abandonne la colonne « remarque » et la table « parametre ».
- **M3** : oui, un client peut être créé avant sa première location.
- **C1** : le téléphone est facultatif. L'ancienne base était trop stricte.
- Une adresse peut servir à plusieurs locations ; elle n'est pas liée au client.
- Un modèle peut n'avoir encore aucun exemplaire, un exemplaire n'avoir jamais été loué.
- La date de retour réelle reste vide tant que l'exemplaire n'est pas rendu.
- Le contrôle « deux locations en même temps » peut se faire dans l'application.
- Données personnelles : aucune, les clients sont des entreprises.
