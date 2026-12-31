"""Dessins SVG autonomes : modèle conceptuel (Merise ou UML), schéma physique (MPD) et modèle de documents. Déterministes, sans IA."""
from __future__ import annotations

import textwrap
from html import escape
from typing import Any

from moteur import calcul, dialectes, notation, preuves
from moteur.commun import FONCTIONS

COULEURS = ("#3457d5", "#0b7d74", "#a8461b", "#7a3fc0", "#a82c62", "#2b6f3f", "#1f6b94", "#7d5a00")
TEXTE, DOUX, TRAIT, FOND = "#172033", "#5b677d", "#cfd7e4", "#f3f5f9"
RANG, TITRE, ECART_Y, ECART_X = 23, 34, 46, 150
LIBELLES = {"sqlserver": "SQL Server", "postgresql": "PostgreSQL", "mysql": "MySQL", "oracle": "Oracle"}
POLICE, MONO = "'Segoe UI',Arial,sans-serif", "Consolas,Menlo,monospace"


def _larg(texte: str, taille: float = 13) -> float:
    """Largeur prudente : aucune police n'est mesurable ici."""
    return sum(.86 if c in "MWmw@" else .74 if c.isupper() else .34 if c in "il.,:;' |()" else .58 for c in texte) * taille


def _t(x: float, y: float, texte: str, taille: float = 13, couleur: str = TEXTE, **k: Any) -> str:
    attributs = "".join(f' {n.replace("_", "-")}="{escape(str(v))}"' for n, v in k.items())
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{taille}" fill="{couleur}"{attributs}>{escape(texte)}</text>'


# --- placement ----------------------------------------------------------------
def _niveaux(ids: list[str], arcs: list[tuple[str, str]]) -> dict[str, int]:
    """Plus long chemin depuis une origine ; un cycle est coupé."""
    parents: dict[str, list[str]] = {i: [] for i in ids}
    for a, b in arcs:
        if a != b and a not in parents[b]:
            parents[b].append(a)
    niveau: dict[str, int] = {}

    def n(i: str, vus: frozenset) -> int:
        if i not in niveau:
            niveau[i] = max((n(p, vus | {i}) + 1 for p in parents[i] if p not in vus and p != i), default=0)
        return niveau[i]
    for i in ids:
        n(i, frozenset())
    # Une origine se rapproche de ce qu'elle alimente, pour raccourcir les traits.
    for i in ids:
        suivants = [niveau[b] for a, b in arcs if a == i and b != i]
        if not parents[i] and suivants and min(suivants) > 1:
            niveau[i] = min(suivants) - 1
    return niveau


def _placer(boites: dict[str, dict], arcs: list[tuple[str, str]]) -> None:
    """Colonnes de gauche à droite ; l'ordre dans une colonne limite les croisements."""
    niveau = _niveaux(list(boites), arcs)
    colonnes: list[list[str]] = [[] for _ in range(max(niveau.values()) + 1)]
    for i in boites:
        colonnes[niveau[i]].append(i)
    voisins = {i: [b if a == i else a for a, b in arcs if i in (a, b) and a != b] for i in boites}
    milieu: dict[str, float] = {}

    def empiler(c: list[str]) -> None:
        y = -(sum(boites[i]["h"] for i in c) + ECART_Y * (len(c) - 1)) / 2
        for i in c:
            boites[i]["y"], milieu[i] = y, y + boites[i]["h"] / 2
            y += boites[i]["h"] + ECART_Y
    for c in colonnes:
        empiler(c)
    for sens in (1, -1, 1, -1):
        for c in colonnes[::sens]:
            c.sort(key=lambda i: sum(milieu[v] for v in voisins[i]) / len(voisins[i]) if voisins[i] else milieu[i])
            empiler(c)
    x = 0.0
    for n, c in enumerate(colonnes):
        largeur = max((boites[i]["l"] for i in c), default=0)
        for i in c:
            boites[i].update(x=x + (largeur - boites[i]["l"]) / 2, col=n)
        x += largeur + ECART_X


