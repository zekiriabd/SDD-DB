"""Page HTML du schéma physique, à explorer avant la dernière validation.

Un seul fichier, sans réseau. Elle montre ce que le script crée ; elle ne modifie jamais le modèle.
"""
from __future__ import annotations

import json
from pathlib import Path

from moteur import calcul, dessin, preuves
from moteur.commun import FONCTIONS


def _defaut(c: dict) -> str | None:
    if c["auto"]:
        return "numéro automatique"
    if c.get("calcul"):
        return f"calculée, {calcul.lisible(c['calcul'])}"
    if c["defaut"] is None:
        return None
    return FONCTIONS[c["defaut"]["fonction"]] if "fonction" in c["defaut"] else str(c["defaut"]["valeur"])


def _verrou(t: dict, v: dict) -> str:
    c = v["condition"]
    texte = f"figée quand {c['table']}.{c['colonne']} vaut {' ou '.join(c['valeurs'])}"
    return texte + (f" ; reste modifiable : {', '.join(v['colonnes_libres'])}" if v["colonnes_libres"] else "")


def donnees(projet: str, mpd: dict, dec: dict, r: dict, cas: list[dict], script: str | None,
            repere: str, changements: list[str]) -> dict:
    moteur = r["moteur"]
    type_ = dessin.type_de(moteur)
    tables = []
    for t in mpd["tables"]:
        pk = t["cle_primaire"]["colonnes"]
        uniques = [u["colonnes"] for u in t["uniques"] if not u.get("condition")] + [pk]
        fk = {c: f["table"] for f in t["cles_etrangeres"] for c in f["colonnes"]}
        facultatives = {c["nom"] for c in t["colonnes"] if c["nullable"]}
        tables.append({
            "nom": t["nom"], "origine": t["origine"], "note": t["commentaire"],
            "association": t["origine"].startswith("REL"),
            "colonnes": [{"nom": c["nom"], "type": type_(c), "vide": c["nullable"], "defaut": _defaut(c),
                          "pk": c["nom"] in pk, "fk": fk.get(c["nom"]), "unique": [c["nom"]] in uniques,
                          "origine": c["origine"], "note": c["commentaire"]} for c in t["colonnes"]],
            "liens": [{"nom": f["nom"], "colonnes": f["colonnes"], "vers": f["table"], "cibles": f["colonnes_cibles"],
                       "cascade": f["suppression"] == "cascade", "annuler": f["suppression"] == "annuler", "facultatif": bool(facultatives & set(f["colonnes"])),
                       "un": any(set(u) <= set(f["colonnes"]) for u in uniques)} for f in t["cles_etrangeres"]],
            "uniques": [{"nom": u["nom"], "texte": dessin.unicite(u), "regles": u["justifie_par"]} for u in t["uniques"]],
            "checks": [{"nom": c["nom"], "texte": dessin.controle(c["expression"]), "regles": c["justifie_par"]} for c in t["checks"]]
            + [{"nom": m["nom"], "texte": dessin.maximum(m), "regles": m["justifie_par"]} for m in t.get("maximums", [])],
            "index": [{"nom": i["nom"], "texte": " + ".join(i["colonnes"])} for i in t["index"]],
            "cycles": [{"nom": x["nom"], "colonne": x["colonne"], "depart": x["initiales"], "passages": x["transitions"],
                        "interdits": [f"{y['vers']} interdit si {y['table']}.{y['colonne']} vaut {' ou '.join(y['valeurs'])}"
                                      for y in x["interdit_si"]], "regles": x["justifie_par"]} for x in t["transitions"]],
            "verrous": [{"nom": v["nom"], "texte": _verrou(t, v), "regles": v["justifie_par"]} for v in t["verrous"]]})
    nom = dessin.LIBELLES.get(moteur) or dec["moteur"]["saisi"] or moteur
    return {"projet": projet, "moteur": f"{nom} {dec['moteur']['version'] or ''}".strip(), "repere": repere,
            "verdict": r["verdict"], "raison": r["raison"], "problemes": r["problemes"], "cas_joues": r["cas_joues"],
            "reserve": preuves.reserve(r), "sans_preuve": (r.get("cas_generes") or {}).get("sans_autre_preuve", []),
            "tables": tables, "script": script, "cas": [{"phrase": c["phrase"], "ok": c["attendu"] == "accepte"} for c in cas],
            "avertissements": mpd["avertissements"], "hors_base": mpd["hors_base"],
            "choix": dec.get("choix_par_defaut", []), "changements": changements,
            "commande": f"python .sddm/moteur/approuver.py {projet}"}


def page(*args) -> str:
    # « < » est échappé : aucun texte du projet ne peut fermer la balise script.
    brut = json.dumps(donnees(*args), ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    modele = (Path(__file__).parent / "page_mpd.html").read_text(encoding="utf-8")
    return modele.replace("/*DONNEES*/null", brut)
