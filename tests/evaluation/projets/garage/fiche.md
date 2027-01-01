# Fiche de réponses : garage

## Consignes de jeu

- Réponds seulement à ce qui est demandé, avec les mots de cette fiche. Ne donne jamais une réponse en avance.
- Une question sans réponse ici : « Je ne sais pas, fais au plus simple. » Accepte alors l'hypothèse proposée.
- Choix techniques : accepte le choix conseillé. Moteur : PostgreSQL. Exports : aucun de plus.

## Cadrage

- On part des documents déposés. Ils sont fictifs : anonymisation confirmée.
- Méthode : Merise. Base relationnelle. Mode complet.

## Réponses

- **M1** : « ouverte », puis « en cours », puis « terminée ». Une intervention ouverte ou en cours peut devenir « annulée ». Rien d'autre.
- **M2** : la plaque peut changer. Le numéro de châssis, lui, ne change jamais : c'est l'identifiant.
- **M3** : on ne supprime pas un client qui a des véhicules.
- **C1** : plusieurs mécaniciens peuvent travailler sur une intervention, au moins un. Le règlement est trop vieux.
- Un client est enregistré avec au moins un véhicule. Un véhicule peut n'avoir aucune intervention.
- Une intervention peut n'utiliser aucune pièce. Un mécanicien peut n'avoir encore rien fait.
- La même pièce n'apparaît qu'une fois par intervention : on augmente la quantité.
- Données personnelles : nom et téléphone du client.
