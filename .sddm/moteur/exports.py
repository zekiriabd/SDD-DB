"""Exports facultatifs du schéma physique, au choix de l'utilisateur. Le script SQL et les SVG sont toujours livrés."""
from __future__ import annotations

import re
import textwrap
import unicodedata
from html import escape
from pathlib import Path

from moteur import calcul, dessin, page_mpd

FICHIERS = {"html": "mpd.html", "drawio": "modele.drawio", "dbml": "mpd.dbml", "mermaid": "mpd.mmd", "plantuml": "mpd.puml"}


def _simple(nom: str) -> str:
    """Nom accepté par les formats texte : sans accent, ni espace, ni signe."""
    s = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    s = re.sub(r"\W+", "_", s).strip("_") or "x"
    return s if s[0].isalpha() else f"c_{s}"


def _liens(mpd: dict) -> list[dict]:
    out = []
    for t in mpd["tables"]:
        uniques = [set(u["colonnes"]) for u in t["uniques"] if not u.get("condition")] + [set(t["cle_primaire"]["colonnes"])]
        vides = {c["nom"] for c in t["colonnes"] if c["nullable"]}
        out += [{**f, "enfant": t["nom"], "un": any(u <= set(f["colonnes"]) for u in uniques),
                 "facultatif": bool(vides & set(f["colonnes"]))} for f in t["cles_etrangeres"]]
    return out


def _marques(t: dict, c: str) -> list[str]:
    fk = {x for f in t["cles_etrangeres"] for x in f["colonnes"]}
    return [m for m, ok in (("PK", c in t["cle_primaire"]["colonnes"]), ("FK", c in fk),
                            ("UK", [c] in [u["colonnes"] for u in t["uniques"] if not u.get("condition")])) if ok]


def dbml(mpd: dict, type_) -> str:
    def q(x: str) -> str:
        return '"' + x.replace('"', "'") + '"'

    def note(x: str) -> str:
        return "'" + x.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ") + "'"
    L = []
    for t in mpd["tables"]:
        pk = t["cle_primaire"]["colonnes"]
        L.append(f"Table {q(t['nom'])} {{")
        for c in t["colonnes"]:
            o = [x for x, ok in (("pk", [c["nom"]] == pk), ("increment", c["auto"]), ("unique", "UK" in _marques(t, c["nom"]))) if ok]
            o.append("null" if c["nullable"] else "not null")
            if c["defaut"] and "valeur" in c["defaut"]:
                o.append(f"default: {note(str(c['defaut']['valeur']))}")
            elif c["defaut"] and c["defaut"]["fonction"] in ("maintenant", "aujourd_hui"):
                o.append("default: `now()`" if c["defaut"]["fonction"] == "maintenant" else "default: `current_date`")
            dit = c["commentaire"] + (f" (calculée : {calcul.lisible(c['calcul'])})" if c.get("calcul") else "")
            L.append(f"  {q(c['nom'])} {q(type_(c))} [{', '.join(o)}, note: {note(dit)}]")
        index = ([f"    ({', '.join(map(q, pk))}) [pk]"] if len(pk) > 1 else []) + [
            f"    ({', '.join(map(q, u['colonnes']))}) [unique]" for u in t["uniques"] if len(u["colonnes"]) > 1 and not u.get("condition")] + [
            f"    ({', '.join(map(q, i['colonnes']))})" for i in t["index"]]
        L += ["  indexes {", *index, "  }"] if index else []
        L += [f"  Note: {note(' | '.join([t['commentaire'], *dessin.regles(t)]))}", "}", ""]
    for f in _liens(mpd):
        L.append(f"Ref {q(f['nom'])}: {q(f['enfant'])}.({', '.join(map(q, f['colonnes']))}) {'-' if f['un'] else '>'} "
                 f"{q(f['table'])}.({', '.join(map(q, f['colonnes_cibles']))}) [delete: {({'cascade': 'cascade', 'annuler': 'set null'}.get(f['suppression'], 'no action'))}]")
    return "\n".join(L) + "\n"


def _cote(f: dict) -> tuple[str, str]:
    return "|o" if f["facultatif"] else "||", "o|" if f["un"] else "o{"


