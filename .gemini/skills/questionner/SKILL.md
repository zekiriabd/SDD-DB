---
name: "questionner"
description: "Questionnaire dynamique, métier puis technique, limité à ce qui manque. À utiliser quand le statut rend l'étape « questionner-metier » ou « questionner-technique »."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Questionner

Complète les questions, puis reporte chaque réponse dans le dictionnaire et les règles, y compris dans le texte `compris` des règles touchées.

**N'ouvre et n'écris jamais toi-même `questions.json`, `dictionnaire.json`, `regles.json` ni `ecrans.json`** : chaque modification te reviendrait en entier. Écris `modele/lot.json`, puis `enregistrer` (voir « Poser et enregistrer »). Pour lire, sers-toi de `statut`, ou d'une recherche ciblée (Grep `"id": "Q-012"`, avec 25 lignes de suite).

## Avant de poser

- Lis les remarques du relecteur sans suite : `python .sddm/moteur/projet.py reprise <projet>` les donne, si tu ne les as pas déjà ; n'ouvre pas `relecture.json`. Chaque remarque reçoit, par le lot, une `suite` dans `relecture.json` : `{"action": "question", "question": "Q-012"}`, ou une liste si elle en demande plusieurs (`"question": ["Q-012", "Q-013"]`), ou `corrige` ou `rejete` avec une `explication`. Une remarque de nature `contradiction` devient toujours une question de sujet `contradiction`.
- Vérifie dans les sources que la réponse n'y est pas déjà.
- Chaque **sujet obligatoire** a au moins une question : posée, proposée en hypothèse, ou écartée (`non_applicable`, voir « Trier »). `identification`, `cycle_de_vie`, `suppression` et `historisation` sont exigés **pour chaque concept** : `concerne` liste les concepts traités (`["CPT-001", "CPT-003"]`). Une même question peut en couvrir plusieurs : « Client, Produit : supprimés ou archivés ? ».
- **Un élément abandonné** (concept, donnée, règle, lien…) qu'une question citait dans `concerne` : garde la question, et déplace l'identifiant dans `concernait`, avec la raison : `{"id": "ATT-014", "raison": "champ abandonné, voir Q-008"}`. Un identifiant que le script n'a jamais vu (abandonné avant toute relecture scellée) se retire de `concerne` et se dit dans la `raison` de la question.
- Avant d'ajouter une question, cherche si une autre demande déjà la même chose : complète-la plutôt que d'en créer une seconde.
- Renseigne `enjeu` (ce que la réponse change dans le modèle, en une phrase), `origine`, et `depend_de` si la question n'a de sens qu'après une autre réponse. `statut` rend `prochain_lot`, dans l'ordre à suivre, avec les choix et le choix conseillé. `reste` compte ce qui suit. `controler` donne la liste complète.

Une `suite` s'ajoute à une remarque ; la remarque elle-même ne se retire ni ne se modifie. Étape `retablir-relecture` : remets le texte donné, ou corrige dans `relecture.json` la `suite` mal écrite que cite le script. C'est à toi de le faire, pas au relecteur. À l'étape `suivre-relecture`, traite de la même façon les remarques sur le modèle.

- Renseigne `destinataire` si ce n'est pas celui de la série : `metier`, `technique` ou `dba`.

## Trier : demander, proposer, écarter

Rien ne se tait : chaque sujet finit dans un de ces trois cas.

1. **Demander** (statut `ouverte`). Les contradictions d'abord, une par une. Puis ce qui change le modèle : pose `change` sur la question, `structure`, `identifiant`, `cardinalite`, `historique` (ce qui est gardé ou figé) ou `regle` (ce que la base refuse). Une telle question arrête la série, même non bloquante. Dans le doute, demande.
2. **Proposer** (statut `hypothese`, **sans** `auteur` ni `date`) : longueurs, valeurs par défaut, arrondis, mots, qui fait quoi. Écris `reponse`, une `raison` propre au projet, et `sources` : la citation qui l'appuie, ou `[]` si aucune source ne le dit. Exemple :

   `{"statut": "hypothese", "reponse": "Deux décimales", "raison": "Le câble se vend au mètre, 12,5 m sur la facture", "sources": [{"type": "source", "ref": "SRC-007", "citation": "…"}]}`
