---
name: "proposer-mcd"
description: "Construction du modèle conceptuel (MCD Merise ou diagramme de classes UML) à partir du dictionnaire validé. À utiliser quand le statut rend l'étape « proposer-mcd »."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Proposer le modèle

Le format est le même en Merise et en UML. En UML, une entité est une classe : chacune a quand même un identifiant.

Donne `mcd` et `exemples` dans `modele/lot.json`, puis lance `python .sddm/moteur/projet.py enregistrer <projet>` (formats : `projet.py format mcd`) à partir du dictionnaire, des règles et des réponses. Ne relis pas les documents pour ajouter une idée nouvelle : ce serait une question.

Si `mcd.json` existe déjà et transcrit un modèle fourni par l'utilisateur, ne le réécris pas : rends d'abord la correction décrite dans [extraire](../extraire/SKILL.md), « Un modèle fourni à corriger », puis modifie seulement ce qui est accepté.

Pour l'historique, l'héritage, les associations à trois et les chemins redondants, lis [guide.md](guide.md).

1. **Entités** : un concept qui a une existence propre et un identifiant. Son champ `concept` (`CPT-nnn`) dit lequel ; une entité née d'un lien n'en a pas. Un simple attribut ou une liste de valeurs n'est pas une entité.
2. **Attributs** : place chaque donnée du dictionnaire une seule fois, par son `ATT-nnn`. Elle dépend de tout l'identifiant et de lui seul (3FN).
3. **Identifiant** : `metier` s'il en existe un, `relatif` s'il dépend d'une autre entité, `herite` pour un sous-type sans identifiant propre, sinon `technique`. Le type de la clé se décide plus tard.
4. **Associations** : pars des `liens` validés du dictionnaire. Chacun se retrouve dans le modèle, avec les mêmes nombres : cite-le dans `liens` de l'association, ou de l'entité quand le lien en devient une. Une patte par entité, avec `min` et `max`. **Quelle que soit la méthode**, la patte d'une entité répond à : « pour UN élément de cette entité, combien de liens ? » C'est la place Merise. Ne recopie jamais une multiplicité UML du même côté : elle est à l'opposé. Une donnée qui dépend des deux entités est portée par l'association. Quand une association relie une entité à elle-même, ou quand deux associations relient les mêmes entités (livrer à une adresse, facturer à une adresse), donne un `role` à la patte : il nomme la colonne et distingue les deux liens.
5. **Verbes** : chaque patte porte un `verbe`, qui se lit de son entité vers l'autre : CLIENT « passe », COMMANDE « est passée par ». Le script en tire une phrase par sens, avec le nombre : « chaque COMMANDE est passée par exactement 1 CLIENT ». Le verbe ne contient ni nombre, ni « peut », ni « doit » : c'est la cardinalité qui le dit. À trois pattes, il se lit devant « combinaisons » : « utilise ». N'écris pas `phrases`, réservé aux anciens fichiers.
6. **Règles** : renseigne la `destination` de chaque règle, par le lot. Une règle que la base ne garantit pas va dans `application`, elle n'est jamais supprimée.
7. **Sources** : chaque entité, chaque association et **chaque patte** cite ce qui la justifie. La source d'une patte prouve son minimum **et** son maximum ; souvent, c'est une réponse de sujet `cardinalite`.
8. **Contraintes** (`contraintes`) : ce que la base doit refuser, sous une forme que le moteur sait traduire.

| Type | Pour |
|---|---|
| `valeurs` | une liste fermée de valeurs |
| `intervalle` | un minimum, un maximum, pour un nombre, une date (`"2020-01-01"`) ou une heure ; `min_exclu: true` pour « strictement supérieur » |
| `comparaison` | deux attributs de la même table |
| `unique` | une unicité en plus de l'identifiant ; plusieurs valeurs absentes restent permises. Dans une table d'association, une patte s'écrit `REL-004/ENT-002` ou `REL-004/rôle`. Avec `si`, elle ne vaut qu'entre les éléments concernés : « un seul prêt en cours par exemplaire » |
| `condition` | ce qui est obligatoire (`obligatoires`) ou doit rester vide (`vides`) dans un cas donné par `si` : « date de retour obligatoire quand le prêt est rendu » |
| `exclusion` | plusieurs liens ou données facultatifs du même élément (`elements`). `mode` : `au_plus_un`, `au_moins_un`, `exactement_un`. Ce sont les contraintes X, T et XT de Merise |
| `format` | la forme d'un texte, voir plus bas |
| `maximum` | un nombre maximum de liens, à partir de 2 : « 5 prêts en cours au plus par adhérent ». `association`, `max`, et `patte` si l'association a sa table. Pour un maximum de 1, utilise la cardinalité, ou `unique` avec `si` |
| `transitions` | un cycle de vie : états initiaux, passages autorisés, et `interdit_si` selon l'état d'un élément lié |
| `verrou` | un élément qui se fige : `attribut` et `valeurs` disent quand, `cible` dit quoi, `sauf` ce qui reste modifiable |

   `si` s'écrit `{"attribut": "ATT-012", "valeurs": ["rendu"]}`, ou `{"attribut": "ATT-014", "vide": true}` (`false` : quand il est rempli). L'attribut et tout ce que la contrainte cite sont dans la même table.

   `format` liste ses `modeles` : `["FA-{chiffre:4}", "{texte}@{texte}.{texte}"]`. Entre accolades : `chiffre`, `majuscule`, `minuscule`, `lettre`, `alphanumerique` avec leur nombre, ou `texte` pour au moins un caractère quelconque. Le reste s'écrit tel quel. Les lettres sont sans accent. Un seul modèle suffit pour que le texte passe.

   Une règle qui dépend du jour où on la vérifie (« jamais dans le futur », « majeur ») n'a pas de contrainte : une base ne la recontrôle pas quand le jour change. Compare à une autre date de la même table, ou donne-lui la destination `application`.

   Une règle qui n'entre dans aucun de ces types a la destination `application`, avec une `explication` : où et comment la traiter.