def mermaid(mpd: dict, type_) -> str:
    L = ["erDiagram"]
    for t in mpd["tables"]:
        L.append(f"    {_simple(t['nom'])} {{")
        L += [f"        {_simple(type_(c))} {_simple(c['nom'])} {', '.join(_marques(t, c['nom']))}".rstrip()
              + (f' "{mots}"' if (mots := ", ".join(m for m, ok in (("obligatoire", not c["nullable"]), ("calculée", c.get("calcul"))) if ok)) else "")
              for c in t["colonnes"]]
        L.append("    }")
    L += [f"    {_simple(f['table'])} {_cote(f)[0]}--{_cote(f)[1]} {_simple(f['enfant'])} : \"{_simple(', '.join(f['colonnes']))}\"" for f in _liens(mpd)]
    return "\n".join(L) + "\n"


def plantuml(mpd: dict, type_) -> str:
    L = ["@startuml", "hide circle", "left to right direction"]
    for t in mpd["tables"]:
        L.append(f"entity \"{t['nom']}\" as {_simple(t['nom'])} {{")
        cle = [c for c in t["colonnes"] if "PK" in _marques(t, c["nom"])]
        for bloc in (cle, [c for c in t["colonnes"] if c not in cle]):
            L += [f"  {'' if c['nullable'] else '* '}{c['nom']} : {type_(c)}" + "".join(
                f" <<{m}>>" for m in _marques(t, c["nom"]) + (["calculée"] if c.get("calcul") else [])) for c in bloc]
            L += ["  --"] if bloc is cle else []
        L.append("}")
    L += [f"{_simple(f['table'])} {_cote(f)[0]}--{_cote(f)[1]} {_simple(f['enfant'])} : {', '.join(f['colonnes'])}" for f in _liens(mpd)]
    return "\n".join(L + ["@enduml"]) + "\n"


# --- draw.io ------------------------------------------------------------------
def _cellule(id_: str, valeur: str, style: str, geo: str, parent: str = "1", extra: str = 'vertex="1"') -> str:
    return f'<mxCell id="{escape(id_)}" value="{escape(valeur)}" style="{escape(style)}" {extra} parent="{escape(parent)}">{geo}</mxCell>'


def _geo(x: float, y: float, l: float, h: float) -> str:
    return f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{l:.0f}" height="{h:.0f}" as="geometry"/>'


def _boite(id_: str, titre: str, b: dict, couleur: str, lignes: list[tuple[str, str]], ovale: bool = False) -> list[str]:
    """Conteneur dont chaque ligne reste un élément modifiable."""
    style = (f"swimlane;html=0;childLayout=stackLayout;horizontal=1;startSize=30;horizontalStack=0;resizeParent=1;resizeParentMax=0;"
             f"collapsible=1;fontStyle=1;fillColor={couleur};fontColor=#FFFFFF;strokeColor={couleur};swimlaneFillColor=#FFFFFF;"
             + ("rounded=1;arcSize=30;" if ovale else ""))
    hauteurs = [6 + 16 * max(1, len(textwrap.wrap(texte, max(12, int(b["l"] / 6.6))))) for _, texte in lignes]
    out = [_cellule(id_, titre, style, _geo(b["x"], b["y"], b["l"], 30 + sum(hauteurs)))]
    for i, (cle, texte) in enumerate(lignes):
        s = ("text;html=0;strokeColor=none;fillColor=none;align=left;verticalAlign=middle;spacingLeft=8;overflow=hidden;whiteSpace=wrap;"
             "portConstraint=eastwest;points=[[0,0.5],[1,0.5]];" + ("fontStyle=1;" if texte.startswith("PK") or texte.endswith("*") else ""))
        out.append(_cellule(f"{id_}/{cle}", texte, s, _geo(0, 30 + sum(hauteurs[:i]), b["l"], hauteurs[i]), id_))
    return out


def _trait(id_: str, de: str, vers: str, style: str) -> str:
    return (f'<mxCell id="{escape(id_)}" value="" style="{escape(style)}" edge="1" parent="1" source="{escape(de)}" target="{escape(vers)}">'
            '<mxGeometry relative="1" as="geometry"/></mxCell>')


def _bout(trait: str, texte: str, position: float) -> str:
    return (f'<mxCell id="{escape(trait)}/{position}" value="{escape(texte)}" style="edgeLabel;html=0;align=center;verticalAlign=bottom;fontStyle=1;" '
            f'vertex="1" connectable="0" parent="{escape(trait)}"><mxGeometry x="{position}" relative="1" as="geometry"><mxPoint as="offset"/></mxGeometry></mxCell>')


