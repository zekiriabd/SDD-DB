"""Le moteur écrit lui-même le script des bases qu'il sait traduire, et l'essaie sur une base jetable. Sans IA.

SQL Server, PostgreSQL, MySQL et Oracle : tables, clés, contrôles, index, cycles de vie, verrous et maximums viennent du schéma validé. L'agent n'écrit que
les vues et les règles en clair, dans `scripts/<base>.sql`, sans aucun CREATE TABLE. S'il y met des CREATE TABLE, son script remplace celui du moteur, et il
est comparé en entier. MongoDB, Firestore et DynamoDB, quand le projet n'a que des bases NoSQL : tout vient du plan des documents.
Un essai se fait dans une base neuve, au nom tiré au hasard, que le moteur crée puis supprime. Sans serveur, rien n'est installé : l'essai dit ce qui manque.
Ce que l'agent a écrit passe par `securite` juste avant d'être joué, même s'il y est déjà passé à la livraison.
"""
from __future__ import annotations

import copy
import re
from pathlib import Path
from types import ModuleType

from moteur import dialectes, dialectes_documents, neutre, securite
from moteur.commun import ErreurProjet, charger
from moteur.dialectes.base import BaseIndisponible, attendu, ecarts

SANS_CAS = {"preparation": [], "cas": [], "lectures": []}


def module(mpd: dict, base: str) -> ModuleType | None:
    """Le traducteur de cette base pour ce schéma. None : l'agent écrit tout."""
    if mpd["type"] == "relationnel":
        return dialectes.charger(base) if base in dialectes.RELATIONNELS else None
    return dialectes_documents.charger(base)


def plan(projet: Path, base: str) -> dict:
    """Le schéma à traduire. Avec plusieurs bases NoSQL, chacune a son plan : elles ne garantissent pas les mêmes choses."""
    mpd = neutre.schema(projet)
    if mpd["type"] == "relationnel" or mpd["garanties"]["moteur"] == base or dialectes_documents.charger(base) is None:
        return mpd
    return neutre.construire(projet, base)[0]


def ecrire(mpd: dict, base: str) -> dict[str, str] | None:
    """{nom de fichier: contenu}, ou None sans traducteur. ErreurProjet : ce que cette base ne peut pas garder, et quoi changer."""
    d = module(mpd, base)
    if d is None:
        return None
    try:
        rendu = [{f"{base}.sql": d.generer(copy.deepcopy(mpd))} if mpd["type"] == "relationnel" else d.fichiers(copy.deepcopy(mpd)) for _ in range(2)]
    except ValueError as exc:
        raise ErreurProjet(str(exc)) from exc
    if rendu[0] != rendu[1]:
        raise ErreurProjet("le script change d'une écriture à l'autre : défaut du moteur, à signaler")
    return rendu[0]


def refus(projet: Path, mpd: dict) -> list[str]:
    """Ce qu'une des bases choisies refuserait, dit avant la validation : après, il faudrait tout revalider."""
    pb = []
    for b in charger(projet, "cadrage").get("bases", []):
        try:
            ecrire(mpd if mpd["type"] == "relationnel" or mpd["garanties"]["moteur"] == b or module(mpd, b) is None else neutre.construire(projet, b)[0], b)
        except (ErreurProjet, ValueError) as exc:
            pb.append(f"{b} : {exc}")
    return pb


def a_completer(mpd: dict, base: str) -> list[str] | None:
    """Ce que l'agent ajoute au script du moteur : vues et règles en clair. None : le moteur n'écrit pas cette base."""
    if module(mpd, base) is None:
        return None
    if mpd["type"] != "relationnel":
        return []
    return [f"VUE {v['nom']}" for v in mpd.get("vues", [])] + [f"RÈGLE {r['id']}" for r in mpd.get("regles", [])]


def est_complet(texte: str) -> bool:
    """Le script de l'agent crée-t-il lui-même les tables ?"""
    return re.search(r"^\s*CREATE\s+(?:\w+\s+)*?TABLE\b", re.sub(r"--[^\n]*|/\*.*?\*/", " ", texte, flags=re.S), re.I | re.M) is not None


def assembler(debut: str, ajout: str, base: str) -> str:
    """Le script du moteur, puis ce que l'agent ajoute. Sur SQL Server et PostgreSQL, tout est créé, ou rien : la part de l'agent est dans la même transaction."""
    plus = f"-- Vues et règles particulières\n{ajout.strip()}" if ajout.strip() else ""
    if base == "postgresql":
        return "\n\n".join(x for x in (debut.rstrip().removesuffix("COMMIT;").rstrip(), plus, "COMMIT;") if x) + "\n"
    if base == "sqlserver":
        return _tout_ou_rien(debut, plus)
    return f"{debut.rstrip()}\n\n{plus}\n" if plus else debut


SUITE = "GO\nIF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;\nGO"


