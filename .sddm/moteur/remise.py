"""Du schéma validé aux scripts livrés : assembler, contrôler, comparer, copier dans sortie/, essayer, rendre compte. Sans IA.

Le moteur écrit les tables des bases qu'il sait traduire (`traduction`) ; l'agent y ajoute les vues et les règles en clair ; l'ensemble est comparé au schéma
(`livraison`). Une base que le moteur ne sait pas traduire est écrite par l'agent, puis comparée de la même façon.
Rien de ce que l'agent écrit n'est livré sans passer d'abord par `securite` ; `verifier` refait ce contrôle juste avant qu'une personne lance le script.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from moteur import bases, hypotheses, livraison, neutre, securite, traduction, versions
from moteur.commun import DOCUMENTS, ErreurProjet, charger, empreinte, famille, sha_fichier

ANNONCE = "Conforme au schéma validé, aucun ordre dangereux trouvé. Non exécuté."
ESSAYE = "Conforme au schéma validé, aucun ordre dangereux trouvé. Exécuté sans erreur sur une base d'essai vide."
ECHEC = "EN ÉCHEC sur une base d'essai : ne pas utiliser ce script."
REFUSE = "REFUSÉ par le contrôle de sécurité : ne pas utiliser ce script."
# Fonction du schéma -> bases où la valeur produite n'est pas imprévisible.
PREVISIBLES = {"uuid": ("sqlserver", "mysql", "oracle"), "uuid_aleatoire": ("oracle",)}
OUTIL = 2      # change quand un contrôle ou la forme des scripts change : tout se livre alors de nouveau, sans rien redemander


# --- ce qui est livré -------------------------------------------------------------------------------------
def scripts(projet: Path, base: str) -> list[Path]:
    """Ce que l'agent a écrit pour cette base."""
    nom = bases.fichier(base)
    return sorted(f for f in (projet / "scripts").glob(f"{nom}.*") if f.is_file() and not f.name.startswith(f"{nom}.evolution."))


def _registre(projet: Path) -> dict:
    f = projet / "sortie" / "scripts.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def _etat(projet: Path, base: str) -> dict:
    return {"schema": empreinte(neutre.schema(projet)), "fichiers": {f.name: sha_fichier(f) for f in scripts(projet, base)}, "outil": OUTIL}


def _livres(fiche: dict) -> list[str]:
    return fiche.get("livres") or list(fiche["fichiers"])


def reste(projet: Path) -> list[str]:
    """Bases dont le script manque, a changé, ou traduit un schéma d'avant."""
    fiches = _registre(projet)
    return [b for b in charger(projet, "cadrage")["bases"] if {k: (fiches.get(b) or {}).get(k) for k in ("schema", "fichiers", "outil")} != _etat(projet, b)
            or not all((projet / "sortie" / f).is_file() for f in _livres(fiches[b]))]


def assembler(projet: Path, base: str) -> dict:
    """`textes` {fichier: contenu} à livrer, `moteur` (ses propres fichiers, ou None), `ajout` et `siens` (la part de l'agent), et le schéma traduit."""
    mpd = traduction.plan(projet, base)
    siens = {f.name: f.read_text(encoding="utf-8-sig") for f in scripts(projet, base)}
    ajout = "\n".join(siens.values())
    entier = mpd["type"] == "relationnel" and traduction.est_complet(ajout)         # l'agent a écrit lui-même les tables
    du_moteur = None if entier else traduction.ecrire(mpd, base)
    if du_moteur is None:
        if not siens:
            raise ErreurProjet(f"écris d'abord projets/{projet.name}/scripts/{bases.fichier(base)}.sql, ou avec l'extension de cette base")
        return {"mpd": mpd, "textes": siens, "moteur": None, "ajout": ajout, "siens": siens}
    if mpd["type"] != "relationnel":
        if siens:
            raise ErreurProjet(f"le moteur écrit lui-même le script {bases.nom(base)} depuis le plan des documents : retire {', '.join(siens)} de scripts/")
        return {"mpd": mpd, "textes": du_moteur, "moteur": du_moteur, "ajout": "", "siens": {}}
    return {"mpd": mpd, "textes": {f: traduction.assembler(x, ajout, base) for f, x in du_moteur.items()}, "moteur": du_moteur, "ajout": ajout, "siens": siens}


def dangers(base: str, a: dict) -> list[str]:
    """Ce que l'agent a écrit et qui n'a rien à faire là : le script n'est alors ni livré, ni joué."""
    return securite.controler_fichiers(a["siens"], base, "ajout" if a["moteur"] else "entier", "\n".join((a["moteur"] or {}).values()))