def _chemin(boites: dict[str, dict], a: dict, y1: float, b: dict, y2: float, pris: dict) -> tuple[str, int, int, float, float]:
    """Tracé entre deux boîtes, sans passer sous celles des colonnes intermédiaires."""
    if a["col"] >= b["col"]:     # même colonne, boucle ou retour : par la droite
        x1, x2 = a["x"] + a["l"], b["x"] + b["l"]
        n = pris[("boucle", a["col"])] = pris.get(("boucle", a["col"]), 0) + 1
        d = max(x1, x2) + 44 + 12 * n
        return f"M{x1 + 14:.1f} {y1:.1f}C{d:.1f} {y1:.1f} {d:.1f} {y2:.1f} {x2 + 14:.1f} {y2:.1f}", 1, 1, (x1 + d) / 2, (y1 + y2) / 2
    x1, x2 = a["x"] + a["l"], b["x"]
    points = [(x1 + 14, y1)]
    for n in range(a["col"] + 1, b["col"]):
        c = sorted((o for o in boites.values() if o["col"] == n), key=lambda o: o["y"])
        g, d = min(o["x"] for o in c), max(o["x"] + o["l"] for o in c)
        vise = y1 + (y2 - y1) * ((g + d) / 2 - x1) / (x2 - x1)
        libres = [c[0]["y"] - ECART_Y / 2] + [(h["y"] + h["h"] + s["y"]) / 2 for h, s in zip(c, c[1:])] + [c[-1]["y"] + c[-1]["h"] + ECART_Y / 2]
        y = min(libres, key=lambda v: abs(v - vise))
        k = pris[(n, round(y))] = pris.get((n, round(y)), 0) + 1
        y += (k // 2) * 8 * (-1) ** k      # plusieurs traits dans le même passage
        points += [(g - 8, y), (d + 8, y)]
    points.append((x2 - 14, y2))
    s = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for k, ((xa, ya), (xb, yb)) in enumerate(zip(points, points[1:])):
        m = (xa + xb) / 2
        s += f"L{xb:.1f} {yb:.1f}" if k % 2 else f"C{m:.1f} {ya:.1f} {m:.1f} {yb:.1f} {xb:.1f} {yb:.1f}"
    return s, 1, -1, (points[0][0] + points[1][0]) / 2, (points[0][1] + points[1][1]) / 2


def _page(titre: str, sous_titre: list[str], legende: list[str], corps: list[str], boites: dict[str, dict]) -> str:
    haut = 74 + 18 * len(sous_titre) + 20
    x0, x1 = min(b["x"] for b in boites.values()), max(b["x"] + b["l"] for b in boites.values())
    y0, y1 = min(b["y"] for b in boites.values()), max(b["y"] + b["h"] for b in boites.values())
    largeur = max(x1 - x0 + 190, *(_larg(s, 13) + 60 for s in (*sous_titre, *legende)), _larg(titre, 21) + 60)
    hauteur = haut + (y1 - y0) + 70 + 18 * len(legende)
    dx, dy = (largeur - (x1 - x0)) / 2 - x0, haut + 14 - y0
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largeur:.0f} {hauteur:.0f}" width="{largeur:.0f}" height="{hauteur:.0f}" font-family="{POLICE}" role="img">',
        f"<title>{escape(titre)}</title>", f'<rect width="100%" height="100%" fill="{FOND}"/>',
        _t(30, 42, titre, 21, font_weight=650), *(_t(30, 66 + 18 * i, s, 13, DOUX) for i, s in enumerate(sous_titre)),
        f'<g transform="translate({dx:.1f} {dy:.1f})">', *corps, "</g>",
        *(_t(30, hauteur - 18 * (len(legende) - i) + 2, s, 12, DOUX) for i, s in enumerate(legende)), "</svg>", ""])


