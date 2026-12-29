"""Contrat des traducteurs de documents : MongoDB, DynamoDB, Firestore.

Chaque module `moteur/dialectes_documents/<nom>.py` expose :

    GARANTIES: dict[str, str]                 ce que la base tient elle-même : voir CLES et VALEURS plus bas
    fichiers(mpd) -> dict[str, str]           {nom de fichier: contenu}, exécutables avec le client officiel ; déterministe
    non_traduits(mpd) -> list[str]            une phrase par élément du plan que ces fichiers ne posent pas, et ce que l'application fait
    disponible() -> tuple[bool, str]          une base jetable peut-elle démarrer, sinon pourquoi ; ne télécharge rien, n'installe rien
    essayer(fichiers, mpd, exemples) -> Essai joue ces fichiers, puis chaque cas de `exemples["cas"]`, sur une base jetable

`exemples` est le contenu de `modele/exemples.json` : `preparation`, `cas`, `lectures`.

Ce que le moteur fait autour (`generation_documents.py`), et que le module ne refait pas : construire et relire le plan, vérifier que deux
rendus sont identiques et que `mpd` n'a pas changé, écrire les fichiers dans `sortie/`, effacer ceux d'avant, compter les cas, donner le verdict,
écrire le rapport. Un module n'écrit rien dans le projet.

Règles :

- Noms de fichiers : ceux de FICHIERS, et eux seuls. Un sous-dossier s'écrit avec `/`.
- Une valeur du plan que la base ne peut pas garder (un décimal avec Firestore) : `fichiers` lève ValueError, avec quoi changer. Rien n'est livré.
- `GARANTIES` : une clé absente vaut « application ». Ne mets `base` que si un essai l'a montré ou si la documentation l'écrit, source en
  commentaire. Une règle `base` ou `client` est posée dans les fichiers : la nommer dans `non_traduits` est une contradiction, refusée.
- `unique_si_vide`, `unique_si_liste`, `unique_absents_liste` sont à part de `unique` et `unique_si` : voir `limites_documents.UNICITES`.
- `cle` : la base refuse elle-même un second document de même clé, avec l'écriture que l'essai emploie.
- Les cas se traduisent avec `cas_documents.traduire(mpd, exemples, GARANTIES)`, commun aux trois : voir l'exemple en tête de ce module.
- `essayer` lève BaseIndisponible si la base ne démarre pas : le verdict reste « non testé ». Un import de pilote (pymongo, boto3) se fait dans
  `disponible` et `essayer`, jamais en tête de module : le plan se rend sans lui.
- Une base propre par cas. Chaque cas reçoit une issue de ISSUES dans `Essai.cas`, y compris ceux qui n'ont pas été joués.
- Un refus ne compte que s'il vient de la règle que `viole` désigne, lue dans un code ou un nom, jamais dans une phrase.
- Un émulateur n'est pas la base : `support="emulateur"`, et ce qu'il ne vérifie pas va dans `non_verifies`.

Lire le plan (`mpd`, format : `.sddm/schemas/mpd-documents.schema.json`) :

- `version` : version visée, facultative. `garanties` : niveaux généraux.
- `collections[].cle` : `nature` (uuid, natif, metier) ; `type` quand elle est métier. Le champ s'appelle `id`, `_id` avec MongoDB.
- `champs[].nature` : donnee, technique, reference (`multiple` : liste d'identifiants), copie, objets (imbriqués ; `min`, `max`, `multiple`).
  `documents.parcourir(champs)` donne (chemin, champ). `obligatoire` sur un champ d'un objet facultatif : obligatoire quand l'objet est là.
- `type` : base, longueur (texte), precision et echelle (décimal). Listes de valeurs, plages, modèles : dans `regles`, jamais dans `champs`.
- Une valeur facultative vide est un champ absent, jamais null. Une liste facultative vide aussi : à écrire absente, sinon un index unique peut
  compter la liste vide comme une valeur (à vérifier à l'essai).
- `uniques[]` : `ignore_absents` : deux documents sans l'un des champs coexistent. `si` : l'unicité ne vaut qu'entre ceux qui remplissent la condition.
- `index[]` : `champs` dans l'ordre, avec `sens` ; `cles` (DynamoDB) : partition, tous cherchés par égalité, puis tri.
- `regles[].type` : valeurs, intervalle, comparaison, condition, exclusion, format (`dialectes.base.expression_reguliere`), maximum,
  cle_tableau, transitions, verrou, sous_type. Même sens que dans `dialectes/base.py` ; une règle ne vaut que si ses champs sont remplis.
- `lectures[]` : accès calculé (`acces`, `par`), `filtre` avec les champs du document de départ, `tri` (`de` : document trié), `tri_par` (base,
  application, ou null). Une `valeur` est un exemple. `suit[]` : les autres documents ; `de` : celui d'où l'on vient (0 : le départ, n : le n-ième de
  `suit`) ; `acces`, `par` et `filtre` à eux. `avant` : à lire avant celui d'où l'on vient, dans l'ordre inverse de `suit` ; il donne la valeur à y
  chercher : son id pour `reference`, ou sa `reference` pour l'id si `inverse`. Sans `avant`, il se lit ensuite, à partir de ce document.
  Ces champs sont facultatifs : `l.get("filtre") is None` pour un plan plus ancien. `remarque` est pour la personne, jamais à relire.
- `hors_base` : déjà écrit d'après GARANTIES ; ne le répète pas dans `non_traduits`. Y mettre ce que le plan ne dit pas : avec DynamoDB et
  Firestore, une écriture simple remplace un document de même clé, sauf condition à l'écriture.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from types import ModuleType

from moteur.dialectes.base import BaseIndisponible

__all__ = ["BaseIndisponible", "Essai", "FICHIERS", "GARANTIES_CLES", "ISSUES", "defauts", "mal_nommes"]

FICHIERS = {"mongodb": ("*.mongodb.js",), "dynamodb": ("schema.dynamodb/*.json", "lectures.dynamodb.json"),
            "firestore": ("firestore.rules", "firestore.indexes.json")}
EMULEES = ("dynamodb", "firestore")     # pas de vrai moteur à installer : un émulateur officiel seulement
GENERALES = ("obligation", "type", "longueur", "structure_fermee", "minimum_imbrique", "maximum_imbrique", "reference", "suppression", "defaut", "copie")
REGLES = ("valeurs", "intervalle", "comparaison", "condition", "exclusion", "format", "maximum", "cle_tableau", "transitions", "verrou", "sous_type")
UNIQUES = ("unique", "unique_si", "unique_si_vide", "unique_si_liste", "unique_absents_liste")
GARANTIES_CLES = (*GENERALES, *REGLES, *UNIQUES, "cle", "transaction")
VALEURS = ("base", "structure", "client", "application")
TRANSACTIONS = ("oui", "sous_condition", "non")
FONCTIONS = ("fichiers", "non_traduits", "disponible", "essayer")
ISSUES = {"accepte": "accepté, comme attendu", "refuse": "refusé par la base, pour la raison attendue",
          "application": "accepté par la base : refus à programmer dans l'application", "sans_objet": "impossible à écrire : la forme du document l'exclut",
          "non_joue": "non joué", "echec": "non conforme"}
RESERVES = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?")


@dataclass
class Essai:
    """Ce qu'une base jetable a montré. `cas` : identifiant -> (issue, détail) ; le détail est exigé pour `echec`, `non_joue` et `sans_objet`."""
    problemes: list[str] = field(default_factory=list)          # script refusé, structure relue différente du plan…
    cas: dict[str, tuple[str, str]] = field(default_factory=dict)
    non_verifies: list[str] = field(default_factory=list)       # ce que cet essai ne prouve pas
    support: str = "base"                                       # ou « emulateur »

    def controler(self, exemples: dict) -> list[str]:
        """Problèmes de l'essai, et cas oubliés ou classés contre ce qu'ils attendent."""
        pb, voulus = list(self.problemes), {c["id"]: c["attendu"] for c in exemples["cas"]}
        if self.support not in ("base", "emulateur"):
            pb.append(f"essai : support « {self.support} » inconnu")
        pb += [f"{i} : résultat d'un cas qui n'existe pas" for i in self.cas if i not in voulus]
        for i, attendu in voulus.items():
            issue, detail = self.cas.get(i, (None, ""))
            if issue is None:
                pb.append(f"{i} : cas passé sous silence par l'essai")
            elif issue not in ISSUES:
                pb.append(f"{i} : issue « {issue} » inconnue")
            elif issue == "echec":
                pb.append(f"{i} : {detail or 'non conforme, sans explication'}")
            elif issue in ("non_joue", "sans_objet") and not detail:
                pb.append(f"{i} : {ISSUES[issue]}, sans dire pourquoi")
            elif issue != "non_joue" and (issue == "accepte") != (attendu == "accepte"):
                pb.append(f"{i} : « {ISSUES[issue]} », alors que le cas attend « {attendu} »")
        return pb

    def nombres(self) -> dict[str, int]:
        return {k: sum(issue == k for issue, _ in self.cas.values()) for k in ISSUES if k != "echec"}


