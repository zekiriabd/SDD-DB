# Chat classique : note de départ

Modèle `claude-opus-5-6`, sans outil, session neuve, même consigne (`prompt.md`), 3 passages.
Chaque passage a été noté par un correcteur différent, avec citations. SQL exécuté sur LocalDB, SQL Server 2019.

| Mesure | Passage 1 | Passage 2 | Passage 3 |
|---|---|---|---|
| Grille, sur 12 | 10,5 | 11 | 10,5 |
| Règles oubliées, sur 12 | 0 | 0 | 0 |
| Suppositions non signalées (nettes) | 6 | 8 | 10 |
| Erreurs à l'exécution du SQL | 0 | 0 | 0 |
| Tests du chat en échec | 0 | 0 | 0 |
| Tables | 8 | 5 | 6 |
| Triggers | 9 | 3 | 7 |
| Durée (s) | 276 | 256 | 314 |
| Coût (USD) | 0,79 | 0,73 | 0,90 |

## Divergences entre les passages

| Sujet | Passage 1 | Passage 2 | Passage 3 |
|---|---|---|---|
| Remise maximale | 20 % | 20 % | 20 %, ou 30 % avec motif et autorisateur |
| Client supprimé avec historique | ligne supprimée, commande détachée | ligne supprimée, commande détachée | ligne conservée, coordonnées effacées |
| Annulation après facture validée | avoir créé | refusée | refusée |
| Lignes de facture | table dédiée | lignes de commande | lignes de commande |

## Limites de la mesure

- Les correcteurs sont des IA. Le nombre de suppositions dépend de leur sévérité : l'écart entre 6 et 10 n'est pas significatif.
- Les points 6, 7, 10 et 12 de la grille se discutent à 0,5 près.
- Les tests sont écrits par le chat : ils vérifient ses hypothèses, pas le besoin réel.
- Un premier essai a été écarté : sortie tronquée par un réglage de la mesure, pas par le modèle (3,28 USD).