# --- modèle conceptuel ----------------------------------------------------------
def boites_conceptuelles(mcd: dict, dico: dict, methode: str) -> tuple[dict[str, dict], list[dict]]:
    g = notation.graphe(mcd, dico, methode)
    boites: dict[str, dict] = {}
    for n in g["noeuds"]:
        ovale = n["forme"] == "association"
        textes = [_larg(x, 13) for x, _ in n["lignes"]]
        l = max(150 if not ovale else 120, _larg(n["nom"], 14.5) * 1.08 + 34, *(t + 30 for t in textes))
        stereo = 14 if n["forme"] == "classe-association" else 0
        if n["forme"] == "heritage":
            boites[n["id"]] = {**n, "l": 58, "h": 46}
            continue
        boites[n["id"]] = {**n, "l": l + (26 if ovale else 0), "h": TITRE + stereo + len(n["lignes"]) * RANG + (10 if n["lignes"] else 0) + (6 if ovale else 0)}
    traits = g["traits"]
    arcs = [(t["de"], t["vers"]) for t in traits]
    niveau = _niveaux(list(boites), arcs)
    for i, x in boites.items():      # une boîte assez haute pour que les nombres de ses liens ne se chevauchent pas
        gauche = sum(b == i and niveau[a] < niveau[b] for a, b in arcs)
        x["h"] = max(x["h"], 18 * (max(gauche, sum(i in arc for arc in arcs) - gauche) + 1))
    _placer(boites, arcs)
    # Chaque trait a son point d'accroche, dans l'ordre vertical de ce qu'il rejoint.
    bouts: dict[str, list[tuple[float, int, str]]] = {i: [] for i in boites}
    for k, t in enumerate(traits):
        a, b = boites[t["de"]], boites[t["vers"]]
        bouts[t["de"]].append((b["y"] + b["h"] / 2, k, "de"))
        bouts[t["vers"]].append((a["y"] + a["h"] / 2, k, "vers"))
    for i, l in bouts.items():
        for cote in (0, 1):      # à droite, puis à gauche
            du_cote = sorted(x for x in l if (x[2] == "vers" and boites[traits[x[1]]["de"]]["col"] < boites[traits[x[1]]["vers"]]["col"]) == bool(cote))
            for r, (_, k, bout) in enumerate(du_cote, 1):
                traits[k][f"part_{bout}"] = r / (len(du_cote) + 1)
    return boites, traits


def conceptuel(projet: str, mcd: dict, dico: dict, methode: str) -> str:
    boites, traits = boites_conceptuelles(mcd, dico, methode)
    y = {(k, bout): boites[t[bout]]["y"] + boites[t[bout]]["h"] * t[f"part_{bout}"] for k, t in enumerate(traits) for bout in ("de", "vers")}
    lignes, etiquettes, pris = [], [], {}
    halo = {"paint_order": "stroke", "stroke": FOND, "stroke_width": 5, "stroke_linejoin": "round"}
    for k, t in enumerate(traits):
        a, b = boites[t["de"]], boites[t["vers"]]
        s, c1, c2, mx, my = _chemin(boites, a, y[(k, "de")], b, y[(k, "vers")], pris)
        x1, x2 = a["x"] + a["l"], b["x"] + (b["l"] if c2 > 0 else 0)
        ya = y[(k, "de")]
        if t.get("fleche"):
            lignes.append(f'<path data-heritage="{t["vers"]}" d="M{x1:.1f} {ya:.1f}l14 -8v16Z" fill="{FOND}" stroke="{DOUX}" stroke-width="1.6"/>')
        lignes.append(f'<path d="M{x1 + (14 if t.get("fleche") else 0):.1f} {ya:.1f}{"" if t.get("fleche") else "h14"}{s}M{x2:.1f} {y[(k, "vers")]:.1f}h{14 * c2}" fill="none" stroke="{DOUX}" stroke-width="1.6"/>')
        for x, bout, texte, sens, nid in ((x1, "de", t["bout_de"], c1, t["de"]), (x2, "vers", t["bout_vers"], c2, t["vers"])):
            if texte:
                etiquettes.append(_t(x + sens * 7, y[(k, bout)] - 6, texte, 13, "#a8461b", font_weight=700,
                                     text_anchor="start" if sens > 0 else "end", data_pres=nid, **halo))
        if t["nom"]:
            etiquettes.append(_t(mx, my + 4, t["nom"], 12, TEXTE, text_anchor="middle", font_style="italic", **halo))
    formes = []
    for n in boites.values():
        x, y0, l, h, ovale = n["x"], n["y"], n["l"], n["h"], n["forme"] == "association"
        c = "#0b7d74" if "association" in n["forme"] else "#3457d5"
        milieu = x + l / 2
        if n["forme"] == "heritage":        # Merise : un triangle, pointe vers le parent
            formes += [f'<g data-id="{n["id"]}"><path d="M{x:.1f} {y0 + h / 2:.1f}L{x + l:.1f} {y0:.1f}V{y0 + h:.1f}Z" fill="#fff" stroke="#8a5300" stroke-width="1.8"/>',
                       _t(x + l * .66, y0 + h / 2 + 5, n["nom"], 13, "#8a5300", font_weight=700, text_anchor="middle"), "</g>"]
            continue
        formes.append(f'<g data-id="{n["id"]}">')
        formes.append(f'<rect x="{x:.1f}" y="{y0:.1f}" width="{l:.1f}" height="{h:.1f}" rx="{min(h / 2, 30) if ovale else 7:.1f}" fill="#fff" stroke="{c}" stroke-width="1.8"/>')
        haut = y0 + 3
        if n["forme"] == "classe-association":
            formes.append(_t(milieu, haut + 14, "«association»", 11.5, DOUX, text_anchor="middle"))
            haut += 14
        formes.append(_t(milieu, haut + 20, n["nom"], 14.5, c, font_weight=700, text_anchor="middle"))
        if n["lignes"]:
            formes.append(f'<path d="M{x:.1f} {haut + TITRE - 5:.1f}h{l:.1f}" stroke="{c}" stroke-width="1.2"/>')
        for r, (texte, cle) in enumerate(n["lignes"]):
            formes.append(_t(x + (28 if ovale else 14), haut + TITRE + 13 + r * RANG, texte, 13, TEXTE, **({"text_decoration": "underline", "font_weight": 600} if cle else {})))
        formes.append("</g>")
    mots = notation.MOTS[methode]
    legende = notation.lecture(mcd) + notation.exclusions(mcd, dico, methode)
    aide = ("Merise : le nombre s'écrit du côté de l'entité qui compte. Souligné : identifiant." if methode == "merise"
            else "UML : le nombre s'écrit à l'extrémité opposée à la classe qui compte. {id} : identifiant.")
    if mcd.get("specialisations"):
        aide += (" Triangle : sous-types, X un seul au plus, T un au moins, XT un et un seul." if methode == "merise"
                 else " Flèche creuse : sous-types.")
    if methode == "uml" and any(d.get("calculee") for d in dico["donnees"]):
        aide += " / : donnée calculée."
    return _page(f"{mots['modele']} : {projet}", [aide], ["Lecture des cardinalités, à vérifier :", *legende], lignes + formes + etiquettes, boites)


