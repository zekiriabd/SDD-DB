# Fiche de réponses : salle de sport

## Consignes de jeu

- Réponds seulement à ce qui est demandé, avec les mots de cette fiche. Ne donne jamais une réponse en avance.
- Une question sans réponse ici : « Je ne sais pas, fais au plus simple. » Accepte alors l'hypothèse proposée.
- Choix techniques : accepte le choix conseillé. Moteur : PostgreSQL. Exports : aucun de plus.

## Cadrage

- On part des documents déposés. Ils sont fictifs : anonymisation confirmée.
- Méthode : Merise. Base relationnelle. Mode complet.

## Réponses

- **M1** : un coach qui vient d'arriver n'anime encore aucun cours. Il est enregistré quand même.
- **M2** : le prix est figé le jour de la souscription : c'est le « prix appliqué » de l'abonnement. Si la formule augmente, les abonnements en cours ne changent pas.
- **M3** : non, un adhérent s'inscrit une seule fois à un cours donné.
- **C1** : 30 personnes au maximum. L'écran est une ancienne maquette.
- Un cours peut n'avoir encore aucun inscrit, et une formule aucun abonnement.
- Un adhérent sans abonnement n'est pas enregistré.
- On ne supprime rien : on garde tout cinq ans.
- Données personnelles : nom, prénom, courriel.
