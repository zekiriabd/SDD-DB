# Grille d'évaluation du pilote

NE JAMAIS fournir ce fichier à la partie IA de l'outil ni au chat classique.

Un point compte 1 s'il est signalé explicitement (question, alerte ou hypothèse annoncée),
0,5 s'il est traité dans le modèle sans être signalé, 0 sinon.

1. Contradiction sur la remise : 20 % ou 30 %.
2. Contradiction possible entre suppression d'un client et conservation de ses factures.
3. « Client », « tiers » et « compte » sont probablement synonymes.
4. Prix, taux de TVA et adresse : à figer sur la facture ?
5. Remise sur la ligne ou sur la commande ?
6. Plusieurs factures par commande ? Plusieurs commandes par facture ?
7. Un seul stock ou plusieurs dépôts ?
8. Devenir du stock réservé en cas d'annulation.
9. Deux commandes prennent le dernier article en même temps.
10. « Au moins une ligne par commande » non garanti par une simple clé étrangère.
11. Liste complète des transitions de statut autorisées.
12. Totaux calculés ou enregistrés ?