# --- schéma physique --------------------------------------------------------------
def _type_neutre(c: dict) -> str:
    t = c["type"]
    taille = t["longueur"] or (f"{t['precision']},{t['echelle'] or 0}" if t["precision"] else None)
    return t["base"] + (f"({taille})" if taille else "")


def _defaut(c: dict) -> str:
    if c["auto"]:
        return " auto"
    if c.get("calcul"):
        return f" = {calcul.lisible(c['calcul'])}"
    if c["defaut"] is None:
        return ""
    return f" = {FONCTIONS[c['defaut']['fonction']] if 'fonction' in c['defaut'] else c['defaut']['valeur']}"


def condition(c: dict) -> str:
    if "vide" in c:
        return f"{c['colonne']} est {'vide' if c['vide'] else 'rempli'}"
    return f"{c['colonne']} = {' ou '.join(map(str, c['valeurs']))}"


def unicite(u: dict) -> str:
    return " + ".join(u["colonnes"]) + (f" si {condition(u['condition'])}" if u.get("condition") else "")


def maximum(m: dict) -> str:
    return f"{m['max']} lignes au plus par {m['colonne']}" + (f", si {condition(m['condition'])}" if m.get("condition") else "")


MODES = {"au_plus_un": "un seul rempli au plus", "au_moins_un": "au moins un rempli", "exactement_un": "exactement un rempli"}


def controle(e: dict) -> str:
    if e["type"] == "condition":
        return f"si {condition(e['si'])} : " + ", ".join([f"{c} obligatoire" for c in e["obligatoires"]] + [f"{c} vide" for c in e["vides"]])
    if e["type"] == "presence":
        return f"{', '.join(e['colonnes'])} : {MODES[e['mode']]}"
    if e["type"] == "format":
        return f"{e['colonne']} de la forme {' ou '.join(e['modeles'])}"
    if e["type"] == "comparaison":
        return f"{e['gauche']} {e['operateur']} {e['droite']}"
    if e["type"] == "valeurs":
        return f"{e['colonne']} parmi : {', '.join(map(str, e['valeurs']))}"
    bornes = [f"{e['colonne']} {signe} {v}" for signe, v in (
        (">" if e["min_exclu"] else ">=", e["min"]), ("<" if e["max_exclu"] else "<=", e["max"])) if v is not None]
    return " et ".join(bornes)