3. **Écarter** (statut `non_applicable`, **sans** `auteur`) : un sujet obligatoire sans objet pour un concept. `justification` dit ce qui, dans **ce** projet, le rend sans objet : « un seul dépôt, cinq utilisateurs, aucun droit cité ». « Sans objet » ou « non applicable » est refusé. La liste des écartés est montrée à l'utilisateur, qui peut en rouvrir un.

Le script refuse en hypothèse une contradiction, un piège (`alerte`), ce qui change le modèle, et ce qui crée ou retire à lui seul un élément ou une règle. Il refuse d'écarter un sujet que le dictionnaire contredit, ou qui change le modèle (sous-types, valeurs multiples, moteur, clé…). Un `auteur` n'y change rien. Pose alors la question ; ne reformule pas pour passer.

Il reconnaît une contradiction à ses mots (deux passages cités, « or », « mais »…) : il en laisse passer, et se trompe parfois. C'est à toi de la voir et de la ranger sous `contradiction` ; s'il en voit une de trop, pose la question quand même.

`a_passer_en_hypothese` dans le statut : des détails non bloquants, à proposer. Si l'un change quand même le modèle, ajoute `change`. Une question bloquante se pose ; ne la passe en hypothèse que si c'est vraiment un détail.

### Le tableau d'hypothèses

Quand il ne reste aucune question à poser, lance `python .sddm/moteur/projet.py questionnaire <projet>` et montre **en entier** le tableau et la liste des sujets écartés de `sortie/questionnaire.md`. Demande : « Répondez “ok” pour tout accepter, ou donnez les lignes à corriger. » Un silence ou un « ok » donné avant le tableau ne vaut pas accord.

- Ligne acceptée : statut `repondue`, avec `auteur` et `date`. Garde `sources`, `question` et `raison` tels quels, même si la ligne est corrigée.
- Ligne corrigée : la réponse de l'utilisateur va dans `reponse`, en nommant chaque donnée changée (« ATT-005 : 20 caractères »), puis dans le dictionnaire et les règles. Si elle contredit une source ou une réponse, ajoute une question `contradiction`.
- Ligne ou donnée de la fiche changée par toi après l'affichage : elle se présente de nouveau.
- Sujet écarté que l'utilisateur veut traiter : repasse-le en `ouverte`.

La série ne se ferme pas tant qu'une ligne n'est pas présentée puis acceptée. En série technique, c'est le même tri et le même tableau.

## Faire répondre quelqu'un d'autre

Pour des questions à transmettre (métier absent, DBA), lance `python .sddm/moteur/projet.py questionnaire <projet>` : il écrit `sortie/questionnaire.md`, à lire, et `sortie/questionnaire.csv`, à remplir dans Excel. L'**utilisateur** importe ensuite les réponses dans son terminal ; donne-lui la commande, ne la lance jamais :

```
python .sddm/moteur/projet.py importer-reponses <projet> <fichier.csv> --auteur "Prénom Nom"
```

Après l'import, reporte chaque réponse là où elle joue, comme une réponse reçue ici. Une réponse vague ou qui en contredit une autre redevient une question.

## Série métier

| Sujet | À éclaircir |
|---|---|
| `identification` | qu'est-ce qui rend chaque élément unique ? un numéro est-il réutilisable ? |
| `cycle_de_vie` | statuts, et **toutes** les transitions autorisées |
| `historisation` | valeurs à figer, et **à quel moment** |
| `suppression` | physique, logique ou archivage, et que deviennent les éléments liés ? |
| `droits` | plusieurs sociétés ou agences ? qui voit quoi ? |
| `donnees_personnelles` | conservation, chiffrement, anonymisation |
| `formats` | devises, langues, fuseaux horaires, unités |
| `synonymes` | plusieurs mots pour la même chose ? |
| `acces_simultanes` | deux personnes prennent la dernière unité ou modifient la même donnée : qui l'emporte ? |
| `tracabilite` | qui a créé ou modifié quoi, et quand ? sur quels éléments ? |
| `acteurs` | qui utilise l'application, pour faire quoi, dans quel ordre ? |
| `restitutions` | listes, états, exports et chiffres attendus : une donnée qu'on veut lire doit exister |
| `sous_types` | un élément a-t-il plusieurs sortes, avec des données ou des règles propres (client particulier, entreprise) ? |
| `valeurs_multiples` | plusieurs adresses, téléphones ou contacts pour un même élément ? |
| `referentiels` | une liste de valeurs est-elle fixe, ou gérée par un utilisateur sans livraison ? |
| `reprise_existant` | obligatoire s'il existe un écran ou une base legacy : que garde-t-on, quelles données reprendre, quels systèmes échangent avec la base ? |

