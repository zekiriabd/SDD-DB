"""Ce qu'un développeur reçoit pour une base NoSQL : lectures et écritures avec leur coût, champs avec les types de la base, un exemple par collection. Sans IA.

Tout vient du schéma neutre validé. Rien n'est décidé ici, et un exemple est inventé : il montre une forme, pas une donnée du client.
"""
from __future__ import annotations

import copy
import json
from datetime import date, datetime, time, timedelta
from typing import Any

from moteur import dessin, dialectes, documents
from moteur.dialectes.base import jetons
from moteur.dossier_documents import RETARD, acces, cellule, tableau

# Noms des types, tels que la base les montre. Une date sans heure et une heure n'existent nulle part : la fiche dit comment elles se gardent.
TYPES = {
    "mongodb": {"texte": "string", "entier": "int", "grand_entier": "long", "decimal": "decimal", "flottant": "double", "booleen": "bool", "date": "date (minuit UTC)",
                "date_heure": "date (UTC)", "date_heure_fuseau": "date (UTC)", "heure": "string HH:MM:SS", "uuid": "string (UUID)", "natif": "objectId", "binaire": "binData",
                "json": "object", "liste": "array", "objet": "object"},
    "firestore": {"texte": "string", "entier": "integer", "grand_entier": "integer", "flottant": "double", "booleen": "boolean", "date": "timestamp (minuit UTC)",
                  "date_heure": "timestamp", "date_heure_fuseau": "timestamp", "heure": "string HH:MM:SS", "uuid": "string (UUID)", "natif": "string", "binaire": "bytes",
                  "json": "map", "liste": "array", "objet": "map"},
    "dynamodb": {"texte": "S", "entier": "N", "grand_entier": "N", "decimal": "N", "flottant": "N", "booleen": "BOOL", "date": "S (ISO 8601)", "date_heure": "S (ISO 8601)",
                 "date_heure_fuseau": "S (ISO 8601)", "heure": "S HH:MM:SS", "uuid": "S (UUID)", "binaire": "B", "json": "M", "liste": "L", "objet": "M"}}
RESERVE = ("firestore", "dynamodb")     # bases sans unicité : une valeur unique s'y réserve dans un document à part
VERBES = {"creer": "crée", "modifier": "modifie", "supprimer": "supprime"}


def base(mpd: dict) -> str:
    return mpd["garanties"]["moteur"]


def nom_base(mpd: dict) -> str:
    return dialectes.NOSQL.get(base(mpd)) or "base NoSQL"


def type_de(mpd: dict, t: dict) -> str:
    """« string 80 » ; le type neutre quand la base n'est pas connue du moteur."""
    noms, n = TYPES.get(base(mpd)), t.get("longueur") or (f"{t['precision']},{t['echelle'] or 0}" if t.get("precision") else "")
    return (noms or {}).get(t["base"], t["base"].replace("_", " ")) + (f" {n}" if n else "")


def type_champ(mpd: dict, x: dict) -> str:
    noms = TYPES.get(base(mpd), {"liste": "liste", "objet": "objet"})
    if x["nature"] == "objets":
        return f"{noms['liste']} de {noms['objet']}" if x["multiple"] else noms["objet"]
    return f"{noms['liste']} de {type_de(mpd, x['type'])}" if x.get("multiple") else type_de(mpd, x["type"])


def type_cle(mpd: dict, c: dict) -> str:
    return type_de(mpd, c["cle"].get("type") or {"base": c["cle"]["nature"]})


def cle_en_clair(c: dict) -> str:
    k = c["cle"]
    return {"uuid": "UUID", "natif": "créée par la base", "metier": k.get("nom"), "composee": " + ".join(k.get("parties", []))}[k["nature"]]


# --- lectures ---------------------------------------------------------------------------------------------
def _seul(c: dict, connus: set[str]) -> bool:
    """Ces champs, connus d'avance, désignent-ils un seul document ?"""
    return "id" in connus or any(set(u["champs"]) <= connus for u in c["uniques"] if "si" not in u)


def _connus(l: dict, rang: int, cols: dict[str, dict]) -> set[str]:
    """Champs cherchés pour une seule valeur dans un document : par le filtre, ou grâce à un document lu avant."""
    filtre = l.get("filtre", []) if rang == 0 else l["suit"][rang - 1].get("filtre", [])
    out = {f["chemin"] for f in filtre if f["operateur"] == "="}
    for n, s in enumerate(l["suit"], 1):
        if s.get("avant") and s.get("de", 0) == rang and _seul(cols[s["collection"]], _connus(l, n, cols)):
            out.add("id" if s.get("inverse") else s["reference"])
    return out