def _tout_ou_rien(debut: str, plus: str) -> str:
    """Une transaction sur plusieurs lots : après une erreur, plus rien ne s'exécute, et tout s'annule à la fin."""
    lots = [x.strip("\n") for t in (debut, plus) for x in re.split(r"^[ \t]*GO[ \t]*$", t, flags=re.M | re.I) if x.strip()]
    return "\n".join([
        lots[0], "GO", "", "-- Tout est créé, ou rien. Sans la ligne « Terminé » à la fin, rien n'a été créé.", "SET XACT_ABORT ON;", "BEGIN TRANSACTION;", "GO", "",
        *(f"{x}\n{SUITE}\n" for x in lots[1:]),
        "COMMIT TRANSACTION;", "PRINT N'Terminé : tout est créé.';", "GO", "SET NOEXEC OFF;", "GO", "IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;", "GO", ""])


# --- essai -------------------------------------------------------------------------------------------
def essayer(mpd: dict, base: str, debut: dict[str, str] | None, ajout: str, exemples: dict | None = None) -> dict:
    """Joue le script dans une base neuve, puis relit sa structure. `verdict` : essaye, echec, ou non_essaye avec sa raison."""
    d = module(mpd, base)
    if d is None:
        return {"verdict": "non_essaye", "raison": "le moteur ne sait pas ouvrir cette base"}
    moteur = "\n".join((debut or {}).values())
    if pb := securite.controler(ajout, base, "ajout" if debut else "entier", moteur):
        return {"verdict": "refuse", "problemes": pb}
    try:
        pb, dit = _documents(d, mpd, debut or {}, exemples) if mpd["type"] != "relationnel" else (_tables(d, mpd, base, moteur, ajout), None)
    except BaseIndisponible as exc:
        return {"verdict": "non_essaye", "raison": str(exc)}
    return {"verdict": "echec", "problemes": pb} if pb else {"verdict": "essaye", **({"support": dit} if dit else {})}


def _tables(d: ModuleType, mpd: dict, base: str, debut: str, ajout: str) -> list[str]:
    """Le texte joué est exactement celui qui est livré, et la structure se relit après la part de l'agent."""
    with d.base_jetable() as b:
        pb = b.executer(assembler(debut, ajout, base) if debut else ajout)
        if not pb:
            lue, voulue = b.lire(), attendu(d, mpd)
    if pb:
        dit = "exécution"
        if debut and ajout.strip():     # à qui la faute ? Les tables, jouées seules, le disent
            with d.base_jetable() as b:
                dit = "exécution" if b.executer(assembler(debut, "", base)) else "vues et règles"
        return [f"{dit}, {e}" for e in pb]
    if debut and ajout.strip():
        _sans_les_ajouts(voulue, lue)
    if not debut:       # script écrit en entier par l'agent : types, contrôles et index peuvent s'écrire autrement, et le texte les a déjà comparés
        for t in [*lue.values(), *voulue.values()]:
            t.update(triggers=[], checks=[], index=[], uniques=[], colonnes={k: x[1:] for k, x in t["colonnes"].items()})
    return [f"structure, {e}" for e in ecarts(voulue, lue)]


def _sans_les_ajouts(voulue: dict, lue: dict) -> None:
    """Les règles de l'agent ajoutent des contrôles, des index et des triggers : ils sont permis. Ce que le moteur a posé doit être encore là, inchangé."""
    for n, t in lue.items():
        for k in ("checks", "index", "uniques", "triggers", "fks"):
            t[k] = [x for x in t[k] if x in voulue.get(n, {}).get(k, [])]


def _documents(d: ModuleType, mpd: dict, fichiers: dict[str, str], exemples: dict | None) -> tuple[list[str], str]:
    possible, raison = d.disponible()
    if not possible:
        raise BaseIndisponible(raison or "aucune base d'essai disponible")
    cas = {**SANS_CAS, **(exemples or {})}
    essai = d.essayer(dict(fichiers), copy.deepcopy(mpd), copy.deepcopy(cas))
    return essai.controler(cas), essai.support


def essayer_evolution(ancien: dict, neuf: dict, base: str, script: str, permis: set[str]) -> dict:
    """Le script d'évolution mène-t-il vraiment du schéma d'avant à l'actuel ? Sur des tables vides : les données de la vraie base ne sont pas essayées."""
    if (d := module(neuf, base)) is None:
        return {"verdict": "non_essaye", "raison": "le moteur ne sait pas ouvrir cette base"}
    if pb := securite.controler(script, base, "evolution", d.generer(copy.deepcopy(neuf)), permis):
        return {"verdict": "refuse", "problemes": pb}
    try:
        with d.base_jetable() as b:
            if b.executer(d.generer(copy.deepcopy(ancien))):
                return {"verdict": "non_essaye", "raison": "le schéma d'avant ne se recrée pas : il a sans doute été écrit à la main"}
            pb = [f"exécution, {e}" for e in b.executer(script)]
            if not pb:
                voulue, lue = attendu(d, neuf), b.lire()
                for n, t in lue.items():        # les triggers des règles en clair ne sont pas dans le schéma
                    t["triggers"] = [x for x in t["triggers"] if x in voulue.get(n, {}).get("triggers", []) or not re.search(r"rg[_-]?\d+", x, re.I)]
                pb = [f"structure, {e}" for e in ecarts(voulue, lue)]
    except BaseIndisponible as exc:
        return {"verdict": "non_essaye", "raison": str(exc)}
    except ValueError as exc:
        return {"verdict": "non_essaye", "raison": str(exc)}
    return {"verdict": "echec", "problemes": pb} if pb else {"verdict": "essaye"}