Sujets selon le besoin : `cardinalite` (minimum **et** maximum, des deux côtés ; la question `concerne` le lien `LIE-nnn`, et la réponse remplit `min`, `max` et `sources` du côté touché dans `dictionnaire.json`), `contradiction`, `calcul`, `perimetre`, `autre`.

### Une donnée en fixe-t-elle une autre ?

Quand deux données d'un concept semblent liées (un code et son libellé, un code postal et une ville, une catégorie et un taux), demande avec un exemple : « connaître le code TVA suffit-il à connaître le taux, toujours ? ». Question de sujet `autre`. Si oui, ajoute une ligne dans `dependances`, qui cite la réponse. Si non (« le taux a changé en 2014 »), la raison va dans `sans_effet`, ou devient une donnée `figee`.

### Fiche de chaque concept

Une question de sujet `formats` par concept, proposée en hypothèse : le tableau en montre chaque donnée sur sa ligne (`Q-061 / ATT-005`), à accepter ou à corriger : type, longueur, obligation, défaut, valeurs permises. Dis ce que tu supposes : une obligation déduite d'une règle, une longueur, une valeur par défaut. La question `concerne` le concept ; cite-la dans `sources` de chaque donnée qu'elle décide. Le tableau ne montre pas l'unicité : écris dans la question ce que tu proposes comme unique. Confirmée, et autre que l'identifiant, elle devient une contrainte `unique` du modèle qui cite cette question. Le script refuse de clore la série tant qu'un type ou une obligation manque.

Les longueurs et précisions encore inconnues suivent le même chemin, avec une proposition par donnée. Reporte aussi ce que les réponses apprennent dans `format`, `unite`, `formule`, `calcul` et `fige_quand`.

## Contradiction dans le modèle (étape `trancher-contradiction`)

Pour chaque problème, montre les deux éléments qui s'opposent et leurs sources, demande lequel est juste, puis ajoute une question `metier` de sujet `contradiction` avec la réponse. Corrige seulement ensuite.

## Pièges de modélisation (étape `confirmer-modele`)

Chaque problème commence par un code, par exemple `HISTORIQUE:REL-003`. Pose la question avec un exemple concret, puis ajoute une question `metier` de sujet `cardinalite`, `calcul` ou `autre`, avec la réponse et le code exact dans `alerte`. Un piège n'est pas une erreur : si l'utilisateur confirme, le modèle ne change pas. Sinon, corrige-le selon [le guide](../proposer-mcd/guide.md).

## Série technique, après validation du modèle

