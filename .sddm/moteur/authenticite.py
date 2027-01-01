"""Une validation écrite hors du moteur se voit.

`validation.py` signe chaque version avec une clé gardée hors du projet, dans le dossier personnel de l'utilisateur, et l'inscrit
au registre du projet, à côté de la clé : un fichier par dossier de projet, signé lui aussi. Une validation ni signée ici ni
inscrite est fausse, sauf si l'utilisateur la reconnaît dans le chat : `projet.py adopter <projet>`.
- Dossier renommé ou copié : il n'a pas de registre, ses signatures suffisent. Dossier connu : une version validée ailleurs y est refusée.
- Autre poste : sa signature ne se vérifie pas ici. L'utilisateur déclare ce poste ; ses versions passent alors, et `statut` le dit.
Limite, à dire : un programme qui a les droits de l'utilisateur peut lire la clé. Cela détecte un contournement, cela ne l'empêche pas.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path

from moteur.commun import charger

CLE = Path.home() / ".sddm" / "cle-validation"


def remede(projet: Path) -> str:
    return (f"Lance python .sddm/moteur/projet.py adopter {projet.name}, et pose à l'utilisateur la question rendue : lui seul sait si ce sont ses "
            "validations. Sinon, il remet versions/ et modele/approbations.json depuis une sauvegarde")


def _cle(creer: bool = False) -> bytes | None:
    if creer and not CLE.is_file():
        CLE.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(CLE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w", encoding="ascii") as f:
                f.write(secrets.token_hex(32))
    return CLE.read_bytes() if CLE.is_file() else None


def _poste(cle: bytes) -> str:
    return hashlib.sha256(b"poste" + cle).hexdigest()[:12]


def _hmac(cle: bytes, quoi: str, texte: str) -> str:
    return hmac.new(cle, f"{quoi}\n{texte}".encode(), "sha256").hexdigest()


def _egal(valeur: object, attendue: str) -> bool:
    return hmac.compare_digest(str(valeur).encode(), attendue.encode())


def signer(v: dict) -> dict:
    """Le sceau seul est signé, pas le nom du dossier : il couvre le contenu et, de proche en proche, tout l'historique d'avant."""
    cle = _cle(creer=True)
    return {**v, "signature": {"poste": _poste(cle), "valeur": _hmac(cle, "validation", v["sceau"])}}


# --- l'accord vu par le garde-fou -------------------------------------------------------------------
# Le garde-fou a lu le « Oui » dans la conversation ; il le dit au moteur par un jeton signé, qui sert une fois. Une commande qui le contourne n'en a pas.
DUREE = 600


def _jeton(repere: str) -> Path:
    return CLE.parent / "accords" / f"{repere}.json"


def deposer_accord(repere: str) -> None:
    f, quand = _jeton(repere), int(time.time())
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"quand": quand, "valeur": _hmac(_cle(creer=True), "accord", f"{repere} {quand}")}), encoding="ascii")


def prendre_accord(repere: str) -> bool:
    """Vrai si le garde-fou a vu cet accord. Le jeton est détruit, bon ou mauvais."""
    f, cle = _jeton(repere), _cle()
    try:
        x = json.loads(f.read_text(encoding="ascii"))
        return bool(cle) and 0 <= time.time() - x["quand"] + 5 <= DUREE + 5 and _egal(x["valeur"], _hmac(cle, "accord", f"{repere} {x['quand']}"))
    except (OSError, ValueError, KeyError, TypeError):
        return False
    finally:
        f.unlink(missing_ok=True)


def garde_fou_attendu() -> bool:
    """Claude Code donne la conversation au garde-fou : un accord sans jeton y est toujours faux. Ailleurs, rien ne peut le vérifier."""
    return bool(os.environ.get("CLAUDECODE"))


# --- registre --------------------------------------------------------------------------------------
def _dossier(projet: Path) -> str:
    return os.path.normcase(projet.resolve())


def _fichier(projet: Path) -> Path:
    return CLE.parent / "projets" / f"{hashlib.sha256(_dossier(projet).encode()).hexdigest()[:16]}.json"


def _lire(f: Path, cle: bytes | None) -> dict | None:
    """Un registre absent, illisible ou retouché ne prouve rien : il est ignoré."""
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
        return r if cle and _egal(r.pop("valeur"), _hmac(cle, "registre", json.dumps(r, sort_keys=True))) else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def inscrire(projet: Path, neuves: set[str] = frozenset(), postes: set[str] = frozenset()) -> None:
    """Inscrit l'historique présent, que l'appelant vient de vérifier ou de faire adopter, et les versions qu'il va écrire."""
    from moteur import versions
    cle, f = _cle(creer=True), _fichier(projet)
    versions_, approbations = _presentes(projet)
    r = {"dossier": _dossier(projet), "connues": sorted({s for _, s, _ in versions_} | set(approbations.values()) | set(neuves)),
         "postes": sorted({*((_lire(f, cle) or {}).get("postes", [])), *postes})}
    if _lire(f, cle) == r:
        return
    f.parent.mkdir(parents=True, exist_ok=True)
    versions.deposer(f, {**r, "valeur": _hmac(cle, "registre", json.dumps(r, sort_keys=True))})