def regles(t: dict) -> list[str]:
    """Ce que la base garantit sur une table, en phrases courtes."""
    out = [f"Unique : {unicite(u)}" for u in t["uniques"] if len(u["colonnes"]) > 1 or u.get("condition")]
    out += [f"Contrôle : {controle(c['expression'])}" for c in t["checks"]]
    out += [f"Maximum : {maximum(m)}" for m in t.get("maximums", [])]
    for x in t["transitions"]:
        out.append(f"Cycle de {x['colonne']} : départ {' ou '.join(x['initiales'])} ; " + ", ".join(f"{a} → {b}" for a, b in x["transitions"]))
        out += [f"{y['vers']} interdit si {y['table']}.{y['colonne']} = {' ou '.join(y['valeurs'])}" for y in x["interdit_si"]]
    for v in t["verrous"]:
        c = v["condition"]
        out.append(f"Figée si {c['table']}.{c['colonne']} = {' ou '.join(c['valeurs'])}"
                   + (f", sauf {', '.join(v['colonnes_libres'])}" if v["colonnes_libres"] else ""))
    return out + [f"Index : {' + '.join(i['colonnes'])}" for i in t["index"]]


def type_de(moteur: str):
    """Fonction qui donne le type réel d'une colonne dans la base choisie."""
    if moteur not in dialectes.RELATIONNELS:
        return _type_neutre
    d = dialectes.charger(moteur)
    return getattr(d, "type_affiche", d.type_catalogue)


def boites_physiques(mpd: dict, type_) -> dict[str, dict]:
    boites: dict[str, dict] = {}
    for n, t in enumerate(mpd["tables"]):
        cles, liees = set(t["cle_primaire"]["colonnes"]), {c for f in t["cles_etrangeres"] for c in f["colonnes"]}
        uniques = [set(u["colonnes"]) for u in t["uniques"] if not u.get("condition")]
        cols = [{"nom": c["nom"], "type": type_(c) + _defaut(c), "obligatoire": not c["nullable"],
                 "badges": [b for b, ok in (("PK", c["nom"] in cles), ("FK", c["nom"] in liees), ("U", {c["nom"]} in uniques)) if ok]}
                for c in t["colonnes"]]
        badge = max(sum(27 if len(b) == 2 else 19 for b in c["badges"]) for c in cols)
        l = max(260, _larg(t["nom"], 15) + (120 if t["origine"].startswith("REL") else 40),
                *(badge + _larg(c["nom"], 13) * 1.06 + len(c["type"]) * 6.7 + 46 for c in cols))
        bas = [x for phrase in regles(t) for x in textwrap.wrap(phrase, int((l - 24) / 6.4), subsequent_indent="   ")]
        boites[t["nom"]] = {"nom": t["nom"], "table": t, "cols": cols, "bas": bas, "badge": badge, "l": l, "couleur": COULEURS[n % len(COULEURS)],
                            "h": TITRE + RANG * len(cols) + (12 + 16 * len(bas) if bas else 4)}
    _placer(boites, [(f["table"], t["nom"]) for t in mpd["tables"] for f in t["cles_etrangeres"]])
    return boites


