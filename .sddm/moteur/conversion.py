"""Document de l'utilisateur -> Markdown, sans IA : même fichier, même texte.

Ce que le Markdown ne peut pas montrer (image, page scannée, lignes coupées) est rendu dans `pertes`, jamais tu.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import warnings
import zipfile
from itertools import groupby
from pathlib import Path

from moteur.commun import sha_fichier

VERSION = 2             # à augmenter dès que le Markdown d'un même document change
LIGNES_MAX = 200        # par feuille : au-delà, des lignes de plus n'apprennent rien sur la structure
LIGNES_REGLES = 5000    # une règle ne se coupe pas : la limite n'arrête qu'un fichier déposé par erreur
OCTETS_MAX = 15_000_000 # contenu décompressé au-delà duquel un classeur se lit sans ses détails
VALEURS_MAX = 50        # par liste déroulante
ANCIENS = {".ppt": ".pdf", ".pptx": ".pdf", ".doc": ".docx", ".xls": ".xlsx", ".odt": ".docx", ".ods": ".xlsx", ".rtf": ".docx", ".xlsb": ".xlsx",
           ".docm": ".docx", ".tif": ".png", ".tiff": ".png", ".heic": ".png"}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


class ConversionImpossible(Exception):
    """Raison à montrer telle quelle à l'utilisateur."""


class Ajout(str):
    """Ligne écrite par le moteur : elle ne prouve rien. `garde` : la part qui vient du document."""
    garde = ""


def _ajout(texte: str, garde: str = "") -> Ajout:
    a = Ajout(texte)
    a.garde = garde
    return a


def _cellule(v) -> str:
    return " ".join(str(v).split()).replace("|", "\\|")


def tableau(lignes: list[list[str]]) -> list[str]:
    """Tableau Markdown ; la première ligne sert d'en-tête."""
    n = max(map(len, lignes))
    lignes = [[_cellule(c) for c in l] + [""] * (n - len(l)) for l in lignes]
    rendu = ["| " + " | ".join(l) + " |" for l in lignes]
    return [rendu[0], "|" + "---|" * n, *rendu[1:]]


def _couper(lignes: list, pertes: list[str], limite: int) -> list:
    if len(lignes) <= limite + 1:
        return lignes
    pertes.append(f"{len(lignes) - 1} lignes, seules les {limite} premières sont reprises")
    return lignes[:limite + 1]