9. **Cas concrets** (`exemples.json`) : au moins un cas `refuse` par règle vérifiée par la base, et un par contrainte quand plusieurs portent la même règle (`controler` signale celles qui n'en ont pas) ; et des cas `accepte` pour les parcours normaux. `preparation` crée les données communes. Dans un cas refusé, seule la **dernière** étape doit échouer. `valeurs` utilise les identifiants : `ATT-nnn` pour une donnée, `REL-nnn` pour le lien d'une entité, `ENT-nnn` ou le rôle exact de la patte dans une association, avec l'alias comme valeur. Pour un sous-type, `SPE-nnn` vaut l'alias du parent ; dans le parent, `SPE-nnn` vaut l'`ENT-nnn` du sous-type choisi. Dates au format `AAAA-MM-JJ`.
   Dans un cas refusé, `viole` dit ce qui doit le refuser : `{"nature": …, "element": …}`. Sans lui, le rapport signale que la raison du refus n'est pas vérifiée.

   | `nature` | `element` | Le cas est refusé parce que |
   |---|---|---|
   | `contrainte` | `CTR-nnn` ou `SPE-nnn` | il enfreint cette contrainte, ou le type d'un sous-type exclusif |
   | `obligation` | `ATT-nnn` ou `REL-nnn` | une donnée ou un lien obligatoire manque |
   | `identifiant` | `ENT-nnn`, ou `REL-nnn` pour le même lien deux fois | l'identifiant existe déjà |
   | `maximum` | `REL-nnn` | l'élément a déjà son seul lien permis ; un maximum chiffré est une `contrainte`, `CTR-nnn` |
   | `lien` | `REL-nnn` | l'élément lié n'existe pas, ou il est encore utilisé |
   | `format` | `ATT-nnn` | la valeur n'a pas le bon type ou la bonne longueur, ou n'est pas dans la liste du dictionnaire |

   Si plusieurs pattes conviennent, ajoute `patte` : le rôle ou l'entité visée par le lien.
   En NoSQL, un cas accepté crée un élément **avec ses éléments obligatoires** (une commande et sa première ligne) : ils pourront vivre dans le même document.
   La phrase est celle que l'utilisateur va valider : « Une commande expédiée ne peut plus être annulée. »

   **Phrases du testeur** : si `modele/phrases.json` existe, un agent qui n'a pas vu ton modèle y a écrit ce que la base doit accepter et refuser. Construis d'abord le modèle, puis traduis **chaque** phrase en cas, et cite-la : `"traduit": ["PHR-004"]`. Garde son sens et son `attendu`. Ne la modifie jamais. Une phrase que le modèle ne sait pas exprimer révèle souvent un oubli : cherche d'abord ce qui manque. Si elle est vraiment hors de portée, pose la question à l'utilisateur et note-la dans `non_traduites` : `{"phrase": "PHR-004", "question": "Q-031"}`. Une même question peut couvrir plusieurs phrases : regroupe-les, car toute question métier ajoutée fait relire les réponses. Pendant cette relecture, `controler` donne l'état du modèle dans `problemes_du_modele`. Un script signale toute phrase sans suite. Seule exception : une phrase dont **toutes** les règles vont uniquement à `application`, dont aucune contrainte ne cite une règle ni une réponse, et dont aucune réponse ne fonde une entité, une association, une patte, un sous-type ou un cas ; si elle cite une réponse, chaque règle a aussi son `explication`. Elle paraît dans `phrases_sans_essai` du statut et dans le dossier : l'utilisateur la voit avant de valider. Une règle qui va seulement à `application` ne justifie aucune contrainte : le script la refuse.

10. **Données de démonstration** (`donnees.json`, facultatif) : seulement si l'utilisateur en veut. `lignes` reprend les étapes `inserer` et `modifier` des cas concrets, dans l'ordre. Tout est fictif. Le jeu doit montrer chaque table, chaque valeur de liste et chaque statut, chaque champ facultatif vide et rempli, et un élément à plusieurs liens partout où le maximum est `n`. Un statut avancé s'atteint par `modifier` : insère d'abord les lignes liées, qui se figent ensuite. Le script écrit `sortie/donnees.<moteur>.sql`, à part du schéma ; s'il refuse le jeu, corrige les lignes citées dans `resultat.json`.

11. **Lectures** (`lectures` dans `exemples.json`, facultatif ; **obligatoire en NoSQL**, famille `document` ou `cle_valeur`) : ce que la base doit savoir relire. En NoSQL, elles décident de la forme des documents : n'en oublie aucune, et demande ce qui manque. Une par écran qui a une action « lire », et une par liste, état ou export demandé (réponses de sujet `restitutions`). Exemple :

   ```json
   {"id": "LEC-001", "phrase": "Les commandes en attente d'un client, de la plus récente à la plus ancienne", "ecran": "ECR-002",
    "depuis": "ENT-002", "donnees": ["ATT-010", "ATT-011", "ATT-002"],
    "filtre": [{"donnee": "ATT-012", "operateur": "=", "valeur": "en attente"}],
    "tri": [{"donnee": "ATT-011", "sens": "decroissant"}],
    "attendu": [["C2", "2026-02-01", "Durand"], ["C1", "2026-01-15", "Durand"]]}
   ```

   - `ecran`, ou `source` (`SRC-nnn`, `RG-nnn`, `Q-nnn`) : ce qui demande cette lecture. `depuis` : l'élément qu'on liste. Aucun de ses éléments ne disparaît parce qu'un lien est vide.
   - `operateur` : `=`, `<>`, `<`, `<=`, `>`, `>=` avec `valeur` ; `parmi` avec `valeurs` ; `vide` et `non_vide` sans valeur. Les filtres s'ajoutent (« et »). `<>` garde les valeurs absentes ; un tri les met à la fin.
   - Comparer deux données du même élément (« stock plus petit que le seuil ») : `{"donnee": "ATT-006", "operateur": "plus_petit_que", "autre": "ATT-007"}`. Opérateurs : `plus_petit_que`, `au_plus`, `egal_a`, `au_moins`, `plus_grand_que`, entre deux entiers ou décimaux, sinon entre deux données du même type (flottant, date, date et heure, heure). Un élément dont l'une des deux est vide ne sort pas. Entre deux éléments différents, sur des textes ou en NoSQL, ce n'est pas possible : lis les deux données, et laisse le tri à l'application.
   - Un filtre sur une donnée liée plusieurs fois et non affichée veut dire « ayant au moins un… ».
   - « Aucune association ne relie… » : il manque un lien dans le modèle. Ne contourne pas en retirant la donnée : c'est ce que la lecture sert à découvrir. Cherche la preuve du lien, sinon pose la question.
   - « Plusieurs chemins possibles » : demande à l'utilisateur lequel est le bon, sauf si une source le dit, puis écris-le sur la donnée : `{"donnee": "ATT-002", "chemin": [{"association": "REL-004", "vers": "payeur"}]}`. `de` et `vers` désignent les pattes d'entrée et de sortie, par leur rôle ou leur entité. Un `chemin` ne vaut que pour la donnée, le filtre ou le tri où il est écrit : répète-le partout où le script le demande. Sans `chemin`, une donnée suit le seul chemin qui ne repasse par aucun élément : pour le nom du **parrain** de l'emprunteur, écris donc le chemin sur chaque donnée et chaque filtre qui parle du parrain. À la validation, l'utilisateur lit le chemin donnée par donnée.
   - Un sous-type et son type général sont reliés sans association : la lecture les traverse seule. Dans un `chemin`, écris `{"association": "SPE-001", "vers": "ENT-002"}`.
   - Un texte se compare au caractère près (majuscules, accents, espaces de fin), sauf `classement` contraire dans les décisions. Un fichier et un contenu JSON ne se comparent pas.
   - `attendu` (conseillé) : les lignes que `preparation` doit donner, dans l'ordre de `donnees`. Fais-les confirmer par l'utilisateur, ne les invente pas. Sans lui, la lecture est seulement exécutée. Une lecture qui attend zéro ligne est comptée à part, car elle ne prouve pas que le filtre sait trouver : ajoute à `preparation` une ligne qu'elle doit rendre. Un tri sur un texte dépend de la langue de la base : pour que son ordre soit vérifié, choisis des valeurs que tout classement range pareil (« Durand », « Martin »), sans mélanger accents, ponctuation ni majuscules au premier caractère différent.
   - `controler` signale dans `avertissements` un écran qui lit ou affiche des données sans lecture, et une fiche à modifier dont des champs ne sont relus par aucune lecture. Ce n'est pas bloquant : ajoute la lecture, ou dis à l'utilisateur pourquoi il n'y en a pas.

Si une cardinalité ou un identifiant n'est prouvé par rien, arrête-toi et ajoute une question bloquante.

Termine par `python .sddm/moteur/projet.py controler <projet>`, puis `python .sddm/moteur/projet.py diagramme <projet>`. Relis chaque phrase de `lecture` face à la source de la patte : si elles se contredisent, une cardinalité est du mauvais côté. Donne le lien vers le dessin SVG, puis présente le modèle en phrases, les cas acceptés et refusés, et les lectures.