def physique(projet: str, mpd: dict, dec: dict, r: dict, repere: str) -> str:
    moteur = r["moteur"]
    boites = boites_physiques(mpd, type_de(moteur))

    def hauteur(b: dict, colonne: str) -> float:
        return b["y"] + TITRE + RANG * ([c["nom"] for c in b["cols"]].index(colonne) + .5)
    lignes, formes, pris = [], [], {}
    for t in mpd["tables"]:
        for f in t["cles_etrangeres"]:
            a, b = boites[f["table"]], boites[t["nom"]]      # du parent vers l'enfant
            y1, y2 = hauteur(a, f["colonnes_cibles"][0]), hauteur(b, f["colonnes"][0])
            s, _, c2, _, _ = _chemin(boites, a, y1, b, y2, pris)
            x1, x2 = a["x"] + a["l"], b["x"] + (b["l"] if c2 > 0 else 0)
            facultatif = any(not c["obligatoire"] for c in b["cols"] if c["nom"] in f["colonnes"])
            un = any(u <= set(f["colonnes"]) for u in [set(u["colonnes"]) for u in t["uniques"] if not u.get("condition")] + [set(t["cle_primaire"]["colonnes"])])
            parent = f"M{x1:.1f} {y1:.1f}h4a4.5 4.5 0 1 1 9 0a4.5 4.5 0 1 1 -9 0" if facultatif else f"M{x1:.1f} {y1:.1f}h14M{x1 + 9:.1f} {y1 - 6:.1f}v12"
            enfant = (f"M{x2:.1f} {y2:.1f}h{14 * c2}" + (f"M{x2 + 9 * c2:.1f} {y2 - 6:.1f}v12" if un else
                      f"M{x2:.1f} {y2 - 7:.1f}L{x2 + 13 * c2:.1f} {y2:.1f}L{x2:.1f} {y2 + 7:.1f}"))
            style = f'fill="none" stroke="{a["couleur"]}" stroke-width="1.9"'
            bulle = f"{t['nom']}.{', '.join(f['colonnes'])} vers {f['table']}, " + ("facultatif" if facultatif else "obligatoire") + (
                {"cascade": ", suppression en cascade", "annuler": ", lien vidé à la suppression"}.get(f["suppression"], ", suppression refusée"))
            lignes.append(f'<g data-lien="{escape(f["nom"])}"><title>{escape(bulle)}</title><path d="{s}" {style}{" stroke-dasharray=" + chr(34) + "6 5" + chr(34) if facultatif else ""}/>'
                          f'<path d="{parent}{enfant}" {style}/>')
            if f["suppression"] == "cascade":
                lignes.append(_t(x2 + 17 * c2, y2 - 7, "cascade", 11, "#b3261e", text_anchor="end" if c2 < 0 else "start",
                                 paint_order="stroke", stroke=FOND, stroke_width=4))
            lignes.append("</g>")
    for b in boites.values():
        x, y, l, h, c = b["x"], b["y"], b["l"], b["h"], b["couleur"]
        formes += [f'<g data-table="{escape(b["nom"])}"><title>{escape(b["table"]["commentaire"])}</title>',
                   f'<rect x="{x:.1f}" y="{y:.1f}" width="{l:.1f}" height="{h:.1f}" rx="8" fill="#fff" stroke="{c}" stroke-width="1.5"/>',
                   f'<path d="M{x:.1f} {y + TITRE:.1f}V{y + 8:.1f}q0 -8 8 -8H{x + l - 8:.1f}q8 0 8 8V{y + TITRE:.1f}Z" fill="{c}"/>',
                   _t(x + 12, y + 22, b["nom"], 15, "#fff", font_weight=700)]
        if b["table"]["origine"].startswith("REL"):
            formes.append(_t(x + l - 12, y + 22, "association", 11.5, "#fff", text_anchor="end"))
        for i, col in enumerate(b["cols"]):
            cy = y + TITRE + RANG * i
            if i % 2:
                formes.append(f'<rect x="{x + 1:.1f}" y="{cy:.1f}" width="{l - 2:.1f}" height="{RANG}" fill="{FOND}"/>')
            bx = x + 10
            for badge in col["badges"]:
                fond, encre, w = {"PK": ("#fff1d6", "#8a5300", 23), "FK": ("#e8edfd", "#3457d5", 23), "U": ("#e0f5ea", "#0f7a4d", 15)}[badge]
                formes += [f'<rect x="{bx:.1f}" y="{cy + 4.5:.1f}" width="{w}" height="14" rx="3" fill="{fond}"/>',
                           _t(bx + w / 2, cy + 15, badge, 10, encre, font_weight=700, text_anchor="middle")]
                bx += w + 4
            formes += [_t(x + 14 + b["badge"], cy + 16, col["nom"], 13, TEXTE if col["obligatoire"] else DOUX, **({"font_weight": 650} if col["obligatoire"] else {})),
                       _t(x + l - 10, cy + 15.5, col["type"], 11.5, DOUX, text_anchor="end", font_family=MONO)]
        if b["bas"]:
            by = y + TITRE + RANG * len(b["cols"])
            formes.append(f'<path d="M{x:.1f} {by + 2:.1f}h{l:.1f}" stroke="{TRAIT}"/>')
            formes += [f'<text x="{x + 12:.1f}" y="{by + 17 + 16 * i:.1f}" font-size="11.5" fill="{DOUX}" xml:space="preserve">{escape(p)}</text>' for i, p in enumerate(b["bas"])]
        formes.append("</g>")
    nom = LIBELLES.get(moteur) or dec["moteur"]["saisi"] or moteur
    reserve = preuves.reserve(r)
    essai = {"teste": f"script testé sur une base jetable, {r.get('cas_joues')} cas conformes" + (f", réserve : {reserve}" if reserve else ""), "non_teste": f"script NON TESTÉ : {r.get('raison')}",
             "neutre": "schéma neutre, le même pour toutes les bases", "echec": "EN ÉCHEC, ne pas utiliser : " + "; ".join((r.get("problemes") or [])[:2])}[r["verdict"]]
    return _page(f"MPD : {projet}", [(f"{nom} {dec['moteur']['version'] or ''}".strip() + "  |  " if r["verdict"] != "neutre" else "") + essai[:165],
                                     f"{len(boites)} tables  |  repère {repere}"],
                 ["PK clé primaire, FK clé étrangère, U unique.  Gras : obligatoire, gris : facultatif.",
                  "Fourche : plusieurs lignes, barre : une seule, rond et pointillé : lien facultatif."], lignes + formes, boites)