| Sujet | À éclaircir |
|---|---|
| `cle_primaire` | règle imposée par l'entreprise ? sinon : création hors ligne, fusion de bases, identifiants visibles à l'extérieur ? Trois « non » : BIGINT auto. Choix : INT auto, BIGINT auto, UUID, mixte (BIGINT + UUID public). Si des données existantes sont reprises **avec leurs numéros**, mets `reprise_existant` à `true` |
| `nommage` | conventions de nommage : `snake_case` (conseillé) ou `PascalCase`. Préviens : `PascalCase` oblige à écrire chaque nom entre guillemets sur PostgreSQL, et perd ses majuscules sur Oracle (`DATEDEBUT`) |
| `transactions` | quelles opérations réussissent ou échouent ensemble ? À reporter dans `notes.transactions` |
| `volumes` | volumes et requêtes fréquentes. À reporter dans `index`, et le reste dans `notes.volumes` |
| `moteur` | relationnelle : SQL Server, PostgreSQL, MySQL, Oracle. NoSQL : MongoDB, Firestore, DynamoDB, Elasticsearch. Toujours « Autre » |
| `version` | version et hébergement du moteur choisi |
| `schema` | facultatif, sur SQL Server et PostgreSQL seulement : les tables vont-elles dans un schéma à elles (`ventes`) ? À reporter dans `schema`. Sinon `dbo` ou `public` |
| `classement` | facultatif, mais à poser dès qu'un texte est unique : « `Dupont` et `DUPONT`, est-ce le même client ? Et `Élodie` et `Elodie` ? » `sensible` (tout compte), `insensible_casse`, `insensible_casse_accents`. Dis ce qui se passe sans réponse : SQL Server confond le plus souvent majuscules et minuscules, les trois autres non. À reporter dans `classement` de `decisions.json` |
| `exports` | **plusieurs choix possibles**, en plus du script SQL et des dessins SVG, toujours livrés : `html` (page interactive), `drawio` (draw.io, modifiable), formats texte (`dbml` pour dbdiagram.io, `mermaid`, `plantuml`), ou rien de plus. PowerAMC, Erwin, MySQL Workbench et DBeaver importent le script SQL : dis-le, ne promets pas leur format natif |

Pour une base NoSQL de famille `document` ou `cle_valeur`, suis plutôt [nosql.md](nosql.md) : l'ordre change, et le plan des documents s'ajoute.

