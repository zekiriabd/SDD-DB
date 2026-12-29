"""Contrat des traducteurs et outils communs.

Chaque module `moteur/dialectes/<nom>.py` expose :

    NOM, LIBELLE
    generer(mpd) -> str            script complet, exécutable dans le client officiel de la base ; déterministe
    type_catalogue(colonne) -> str type tel que `lire` le rend, pour la comparaison
    type_affiche(colonne) -> str   facultatif : type à montrer, si `type_catalogue` ajoute des détails
    nom_physique(nom) -> str       nom tel que le catalogue le rend
    citer(nom) -> str              nom cité dans une instruction
    litteral(valeur, base) -> str  valeur SQL ; `base` est le type neutre
    noms_triggers(table) -> list[str]
    predicat(table, unicité) -> str   condition d'une unicité, telle que le script l'écrit
    ENTETE_TESTS, DEBUT_CAS, FIN_CAS  habillage du fichier de cas, rejouable dans le client officiel
    table_lue(nom) -> str          facultatif : table lue par une sous-requête, si la citer ne suffit pas
    table_catalogue(table) -> str  facultatif : table telle que `lire` la nomme, si `nom_physique` ne suffit pas
    index_utiles(table) -> list    facultatif : index simples réellement créés, si une unicité en rend inutiles
    base_jetable() -> gestionnaire de contexte qui rend une `Base`, et supprime tout à la fin

Une `Base` expose :

    executer(script) -> list[str]           messages d'erreur ([] si tout passe) ; découpe le script comme le client
    jouer(instructions) -> tuple[int, str] | None
                                            joue les instructions dans une transaction TOUJOURS annulée ;
                                            rend (indice, message) de la première en échec, sinon None ;
                                            un UPDATE ou DELETE sans ligne trouvée rend AUCUNE_LIGNE
    interroger(preparation, select) -> tuple[list | None, str | None]
                                            joue la préparation puis la lecture, dans une transaction TOUJOURS annulée ;
                                            rend (lignes, None), ou (None, message)
    lire() -> dict                          structure réelle, au format de `attendu`

Format comparé : {table: {"colonnes": {nom: [type, nullable, auto]}, "pk": [..], "uniques": [[..]],
"fks": [[[cols], table, [cols cibles], action]], "checks": [noms], "index": [[..]], "triggers": [noms]}}
avec les listes de listes triées, et l'ordre des colonnes conservé à l'intérieur d'une clé.

Sens des éléments du schéma neutre :

- unique, `ignore_nuls` vrai : plusieurs lignes à NULL coexistent, les valeurs présentes restent uniques.
- colonne `auto` : numéro généré par la base ; avec `numero_fourni`, facultatif, on peut aussi l'écrire soi-même. Défaut `{"fonction": "uuid"}` : UUID généré par la base,
  ordonné dans le temps quand le moteur le permet. `{"fonction": "uuid_aleatoire"}` : imprévisible, pour un
  identifiant visible à l'extérieur. `{"fonction": "maintenant"}` (date_heure) : l'instant en UTC, quelle que
  soit la session. `{"fonction": "aujourd_hui"}` (date) : le jour vu par la base.
- colonne `calcul`, facultatif : la base calcule la valeur à partir de colonnes de la même table, et refuse qu'on l'écrive. Voir
  `calcul.py` ; arrondi au plus proche, la moitié s'éloigne de zéro. `lire` ajoute au type ce que rend `calcul.relire`.
- table `schema`, facultatif, le même pour toutes : schéma créé par le script s'il n'est pas celui de la base.
- type `flottant` : 64 bits, approché. `json` : texte JSON contrôlé par la base, jamais dans une clé, un index ou une
  règle. `date_heure_fuseau` : un instant ; deux écritures du même instant sont égales. Le décalage saisi n'est pas
  toujours gardé.
- type `classement`, facultatif, sur un texte : quand deux textes sont égaux, pour les unicités et les
  comparaisons entre colonnes. `sensible`, `insensible_casse` (« A » = « a »), `insensible_casse_accents`
  (« É » = « e »). Absent : le classement habituel de la base. Les valeurs écrites dans une règle (listes, états,
  verrous) se comparent toujours exactement.
- unique `condition`, facultatif : l'unicité ne vaut qu'entre les lignes qui remplissent la condition. Une telle unicité
  n'identifie pas une ligne, et ne sert pas d'index à une clé étrangère.
- condition : {"colonne", "valeurs"}, comparaison exacte, ou {"colonne", "vide"}. Une colonne vide n'a aucune des valeurs.
- check `condition` : quand `si` est vrai, les `obligatoires` sont remplies et les `vides` sont vides.
- check `presence` : combien de ces `colonnes` sont remplies, `au_plus_un`, `au_moins_un` ou `exactement_un`.
- check `format` : le texte entier suit l'un des `modeles`. Voir `jetons`.
- table `maximums`, facultatif : au plus `max` lignes de cette table ont la même `colonne`, lien vers `table`.`cible` ;
  avec une `condition`, seules les lignes qui la remplissent comptent. Une modification qui n'ajoute pas de ligne au
  compte passe toujours. Deux ajouts simultanés ne dépassent pas le nombre.
- transitions : à l'insertion, la valeur doit être dans `initiales` ; à la modification, un changement de
  valeur doit figurer dans `transitions` (ne pas changer la valeur est permis). `interdit_si` : le passage à
  `vers` est refusé s'il existe dans `table` une ligne liée (`liens` : [colonne de cette table, colonne de
  l'autre]) dont `colonne` est dans `valeurs`.
- verrou sans `liens` : une ligne dont l'ANCIENNE `colonne` est dans `valeurs` ne se supprime pas, et ne se
  modifie pas, sauf ses `colonnes_libres`. Une valeur réécrite à l'identique n'est pas une modification ;
  NULL compte comme une valeur.
- verrou avec `liens` ([colonne de cette table, colonne de la table de `condition`]) : insertion,
  modification et suppression refusées si la ligne liée, ancienne ou nouvelle, a sa `colonne` dans
  `valeurs`. `colonnes_libres` s'applique aux modifications.
- `suppression: cascade` : supprimer le parent supprime les lignes. Le verrou de la ligne liée ne doit pas
  empêcher cette cascade quand le parent lui-même est supprimable.
- `suppression: annuler` : supprimer le parent garde la ligne et vide sa clé étrangère, qui est facultative. C'est une
  modification de la ligne : le verrou qui la fige la refuse, sauf s'il vient du parent supprimé lui-même.
- Triggers : corrects pour une instruction portant sur PLUSIEURS lignes. Message court en français, qui nomme
  la table et la règle (`justifie_par`).
- Tout nom est cité : `order` est un nom de colonne valide. Les textes contiennent apostrophes et accents.
"""
from __future__ import annotations