def cout(mpd: dict, l: dict) -> tuple[str, bool]:
    """(ce que coûte cette lecture, augmente-t-elle avec le nombre d'éléments trouvés ?)."""
    cols = {c["nom"]: c for c in mpd["collections"]}
    un = {0: _seul(cols[l["collection"]], _connus(l, 0, cols))}
    avant = [s["collection"] for s in l["suit"] if s.get("avant")]
    fixes, chacun = [], []
    for n, s in enumerate(l["suit"], 1):
        if s.get("avant"):
            continue
        de = s.get("de", 0)
        un[n] = un.get(de, False) and not s.get("inverse")
        (fixes if un.get(de, False) else chacun).append(s["collection"])
    if base(mpd) == "mongodb":
        liees = list(dict.fromkeys([*avant, *fixes, *chacun]))
        return "1 requête" + (f", avec jointure ($lookup) vers {', '.join(liees)}" if liees else ""), bool(chacun)
    n = 1 + len(avant) + len(fixes)
    dit = f"{n} requête{'s' if n > 1 else ''}"
    if n > 1:
        dit += f" ({', '.join([*avant, l['collection'], *fixes])})"
    return dit + "".join(f", puis 1 lecture dans {c} pour chaque résultat" for c in chacun), bool(chacun)


def lectures(mpd: dict, exemples: dict) -> list[str]:
    """Une phrase par lecture : ce que l'écran demande, et ce qu'il coûte."""
    dites = {x["id"]: x["phrase"] for x in exemples.get("lectures", [])}
    return [f"{l['id']} {dites.get(l['id'], '')} : {cout(mpd, l)[0]}" for l in mpd["lectures"]]


# --- écritures --------------------------------------------------------------------------------------------
def _place(mpd: dict, i: str) -> tuple[dict, str] | None:
    """(collection, liste ou objet qui le contient) d'un élément du modèle."""
    for c in mpd["collections"]:
        if c["origine"] == i:
            return c, ""
        for p, x in documents.parcourir(c["champs"]):
            if x["nature"] == "objets" and x["origine"] == i:
                return c, p
            if x["nature"] == "reference" and x["origine"] == i and x["multiple"]:
                return c, p
    return None


def ecriture(mpd: dict, e: dict) -> dict:
    """Documents touchés par une écriture, copies à refaire, valeurs à réserver, éléments à relire avant."""
    ecrit, suites, relire, transaction = [], [], [], 0
    for i in [e["sur"], *e.get("avec", [])]:
        if (trouve := _place(mpd, i)) is None:
            continue
        c, dedans = trouve
        verbe = VERBES[e["type"]]
        mot = f"{verbe} 1 {c['nom']}" if not dedans else f"modifie 1 {c['nom']} ({dedans})"
        if mot not in ecrit and not (dedans and any(x.endswith(f"1 {c['nom']}") for x in ecrit)):       # l'élément imbriqué part avec son document
            ecrit.append(mot)
            transaction += 1
        champs = {p: x for p, x in documents.parcourir(c["champs"]) if not dedans or p.startswith(f"{dedans}.") or p == dedans}
        touches = set(e.get("donnees", [])) or {x["origine"] for x in champs.values()}
        if e["type"] == "creer" or e.get("donnees"):
            relire += [x["reference"]["collection"] for x in champs.values() if x["nature"] == "reference" and (e["type"] == "creer" or x["origine"] in touches)]
        if base(mpd) in RESERVE and not dedans:
            for u in c["uniques"]:
                if u["garantie"] == "application" and u["champs"] != c["cle"].get("parties") and (
                        e["type"] != "modifier" or not e.get("donnees") or any(champs.get(p, {}).get("origine") in touches for p in [*u["champs"], *([u["si"]["chemin"]] if "si" in u else [])])):
                    suites.append(f"{ {'creer': 'réserve', 'modifier': 'réserve ou libère', 'supprimer': 'libère'}[e['type']]} la valeur de {' + '.join(u['champs'])}{documents._si(u)}")
                    transaction += 1
        if e["type"] == "modifier":
            for d in mpd["collections"]:
                copies = [(p, x["copie"]["mise_a_jour"]) for p, x in documents.parcourir(d["champs"])
                          if x["nature"] == "copie" and x["copie"]["collection"] == c["nom"] and x["origine"] in touches]
                for quand in ("immediate", "differee"):
                    if siennes := [p for p, q in copies if q == quand]:
                        suites.append(f"met à jour {', '.join(siennes)} dans chaque {d['nom']} concerné, {RETARD[quand]}")
                        transaction += quand == "immediate"
    faits = {t[0]["nom"] for i in [e["sur"], *e.get("avec", [])] if (t := _place(mpd, i)) and e["type"] == "creer"}
    relire = [x for x in relire if x not in faits]
    return {"ecrit": ecrit, "suites": list(dict.fromkeys(suites)), "relire": list(dict.fromkeys(relire)), "ensemble": transaction > 1}