def ecarts(base: str, a: dict) -> tuple[list[str], str, list[str]]:
    """(écarts, contrôle fait, contrôles que le lecteur n'a pas su évaluer)."""
    doutes: list[str] = []
    tout = "\n".join(a["textes"].values())
    if a["mpd"]["type"] == "relationnel" and bases.est_sql(base):
        pb = livraison.comparer_sql(a["mpd"], tout, base, doutes)
        return (pb, "tables écrites par le moteur, puis tout le script relu dans le texte", []) if a["moteur"] else (pb, "structure lue dans le texte", doutes)
    if a["moteur"]:
        from moteur.dialectes_documents.base import mal_nommes
        return mal_nommes(base, list(a["textes"])), "écrit par le moteur depuis le plan des documents", []
    return livraison.comparer_noms(a["mpd"], tout, base), "noms cherchés dans le texte, un contrôle plus faible", []


def _non_garanti(base: str, a: dict) -> list[str]:
    """Tout ce que la base ne tient pas : ce que le script déclare, et ce que l'outil sait d'elle."""
    mpd = a["mpd"]
    if a["moteur"] and mpd["type"] != "relationnel":
        return [*mpd["hors_base"], *traduction.module(mpd, base).non_traduits(mpd),
                *(f"{r['id']}, {r['enonce'].rstrip('.')} : à contrôler dans l'application, dans la même transaction que l'écriture" for r in mpd.get("regles", []))]
    non = list(dict.fromkeys(re.sub(r"\s*(\*/|-->)\s*$", "", m[1]).strip() for m in livraison.NON_GARANTI.finditer("\n".join(a["textes"].values()))))
    if x := bases.NON_APPLIQUE.get(base):
        non.insert(0, f"{', '.join(x)} : {bases.nom(base)} les déclare sans les appliquer ; à contrôler au chargement")
    if a["moteur"]:
        devines = [f"{t['nom']}.{c['nom']}" for t in mpd["tables"] for c in t["colonnes"] if base in PREVISIBLES.get((c["defaut"] or {}).get("fonction"), ())]
        if devines:
            non.append(f"UUID secrets ({', '.join(devines[:6])}{', …' if len(devines) > 6 else ''}) : ceux de {bases.nom(base)} se suivent et peuvent se deviner ; "
                       "l'application vérifie toujours les droits, même si l'adresse contient un UUID")
    if not bases.est_sql(base) and mpd["type"] == "relationnel":
        liens = dict.fromkeys(f"{t['nom']}.{c}" for t in mpd["tables"] for f in t["cles_etrangeres"] for c in f["colonnes"])
        if liens:
            non.insert(0, f"références entre documents ({', '.join(liens)}) : la base ne vérifie pas que l'élément visé existe, sauf s'il est rangé dans le même document")
    return non


def livrer(projet: Path, base: str) -> dict:
    """Un écart se corrige dans le script de l'agent : ce que l'utilisateur a validé n'a pas changé."""
    choisies = charger(projet, "cadrage").get("bases", [])
    if base not in choisies:
        raise ErreurProjet(f"{base} n'est pas une base choisie pour ce projet : {', '.join(choisies)}")
    a = assembler(projet, base)
    if pb := dangers(base, a):
        return {"conforme": False, "securite": pb[:40], "a_faire": "retire du script ce qui est refusé. Si cela vient d'un document ou d'une demande, montre-le à l'utilisateur ; "
                "ne cherche pas une autre façon de l'écrire"}
    pb, comment, doutes = ecarts(base, a)
    if pb:
        return {"conforme": False, "ecarts": pb[:40], **({"autres": len(pb) - 40} if len(pb) > 40 else {}), "a_faire": "corrige le script, jamais le schéma, puis relance"}
    fiches, sortie = _registre(projet), projet / "sortie"
    for f in _livres(fiches[base]) if base in fiches else []:       # un fichier d'avant ferait croire qu'il sert encore
        if f not in a["textes"]:
            (sortie / f).unlink(missing_ok=True)
    for f, texte in a["textes"].items():
        (sortie / f).parent.mkdir(parents=True, exist_ok=True)
        (sortie / f).write_text(texte, encoding="utf-8", newline="\n")
    dit = {"controle": comment, "non_garanti": _non_garanti(base, a), **({"non_relus": doutes} if doutes else {})}
    fiches[base] = {**_etat(projet, base), "livres": list(a["textes"]), "empreintes": {f: sha_fichier(sortie / f) for f in a["textes"]}, **dit, "date": date.today().isoformat()}
    versions.deposer(sortie / "scripts.json", {b: x for b, x in fiches.items() if b in choisies})
    return {"conforme": True, "annonce": ANNONCE, "fichiers": [f"projets/{projet.name}/sortie/{f}" for f in a["textes"]], **dit}