import math
import re
from collections.abc import Callable
from datetime import datetime
from types import ModuleType

from moteur import calcul

AUCUNE_LIGNE = "aucune ligne touchée"


def flottant(valeur) -> str:
    """Littéral à exposant : la base y lit un flottant, pas un décimal exact."""
    n = float(valeur)
    if not math.isfinite(n):
        raise ValueError(f"{valeur} n'est pas un nombre sur 64 bits")
    s = repr(n)
    return s if "e" in s else f"{s}e0"


def instant(valeur) -> datetime:
    d = datetime.fromisoformat(str(valeur))
    if d.tzinfo is None:
        raise ValueError(f"{valeur} : fuseau horaire attendu, par exemple +02:00 ou Z")
    return d


def insensible(colonne: dict) -> bool:
    """La colonne confond des textes différents : une règle doit alors imposer elle-même la comparaison exacte."""
    return colonne["type"].get("classement") in ("insensible_casse", "insensible_casse_accents")


def sans_effet(sql: str, lignes: int) -> bool:
    """UPDATE ou DELETE qui ne trouve rien : le cas ne teste pas ce qu'il annonce."""
    return lignes == 0 and sql.lstrip()[:6].upper() in ("UPDATE", "DELETE")


PRESENCE = {"au_plus_un": "<= 1", "au_moins_un": ">= 1", "exactement_un": "= 1"}


def condition(c: dict, colonne: str, parmi: Callable[[list], str]) -> str:
    """SQL d'une condition ; `parmi(valeurs)` écrit la comparaison exacte à une liste."""
    if "vide" in c:
        return f"{colonne} IS {'' if c['vide'] else 'NOT '}NULL"
    return parmi(c["valeurs"])


def presence(e: dict, citer: Callable[[str], str]) -> str:
    return " + ".join(f"CASE WHEN {citer(c)} IS NOT NULL THEN 1 ELSE 0 END" for c in e["colonnes"]) + f" {PRESENCE[e['mode']]}"


def obligation(e: dict, si: str, citer: Callable[[str], str]) -> str:
    suites = [f"{citer(c)} IS NOT NULL" for c in e["obligatoires"]] + [f"{citer(c)} IS NULL" for c in e["vides"]]
    return f"NOT ({si}) OR ({' AND '.join(suites)})"


JETON_FORMAT = re.compile(r"\{(\w+)(?::(\d+))?\}|([^{}])")