La réponse métier `tracabilite` (qui a modifié quoi, quand, quelles tables, lignes supprimées gardées ou non) et `acces_simultanes` se reportent ici dans `colonnes_techniques` : `creation`, `modification`, `suppression_logique` (avec `auteur: true` si l'on veut savoir qui), `version`, `societe` ; chacune avec `tables` : `"toutes"` ou une liste d'identifiants. Exemple : `{"creation": {"tables": "toutes", "auteur": true}, "version": {"tables": ["ENT-002"]}}`.

Reporte ensuite les réponses dans `modele/decisions.json` (format : `python .sddm/moteur/projet.py format decisions`). Ce qui n'a pas été demandé va dans `choix_par_defaut`, en clair.

Une réponse métier que le schéma ne peut pas porter (`droits`, `acces_simultanes`, conservation des données) va dans `notes`, sous son sujet : le rapport la reprend dans « À traiter dans l'application ». Pour chaque donnée personnelle du dictionnaire, ajoute sa durée à `donnees_personnelles` : `{"attribut": "ATT-004", "conservation": "3 ans après le dernier achat"}`.

### Rôles et droits de la base

Seulement si une règle, un document ou une réponse métier `droits` en parle, et sur une base relationnelle. Une question technique de sujet `autre` : qui lit, ajoute, modifie, supprime quoi ? seulement certaines données ? seulement ses propres lignes (sa société, ses dossiers), et comment la base reconnaît-elle l'utilisateur ? Reporte la réponse dans `droits` : `{"role": "magasinier", "description": "Corrige le stock", "sources": ["RG-012"], "tables": [{"table": "ENT-003", "actions": ["lire", "modifier"], "colonnes": ["ATT-023"]}]}` ; pour ses seules lignes, ajoute `"lignes": {"colonne": "societe", "egale": {"contexte": "societe"}}`, ou `"egale": "utilisateur"`. N'invente aucun rôle ni aucun droit : ce qui n'est pas écrit est refusé. MySQL ne filtre pas les lignes, la règle revient alors à l'application : dis-le. Sans rôle décidé, le besoin reste dans `notes.droits`.

### Choix du moteur

Le moteur se choisit ici, après le modèle, jamais avant. S'il est imposé, enregistre-le avec cette raison, sans rouvrir le débat. Sinon, demande d'abord les quatre critères, puis propose un moteur avec sa raison :

- `volumes` : lignes par an, taille à cinq ans ;
- `acces_simultanes` : combien de personnes ou de traitements écrivent en même temps ;
- `hebergement` : serveurs, cloud et licences déjà en place ;
- `competences` : ce que l'équipe sait exploiter et dépanner.

Dans `decisions.moteur` (champs facultatifs) : `justification`, `criteres` (un constat par critère, `autre` pour le reste) et `ecartes`, chaque moteur envisagé puis refusé avec sa `raison`. N'écris que ce que l'utilisateur a dit ou accepté : un critère sans réponse reste absent. Le dossier reprend le tout, et l'utilisateur le valide avec le schéma physique : le changer redemande sa validation. Le moteur choisi ne figure pas dans `ecartes`, même sous un autre nom ou une autre version (« Postgres », « SQL Server 2022 »).

### Index : à partir des lectures

Avec le sujet `volumes`, demande pour chaque lecture de `exemples.json` : combien de lignes dans la table, combien de fois par jour, et sur quoi on cherche. Propose ensuite, sans jamais ajouter un index de toi-même :

- un index pour une lecture **fréquente** sur une table **grande** (des milliers de lignes ou plus), sur ses colonnes de filtre. Une petite table n'en a pas besoin ;
- **l'ordre des colonnes** : d'abord celles cherchées par égalité, puis une seule borne (« depuis le… ») ou la colonne de tri. Un index sur (statut, date) sert à chercher par statut, ou par statut et date, jamais par date seule ;
- **pas d'index sur une seule colonne à très peu de valeurs** (oui ou non, statut) : place-la devant une autre colonne ;
- **pas d'index sur un texte long** : au-delà de 850 caractères sur SQL Server, 675 sur PostgreSQL, 768 sur MySQL, il ne tient plus toujours dans un index ;
- un index n'aide ni « commence après » (`<`, `>=`…) sur un texte, ni un tri sur les données d'un élément lié ;
- un index sur un lien puis une date (`["REL-002", "ATT-011"]`) sert « les prêts de cet adhérent depuis le… » ;
- rien pour un identifiant, une donnée unique ou un lien : ils sont déjà indexés ;
- chaque index ralentit les écritures : préfère un index qui sert deux lectures à deux index.

`justification` cite la lecture et le volume : « LEC-003, liste du matin, 200 000 commandes ». Elle paraît dans le rapport et dans le dossier, et l'utilisateur la valide avec le schéma physique. Après la génération, présente les avertissements « lecture filtrée sans index utile » : l'utilisateur ajoute l'index, ou accepte de s'en passer. S'il refuse, écris-le dans `decisions.json`, une ligne par lecture : `"index_ecartes": [{"lecture": "LEC-005", "justification": "…"}]`, avec sa raison à lui. Le rapport écrit alors « index écarté », et l'utilisateur le valide avec le schéma physique. Sans cette ligne, l'avertissement reste ; il cite seulement les réponses qui parlent d'index et de cette lecture.

Un index porte sur des colonnes simples. S'il doit être **unique**, c'est une règle du métier : contrainte `unique` du modèle, avec sa preuve. Un index **partiel** ou à **colonnes incluses** n'existe pas dans les quatre bases : dis-le, et laisse le DBA l'ajouter à la main.

### Suppressions : une question par côté

Pour chaque association, pose la question **côté par côté**, avec les mots du métier : « si on supprime un étudiant, ses inscriptions sont-elles supprimées avec lui (`cascade`), ou la suppression est-elle refusée tant qu'il a des inscriptions (`interdire`) ? ». Puis la même question pour le cours.

- Une ligne par côté dans `suppressions`, avec `patte` : le rôle de la patte, sinon l'identifiant de son entité. Exemple : `{"association": "REL-003", "patte": "ENT-001", "action": "cascade"}`.
- Une association à deux entités dont un côté vaut au plus 1 n'a qu'**un** côté à décider : celui de l'entité visée par la clé étrangère (« si on supprime un client, que deviennent ses commandes ? »). `patte` est alors facultatif.
- Un lien **facultatif** a un troisième choix, `annuler` : la ligne reste, son lien est vidé (« si on supprime un service, ses employés restent, sans service »). Il est refusé sur un lien obligatoire et sur une association à plusieurs.
- Sans décision, la suppression est refusée (`interdire`).
- `statut` rend des `avertissements` avant la génération, par exemple une cascade qui peut laisser un élément sans lien alors que le modèle en exige un. Dis-le à l'utilisateur, qui peut encore changer sa décision.

Pour « Autre », mets `nom: autre` et le nom donné dans `saisi`. Préviens l'utilisateur : le schéma neutre sera livré, mais aucun script testé.

Si le moteur saisi dans « Autre » n'est pas du type choisi au cadrage, explique-le avant de continuer.

## Poser et enregistrer

- **Une décision par question.** Si la réponse peut être « oui pour l'un, non pour l'autre », fais-en deux, liées par `depend_de` si besoin. Couvrir plusieurs concepts avec la même décision reste permis.
- Pose par **lots de quatre au plus**. Une **contradiction** se pose toujours seule. En série métier, pose le `prochain_lot` du statut. Ailleurs, regroupe par concept (Client, puis Commande…). Termine chaque lot par le rappel : « Répondez “ok” pour accepter les choix conseillés de ce lot. » Un « ok » vaut pour les questions affichées, jamais pour la suite. Enregistre alors chaque choix conseillé comme réponse de l'utilisateur.
- Reporte chaque réponse là où elle joue : l'élément touché la cite dans `sources` (`{"type": "question", "ref": "Q-012"}`). Une réponse qui ne change rien porte la raison dans `sans_effet`.
- L'ordre du statut fait foi. `reste.non_bloquantes` compte les autres, et `statut` les rend dans `questions_en_attente` dès l'étape suivante ; propose-les ensuite, sans insister. À l'étape `questionner-reste`, elles doivent toutes être closes.
- Préfère un **exemple concret** : « Une commande sans client est refusée. Exact ? »
- Donne le choix conseillé et sa raison. Ne pousse pas ta préférence si l'entreprise impose une règle.
- `bloquante: true` si la réponse change une entité, une cardinalité ou un identifiant.
- **Enregistre tout un lot en une fois.** Dès que l'utilisateur a répondu, écris un seul fichier, `modele/lot.json`, avec les questions **et** tout ce que les réponses changent (dictionnaire, règles, relecture), puis lance `python .sddm/moteur/projet.py enregistrer <projet>`. Il reporte tout ou rien, et rend le statut suivant : ne relance pas `statut`. Exemple :

  `{"questions": {"questions": [{"id": "Q-012", "statut": "repondue", "reponse": "…", "auteur": "…", "date": "2026-01-15"}]}, "dictionnaire": {"donnees": [{"id": "ATT-014", "obligatoire": true, "sources": [{"type": "question", "ref": "Q-012"}]}]}}`

  Un identifiant connu ne reçoit que les champs donnés (une liste, `sources` comprise, est remplacée en entier : redonne les sources à garder, un document par sa seule référence, sans sa citation) ; un nouveau est ajouté ; `"retirer": ["champ"]` enlève un champ ; `"supprimer": true` retire l'élément, sauf une question. Un fichier absent est créé. `decisions.json` passe aussi par le lot : un objet se complète clé par clé, une liste ou une valeur remplace l'ancienne ; `"decisions": {"retirer": ["droits"]}` enlève un champ, et le donner en même temps le remplace en entier. Il se crée en une fois, avec `cle_primaire`, `nommage`, `moteur`, `exports`, `suppressions`, `index` et `choix_par_defaut` : tant que le moteur n'est pas choisi, n'envoie que les questions.
- Chaque réponse porte `auteur` et `date`. N'enregistre **jamais** une réponse que l'utilisateur n'a pas donnée.
- Une réponse changée après une validation remet cette validation en attente : c'est voulu.
- « Je ne sais pas » : demande si quelqu'un d'autre sait.
  - **Oui** : statut `differee`, avec la personne ou le service dans `attend_de`. Une question bloquante différée arrête toujours l'étape. Une contradiction ne se diffère pas : elle reste `ouverte`, et tu dis à l'utilisateur qui consulter.
  - **Non** : montre ton choix conseillé et demande s'il le prend. S'il l'accepte, c'est sa réponse : `repondue`. Sinon, et pour un détail seulement, statut `hypothese` avec son nom dans `auteur` et une `raison`, sans `sources` : elle laisse avancer, et se repose à l'étape `questionner-reste`. Ce qui se demande (« Trier ») ne se ferme que sur une réponse.
- Ne passe pas `bloquante` à `false` pour débloquer une étape : l'utilisateur voit la liste des questions sans réponse au moment de valider.
