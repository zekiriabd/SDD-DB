"""Relecture de la conversion : ce que le document montre est repris, ou déclaré perdu ; l'habillage ne prouve rien."""
import builtins
import json
import time

import docx
import openpyxl
import pytest
from docx.oxml import parse_xml
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font
from openpyxl.worksheet.datavalidation import DataValidation

from moteur import commun, controles, conversion, projet as pilote
from moteur.conversion import ConversionImpossible, convertir
from test_conversion_documents import _pdf, classer, deposer
from test_parcours import etape, extraire, p  # noqa: F401

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:o="urn:schemas-microsoft-com:office:office" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"')


def word(tmp_path, d):
    d.save(tmp_path / "a.docx")
    return convertir(tmp_path / "a.docx")


# --- Word ----------------------------------------------------------------------
def test_word_texte_barre(tmp_path):
    d = docx.Document()
    p = d.add_paragraph("Remise de ")  # noqa: F811
    for x in ("10 %", " max "):
        p.add_run(x).font.strike = True
    p.add_run("5 %").font.strike = False
    d.styles.add_style("Abandon", 1).font.double_strike = True
    d.add_paragraph("règle morte", style="Abandon")
    d.add_table(1, 1).cell(0, 0).paragraphs[0].add_run("case").font.strike = True
    md, _ = word(tmp_path, d)
    assert "Remise de ~~10 % max~~ 5 %" in md and "~~règle morte~~" in md and "| ~~case~~ |" in md


def numerotation(d, niveaux):
    """Ajoute une numérotation, rend son numId."""
    racine = d.part.numbering_part.element
    lvl = "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="{s}"/><w:numFmt w:val="{f}"/><w:lvlText w:val="{t}"/></w:lvl>'
                  for i, (s, f, t) in enumerate(niveaux))
    racine.insert(0, parse_xml(f'<w:abstractNum {NS} w:abstractNumId="90">{lvl}</w:abstractNum>'))
    for n, reprise in ((90, ""), (91, '<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>')):
        racine.append(parse_xml(f'<w:num {NS} w:numId="{n}"><w:abstractNumId w:val="90"/>{reprise}</w:num>'))


def numeroter(p, num, niveau):  # noqa: F811
    p._p.get_or_add_pPr().append(parse_xml(f'<w:numPr {NS}><w:ilvl w:val="{niveau}"/><w:numId w:val="{num}"/></w:numPr>'))


def test_word_numerotation_automatique(tmp_path):
    d = docx.Document()
    numerotation(d, [(3, "decimal", "Article %1"), (1, "decimal", "%1.%2"), (1, "lowerLetter", "%3)"), (1, "chicago", "%4")])
    for texte, num, niveau in (("Prix", 90, 0), ("Remise", 90, 1), ("fixe", 90, 2), ("libre", 90, 2), ("Taxe", 90, 1),
                               ("Client", 90, 0), ("Compte", 90, 1), ("Annexe", 91, 0), ("note", 91, 3)):
        numeroter(d.add_paragraph(texte), num, niveau)
    for x in ("un", "deux"):
        d.add_paragraph(x, style="List Number")
    d.add_paragraph("puce", style="List Bullet")
    t = d.add_table(2, 2)
    for i in range(2):
        numeroter(t.cell(i, 0).paragraphs[0], 90, 0)
        t.cell(i, 1).text = f"ligne {i}"
    md, pertes = word(tmp_path, d)
    for x in ("Article 3 Prix", "3.1 Remise", "a) fixe", "b) libre", "3.2 Taxe", "Article 4 Client", "4.1 Compte", "Article 1 Annexe",
              "1. un", "2. deux", "- puce", "| Article 2 | ligne 0 |", "| Article 3 | ligne 1 |"):
        assert f"\n{x}\n" in f"\n{md}", x
    assert any("chicago" in x for x in pertes), "un format rendu autrement est dit"