def jetons(modele: str) -> list[tuple[str, int | str]]:
    """Un modèle de texte, morceau par morceau : ("chiffre", 4) pour {chiffre:4}, ("", "F") pour un caractère écrit tel quel.

    `texte` vaut un caractère ou plus, quels qu'ils soient ; les lettres sont celles de A à Z, sans accent."""
    return [("", c) if c else (genre, int(n or 1)) for genre, n, c in JETON_FORMAT.findall(modele)]


CLASSES = {"chiffre": "[0-9]", "majuscule": "[A-Z]", "minuscule": "[a-z]", "lettre": "[A-Za-z]", "alphanumerique": "[A-Za-z0-9]"}


def expression_reguliere(modele: str, classes: dict[str, str] = CLASSES) -> str:
    """Sans début ni fin : chaque base a sa façon de dire « le texte entier »."""
    out = ""
    for genre, x in jetons(modele):
        if not genre:
            out += "\\" + x if x in r"\.[]()*+?|^$" else x
        else:
            out += ".+" if genre == "texte" else classes[genre] + (f"{{{x}}}" if x > 1 else "")
    return out


def empreinte(predicat: str, colonnes: list[str]) -> list[str]:
    """Ce que dit la condition d'une unicité, sans sa mise en forme : chaque base la réécrit à sa façon."""
    chaine = r"'((?:[^']|'')*)'"
    reste = re.sub(r"::[a-z ]+(\[\])?", " ", re.sub(chaine, " ", predicat).lower())
    noms = [c for c in colonnes if re.search(rf"(?<!\w){re.escape(c.lower())}(?!\w)", reste)]
    for c in noms:
        reste = re.sub(rf"(?<!\w){re.escape(c.lower())}(?!\w)", " ", reste)
    valeurs = re.findall(chaine, predicat) + re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])|\btrue\b|\bfalse\b", reste)
    mots = [mot for mot, motif in (("vide", r"is\s+null"), ("rempli", r"is\s+not\s+null")) if re.search(motif, reste)]
    return [f"SI {' '.join(sorted(noms))} : {', '.join(sorted(valeurs) + mots)}"]


class BaseIndisponible(RuntimeError):
    """La base de test ne peut pas être démarrée : le script reste « non testé »."""


def couvert_par_une_unicite(t: dict, i: dict) -> bool:
    """Vrai si une unicité de la table commence par les colonnes de l'index, dans le même ordre."""
    return any(u["colonnes"][:len(i["colonnes"])] == i["colonnes"] for u in t["uniques"] if not u.get("condition"))


def index_utiles(d: ModuleType, t: dict) -> list[dict]:
    """Le schéma neutre demande un index par clé étrangère ; le dialecte dit lesquels il crée vraiment."""
    return getattr(d, "index_utiles", lambda table: table["index"])(t)


def attendu(d: ModuleType, mpd: dict) -> dict:
    n = d.nom_physique
    out = {}
    for t in mpd["tables"]:
        out[getattr(d, "table_catalogue", lambda x: n(x["nom"]))(t)] = {
            "colonnes": {n(c["nom"]): [d.type_catalogue(c) + calcul.attendu(c, n), c["nullable"], c["auto"]] for c in t["colonnes"]},
            "pk": [n(c) for c in t["cle_primaire"]["colonnes"]],
            "uniques": sorted([n(c) for c in u["colonnes"]] + (empreinte(d.predicat(t, u), [n(c["nom"]) for c in t["colonnes"]])
                                                               if u.get("condition") else []) for u in t["uniques"]),
            "fks": sorted([[n(c) for c in f["colonnes"]], n(f["table"]), [n(c) for c in f["colonnes_cibles"]],
                           f["suppression"]] for f in t["cles_etrangeres"]),
            "checks": sorted(n(c["nom"]) for c in t["checks"]),
            "index": sorted([n(c) for c in i["colonnes"]] for i in index_utiles(d, t)),
            "triggers": sorted(n(x) for x in d.noms_triggers(t)),
        }
    return out


def ecarts(voulu: dict, reel: dict, chemin: str = "") -> list[str]:
    if isinstance(voulu, dict) and isinstance(reel, dict):
        out = []
        for k in sorted(voulu.keys() | reel.keys()):
            ici = f"{chemin}.{k}" if chemin else k
            if k not in reel:
                out.append(f"{ici} : absent de la base")
            elif k not in voulu:
                out.append(f"{ici} : en trop dans la base")
            else:
                out += ecarts(voulu[k], reel[k], ici)
        return out
    return [] if voulu == reel else [f"{chemin} : attendu {voulu}, trouvé {reel}"]