def _ecritures(mpd: dict, exemples: dict) -> list[str]:
    lignes = []
    for e in exemples.get("ecritures", []):
        r = ecriture(mpd, e)
        lignes.append((f"{e['id']} : {e['phrase']}", " ; ".join(r["ecrit"]) + (" (une seule transaction)" if r["ensemble"] else ""), " ; ".join(r["suites"]) or "—",
                       ", ".join(r["relire"]) or "—"))
    return tableau(("Écriture", "Documents écrits", "À faire en plus", "À relire avant"), lignes) if lignes else ["Aucune écriture décrite.", ""]


# --- un exemple par collection ----------------------------------------------------------------------------
UUIDS = "{:08x}-0000-4000-8000-000000000000"       # les 26 derniers caractères sont les mêmes partout


def _format(modele: str) -> str:
    """Un texte qui suit un modèle : « CT-{chiffre:4} » donne « CT-0001 »."""
    dits = {"chiffre": "1", "majuscule": "A", "minuscule": "a", "lettre": "a", "alphanumerique": "a", "texte": "exemple"}
    return "".join(x if not genre else "0" * (x - 1) + "1" if genre == "chiffre" else dits[genre] * (1 if genre == "texte" else x) for genre, x in jetons(modele))


def _valeur(t: dict, nom: str, rang: int) -> Any:
    b = t["base"]
    if b in ("entier", "grand_entier"):
        return 1
    if b in ("flottant", "decimal"):
        return 1.5 if b == "flottant" else "1." + "0" * int(t.get("echelle") or 0) if t.get("echelle") else "1"
    fixe = {"booleen": False, "date": "2026-01-15", "date_heure": "2026-01-15T09:00:00", "date_heure_fuseau": "2026-01-15T09:00:00+00:00", "heure": "09:00:00",
            "uuid": UUIDS.format(rang), "natif": f"{rang:024x}", "binaire": "AA==", "json": {}}
    if b in fixe:
        return fixe[b]
    return nom.replace("_", " ")[:int(t["longueur"])] if t.get("longueur") else nom.replace("_", " ")


def _cles(mpd: dict) -> dict[str, Any]:
    """Une clé d'exemple par collection : la même partout où elle est citée."""
    out: dict[str, Any] = {}
    for n, c in enumerate(mpd["collections"], 1):
        t = c["cle"].get("type") or {"base": c["cle"]["nature"]}
        regle = next((r for r in c["regles"] if r.get("chemin") == "id" and r["type"] in ("format", "valeurs")), None)
        out[c["nom"]] = (_format(regle["modeles"][0]) if regle["type"] == "format" else regle["valeurs"][0]) if regle else _valeur(t, c["nom"], n)
    return out