def test_word_liste_deroulante(tmp_path):
    d = docx.Document()
    choix = '<w:listItem w:displayText="Brouillon" w:value="B"/><w:listItem w:value="Validée"/>'
    p = d.add_paragraph("Statut : ")  # noqa: F811
    p._p.append(parse_xml(f'<w:sdt {NS}><w:sdtPr><w:dropDownList>{choix}</w:dropDownList></w:sdtPr>'
                          '<w:sdtContent><w:r><w:t>Brouillon</w:t></w:r></w:sdtContent></w:sdt>'))
    t = d.add_table(1, 2)
    t.cell(0, 0).text = "Mode"
    tc = t.cell(0, 1)._tc
    tc.getparent().replace(tc, parse_xml(
        f'<w:sdt {NS}><w:sdtPr><w:alias w:val="Paiement"/><w:comboBox><w:listItem w:displayText="Chèque" w:value="c"/></w:comboBox></w:sdtPr>'
        '<w:sdtContent><w:tc><w:p><w:r><w:t>Virement</w:t></w:r></w:p></w:tc></w:sdtContent></w:sdt>'))
    d.add_paragraph("Civilité")._p.append(parse_xml(
        f'<w:r {NS}><w:fldChar w:fldCharType="begin"><w:ffData><w:ddList><w:result w:val="1"/><w:listEntry w:val="M."/>'
        '<w:listEntry w:val="Mme"/></w:ddList></w:ffData></w:fldChar></w:r>'))
    md, _ = word(tmp_path, d)
    assert "- Statut : Brouillon : Brouillon, Validée" in md and "- Paiement : Chèque" in md
    assert "| Mode | Virement |" in md, "une cellule entière dans un contrôle ne disparaît pas"
    assert "- Civilité : M., Mme (choisi : Mme)" in md


def test_word_objets_declares(tmp_path):
    d = docx.Document()
    p = d.add_paragraph("Voir")  # noqa: F811
    p._p.append(parse_xml(f'<w:r {NS}><w:object><o:OLEObject ProgID="Excel.Sheet.12"/></w:object></w:r>'))
    for uri in ("http://schemas.openxmlformats.org/drawingml/2006/chart", "http://schemas.openxmlformats.org/drawingml/2006/diagram"):
        p._p.append(parse_xml(f'<w:r {NS}><w:drawing><a:graphic><a:graphicData uri="{uri}"/></a:graphic></w:drawing></w:r>'))
    _, pertes = word(tmp_path, d)
    texte = " ".join(pertes)
    assert "Excel.Sheet.12" in texte and "1 graphique" in texte and "1 SmartArt" in texte


def test_word_premiere_page_et_pages_paires(tmp_path):
    d = docx.Document()
    s = d.sections[0]
    s.first_page_header.paragraphs[0].text, s.first_page_footer.paragraphs[0].text = "Confidentiel", "Indice C"
    s.even_page_footer.paragraphs[0].text = "pied pair"
    d.add_paragraph("x")
    assert "Confidentiel" not in word(tmp_path, d)[0], "jamais affiché tant que l'option est fermée"
    s.different_first_page_header_footer = d.settings.odd_and_even_pages_header_footer = True
    md, _ = word(tmp_path, d)
    assert "Confidentiel" in md and "Indice C" in md and "pied pair" in md


def test_word_texte_deplace_une_seule_fois(tmp_path):
    d = docx.Document()
    p = d.add_paragraph("a ")  # noqa: F811
    for sens in ("From", "To"):
        p._p.append(parse_xml(f"<w:move{sens} {NS}><w:r><w:t>déplacé</w:t></w:r></w:move{sens}>"))
    assert word(tmp_path, d)[0].count("déplacé") == 1