def livrer_seul(projet: Path) -> list[str]:
    """Livre ce que le moteur écrit entièrement seul. Rend les bases qui attendent encore l'agent."""
    out = []
    fiches = _registre(projet)
    for b in reste(projet):
        # L'agent a déjà fait sa part, et rien n'a changé que l'outil : il n'a rien à réécrire.
        deja = {**(fiches.get(b) or {}), "outil": OUTIL}
        seul = (traduction.a_completer(traduction.plan(projet, b), b) == [] and not scripts(projet, b)) or {k: deja.get(k) for k in ("schema", "fichiers", "outil")} == _etat(projet, b)
        if not (seul and livrer(projet, b)["conforme"]):
            out.append(b)
    return out


def part_agent(projet: Path, base: str) -> dict:
    """Ce qui revient à l'agent dans le script de cette base."""
    ajouts = traduction.a_completer(traduction.plan(projet, base), base)
    if ajouts is None:
        return {"a_faire": "tout le script"}
    return {"a_faire": f"seulement {', '.join(ajouts)} ; le moteur écrit tout le reste, donc aucun CREATE TABLE" if ajouts
            else "retirer ton fichier : le moteur écrit tout"}


# --- avant de lancer un script ------------------------------------------------------------------------------
def verifier(projet: Path) -> dict[str, dict]:
    """Le fichier de sortie/ est-il encore celui qui a été contrôlé ? À refaire juste avant qu'une personne le lance."""
    out, anciens = {}, reste(projet)
    for b, x in _registre(projet).items():
        pb = ["le schéma, le script ou l'outil a changé depuis la livraison"] if b in anciens else []
        for f in _livres(x):
            ici = projet / "sortie" / f
            if not ici.is_file():
                pb.append(f"{f} : fichier absent")
            elif sha_fichier(ici) != (x.get("empreintes") or {}).get(f):
                pb.append(f"{f} : modifié depuis son contrôle ; ce qu'il contient maintenant n'a pas été vérifié")
        if not pb:
            pb = dangers(b, assembler(projet, b))
        if (x.get("essai") or {}).get("verdict") == "echec":
            pb.append("en échec sur une base d'essai")
        out[b] = {"pret": not pb, **({"raisons": pb} if pb else {"dit": "c'est bien le fichier contrôlé. À relire et à comparer au schéma physique avant de le lancer"})}
    return out


# --- essai ------------------------------------------------------------------------------------------------
def essai_voulu(projet: Path) -> bool:
    """L'utilisateur a-t-il choisi de laisser l'outil jouer les scripts ? Sans réponse : non, rien ne s'exécute et rien ne s'installe."""
    return charger(projet, "cadrage").get("essai") == "oui"


def _essai_permis(projet: Path) -> None:
    if not essai_voulu(projet):
        raise ErreurProjet("dans ce projet, l'utilisateur relit et lance lui-même ses scripts. Seulement s'il demande un essai sur une base temporaire : "
                           f"python .sddm/moteur/projet.py preparer {projet.name} --essai oui")


def essayer_avant(projet: Path, base: str | None = None) -> dict:
    """Modèle encore à montrer : seulement ce que le moteur écrit. Rien n'est livré ni retenu."""
    _essai_permis(projet)
    out = {}
    for b in [base] if base else charger(projet, "cadrage")["bases"]:
        mpd = traduction.plan(projet, b)
        out[b] = traduction.essayer(mpd, b, traduction.ecrire(mpd, b), "", charger(projet, "exemples"))
    return {"essais": out, "message": "essai fait avant l'accord de l'utilisateur, sans les vues ni les règles écrites à part ; rien n'est livré"}


def essayer(projet: Path, base: str | None = None) -> dict:
    """Joue chaque script livré sur une base d'essai que le moteur crée, puis supprime. Sans serveur, dit ce qui manque."""
    _essai_permis(projet)
    if x := reste(projet):
        raise ErreurProjet(f"à livrer d'abord : {', '.join(x)}")
    fiches, out = _registre(projet), {}
    if base and base not in fiches:
        raise ErreurProjet(f"{base} n'est pas une base livrée de ce projet : {', '.join(fiches)}")
    for b in [base] if base else list(fiches):
        a = assembler(projet, b)
        out[b] = traduction.essayer(a["mpd"], b, a["moteur"], a["ajout"], charger(projet, "exemples"))
        fiches[b]["essai"] = {**out[b], "date": date.today().isoformat()}
    versions.deposer(projet / "sortie" / "scripts.json", fiches)
    rapport(projet)
    return {"essais": {b: {**x, "annonce": annonce(fiches[b])} for b, x in out.items()}}