def defauts(nom: str, module: ModuleType) -> list[str]:
    """Écarts d'un traducteur au contrat : à lancer aussi dans ses propres tests."""
    pb = [f"traducteur {nom} : {f}() manque" for f in FONCTIONS if not callable(getattr(module, f, None))]
    table = getattr(module, "GARANTIES", None)
    if not isinstance(table, dict):
        return [*pb, f"traducteur {nom} : table GARANTIES absente"]
    for k, v in table.items():
        if k not in GARANTIES_CLES:
            pb.append(f"traducteur {nom} : garantie « {k} » inconnue")
        elif v not in (TRANSACTIONS if k == "transaction" else VALEURS):
            pb.append(f"traducteur {nom} : garantie {k} = « {v} », valeur inconnue")
    return pb


def mal_nommes(nom: str, noms: list[str]) -> list[str]:
    """Fichiers qui sortiraient de `sortie/`, écraseraient ceux d'un autre, ou que Windows refuse."""
    pb, vus = [], set()
    for f in noms:
        morceaux = f.split("/")
        propre = all(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", m) and not m.endswith(".") for m in morceaux)
        if not propre or not any(m.count("/") == f.count("/") and fnmatchcase(f, m) for m in FICHIERS.get(nom, ())):
            pb.append(f"traducteur {nom} : nom de fichier « {f} » refusé, attendu {' ou '.join(FICHIERS.get(nom, ())) or 'aucun'}")
        elif any(RESERVES.fullmatch(m) for m in morceaux):
            pb.append(f"{f} : Windows réserve ce nom ; renomme l'entité ou l'association")
        elif f.lower() in vus:
            pb.append(f"{f} : deux fichiers ne diffèrent que par les majuscules ; renomme une entité ou une association")
        vus.add(f.lower())
    return pb
