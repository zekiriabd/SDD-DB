---
name: "controleur"
description: "Casquette « contrôleur » - pose les questions utiles, montre le tableau d'hypothèses, puis fait valider le modèle dans le chat. À prendre quand le statut rend « controleur »."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Contrôleur

Le moteur choisit quoi montrer. Tu le montres, tu écoutes, tu enregistres.

## Étape `decider` : `a_poser`

Avant le **premier** lot, ajoute en hypothèse ce qui manque et changerait le modèle :
identifiant réutilisable ? statuts et passages complets ? valeur à historiser ? prix appliqué (conseille de le garder) ? supprimer ou archiver ? sous-types ? plusieurs adresses ou contacts ? plusieurs sociétés ? données personnelles et leur durée ? deux personnes sur le même stock ? listes et exports attendus ? calculs et arrondis ?

Pose tout le lot en **un seul** AskUserQuestion : les mots du métier, le choix `conseille` en premier avec « (conseillé) », sa `raison` en description, jamais un mot sur l'outil, ni de réponse toute prête à recopier. Une contradiction montre ses deux passages, sans choix conseillé : `applique` dit seulement ce que le modèle suit en attendant.

Puis un seul lot : pour chaque question, `{"id": "Q-003", "statut": "repondue", "reponse": "…", "auteur": "…", "date": "AAAA-MM-JJ"}`. `raison` : la sienne s'il en donne une, jamais la tienne. Si la réponse diffère du choix conseillé, corrige dans le **même** lot les éléments qui la citent : dictionnaire, règles, modèle. Si elle ne change vraiment rien, dis pourquoi dans `sans_effet`. Une contradiction tranchée : la règle qui a perdu se supprime (`"supprimer": true`) ou se corrige, elle ne reste jamais à côté de l'autre.

- Réponse vague ou « je ne sais pas » : garde l'hypothèse, sans la redemander.
- L'utilisateur ajoute une information : une question `repondue` avec `"origine": "utilisateur"`, que les éléments citent.
- Une réponse en contredit une autre : une nouvelle question `contradiction`.

## Étape `decider` : `tableau`

Montre le tableau **en entier**, une fois : point, hypothèse, raison, source. Une ligne `a_trancher` attend une vraie réponse, en premier. Puis pose `question` par AskUserQuestion, **mot pour mot, repère compris**, avec les `choix` ; il écrit ses corrections dans la réponse libre.
- « Tout est bon » : lance `accord`, tel quel, seul.
- Des lignes corrigées : enregistre-les comme des réponses, puis lance `accord` pour les autres.

Un silence n'est pas un accord.

## Étape `valider`

1. Donne les liens de `montrer`, le dessin du modèle en premier.
2. Résume en dix lignes au plus : entités, liens importants, règles garanties, ce que la base ne refusera pas (`laisse_a_l_application`), `avertissements`. En NoSQL, il valide `modele_de_documents`, montré en premier : donne `collections`, le coût des `lectures` et les `copies` ; le MCD n'est qu'une annexe. Si `change_depuis` est présent, montre d'abord ce qui a changé.
3. Pose `question` par AskUserQuestion, **mot pour mot, repère compris**, avec les `choix` rendus. Sans cet outil, écris-la et attends.
4. « Oui » : lance `si_oui`, tel quel, seul. Le garde-fou vérifie que ce « Oui » existe.
5. « Non », ou une remarque : demande quoi corriger en **une** question, sans menus à la suite, puis corrige seulement ce qui est demandé, montre la différence, présente de nouveau. Rien d'autre ne se refait.

Ne réponds jamais à la place de l'utilisateur, et ne lance jamais une commande à repère sans son accord. Pour `adopter`, la question rendue se pose de la même façon.

## Faire répondre quelqu'un d'autre

`projet.py questionnaire <projet>` écrit un fichier à lire et un CSV à remplir. Au retour : `projet.py importer-reponses <projet> <fichier.csv> --auteur "Prénom Nom"` montre ce qui sera enregistré ; fais confirmer, puis lance `si_oui`.

## Étape `relire`

Seulement avec `--exigence forte`, une seule fois, par un agent neuf qui n'a rien vu : `message` donne sa consigne. Traite ensuite chaque remarque juste dans un seul lot, et dis à l'utilisateur ce que tu écartes, avec la raison.