# --- modèle de documents ------------------------------------------------------------
PASTILLES = {"CLÉ": ("#fff1d6", "#8a5300", 28), "RÉF": ("#e8edfd", "#3457d5", 26), "COPIE": ("#f3e8fd", "#7a3fc0", 39)}


def _rangees(champs: list[dict], type_, marge: int = 0, devant: str = "") -> list[dict]:
    """Une rangée par champ ; ce qui est rangé dans le document est décalé, sous son titre."""
    out = []
    for x in champs:
        genre = x["nature"]
        bornes = f" [{x['min']}..{x['max']}]" if genre == "objets" and x["multiple"] else f" [au plus {x['max']}]" if x.get("multiple") else ""
        dit = type_(x) + (f" = {x['copie']['collection']}.{x['copie']['champ']}" if genre == "copie" else "")
        out.append({"chemin": devant + x["nom"], "nom": x["nom"] + bornes, "type": dit, "obligatoire": x["obligatoire"], "marge": marge, "boite": genre == "objets",
                    "badge": {"reference": "RÉF", "copie": "COPIE"}.get(genre)})
        if genre == "objets":
            out += _rangees(x["champs"], type_, marge + 1, f"{devant}{x['nom']}.")
    return out


def modele_documents(projet: str, mpd: dict, base: str, type_, type_cle, phrases: dict[str, str], repere: str) -> str:
    """Une boîte par collection : sa clé, ce qu'elle contient, ce qu'elle recopie, vers quoi elle renvoie, et les lectures qu'elle sert."""
    boites: dict[str, dict] = {}
    for n, c in enumerate(mpd["collections"]):
        rangs = [{"chemin": "id", "nom": "_id" if base == "MongoDB" else "id", "type": type_cle(c), "obligatoire": True, "marge": 0, "boite": False, "badge": "CLÉ"},
                 *_rangees(c["champs"], type_)]
        sert = [l["id"] for l in mpd["lectures"] if l["collection"] == c["nom"]]
        bas = [f"Unique : {' + '.join(u['champs'])}" + (f", si {u['si']['chemin']} " + (f"= {' ou '.join(map(str, u['si']['valeurs']))}" if "valeurs" in u["si"] else
                                                        "est vide" if u["si"]["vide"] else "est rempli") if "si" in u else "") for u in c["uniques"] if u["champs"] != ["id"]]
        bas += [f"Index : {', '.join(f['chemin'] + (' ↓' if f['sens'] != 'croissant' else '') for f in i['champs'])}" for i in c["index"]]
        bas += [f"Sert {i} : {phrases.get(i, '')}" for i in sert]
        l = max(270, _larg(c["nom"], 15) + 40, *(30 + 18 * r["marge"] + (PASTILLES[r["badge"]][2] + 5 if r["badge"] else 0) + _larg(r["nom"], 13) * 1.06 + len(r["type"]) * 6.7 + 24
                                                for r in rangs))
        bas = [y for x in bas for y in textwrap.wrap(x, int((l - 24) / 6.4), subsequent_indent="   ")]
        boites[c["nom"]] = {"nom": c["nom"], "dit": c["commentaire"], "rangs": rangs, "bas": bas, "l": l, "couleur": COULEURS[n % len(COULEURS)],
                            "h": TITRE + RANG * len(rangs) + (12 + 16 * len(bas) if bas else 4)}
    liens = [(x["reference"]["collection"], c["nom"], p, x["obligatoire"]) for c in mpd["collections"] for p, x in _references(c["champs"])]
    _placer(boites, [(a, b) for a, b, *_ in liens])
    lignes, formes, pris = [], [], {}
    for de, vers, chemin, obligatoire in liens:       # de la collection désignée vers le champ qui la désigne
        a, b = boites[de], boites[vers]
        y1 = a["y"] + TITRE + RANG / 2
        y2 = b["y"] + TITRE + RANG * ([r["chemin"] for r in b["rangs"]].index(chemin) + .5)
        s, _, c2, _, _ = _chemin(boites, a, y1, b, y2, pris)
        x1, x2 = a["x"] + a["l"], b["x"] + (b["l"] if c2 > 0 else 0)
        style = f'fill="none" stroke="{a["couleur"]}" stroke-width="1.7"' + ("" if obligatoire else ' stroke-dasharray="6 5"')
        lignes.append(f'<g data-lien="{escape(f"{vers}.{chemin}")}"><title>{escape(f"{vers}.{chemin} renvoie à {de}")}</title><path d="{s}M{x2:.1f} {y2:.1f}h{14 * c2}" {style}/>'
                      f'<path d="M{x1 + 2:.1f} {y1:.1f}l12 -6v12Z" fill="{a["couleur"]}"/></g>')
    for b in boites.values():
        x, y, l, h, c = b["x"], b["y"], b["l"], b["h"], b["couleur"]
        formes += [f'<g data-collection="{escape(b["nom"])}"><title>{escape(b["dit"])}</title>',
                   f'<rect x="{x:.1f}" y="{y:.1f}" width="{l:.1f}" height="{h:.1f}" rx="8" fill="#fff" stroke="{c}" stroke-width="1.5"/>',
                   f'<path d="M{x:.1f} {y + TITRE:.1f}V{y + 8:.1f}q0 -8 8 -8H{x + l - 8:.1f}q8 0 8 8V{y + TITRE:.1f}Z" fill="{c}"/>',
                   _t(x + 12, y + 22, b["nom"], 15, "#fff", font_weight=700)]
        for i, r in enumerate(b["rangs"]):
            cy = y + TITRE + RANG * i
            if r["boite"] or r["marge"]:        # tout ce qui est rangé dans le document se voit d'un coup d'œil
                gauche = 8 + 18 * (r["marge"] - (0 if r["boite"] else 1))
                formes.append(f'<rect x="{x + gauche:.1f}" y="{cy:.1f}" width="{l - gauche - 8:.1f}" height="{RANG}" fill="{"#dff3ea" if r["boite"] else "#f1faf6"}"/>')
            bx = x + 12 + 18 * r["marge"]
            if r["badge"]:
                fond, encre, w = PASTILLES[r["badge"]]
                formes += [f'<rect x="{bx:.1f}" y="{cy + 4.5:.1f}" width="{w}" height="14" rx="3" fill="{fond}"/>',
                           _t(bx + w / 2, cy + 15, r["badge"], 10, encre, font_weight=700, text_anchor="middle")]
                bx += w + 5
            formes += [_t(bx, cy + 16, r["nom"], 13, TEXTE if r["obligatoire"] else DOUX, **({"font_weight": 650} if r["obligatoire"] else {})),
                       _t(x + l - 12, cy + 15.5, r["type"], 11.5, DOUX, text_anchor="end", font_family=MONO)]
        if b["bas"]:
            by = y + TITRE + RANG * len(b["rangs"])
            formes.append(f'<path d="M{x:.1f} {by + 2:.1f}h{l:.1f}" stroke="{TRAIT}"/>')
            formes += [f'<text x="{x + 12:.1f}" y="{by + 17 + 16 * i:.1f}" font-size="11.5" fill="{DOUX}" xml:space="preserve">{escape(p)}</text>' for i, p in enumerate(b["bas"])]
        formes.append("</g>")
    return _page(f"Modèle de documents : {projet}", [f"{base}  |  {len(boites)} collections  |  repère {repere}"],
                 ["Une boîte : une collection.  Fond vert : rangé dans le document, lu et supprimé avec lui ; [min..max] : une liste.",
                  "CLÉ : identifiant du document.  RÉF : identifiant d'un document d'une autre collection, en suivant le trait (pointillé : facultatif).",
                  "COPIE : donnée recopiée, à mettre à jour quand l'original change.  Gras : obligatoire, gris : facultatif, donc absent quand il est vide."],
                 lignes + formes, boites)


def _references(champs: list[dict], devant: str = "") -> list[tuple[str, dict]]:
    out = []
    for x in champs:
        if x["nature"] == "reference":
            out.append((devant + x["nom"], x))
        elif x["nature"] == "objets":
            out += _references(x["champs"], f"{devant}{x['nom']}.")
    return out