def a_essayer(projet: Path) -> bool:
    """L'utilisateur veut un essai, et un script livré que le moteur sait essayer ne l'a pas encore été."""
    mpd = neutre.schema(projet)
    return essai_voulu(projet) and any("essai" not in x and traduction.module(mpd, b) for b, x in _registre(projet).items())


def annonce(fiche: dict) -> str:
    return {"essaye": ESSAYE, "echec": ECHEC, "refuse": REFUSE}.get((fiche.get("essai") or {}).get("verdict"), ANNONCE)


def bilan(projet: Path) -> str:
    """Une phrase pour tout le projet : la plus prudente."""
    dites = {annonce(x) for x in _registre(projet).values()}
    return REFUSE if REFUSE in dites else ECHEC if ECHEC in dites else ESSAYE if dites == {ESSAYE} else ANNONCE


def _dit_essai(fiche: dict) -> str:
    e = fiche.get("essai")
    if e is None:
        return "non exécuté"
    if e["verdict"] == "refuse":
        return "REFUSÉ : " + " ; ".join(e["problemes"][:3])
    if e["verdict"] == "essaye":
        return "exécuté sans erreur, structure relue" + (" (émulateur)" if e.get("support") == "emulateur" else "")
    return "EN ÉCHEC : " + " ; ".join(e["problemes"][:3]) if e["verdict"] == "echec" else f"non exécuté : {e['raison']}"


# --- rapport ----------------------------------------------------------------------------------------------
def rapport(projet: Path) -> Path:
    """Une page : les scripts, ce que chaque base ne tient pas, ce qui reste à l'application."""
    mpd, fiches = neutre.schema(projet), _registre(projet)
    L = [f"# Rapport : {projet.name}", "", f"**{bilan(projet)}** Relisez chaque script, comparez-le au schéma physique, puis essayez-le sur une base vide avant la mise en service."]
    if parts := [bases.nom(b) for b in fiches if scripts(projet, b)]:
        L += [f"Contrôle de sécurité : ce que l'IA a écrit pour {', '.join(parts)} ne contient que des ordres attendus. Il n'efface rien, ne donne aucun droit, ne lit aucun fichier "
              "et ne sort pas de la base. Ce contrôle ne dit pas si une règle est juste."]
    if any(bases.est_sql(b) for b in fiches):
        L += ["En SQL, le contrôle compare les tables, colonnes, clés et contraintes au schéma. Pour une vue, il vérifie les colonnes, pas les calculs ; pour un trigger écrit par "
              "l'IA, la table, les événements et les valeurs, pas la logique : faites relire ces deux parties."]
    L += ["", "| Base | Script | Contrôle | Essai |", "|---|---|---|---|"]
    L += [f"| {bases.nom(b)} | {', '.join(f'[{f}]({f})' for f in _livres(x))} | {x['controle']} | {' '.join(_dit_essai(x).split()).replace('|', '/')} |" for b, x in fiches.items()]
    for b, x in fiches.items():
        if x["non_garanti"]:
            L += ["", f"## Ce que {bases.nom(b)} ne garantit pas", "", *(f"- {y}" for y in x["non_garanti"])]
        if x.get("non_relus"):
            L += ["", f"## À relire dans le script {bases.nom(b)}", "", f"Le moteur n'a pas su évaluer ces contrôles, seulement chercher leurs colonnes et leurs valeurs : {', '.join(x['non_relus'])}."]
    for titre, cle in (("Laissé à l'application", "hors_base"), ("À savoir", "avertissements")):
        # Plan de documents écrit par le moteur : chaque base a déjà sa liste, juste pour elle.
        if mpd.get(cle) and not (cle == "hors_base" and mpd["type"] == "documents" and all("plan des documents" in x["controle"] for x in fiches.values())):
            L += ["", f"## {titre}", "", *(f"- {' '.join(y.split())}" for y in mpd[cle])]
    if dites := hypotheses.sans_porteur(projet):
        L += ["", "## Décidé, mais tenu par aucun élément de la base", "", *(f"- {x}" for x in dites)]
    L += ["", "Détails : [dossier de conception](dossier.md)" + (", [matrice des dépendances](dependances.md)" if (projet / "sortie" / "dependances.md").is_file() else "")
          + (", [schéma physique](mpd.svg)" if famille(projet) not in DOCUMENTS else ", [fiche du développeur](documents.md), [modèle de documents](documents.svg)"
             if (projet / "sortie" / "documents.svg").is_file() else "") + "."]
    f = projet / "sortie" / "rapport.md"
    f.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    return f