def _suivante(v: Any) -> Any:
    """Juste après : de quoi respecter « fin après début »."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v + 1
    for lire, pas in ((date.fromisoformat, timedelta(days=1)), (datetime.fromisoformat, timedelta(hours=1))):
        try:
            return (lire(v) + pas).isoformat()
        except (ValueError, TypeError):
            continue
    try:
        h = time.fromisoformat(v)
        return h.replace(hour=min(h.hour + 1, 23)).isoformat()
    except (ValueError, TypeError):
        return v


def _objets(d: Any, chemin: list[str]) -> list[dict]:
    """Chaque objet qui porte le dernier nom du chemin."""
    ici = [d]
    for nom in chemin:
        ici = [y for x in ici if nom in x for y in (x[nom] if isinstance(x[nom], list) else [x[nom]])]
    return ici


def exemple(mpd: dict, c: dict) -> dict:
    """Un document inventé qui suit les règles du plan, champs facultatifs compris."""
    cles = _cles(mpd)
    regles = {(r["type"], r.get("chemin")): r for r in c["regles"] if r["type"] in ("valeurs", "intervalle", "format", "transitions")}

    cites: dict[str, int] = {}

    def renvoi(vers: str) -> Any:
        """Deux renvois vers la même collection désignent deux documents, quand la clé permet de les distinguer."""
        n = cites[vers] = cites.get(vers, 0) + 1
        v = cles.get(vers)
        return v if n == 1 or not (isinstance(v, str) and v.endswith(UUIDS[-26:])) else f"{v[:-1]}{n - 1}"

    def remplir(champs: list[dict], devant: str) -> dict:
        out = {}
        for x in champs:
            p = devant + x["nom"]
            if x["nature"] == "objets":
                un = remplir(x["champs"], p + ".")
                out[x["nom"]] = [un] if x["multiple"] else un
                continue
            if x["nature"] == "reference":
                v = renvoi(x["reference"]["collection"])
            elif r := regles.get(("transitions", p)):
                v = r["initiales"][0]
            elif r := regles.get(("valeurs", p)):
                v = r["valeurs"][0]
            elif r := regles.get(("format", p)):
                v = _format(r["modeles"][0])
            elif (r := regles.get(("intervalle", p))) and (borne := r["min"] if r["min"] is not None else r["max"]) is not None:
                bas = r["min"] is not None
                v = borne if not r["min_exclu" if bas else "max_exclu"] else borne + (1 if bas else -1)
                v = max(v, 1) if bas and (r["max"] is None or r["max"] > 1) else v
            else:
                v = _valeur(x["type"], x["nom"], 99)
            out[x["nom"]] = [v] if x.get("multiple") else v
        return out
    d = remplir(c["champs"], "")
    cle = cles[c["nom"]]
    if c["cle"].get("parties"):
        cle = "_".join(str(_objets(d, p.split(".")[:-1])[0][p.split(".")[-1]]) for p in c["cle"]["parties"])
    _accorder(c, d)
    return {"_id" if base(mpd) == "mongodb" else "id": cle, **d}


def _accorder(c: dict, d: dict) -> None:
    """Retire ou décale ce qu'une règle entre deux champs refuserait."""
    def vrai(o: dict, si: dict) -> bool:
        nom = si["chemin"].rpartition(".")[2]
        return o.get(nom) in si["valeurs"] if "valeurs" in si else (nom not in o) == si["vide"]
    for r in c["regles"]:
        cites = r.get("elements") or ([r["gauche"], r["droite"]] if r["type"] == "comparaison" else [r["si"]["chemin"]] if r["type"] == "condition" else [])
        if not cites:
            continue
        for o in _objets(d, cites[0].split(".")[:-1]):
            noms = [x.rpartition(".")[2] for x in cites]
            if r["type"] == "exclusion" and r["mode"] != "au_moins_un":
                for n in noms[1:]:
                    o.pop(n, None)
            elif r["type"] == "comparaison" and all(n in o for n in noms):
                g, dr = noms
                if r["operateur"] in (">", ">="):
                    o[g] = _suivante(o[dr])
                elif r["operateur"] in ("<", "<="):
                    o[dr] = _suivante(o[g])
                elif r["operateur"] == "=":
                    o[g] = copy.deepcopy(o[dr])
            elif r["type"] == "condition" and vrai(o, r["si"]):
                for x in r["vides"]:
                    o.pop(x.rpartition(".")[2], None)


# --- la fiche ---------------------------------------------------------------------------------------------
def _regles_de(c: dict, chemin: str) -> list[str]:
    """Ce qu'un champ doit respecter, dit une fois à côté de lui."""
    out = []
    for r in c["regles"]:
        if r.get("chemin") == chemin or chemin in (r.get("gauche"), *r.get("elements", []), *r.get("obligatoires", []), *r.get("vides", [])):
            out.append(documents.regle_en_clair(c, r).removeprefix(f"{c['nom']}.{chemin} : ").removeprefix(f"{c['nom']}.{chemin} ").removeprefix(f"{c['nom']} : ").removeprefix(f"{c['nom']}, "))
    out += [f"unique{' avec ' + ', '.join(p for p in u['champs'] if p != chemin) if len(u['champs']) > 1 else ''}{documents._si(u)}" for u in c["uniques"] if chemin in u["champs"]]
    return out