def _page(nom: str, cellules: list[str]) -> str:
    return (f'<diagram id="{escape(nom)}" name="{escape(nom)}"><mxGraphModel grid="1" gridSize="10" page="0" arrows="1" connect="1"><root>'
            f'<mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(cellules)}</root></mxGraphModel></diagram>')


def drawio(mpd: dict, mcd: dict, dico: dict, type_) -> str:
    """Trois pages modifiables : schéma physique, MCD Merise, diagramme de classes UML."""
    pages, c = [], []
    for b in dessin.boites_physiques(mpd, type_).values():
        t = b["table"]
        c += _boite(f"t/{b['nom']}", b["nom"], b, b["couleur"], [
            (x["nom"], " ".join([*(["/".join(x["badges"])] if x["badges"] else []), x["nom"], ":", x["type"]]) + (" *" if x["obligatoire"] else "")) for x in b["cols"]]
            + [(f"regle{i}", r) for i, r in enumerate(dessin.regles(t))])
    for f in _liens(mpd):
        c.append(_trait(f"f/{f['nom']}", f"t/{f['table']}/{f['colonnes_cibles'][0]}", f"t/{f['enfant']}/{f['colonnes'][0]}",
                        "edgeStyle=entityRelationEdgeStyle;html=0;rounded=1;startArrow=" + ("ERzeroToOne" if f["facultatif"] else "ERmandOne")
                        + ";endArrow=" + ("ERzeroToOne" if f["un"] else "ERzeroToMany") + ";startFill=0;endFill=0;"))
    pages.append(_page("MPD", c))
    for methode, nom in (("merise", "MCD Merise"), ("uml", "Classes UML")):
        boites, traits = dessin.boites_conceptuelles(mcd, dico, methode)
        c = [x for b in boites.values() for x in _boite(
            b["id"], (f"sous-types {b['nom']}".strip() if b["forme"] == "heritage" else b["nom"]) + (" «association»" if b["forme"] == "classe-association" else ""), b,
            "#0B7D74" if "association" in b["forme"] else "#3457D5",
            [(str(i), t + (" *" if cle else "")) for i, (t, cle) in enumerate(b["lignes"])], b["forme"] == "association")]
        for i, t in enumerate(traits):
            # Les côtés sont imposés : sinon draw.io fait passer le trait sur une boîte voisine.
            cote = 0 if boites[t["de"]]["col"] < boites[t["vers"]]["col"] else 1
            c.append(_trait(f"l{i}", t["de"], t["vers"], "edgeStyle=entityRelationEdgeStyle;html=0;rounded=1;endArrow=none;"
                            + ("startArrow=block;startFill=0;startSize=14;" if t.get("fleche") else "") +
                            f"exitX=1;exitY={t['part_de']:.3f};entryX={cote};entryY={t['part_vers']:.3f};"))
            c += [_bout(f"l{i}", x, p) for x, p in ((t["bout_de"], -.8), (t["nom"], 0), (t["bout_vers"], .8)) if x]
        pages.append(_page(nom, c))
    return f'<mxfile host="SDD-DB">{"".join(pages)}</mxfile>\n'


def ecrire(sortie: Path, choix: list[str], projet: str, mpd: dict, mcd: dict, dico: dict, dec: dict, r: dict,
           cas: list[dict], script: str | None, repere: str, changements: list[str]) -> list[str]:
    """Écrit les exports choisis et retire ceux d'un choix précédent."""
    type_ = dessin.type_de(r["moteur"])
    fabriques = {"html": lambda: page_mpd.page(projet, mpd, dec, r, cas, script, repere, changements),
                 "drawio": lambda: drawio(mpd, mcd, dico, type_), "dbml": lambda: dbml(mpd, type_),
                 "mermaid": lambda: mermaid(mpd, type_), "plantuml": lambda: plantuml(mpd, type_)}
    for nom, fichier in FICHIERS.items():
        if nom in choix:
            (sortie / fichier).write_text(fabriques[nom](), encoding="utf-8", newline="\n")
        else:
            (sortie / fichier).unlink(missing_ok=True)
    return [FICHIERS[n] for n in FICHIERS if n in choix]