def texte_brut(chemin: Path) -> str:
    octets = chemin.read_bytes()
    if octets[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return octets.decode("utf-16")
    if b"\0" in octets[:200]:        # UTF-16 sans marque : un octet nul sur deux
        return octets.decode("utf-16-le" if octets[1:2] == b"\0" else "utf-16-be", errors="replace")
    try:
        return octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        return octets.decode("cp1252", errors="replace")


# --- Word --------------------------------------------------------------------
def _texte_word(element) -> str:
    """Texte visible : insertions suivies comprises, suppressions suivies exclues (w:delText), texte barré entre ~~."""
    morceaux: list[tuple[str, bool]] = []

    def lire(e, barre: bool) -> None:
        if e.tag == W + "p":
            morceaux.append((f" {e.get('numero', '')} ", False))
        for x in e:
            if x.tag == W + "t":
                morceaux.append((x.text or "", barre))
            elif x.tag in (W + "tab", W + "br", W + "cr"):
                morceaux.append((" ", barre))
            elif x.tag not in (W + "txbxContent", W + "pPr", W + "del", W + "moveFrom") and not str(x.tag).endswith("}Fallback"):
                lire(x, barre or x.get("barre") is not None)
    lire(element, False)
    out = ""
    for barre, groupe in groupby(morceaux, key=lambda m: m[1]):
        t = "".join(x for x, _ in groupe)
        out += f"{t[:1] if t[:1].isspace() else ''}~~{t.strip()}~~{t[-1:] if t[-1:].isspace() else ''}" if barre and t.strip() else t
    return " ".join(out.split())


def _val(e, defaut: str = "") -> str:
    return defaut if e is None else e.get(W + "val", defaut)


def _romain(n: int) -> str:
    out = ""
    for v, x in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"),
                 (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        out, n = out + x * (n // v), n % v
    return out


CHIFFRES = {"decimal": str, "decimalZero": lambda n: f"{n:02}", "none": lambda n: "", "lowerRoman": _romain,
            "upperRoman": lambda n: _romain(n).upper(), "lowerLetter": lambda n: chr(97 + (n - 1) % 26) * ((n - 1) // 26 + 1),
            "upperLetter": lambda n: chr(65 + (n - 1) % 26) * ((n - 1) // 26 + 1)}


class _Reperes:
    """Marque dans l'arbre ce que seul Word calcule : numéro et puce des paragraphes, texte barré."""

    def __init__(self, d) -> None:
        from lxml import etree
        self.styles = {x.get(W + "styleId"): x for x in d.styles.element.iter(W + "style")}
        self.compteurs, self.repris, self.inconnus = {}, set(), set()
        racine = next((etree.fromstring(x.target_part.blob) for x in d.part.rels.values() if x.reltype.endswith("/numbering")), [])
        abstraits = {a.get(W + "abstractNumId"): a for a in racine if a.tag == W + "abstractNum"}
        modeles = {_val(a.find(W + "styleLink")): a for a in abstraits.values()}
        self.nums = {}
        for n in (x for x in racine if x.tag == W + "num"):
            a = abstraits.get(_val(n.find(W + "abstractNumId")))
            if a is None:
                continue
            a = modeles.get(_val(a.find(W + "numStyleLink")), a) if a.find(W + "numStyleLink") is not None else a
            change = {x.get(W + "ilvl"): x for x in n.iter(W + "lvlOverride")}
            niveaux = {x.get(W + "ilvl"): x for x in a.iter(W + "lvl")}
            niveaux |= {k: x.find(W + "lvl") for k, x in change.items() if x.find(W + "lvl") is not None}
            debuts = {int(k): int(_val(x.find(W + "startOverride"), "1")) for k, x in change.items() if x.find(W + "startOverride") is not None}
            self.nums[n.get(W + "numId")] = (a.get(W + "abstractNumId"), {int(k): x for k, x in niveaux.items()}, debuts)

    def _herite(self, style: str | None, lire):
        """Première valeur trouvée en remontant les styles dont celui-ci dépend."""
        vus = set()
        while style in self.styles and style not in vus:
            vus.add(style)
            if (v := lire(self.styles[style])) is not None:
                return v
            style = _val(self.styles[style].find(W + "basedOn"))
        return None

    @staticmethod
    def _barre(porteur) -> bool | None:
        poses = [x for x in (porteur.find(f"{W}rPr/{W}{n}") for n in ("strike", "dstrike")) if x is not None]
        return any(_val(x, "1") not in ("0", "false", "off") for x in poses) if poses else None

    def _numero(self, num: str, niveau: int) -> str | None:
        """Numéro affiché, ou None pour une puce."""
        if num not in self.nums or niveau not in self.nums[num][1]:
            return None
        cle, niveaux, debuts = self.nums[num]
        genre = lambda n: _val(niveaux[n].find(W + "numFmt"), "decimal")  # noqa: E731
        if genre(niveau) == "bullet":
            return None
        debut = lambda n: int(_val(niveaux[n].find(W + "start"), "1")) if n in niveaux else 1  # noqa: E731
        c = self.compteurs.setdefault(cle, {})
        if niveau in debuts and (num, niveau) not in self.repris:
            self.repris.add((num, niveau))
            c[niveau] = debuts[niveau] - 1
        c[niveau] = c.get(niveau, debut(niveau) - 1) + 1
        for n in [n for n in c if n > niveau and not (n in niveaux and _val(niveaux[n].find(W + "lvlRestart")) == "0")]:
            del c[n]
        decimal = niveaux[niveau].find(W + "isLgl") is not None

        def chiffre(m) -> str:
            n = int(m[1]) - 1
            g = "decimal" if decimal or n not in niveaux else genre(n)
            if g not in CHIFFRES:
                self.inconnus.add(g)
            valeur = c.get(n, debut(n))
            return CHIFFRES.get(g, str)(valeur) if valeur > 0 else str(valeur)
        return re.sub(r"%(\d)", chiffre, _val(niveaux[niveau].find(W + "lvlText")))

    def poser(self, racine) -> None:
        for p in racine.iter(W + "p"):
            if any(str(a.tag).endswith("}Fallback") for a in p.iterancestors()):
                continue
            pr = p.find(W + "pPr")
            pr = pr if pr is not None else {}
            style = _val(pr.find(W + "pStyle")) if len(pr) else ""
            style = style or next((k for k, x in self.styles.items() if x.get(W + "type") == "paragraph" and x.get(W + "default") == "1"), "")
            barre = self._herite(style, self._barre)
            for r in p.iterchildren(W + "r", W + "ins", W + "hyperlink", W + "sdt", W + "smartTag", W + "moveTo", W + "fldSimple"):
                for x in r.iter(W + "r"):
                    ici = self._barre(x)
                    ici = self._herite(_val(x.find(f"{W}rPr/{W}rStyle")), self._barre) if ici is None else ici
                    if barre if ici is None else ici:
                        x.set("barre", "1")
            if len(pr) and pr.find(f"{W}rPr/{W}del") is not None:
                continue        # paragraphe supprimé en suivi : Word ne le numérote plus
            direct = pr.find(W + "numPr") if len(pr) else None
            num, niveau = (_val(direct.find(W + x)) for x in ("numId", "ilvl")) if direct is not None else ("", "")
            if not num:
                porteur = self._herite(style, lambda x: x if x.find(f"{W}pPr/{W}numPr/{W}numId") is not None else None)
                if porteur is None:
                    continue
                num = _val(porteur.find(f"{W}pPr/{W}numPr/{W}numId"))
                lies = [str(n) for n, x in self.nums.get(num, ("", {}, {}))[1].items() if _val(x.find(W + "pStyle")) == porteur.get(W + "styleId")]
                niveau = niveau or next(iter(lies), _val(porteur.find(f"{W}pPr/{W}numPr/{W}ilvl")))
            if num != "0":
                numero = self._numero(num, int(niveau or 0))
                p.set("puce" if numero is None else "numero", numero or "")


def _paragraphe(p) -> str:
    texte = _texte_word(p._p)
    if not texte:
        return ""
    style = (p.style.name if p.style is not None else "") or ""
    if m := re.fullmatch(r"(?:Heading|Titre) (\d)", style, re.I):
        return "#" * min(int(m[1]) + 1, 6) + " " + texte
    if style == "Title":
        return "# " + texte
    liste = style.startswith("List") or p._p.get("puce") is not None
    return f"- {texte}" if liste and p._p.get("numero") is None else texte


def _table_word(t) -> list[str]:
    lignes = []
    for r in t.rows:
        vues, ligne = set(), []
        for c in r.cells:       # une cellule fusionnée revient plusieurs fois : elle ne compte qu'une fois
            ligne.append("" if c._tc in vues else " ".join(x for x in (_texte_word(p._p) for p in c.paragraphs) if x))
            vues.add(c._tc)
            for interne in c.tables:
                ligne[-1] += " " + " ; ".join(_texte_word(x._tr) for x in interne.rows)
        if any(x.strip() for x in ligne):
            lignes.append(ligne)
    return tableau(lignes) if lignes else []


def _blocs_word(conteneur, parent) -> list[str]:
    """Paragraphes et tableaux dans l'ordre, y compris dans un contrôle de contenu (w:sdt)."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    L = []
    for x in conteneur:
        if x.tag == W + "p":
            rendu = [t for t in [_paragraphe(Paragraph(x, parent))] if t]
        elif x.tag == W + "tbl":
            rendu = _table_word(Table(x, parent))
        elif x.tag in (W + "sdt", W + "sdtContent"):
            L += _blocs_word(x, parent)
            continue
        else:
            continue
        L += [*rendu, ""] if rendu else []
    return L


def _notes_word(d, genre: str, reperes: _Reperes) -> list[str]:
    from lxml import etree
    for rel in d.part.rels.values():
        if rel.reltype.endswith("/" + genre):
            racine = etree.fromstring(rel.target_part.blob)
            reperes.poser(racine)
            return [x for x in (_texte_word(n) for n in racine) if x]
    return []


def _marges(d) -> list:
    """En-têtes et pieds de page affichés : ceux de la première page et des pages paires seulement si l'option est ouverte."""
    paires = d.settings.odd_and_even_pages_header_footer
    zones = [z for s in d.sections for z in (s.header, s.footer,
             *((s.first_page_header, s.first_page_footer) if s.different_first_page_header_footer else ()),
             *((s.even_page_header, s.even_page_footer) if paires else ()))]
    return [z for z in zones if not z.is_linked_to_previous]


def _listes_word(racine) -> list[str]:
    """Valeurs des listes déroulantes : contrôles de contenu, et anciens champs de formulaire."""
    L = []
    for x in racine.iter(W + "sdt", W + "ffData"):
        nom, suite = "", ""
        if x.tag == W + "sdt":
            choix = [i.get(W + "displayText") or i.get(W + "value", "") for i in x.iterfind(f"{W}sdtPr//{W}listItem")]
            nom = _val(x.find(f"{W}sdtPr/{W}alias")) or _val(x.find(f"{W}sdtPr/{W}tag"))
        else:
            choix = [_val(i) for i in x.iterfind(f"{W}ddList/{W}listEntry")]
            n = int(_val(x.find(f"{W}ddList/{W}result"), "0"))
            suite = f" (choisi : {choix[n]})" if n < len(choix) else ""     # Word l'affiche, sans l'écrire dans le texte
        if choix := [c for c in choix if c.strip()]:
            nom = nom or next((_texte_word(a) for a in x.iterancestors(W + "p")), "") or "sans nom"
            reste = f" … ({len(choix)} valeurs)" if len(choix) > VALEURS_MAX else ""
            L.append(f"- {nom} : {', '.join(choix[:VALEURS_MAX])}{reste}{suite}")
    return L


def _objets_word(racines: list, pertes: list[str]) -> None:
    """Déclare ce qui ne se convertit pas."""
    vus = [x for r in racines for x in r.iter() if isinstance(x.tag, str) and not any(str(a.tag).endswith("}Fallback") for a in x.iterancestors())]
    uris = [x.get("uri", "") for x in vus if x.tag == A + "graphicData"]
    images = [x for x in vus if x.tag == A + "blip" or x.tag.endswith("}imagedata") and not any(a.tag == W + "object" for a in x.iterancestors())]
    objets = [x.get("ProgID") or "type inconnu" for x in vus if x.tag.endswith("}OLEObject")]
    for n, quoi in ((len(images), "image(s) non converties : dépose-les à part si elles montrent un écran ou un schéma"),
                    (len(objets), f"objet(s) incorporé(s) non convertis ({', '.join(dict.fromkeys(objets))}) : dépose chaque fichier à part"),
                    (sum("/chart" in u for u in uris), "graphique(s) non convertis : dépose leurs données à part si elles comptent"),
                    (sum(u.endswith("/diagram") for u in uris), "SmartArt non converti(s) : dépose une capture à part"),
                    (sum(x.tag == W + "altChunk" for x in vus), "document(s) inséré(s) non lus : dépose chaque fichier à part")):
        if n:
            pertes.append(f"{n} {quoi}")


def _word(chemin: Path, pertes: list[str], limite: int) -> list[str]:
    import docx
    d = docx.Document(str(chemin))
    marges, reperes = _marges(d), _Reperes(d)
    racines = [d.element.body, *(z._element for z in marges)]
    listes = [x for r in racines for x in r.iter(W + "sdt") if x.getparent().tag in (W + "tbl", W + "tr")]
    for r in racines:
        reperes.poser(r)
    choix = [x for r in racines for x in _listes_word(r)]
    for x in listes:        # ligne ou cellule entière dans un contrôle : la bibliothèque ne la verrait pas
        contenu = x.find(W + "sdtContent")
        for y in list(contenu) if contenu is not None else []:
            x.addprevious(y)
        x.getparent().remove(x)
    L = _blocs_word(d.element.body, d._body)
    zones = [_texte_word(x) for r in racines for x in r.iter(W + "txbxContent")
             if not any(str(a.tag).endswith("}Fallback") for a in x.iterancestors())]
    bords = dict.fromkeys(x for z in marges for x in _blocs_word(z._element, z))
    for titre, textes in (("Zones de texte", zones), ("Notes de bas de page", _notes_word(d, "footnotes", reperes)),
                          ("Notes de fin", _notes_word(d, "endnotes", reperes)), ("Commentaires", _notes_word(d, "comments", reperes))):
        if textes := [x for x in textes if x]:
            L += [_ajout(f"## {titre}"), "", *(f"- {x}" for x in textes), ""]
    if choix:
        L += [_ajout("## Listes déroulantes (valeurs permises)"), "", *choix, ""]
    if textes := [x for x in bords if x]:
        L += [_ajout("## En-têtes et pieds de page"), "", *textes, ""]
    if reperes.inconnus:
        pertes.append(f"numérotation de format {', '.join(sorted(reperes.inconnus))} rendue en chiffres")
    _objets_word(racines, pertes)
    return L


# --- Excel -------------------------------------------------------------------
def _valeur(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "VRAI" if v else "FAUX"
    if isinstance(v, dt.datetime):
        return v.date().isoformat() if v.time() == dt.time() else v.isoformat(" ")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _affiche(v, fmt: str | None) -> str:
    """Valeur complète, avec ce que son format ajoute au sens : %, devise, unité, zéros de tête."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not fmt or fmt == "General":
        return _valeur(v)
    parties = re.findall(r'(?:"[^"]*"|\\.|\[[^\]]*\]|[^;"\\\[])+|(?<=;)(?=;)', fmt)
    if not parties or re.search(r"\[[<>=]", fmt):
        return _valeur(v)
    n = 1 if v < 0 and len(parties) > 1 else 2 if v == 0 and len(parties) > 2 else 0
    f = re.sub(r"\[\$([^\]-]*)[^\]]*\]", r'"\1"', parties[n])     # [$€-40C] : devise
    f = re.sub(r"\[[^\]]*\]|[_*].", "", f)                          # couleur, espace, remplissage
    # Les caractères écrits tels quels sont mis à l'abri, pour ne pas confondre un « 0 » de texte et un chiffre.
    fixes: list[str] = []
    f = re.sub(r'"([^"]*)"|\\(.)', lambda m: fixes.append(m[1] or m[2] or "") or chr(0xE000 + len(fixes) - 1), f)
    rendre = lambda t: " ".join("".join(fixes[ord(c) - 0xE000] if 0xE000 <= ord(c) < 0xE000 + len(fixes) else c for c in t).split())  # noqa: E731
    blancs = "".join(chr(0xE000 + i) for i, x in enumerate(fixes) if not x.strip())
    m = re.search(rf"General|[#0?](?:[#0?.,\s{blancs}]*[#0?.,])?(?:E[+-]0+)?", f)
    if m is None:
        texte = rendre(f)
        return f"{_valeur(v)} (affiché : {texte})" if texte and "@" not in f else _valeur(v)
    avant, apres = rendre(f[:m.start()]).strip("-+() "), rendre(f[m.end():]).strip("() ")
    if "/" in f[m.end():m.end() + 2] or re.search(r"[#0?]", f[:m.start()] + f[m.end():]):
        return _valeur(v)       # fraction, ou masque trop particulier
    x = abs(v)
    if "%" in avant + apres:
        x = round(x * 100, 10)
    if milliers := len(re.search(r",*$", m[0])[0]):
        x = round(x / 1000 ** milliers, 10)
    texte, chiffres = _valeur(x), re.sub(r"[^#0?]", "", m[0])
    if texte.isdigit() and not set(m[0]) & set(".,E") and "0" in chiffres:
        texte = texte.zfill(len(chiffres) - chiffres.index("0"))
    return ("-" if v < 0 else "") + " ".join(t for t in (avant, texte, apres) if t)


def _texte_cellule(c, v) -> str:
    """`v` : valeur calculée de la cellule `c`. Le texte barré est rendu entre ~~, même en partie."""
    from openpyxl.cell.rich_text import CellRichText
    barree = bool(c.font and c.font.strike)
    if isinstance(c.value, CellRichText):
        texte = ""
        for barre, groupe in groupby(c.value, key=lambda t: bool(t.font.strike) if hasattr(t, "font") else barree):
            t = "".join(map(str, groupe))
            texte += t.replace(t.strip(), f"~~{t.strip()}~~") if barre and t.strip() else t
        return texte
    texte = _affiche(v, c.number_format)
    return f"~~{texte.strip()}~~" if barree and texte.strip() else texte


OPERATEURS = {"between": "entre {} et {}", "notBetween": "hors de {} à {}", "equal": "égal{e} à {}", "notEqual": "différent{e} de {}",
              "greaterThan": "supérieur{e} à {}", "lessThan": "inférieur{e} à {}", "greaterThanOrEqual": "supérieur{e} ou égal{e} à {}",
              "lessThanOrEqual": "inférieur{e} ou égal{e} à {}"}
SAISIES = {"whole": ("nombre entier", ""), "decimal": ("nombre", ""), "date": ("date", "e"), "time": ("heure", "e"),
           "textLength": ("longueur du texte", "e")}


def _regle(dv, origine) -> str:
    """Une validation de saisie autre qu'une liste, en français ; vide si elle ne dit rien."""
    from openpyxl.utils.datetime import from_excel

    def borne(x) -> str:
        try:
            return _valeur(from_excel(float(x), origine)) if dv.type in ("date", "time") else str(x)
        except (TypeError, ValueError, OverflowError):
            return str(x)       # référence ou formule
    if dv.type == "custom":
        texte = f"formule `{dv.formula1}`"
    elif dv.type in SAISIES:
        nom, e = SAISIES[dv.type]
        texte = f"{nom} " + OPERATEURS[dv.operator or "between"].format(borne(dv.formula1), borne(dv.formula2), e=e)
    else:
        texte = ""
    messages = [f"{nom} : {_cellule(x)}" for nom, x in (("message", dv.error), ("consigne", dv.prompt)) if x]
    return f"- {dv.sqref} : " + " ; ".join([texte] * bool(texte) + messages) if texte or messages else ""


def _blocs(lignes: dict[int, dict[int, str]]) -> list[list[int]]:
    """Une ligne vide sépare deux tableaux."""
    out: list[list[int]] = []
    for n in sorted(lignes):
        if out and n == out[-1][-1] + 1:
            out[-1].append(n)
        else:
            out.append([n])
    return out


def _cellules(ws, l1: int = 1, l2: int = 2 ** 20, c1: int = 1, c2: int = 2 ** 14) -> list:
    """Cellules qui existent, dans l'ordre : une cellule isolée très loin ne fait pas parcourir tout le rectangle."""
    if (l2 - l1 + 1) * (c2 - c1 + 1) < len(ws._cells):
        return [ws._cells[l, c] for l in range(l1, l2 + 1) for c in range(c1, c2 + 1) if (l, c) in ws._cells]
    return [ws._cells[k] for k in sorted(ws._cells) if l1 <= k[0] <= l2 and c1 <= k[1] <= c2]


def _liste(wb, feuille, formule: str) -> list[str]:
    """Valeurs d'une liste déroulante : écrites sur place, ou lues dans une plage."""
    from openpyxl.utils.cell import range_boundaries
    f = str(formule or "").lstrip("=")
    if f.startswith('"'):
        return [x.strip() for x in f.strip('"').split(",") if x.strip()]
    nom = wb.defined_names.get(f) or feuille.defined_names.get(f)
    if nom is not None:
        f = nom.attr_text
    onglet, _, plage = f.rpartition("!")
    try:
        ws = wb[onglet.strip("'").replace("''", "'")] if onglet else feuille
        c1, l1, c2, l2 = range_boundaries(plage.replace("$", ""))
        cellules = _cellules(ws, l1 or 1, l2 or ws.max_row, c1 or 1, c2 or ws.max_column)
        return list(dict.fromkeys(_affiche(c.value, c.number_format) for c in cellules if c.value is not None))
    except (KeyError, ValueError, TypeError):
        return []


def _excel(chemin: Path, pertes: list[str], limite: int) -> list[str]:
    import openpyxl
    from openpyxl.utils import get_column_letter as lettre
    with zipfile.ZipFile(chemin) as z:
        leger = sum(i.file_size for i in z.infolist() if i.filename.startswith("xl/worksheets/")) > OCTETS_MAX
    with warnings.catch_warnings(record=True) as avis:
        warnings.simplefilter("always")
        calcule = openpyxl.load_workbook(chemin, data_only=True, read_only=leger)
        ecrit = openpyxl.load_workbook(chemin, read_only=leger, rich_text=True)
    if any("Data Validation extension" in str(a.message) for a in avis):
        pertes.append("règles de saisie ou listes déroulantes qui visent une autre feuille : non lues, "
                      "demande leurs valeurs ou copie la liste dans la même feuille")
    if leger:
        pertes.append("classeur volumineux : listes déroulantes, règles de saisie, commentaires et images non lus")
    if ecrit.chartsheets:
        pertes.append(f"feuilles graphiques non converties : {', '.join(x.title for x in ecrit.chartsheets)}")
    L, vides, masquees = [], [], []
    for ws in ecrit.worksheets:
        if ws.sheet_state != "visible":
            masquees.append(ws.title)       # peut contenir des données que personne ne pense livrer
            continue
        fin = limite * 2 if leger else ws.max_row
        rangs = (lambda f, n: f.iter_rows(max_row=n)) if leger else (lambda f, n: [_cellules(f)])
        valeurs = {(c.row, c.column): c.value for r in rangs(calcule[ws.title], fin) for c in r if c.value is not None}
        lignes, formules, suite = {}, {}, False
        for n, rang in enumerate(rangs(ws, fin + 1), 1):
            if n > fin:
                suite = leger       # la feuille continue après la partie lue
                break
            for c in rang:
                if c.value is None or str(c.value).strip() == "":
                    continue
                v = valeurs.get((c.row, c.column))
                if c.data_type == "f":
                    formules.setdefault(c.column, (f"{lettre(c.column)}{c.row}", getattr(c.value, "text", c.value)))
                    v = "(formule non calculée)" if v is None else v
                lignes.setdefault(c.row, {})[c.column] = _texte_cellule(c, v)
        debut = len(L)
        if suite or len(lignes) > limite:
            total = f"plus de {min(limite, len(lignes))}" if leger else len(lignes)
            pertes.append(f"feuille {ws.title} : {total} lignes, seules les {min(limite, len(lignes))} premières sont reprises")
            lignes = {n: lignes[n] for n in sorted(lignes)[:limite]}
        L += [_ajout(f"## Feuille : {ws.title}", ws.title), ""]
        for bloc in _blocs(lignes):
            cols = sorted({k for n in bloc for k in lignes[n]})
            large = cols[-1] - cols[0] > 2 * len(cols) + 20
            rendu = [[lignes[n].get(k, "") for k in (cols if large else range(cols[0], cols[-1] + 1))] for n in bloc]
            if len(cols) == 1 and len(bloc) == 1:
                L += [rendu[0][0], ""]
                continue
            omises = f" (colonnes vides omises, reste {', '.join(map(lettre, cols))})" if large else ""
            L += [_ajout(f"Plage {lettre(cols[0])}{bloc[0]}:{lettre(cols[-1])}{bloc[-1]}{omises}"), "", *tableau(rendu), ""]
        if formules:
            L += [_ajout("Formules (données calculées) :"), "", *(f"- colonne {lettre(k)}, par exemple {ici} : `{f}`"
                                                                  for k, (ici, f) in sorted(formules.items())), ""]
        if leger:
            if not lignes:
                del L[debut:]
                vides.append(ws.title)
            continue
        listes, regles = [], []
        for dv in ws.data_validations.dataValidation:
            if dv.type == "list":
                choix = _liste(calcule, calcule[ws.title], dv.formula1)
                reste = f" … ({len(choix)} valeurs)" if len(choix) > VALEURS_MAX else ""
                listes.append(f"- {dv.sqref} : " + (", ".join(choix[:VALEURS_MAX]) + reste if choix else f"valeurs non lues ({dv.formula1})"))
            elif regle := _regle(dv, ecrit.epoch):
                regles.append(regle)
        if listes:
            L += [_ajout("Listes déroulantes (valeurs permises) :"), "", *listes, ""]
        if regles:
            L += [_ajout("Règles de saisie :"), "", *regles, ""]
        notes = [f"- {c.coordinate} : {_cellule(c.comment.text)}" for c in _cellules(ws) if c.comment]
        if notes:
            L += [_ajout("Commentaires :"), "", *notes, ""]
        dessins = ws._images or ws._charts
        if dessins:
            pertes.append(f"feuille {ws.title} : image ou graphique non converti")
        if len(L) == debut + 2:     # rien sous le titre
            del L[debut:]
            vides += [] if dessins else [ws.title]
    if leger:
        calcule.close(), ecrit.close()
    if vides:
        pertes.append(f"feuilles vides ignorées : {', '.join(vides)}")
    if masquees:
        pertes.append(f"feuilles masquées non reprises : {', '.join(masquees)} ; affiche-les si elles comptent")
    return L


# --- PDF, CSV ----------------------------------------------------------------
SCANNEES = "page(s) sans texte, sans doute scannées"


def _trace(page) -> bool:
    """Vrai si la page montre un dessin ; un fond blanc n'en est pas un."""
    blanc = lambda c: c is not None and set(c if isinstance(c, (tuple, list)) else [c]) == ({0} if isinstance(c, (tuple, list)) and len(c) == 4 else {1})  # noqa: E731
    return any(o.get("stroke") or not blanc(o.get("non_stroking_color")) for o in (*page.lines, *page.curves, *page.rects))


def _pdf(chemin: Path, pertes: list[str], limite: int) -> list[str]:
    import pdfplumber
    L, muettes, melees = [], [], []
    with pdfplumber.open(chemin) as pdf:
        for n, page in enumerate(pdf.pages, 1):
            texte = (page.extract_text() or "").strip()
            if not texte:
                if page.images or _trace(page):
                    muettes.append(str(n))      # une page blanche n'est pas une perte
                continue
            if page.images:
                melees.append(str(n))
            L += [_ajout(f"## Page {n}"), "", texte, ""]
            for t in page.extract_tables():
                # Un en-tête seul : les lignes sans bordures sont déjà dans le texte de la page.
                if len(lignes := [[c or "" for c in r] for r in t if any(r)]) > 1:
                    L += [_ajout("Tableau :"), "", *tableau(lignes), ""]
    if muettes:
        pertes.append(f"{SCANNEES} : {', '.join(muettes)} ; à lire comme une image")
    if melees:
        pertes.append(f"page(s) avec du texte et une image non convertie : {', '.join(melees)} ; "
                      "dépose l'image à part si elle montre autre chose qu'un logo")
    return L


def _scannees(pertes: list[str]) -> list[int]:
    return [int(n) for x in pertes if x.startswith(SCANNEES) for n in re.findall(r"\d+", x)]


def _sans_extension(chemin: Path, pertes: list[str], limite: int) -> list[str]:
    octets = chemin.read_bytes()
    if octets.startswith((b"%PDF", b"PK", b"\xd0\xcf")) or b"\0" in octets and octets[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise ConversionImpossible("fichier sans extension : renomme-le avec la sienne (.docx, .xlsx, .pdf, .png…)")
    return texte_brut(chemin).splitlines()


def _csv(chemin: Path, pertes: list[str], limite: int) -> list[str]:
    texte = texte_brut(chemin)
    try:
        separateur = csv.Sniffer().sniff(texte[:5000], delimiters=";,\t|").delimiter
    except csv.Error:
        separateur = ","
    # Seul le séparateur se devine : les guillemets peuvent n'apparaître qu'après l'échantillon.
    lire = lambda **k: [r for r in csv.reader(io.StringIO(texte, newline=""), delimiter=separateur, quotechar='"', doublequote=True,  # noqa: E731
                                             skipinitialspace=True, **k) if any(x.strip() for x in r)]
    try:
        lignes = lire(strict=True)
    except csv.Error:
        pertes.append("guillemets mal fermés : des colonnes ou des lignes peuvent être mélangées, vérifie le fichier")
        lignes = lire()
    return tableau(_couper(lignes, pertes, limite)) if lignes else []


FORMATS = {".docx": _word, ".xlsx": _excel, ".xlsm": _excel, ".pdf": _pdf, ".csv": _csv, "": _sans_extension,
           **dict.fromkeys((".md", ".txt", ".json", ".xml", ".sql"), lambda f, *_: texte_brut(f).splitlines())}
TEXTES = (".md", ".txt", ".json", ".xml", ".sql", "")
# Refus qui ne tiennent pas au document : il se reconvertit dès que la cause a disparu.
ABSENTE, OCCUPE = "bibliothèque absente", "fichier occupé"
TELS_QUELS = {".html", ".htm", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}


def _lignes(chemin: Path, limite: int) -> tuple[list[str], list[str]]:
    ext, pertes = chemin.suffix.lower(), []
    if ext in ANCIENS:
        raise ConversionImpossible(f"format {ext} non lu : enregistre le fichier en {ANCIENS[ext]}")
    if ext not in FORMATS:
        raise ConversionImpossible(f"format {ext} non converti : enregistre le fichier en .docx, .xlsx, .pdf, .txt ou .png, ou retire-le de entrees/")
    try:
        brutes = FORMATS[ext](chemin, pertes, limite)
    except ConversionImpossible:
        raise
    except ImportError as exc:
        raise ConversionImpossible(f"{ABSENTE} ({exc.name}) : lance python bootstrap.py, puis reconvertis") from exc
    except (PermissionError, MemoryError) as exc:
        raise ConversionImpossible(f"{OCCUPE} ({type(exc).__name__}) : ferme-le dans les autres logiciels, puis reconvertis") from exc
    except Exception as exc:  # noqa: BLE001 : un fichier abîmé ou protégé ne doit pas arrêter les autres
        raise ConversionImpossible(f"illisible, abîmé ou protégé par un mot de passe ({type(exc).__name__})") from exc
    lignes = [x for l in brutes for x in ([l] if isinstance(l, Ajout) else [y.rstrip() for y in l.split("\n")])]
    while lignes and not lignes[-1]:
        lignes.pop()
    while lignes and not lignes[0]:
        lignes.pop(0)
    if not lignes:
        pertes.append("aucun texte trouvé")
    return lignes, pertes


def convertir(chemin: Path, limite: int = LIGNES_MAX) -> tuple[str, list[str]]:
    """(Markdown, pertes). Lève ConversionImpossible, avec le remède."""
    lignes, pertes = _lignes(chemin, limite)
    return "\n".join(lignes).strip() + "\n", pertes


# --- projet : dossier markdown/, réservé au moteur ------------------------------
def a_convertir(chemin: Path) -> bool:
    """Faux si l'agent peut lire le fichier tel quel : image, HTML, texte en UTF-8."""
    ext = chemin.suffix.lower()
    if ext in TELS_QUELS:
        return False
    if ext in TEXTES:
        try:
            texte = chemin.read_bytes().decode("utf-8")
            return "\0" in texte or not ext and texte.startswith(("%PDF", "PK"))
        except UnicodeDecodeError:
            return True
    return True


def cible(projet: Path, source: str) -> Path:
    """Même chemin que sous entrees/, extension d'origine comprise : deux sources n'ont jamais le même Markdown."""
    return projet / "markdown" / (source.removeprefix("entrees/") + ".md")


def registre(projet: Path) -> dict[str, dict]:
    f = projet / "markdown" / "index.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}


def etat(projet: Path, source: str, fiches: dict[str, dict]) -> str | None:
    """None si le Markdown correspond à la source, sinon ce qui ne va pas."""
    f = fiches.get(source)
    if f is None:
        return "Markdown à produire"
    if f["source"] != sha_fichier(projet / source):
        return "Markdown périmé, le document a changé"
    if f["refus"]:
        if f["refus"].startswith((ABSENTE, OCCUPE)):
            return f["refus"]
        return "refusé par une version précédente du convertisseur, à réessayer" if _ancienne(f) else None
    md = cible(projet, source)
    if not md.is_file() or sha_fichier(md) != f["markdown"]:
        return "Markdown modifié ou supprimé à la main"
    # Tant que rien n'est extrait, reconvertir ne coûte rien. Ensuite, `anciens` le signale sans bloquer.
    return "converti par une version précédente du convertisseur" if _ancienne(f) and not _extrait(projet) else None


def _ancienne(fiche: dict) -> bool:
    return fiche.get("version", 1) < VERSION


def _extrait(projet: Path) -> bool:
    return (projet / "modele" / "dictionnaire.json").is_file()


def anciens(projet: Path) -> list[str]:
    """Documents dont le Markdown, encore valable, serait plus complet aujourd'hui."""
    return [s for s, f in registre(projet).items() if not f["refus"] and _ancienne(f)]


def pages_scannees(projet: Path, source: str) -> list[int] | None:
    """None si l'on ne sait pas : image, ou document converti par une version précédente."""
    return registre(projet).get(source, {}).get("scannees")


def texte_converti(projet: Path, source: str) -> str:
    """Le Markdown sans ce que le moteur y a ajouté : en-tête, « Non repris », titres."""
    lignes = cible(projet, source).read_bytes().decode("utf-8").split("\n")
    for n, garde in registre(projet)[source].get("habillage", {}).items():
        lignes[int(n)] = garde
    return "\n".join(lignes)


def reste_a_convertir(projet: Path, sources: list[dict]) -> list[str]:
    fiches, a_faire = registre(projet), [s["chemin"] for s in sources if a_convertir(projet / s["chemin"])]
    pb = [f"{s} : {e}" for s in a_faire if (e := etat(projet, s, fiches))]
    return pb + [f"{s} : Markdown sans document" for s in fiches if s not in a_faire]


def refus(projet: Path) -> list[str]:
    return [f"{s} : {f['refus']}" for s, f in registre(projet).items() if f["refus"]]


def convertir_projet(projet: Path, sources: list[dict]) -> dict:
    """Refait tout le dossier markdown/. Ne rend jamais de contenu, seulement ce qui a été fait et perdu."""
    avant, fiches, a_relire = registre(projet), {}, []
    for s in sources:
        chemin, md = projet / s["chemin"], cible(projet, s["chemin"])
        if not a_convertir(chemin):
            continue
        fiche = {"source": sha_fichier(chemin), "markdown": None, "refus": None, "pertes": [], "version": VERSION}
        fiches[s["chemin"]] = fiche
        try:
            lignes, fiche["pertes"] = _lignes(chemin, LIGNES_REGLES if s["nature"] == "regle" else LIGNES_MAX)
        except ConversionImpossible as exc:
            fiche["refus"] = str(exc)
            md.unlink(missing_ok=True)
            continue
        tete = [f"<!-- Converti de {s['chemin']} : ne pas modifier -->", ""]
        if fiche["pertes"]:
            tete += ["> **Non repris du document d'origine :**", *(f"> - {x}" for x in fiche["pertes"]), ""]
        tout = [*map(_ajout, tete), *lignes]
        fiche |= {"vide": not lignes, "scannees": _scannees(fiche["pertes"]),
                  "habillage": {str(n): x.garde for n, x in enumerate(tout) if isinstance(x, Ajout) and x}}
        ancien = sha_fichier(md) if md.is_file() else None
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text("\n".join(tout) + "\n", encoding="utf-8", newline="\n")
        fiche["markdown"] = sha_fichier(md)
        if _extrait(projet) and ancien not in (None, fiche["markdown"]) and avant.get(s["chemin"], {}).get("source") == fiche["source"]:
            a_relire.append(md.relative_to(projet).as_posix())
    for orphelin in avant.keys() - fiches.keys():
        cible(projet, orphelin).unlink(missing_ok=True)
    if avant or fiches:
        (projet / "markdown").mkdir(exist_ok=True)
        (projet / "markdown" / "index.json").write_text(json.dumps(fiches, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    # Même document, autre Markdown : l'extraction n'a pas vu ce qui vient d'apparaître.
    return {**({"a_relire": a_relire} if a_relire else {}), "convertis": [cible(projet, k).relative_to(projet).as_posix() for k, f in fiches.items() if not f["refus"]],
            "pertes": {k: f["pertes"] for k, f in fiches.items() if f["pertes"]}, "refus": refus(projet)}