# --- vérification ----------------------------------------------------------------------------------
def _presentes(projet: Path) -> tuple[list[tuple[int, str, object]], dict[str, str]]:
    """(numéro, sceau, signature) de chaque version, puis les approbations qui n'en citent aucune."""
    out = []
    for f in sorted(x for x in (projet / "versions").glob("*.json") if re.fullmatch(r"\d{4,}", x.stem)):
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
            out.append((int(f.stem), str(v["sceau"]), v.get("signature")))
        except (UnicodeDecodeError, ValueError, KeyError, AttributeError, TypeError):
            continue        # fichier illisible : dit par `versions`
    fiche = charger(projet, "approbations") or {}
    return out, {k: f"{k}:{x.get('sha256')}" for k, x in fiche.items() if "version" not in x}


def examiner(projet: Path) -> tuple[list[str], list[str], set[str]]:
    """Ce qui trahit une validation écrite à la main, ce qui passe sans être vérifié, et les postes inconnus."""
    cle = _cle()
    registre = _lire(_fichier(projet), cle)
    connues, postes = set((registre or {}).get("connues", [])), set((registre or {}).get("postes", []))
    versions_, approbations = _presentes(projet)
    faux, nues, ailleurs, inconnus, dits = [], [], [], set(), []
    if registre is None:        # dossier neuf, renommé ou copié : ce qui a été adopté ailleurs le reste
        autres = [r for f in sorted((CLE.parent / "projets").glob("*.json")) if (r := _lire(f, cle))]
        connues = {s for r in autres for s in r["connues"]}
        if d := [r["dossier"] for r in autres if {s for _, s, _ in versions_} & set(r["connues"])]:
            dits.append(f"validations faites dans {' et '.join(d)}, dont ce dossier est une copie ou le nouveau nom")
    for n, sceau, s in versions_:
        poste = s.get("poste") if isinstance(s, dict) else None
        ici = cle is not None and poste == _poste(cle)
        if s is not None and not ici:
            ailleurs.append(str(n))
            if sceau not in connues and poste not in postes:
                inconnus.add(str(poste))
                faux.append(f"la version {n} est signée par un poste inconnu, {poste}")
        elif s is None:
            if sceau in connues:
                nues.append(str(n))
            else:
                faux.append(f"la version {n} n'est pas signée")
        elif sceau in connues:
            continue
        # La seconde forme est celle d'avant le registre : elle contenait le nom du dossier.
        elif not any(_egal(s.get("valeur"), _hmac(cle, quoi, sceau)) for quoi in ("validation", projet.name)):
            faux.append(f"la version {n} porte une fausse signature, ou une ancienne d'avant un changement de nom du dossier")
        elif registre is not None:
            faux.append(f"la version {n} a été validée dans un autre dossier, pas dans celui-ci")
    faux += [f"l'approbation de {k} ne cite aucune version" for k, x in approbations.items() if x not in connues]
    if nues or connues & set(approbations.values()):
        dits.append("validations sans signature, adoptées par l'utilisateur" + (f" : versions {', '.join(nues)}" if nues else ""))
    if ailleurs:
        dits.append(f"validations signées sur un autre poste, impossibles à vérifier ici : versions {', '.join(ailleurs)}")
    return faux, dits, inconnus


def verifier(projet: Path) -> tuple[list[str], list[str]]:
    """Ce qui bloque, avec le remède, puis ce qui est à dire sans bloquer."""
    from moteur import versions
    faux, dits, _ = examiner(projet)
    if not faux:
        versions.toutes(projet)     # version citée absente, sans sceau ou modifiée, approbation qui ne lui correspond pas : ErreurProjet
    return [f"Validations non reconnues : {' ; '.join(faux)}. Rien ne prouve qu'elles viennent de l'utilisateur. {remede(projet)}"] if faux else [], dits
