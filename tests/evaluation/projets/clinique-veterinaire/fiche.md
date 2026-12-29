# Fiche de réponses : clinique vétérinaire

## Consignes de jeu

- Réponds seulement à ce qui est demandé, avec les mots de cette fiche. Ne donne jamais une réponse en avance.
- Une question sans réponse ici : « Je ne sais pas, fais au plus simple. » Accepte alors l'hypothèse proposée.
- Choix techniques : accepte le choix conseillé. Moteur : PostgreSQL. Exports : aucun de plus.

## Cadrage

- On part des documents déposés. Ils sont fictifs : anonymisation confirmée.
- Méthode : Merise. Base relationnelle. Mode complet.

## Réponses

- **M1** : la puce est facultative : un chaton n'en a pas encore. Quand elle existe, elle est unique.
- **M2** : le stock diminue à la main, le soir. La base vérifie seulement qu'il ne passe pas sous zéro.
- **M3** : on garde tout, sans marquer le décès : hors périmètre pour l'instant.
- **C1** : un animal peut avoir plusieurs propriétaires, au moins un. L'ordonnance a raison.
- Un propriétaire est enregistré avec au moins un animal.
- Un animal peut n'avoir encore aucune consultation, un vétérinaire non plus.
- Un même médicament est prescrit une seule fois par consultation.
- Une consultation peut se terminer sans médicament.
- Données personnelles : nom et téléphone du propriétaire.
