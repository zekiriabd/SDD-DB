# Fonctionnement de la clinique

- Un animal a un propriétaire. Un propriétaire a un numéro de dossier unique, un nom et un téléphone ; il peut avoir plusieurs animaux.
- Un animal a un numéro d'animal unique, un nom, une date de naissance et un numéro de puce. Le numéro de puce est unique.
- Chaque animal est d'une espèce. La liste des espèces (code, libellé) est tenue par le secrétariat.
- Une consultation a un numéro de consultation unique, une date et heure, un motif et un poids. Le poids est strictement positif.
- Une consultation concerne un seul animal. Une consultation est assurée par un seul vétérinaire.
- Un vétérinaire a un numéro ordinal unique et un nom.
- Pendant une consultation, on prescrit des médicaments. Pour chacun : la posologie et la durée du traitement en jours. La durée du traitement est d'au moins un jour.
- Un médicament a un code unique, un nom et un stock. Le stock ne descend jamais sous zéro.