# --- Excel ---------------------------------------------------------------------
def test_excel_regles_de_saisie(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Saisie"])
    for zone, args in (("A2", dict(type="whole", operator="between", formula1="1", formula2="99")),
                       ("B2", dict(type="textLength", operator="lessThanOrEqual", formula1="10")),
                       ("C2", dict(type="custom", formula1="LEN(C2)=5", error="Cinq caractères", showErrorMessage=True)),
                       ("D2", dict(type="date", operator="greaterThan", formula1="45292"))):
        dv = DataValidation(**args)
        dv.add(zone)
        ws.add_data_validation(dv)
    wb.save(tmp_path / "a.xlsx")
    md, _ = convertir(tmp_path / "a.xlsx")
    assert "Règles de saisie" in md
    for x in ("- A2 : nombre entier entre 1 et 99", "- B2 : longueur du texte inférieure ou égale à 10",
              "- C2 : formule `LEN(C2)=5` ; message : Cinq caractères", "- D2 : date supérieure à 2024-01-01"):
        assert x in md, x


@pytest.mark.parametrize("valeur, fmt, attendu", [
    (0.2, "0%", "20 %"), (0.196, "0%", "19.6 %"), (0.07, "0.00%", "7 %"), (12.5, '#,##0.00\\ "€"', "12.5 €"),
    (-3, "[$$-409]#,##0.00;[Red]-[$$-409]#,##0.00", "-$ 3"), (1500, '0.0,"k€"', "1.5 k€"), (1000, "00000", "01000"),
    (102030405, '0#" "##" "##" "##" "##', "0102030405"), (0, '_-* #,##0.00\\ "€"_-;-* #,##0.00\\ "€"_-;_-* "-"??\\ "€"_-', "0 €"),
    (5, "0.00", "5"), (1234.5, "#,##0.00", "1234.5"), (7, "General", "7"), (7, 'General" kg"', "7 kg"), (1, '"Oui";;"Non"', "1 (affiché : Oui)"),
    (0.5, "# ?/?", "0.5"), (1200, "0.00E+00", "1200"), (True, "0%", "VRAI")])
def test_excel_format_qui_change_le_sens(tmp_path, valeur, fmt, attendu):
    wb = openpyxl.Workbook()
    wb.active.append(["Taux", "x"])
    wb.active.append([valeur, "y"])
    wb.active["A2"].number_format = fmt
    wb.save(tmp_path / "a.xlsx")
    assert f"| {attendu} | y |" in convertir(tmp_path / "a.xlsx")[0]


def test_excel_barre_graphique_et_feuille_sans_cellule(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Ancien", CellRichText("prix ", TextBlock(InlineFont(strike=True), "HT"), " TTC"), 3])
    ws["A1"].font = Font(strike=True)
    c = BarChart()
    c.add_data(Reference(ws, min_col=3, min_row=1))
    wb.create_chartsheet("Courbe").add_chart(c)
    dv = DataValidation(type="list", formula1='"oui,non"')
    dv.add("B2")
    vierge = wb.create_sheet("Formulaire")
    vierge.add_data_validation(dv)
    c = BarChart()
    c.add_data(Reference(ws, min_col=3, min_row=1))
    vierge.add_chart(c)
    wb.save(tmp_path / "a.xlsx")
    md, pertes = convertir(tmp_path / "a.xlsx")
    assert "| ~~Ancien~~ | prix ~~HT~~ TTC | 3 |" in md and "B2 : oui, non" in md
    assert any("Courbe" in x for x in pertes) and any("Formulaire" in x and "graphique" in x for x in pertes)
    assert not any("vides" in x for x in pertes)


def test_excel_cellule_isolee_tres_loin(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["a", "b"])
    ws["XFD1"] = "bord"
    ws.cell(200_000, 1000).value = "loin"
    dv = DataValidation(type="list", formula1="$A:$A")
    dv.add("B2")
    ws.add_data_validation(dv)
    wb.save(tmp_path / "a.xlsx")
    t = time.perf_counter()
    md, _ = convertir(tmp_path / "a.xlsx")
    assert time.perf_counter() - t < 3 and "loin" in md and len(md) < 1000
    assert "| a | b | bord |" in md and "colonnes vides omises" in md and "B2 : a" in md


def test_excel_validations_recentes_declarees(tmp_path):
    """Excel range à part une liste qui vise une autre feuille : la bibliothèque ne la lit pas."""
    import zipfile
    wb = openpyxl.Workbook()
    wb.active.append(["Statut"])
    wb.save(tmp_path / "b.xlsx")
    ext = ('<extLst><ext uri="{CCE6A557-97BC-4b89-ADB6-D9C93CAAB3DF}" xmlns:x14="http://schemas.microsoft.com/office/spreadsheetml/2009/9/main">'
           '<x14:dataValidations count="1"/></ext></extLst></worksheet>')
    with zipfile.ZipFile(tmp_path / "b.xlsx") as z, zipfile.ZipFile(tmp_path / "a.xlsx", "w") as s:
        for n in z.namelist():
            s.writestr(n, z.read(n).replace(b"</worksheet>", ext.encode()) if "sheet1" in n else z.read(n))
    assert any("autre feuille" in x for x in convertir(tmp_path / "a.xlsx")[1])


# --- PDF, CSV --------------------------------------------------------------------
IMAGE = "q 9 0 0 9 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 ID x EI Q"


def pdf_brut(*flux):
    """Pages au contenu libre : _pdf écrit « (texte) Tj », on ferme donc le texte avant le reste."""
    return _pdf([f"{t}) Tj ET {suite} BT /F1 1 Tf (" if suite else t for t, suite in flux])


def test_pdf_images_et_traces_declares(tmp_path):
    (tmp_path / "a.pdf").write_bytes(pdf_brut(("Facture", ""), ("Avec logo", IMAGE), (" ", "10 10 m 200 300 l S"), (" ", "1 g 0 0 612 792 re f")))
    md, pertes = convertir(tmp_path / "a.pdf")
    avec = next(x for x in pertes if "du texte et une image" in x)
    sans = next(x for x in pertes if x.startswith(conversion.SCANNEES))
    assert ": 2 ;" in avec and ": 3 ;" in sans, "la page 4 n'a qu'un fond blanc : rien n'est perdu"
    assert "Avec logo" in md and len(pertes) == 2


def test_csv_guillemets_apres_l_echantillon(tmp_path):
    (tmp_path / "a.csv").write_text("code;nom\n" + "".join(f"{i};nom numéro {i}\n" for i in range(150)) + '150;"Dupont ; ""fils"""\n', encoding="utf-8")
    md, pertes = convertir(tmp_path / "a.csv")
    assert '| 150 | Dupont ; "fils" |' in md and "| code | nom |" in md and pertes == []
    (tmp_path / "b.csv").write_text('code;nom\n1;"jamais fermé\n2;b\n', encoding="utf-8")
    assert "guillemets" in convertir(tmp_path / "b.csv")[1][0]


# --- fichiers sans remède ----------------------------------------------------------
@pytest.mark.parametrize("nom, octets, remede", [
    ("a.docm", b"PK", ".docx"), ("a.tiff", b"II*\0", ".png"), ("a.TIF", b"II*\0", ".png"), ("a.zip", b"PK", "retire-le"),
    ("cahier", b"%PDF-1.4", "extension"), ("cahier", b"PK\x03\x04", "extension")])
def test_refus_avec_remede(tmp_path, nom, octets, remede):
    (tmp_path / nom).write_bytes(octets)
    assert conversion.a_convertir(tmp_path / nom)
    with pytest.raises(ConversionImpossible, match=remede):
        convertir(tmp_path / nom)


def test_textes_lisibles(p):  # noqa: F811
    for nom, octets in (("a.json", '{"prix": "réel"}'.encode()), ("a.xml", "<prix>réel</prix>".encode("cp1252")), ("LISEZMOI", "prix réel".encode())):
        deposer(p, f"documents/{nom}").write_bytes(octets)
    classer(p)
    conversion.convertir_projet(p, commun.charger(p, "cadrage")["sources"])
    assert etape(p) == "extraire"
    for nom in ("a.json", "a.xml", "LISEZMOI"):
        assert "réel" in controles.texte_source(p, f"entrees/documents/{nom}")


# --- registre et citations -----------------------------------------------------------
def citer(p, nom, citation, lieu=None):  # noqa: F811
    ref = next(s["id"] for s in commun.charger(p, "cadrage")["sources"] if s["chemin"].endswith(nom))
    s = {"type": "source", "ref": ref, "citation": citation, **({"lieu": lieu} if lieu else {})}
    return controles._sources(p, [{"id": "ATT-001", "sources": [s]}], *controles._references(p))


def preparer(p):  # noqa: F811
    classer(p)
    res = conversion.convertir_projet(p, commun.charger(p, "cadrage")["sources"])
    extraire(p)
    return res


def test_bibliotheque_absente_se_reconvertit(p, monkeypatch):  # noqa: F811
    d = docx.Document()
    d.add_paragraph("x")
    d.save(deposer(p, "documents/a.docx"))
    classer(p)
    sources, vrai = commun.charger(p, "cadrage")["sources"], builtins.__import__
    with monkeypatch.context() as m:
        m.setattr(builtins, "__import__", lambda nom, *a, **k: (_ for _ in ()).throw(ImportError(name=nom)) if nom == "docx" else vrai(nom, *a, **k))
        assert "bootstrap.py" in conversion.convertir_projet(p, sources)["refus"][0]
    s = pilote.statut(p)
    assert s["etape"] == "convertir" and "bootstrap.py" in s["problemes"][0], "le remède reste visible"
    conversion.convertir_projet(p, sources)
    assert etape(p) == "extraire"


def test_habillage_n_est_pas_une_preuve(p):  # noqa: F811
    wb = openpyxl.Workbook()
    wb.active.title = "Tarifs"
    wb.active.append(["Prix", "=1+1"])
    wb.create_sheet("Rien")
    wb.save(deposer(p, "documents/a.xlsx"))
    deposer(p, "documents/b.pdf").write_bytes(_pdf(["Facture F-12", "suite", ""]))
    preparer(p)
    for nom, texte in (("a.xlsx", "Converti de entrees/documents/a.xlsx"), ("a.xlsx", "Non repris du document"), ("a.xlsx", "feuilles vides ignorées"),
                       ("a.xlsx", "Plage A1:B1"), ("a.xlsx", "Feuille :"), ("a.xlsx", "Formules (données calculées)"), ("b.pdf", "Page 1"),
                       ("b.pdf", "à lire comme une image")):
        assert citer(p, nom, texte), texte
    assert not citer(p, "a.xlsx", "Tarifs"), "le nom d'une feuille vient du document"
    assert not citer(p, "b.pdf", "Facture F-12") and not citer(p, "b.pdf", "F-12 suite"), "une phrase peut passer d'une page à l'autre"


def test_accents_decomposes(p):  # noqa: F811
    deposer(p, "documents/a.txt").write_text("Pre\u0301nom du be\u0301ne\u0301ficiaire", encoding="utf-8")
    deposer(p, "documents/b.txt").write_text("Prénom de l'élève", encoding="utf-8")
    preparer(p)
    assert not citer(p, "a.txt", "Prénom du bénéficiaire") and not citer(p, "b.txt", "Pre\u0301nom")


def ancien_registre(p):  # noqa: F811
    """Registre tel que l'écrivait la version précédente du convertisseur."""
    f = p / "markdown" / "index.json"
    fiches = json.loads(f.read_text(encoding="utf-8"))
    f.write_text(json.dumps({k: {c: v[c] for c in ("source", "markdown", "refus", "pertes", "vide") if c in v} for k, v in fiches.items()}), encoding="utf-8")


def test_projet_converti_par_une_version_precedente(p, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    deposer(p, "documents/a.pdf").write_bytes(_pdf(["Facture F-12", ""]))
    classer(p)
    sources = commun.charger(p, "cadrage")["sources"]
    conversion.convertir_projet(p, sources), ancien_registre(p)
    assert etape(p) == "convertir", "rien n'est encore extrait : reconvertir ne coûte rien"
    conversion.convertir_projet(p, sources), extraire(p)
    avant = etape(p)
    ancien_registre(p)
    assert etape(p) == avant != "convertir", "une étude en cours n'est pas bloquée"
    assert not citer(p, "a.pdf", "Page 1") and not citer(p, "a.pdf", "illisible", "en bas"), "ses citations gardent leur règle"
    capsys.readouterr()
    pilote.main(["statut", "livres"])
    assert "convertir livres" in json.loads(capsys.readouterr().out)["conversion_ancienne"], "mais c'est dit"
    md = p / "markdown" / "documents" / "a.pdf.md"
    md.write_text(md.read_text(encoding="utf-8") + "vieux", encoding="utf-8")
    assert conversion.convertir_projet(p, sources)["a_relire"] == ["markdown/documents/a.pdf.md"]
    pilote.main(["statut", "livres"])
    assert "conversion_ancienne" not in json.loads(capsys.readouterr().out)


def test_ancien_refus_reessaye(p):  # noqa: F811
    deposer(p, "documents/a.csv").write_text("a;b", encoding="utf-8")
    preparer(p)
    f = p / "markdown" / "index.json"
    fiches = json.loads(f.read_text(encoding="utf-8"))
    fiches["entrees/documents/a.csv"] = {**fiches["entrees/documents/a.csv"], "refus": "format .csv non converti", "version": 1}
    f.write_text(json.dumps(fiches), encoding="utf-8")
    assert etape(p) == "convertir"