def _dictionnaire(mpd: dict, c: dict) -> list[str]:
    lignes = [("id" if base(mpd) != "mongodb" else "_id", type_cle(mpd, c), "oui", f"clé : {cle_en_clair(c)}" + "".join(f" ; {x}" for x in _regles_de(c, "id")))]
    for p, x in documents.parcourir(c["champs"]):
        dit = []
        if x["nature"] == "objets":
            dit.append(f"{'liste imbriquée, ' + str(x['min']) + ' à ' + str(x['max']) + ' éléments' if x['multiple'] else 'objet imbriqué'}")
        elif x["nature"] == "reference":
            dit.append(f"référence vers {x['reference']['collection']}" + (f", {x['max']} au plus" if x["multiple"] else ""))
        elif x["nature"] == "copie":
            dit.append(f"copie de {x['copie']['collection']}.{x['copie']['champ']}, mise à jour {RETARD[x['copie']['mise_a_jour']]}")
        elif x.get("calcul"):
            dit.append("calculé par l'application")
        lignes.append((p, type_champ(mpd, x), "oui" if x["obligatoire"] else "non", " ; ".join(dit + _regles_de(c, p)) or "—"))
    return tableau(("Champ", "Type", "Obligatoire", "Règles"), lignes)


def dessiner(projet: str, mpd: dict, exemples: dict, repere: str) -> str:
    """documents.svg : ce que l'utilisateur valide."""
    return dessin.modele_documents(projet, mpd, nom_base(mpd), lambda x: type_champ(mpd, x), lambda c: type_cle(mpd, c) + (f" = {cle_en_clair(c)}" if c["cle"].get("parties") else ""),
                                   {x["id"]: x["phrase"] for x in exemples.get("lectures", [])}, repere)


def fiche(projet: str, mpd: dict, exemples: dict, annexe: str) -> str:
    """documents.md : tout ce qu'il faut pour programmer, dans l'ordre où on en a besoin."""
    phrases = {x["id"]: x["phrase"] for x in exemples.get("lectures", [])}
    L = [f"# Modèle de documents : {projet}", "", f"Base : {nom_base(mpd)}.", "", "![Modèle de documents](documents.svg)", "",
         "## 1. Lectures", "", "Ce sont elles qui décident de la forme des documents.", ""]
    L += tableau(("Lecture", "Collection", "Accès", "Coût", "Remarque"), [
        (f"{l['id']} : {phrases.get(l['id'], '')}", l["collection"], acces(l), cout(mpd, l)[0], l["remarque"] or "—") for l in mpd["lectures"]])
    L += ["## 2. Écritures", ""] + _ecritures(mpd, exemples)
    L += ["## 3. Collections", "", "Un champ facultatif sans valeur est absent du document, jamais `null`. Les exemples sont inventés : ils montrent la forme ; "
          "une date y est écrite en texte, pour se lire.", ""]
    for c in mpd["collections"]:
        L += [f"### {c['nom']}", "", " ".join(c["commentaire"].split()), "", *_dictionnaire(mpd, c),
              "```json", json.dumps(exemple(mpd, c), ensure_ascii=False, indent=2), "```", ""]
    if index := [(i["nom"], c["nom"], ", ".join(f["chemin"] + (" décroissant" if f["sens"] != "croissant" else "") for f in i["champs"]), ", ".join(i["lectures"]) or "—")
                 for c in mpd["collections"] for i in c["index"]]:
        L += ["## 4. Index", ""] + tableau(("Index", "Collection", "Champs", "Lectures servies"), index)
    titre = "## 5. À tenir dans l'application" + (", ou par la base si elle le peut" if base(mpd) == "autre" else "")
    L += [titre, "", *(f"- {cellule(x)}" for x in mpd["hors_base"]), *(f"- {r['id']} : {cellule(r['enonce'])}" for r in mpd.get("regles", [])), ""]
    L += ["## 6. Droits d'accès", "", "Le plan ne dit pas qui peut lire ou écrire : à décider pour chaque collection avant la mise en service."
          + (" Les règles Firestore livrées refusent tout tant que ce n'est pas fait." if base(mpd) == "firestore" else ""), ""]
    L += ["## Annexe : les notions du métier", "", f"Ce dessin sert à s'accorder sur les mots. Ce n'est pas la forme de la base : [{annexe}]({annexe}).", ""]
    return "\n".join(L)
