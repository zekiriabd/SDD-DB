"""Word, Excel, PDF et textes -> Markdown : rien d'inventé, et ce qui se perd est dit."""
import json

import docx
import openpyxl
import pytest
from openpyxl.comments import Comment
from openpyxl.worksheet.datavalidation import DataValidation

from moteur import commun, controles, conversion, projet as pilote
from moteur.conversion import ConversionImpossible, convertir
from test_parcours import approuver, cadrer, ecrire, etape, extraire, p, poser_mcd  # noqa: F401


def test_word(tmp_path):
    d = docx.Document()
    d.add_heading("Commandes", 1)
    d.add_paragraph("Un client passe des commandes.")
    d.add_paragraph("Une remise", style="List Bullet")
    t = d.add_table(2, 3)
    for c, x in zip([c for r in t.rows for c in r.cells], ["Champ", "Type", "Note", "Prix | HT", "nombre", "€"]):
        c.text = x
    t.cell(1, 1).merge(t.cell(1, 2))
    d.add_paragraph("Après le tableau")
    d.sections[0].footer.paragraphs[0].text = "Réf. BC-12"
    p = d.add_paragraph("suivi ")
    from docx.oxml import parse_xml
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    p._p.append(parse_xml(f"<w:ins {ns}><w:r><w:t>ajouté</w:t></w:r></w:ins>"))
    p._p.append(parse_xml(f"<w:del {ns}><w:r><w:delText>retiré</w:delText></w:r></w:del>"))
    d.save(tmp_path / "a.docx")
    md, pertes = convertir(tmp_path / "a.docx")
    assert "## Commandes" in md and "- Une remise" in md and "| Champ | Type | Note |\n|---|---|---|" in md
    assert "Prix \\| HT" in md and md.count("nombre") == 1 and md.index("Prix") < md.index("Après le tableau")
    assert "Réf. BC-12" in md and "suivi ajouté" in md and "retiré" not in md and pertes == []


def classeur(chemin):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Lignes"
    for r in (["Produit", "Quantité", "Prix", "Total", "Statut"], ["P1", 2.0, 1.5, "=B2*C2", "validée"], [], ["Note"]):
        ws.append(r)
    ws["A1"].comment = Comment("Code du catalogue", "x")
    wb.create_sheet("Vide")
    ref = wb.create_sheet("Réf")
    for x in ("brouillon", "validée"):
        ref.append([x])
    ref.sheet_state = "hidden"
    for formule, zone in (('"oui,non"', "F2:F9"), ("'Réf'!$A$1:$A$2", "E2:E9")):
        dv = DataValidation(type="list", formula1=formule)
        dv.add(zone)
        ws.add_data_validation(dv)
    wb.save(chemin)


def test_excel(tmp_path):
    classeur(tmp_path / "a.xlsx")
    md, pertes = convertir(tmp_path / "a.xlsx")
    assert "## Feuille : Lignes" in md and "Feuille : Réf" not in md and "Feuille : Vide" not in md
    assert "| P1 | 2 | 1.5 | (formule non calculée) | validée |" in md and "`=B2*C2`" in md
    assert "E2:E9 : brouillon, validée" in md and "F2:F9 : oui, non" in md and "A1 : Code du catalogue" in md
    assert "\nNote\n" in md and pertes[0] == "feuilles vides ignorées : Vide" and "masquées non reprises : Réf" in pertes[1]
    assert convertir(tmp_path / "a.xlsx")[0] == md


def test_grand_tableau_coupe_et_dit(tmp_path):
    (tmp_path / "a.csv").write_text("code;nom\n" + "".join(f"{i};n{i}\n" for i in range(500)), encoding="utf-8")
    md, (perte,) = convertir(tmp_path / "a.csv")
    assert "| code | nom |" in md and "| 199 | n199 |" in md and "| 200 |" not in md and "500 lignes" in perte


@pytest.mark.parametrize("codage", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
def test_texte_quel_que_soit_l_encodage(tmp_path, codage):
    (tmp_path / "a.txt").write_text("Un prêt validé", encoding=codage)
    assert convertir(tmp_path / "a.txt") == ("Un prêt validé\n", [])


def _pdf(textes):
    """PDF minimal, une page par texte."""
    objets, n = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"], []
    for t in textes:
        flux = f"BT /F1 12 Tf 72 700 Td ({t}) Tj ET" if t else "q 9 0 0 9 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 ID x EI Q"
        n.append(len(objets) + 1)
        objets += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objets) + 2} 0 R "
                   "/Resources << /Font << /F1 3 0 R >> >> >>", f"<< /Length {len(flux)} >>\nstream\n{flux}\nendstream"]
    objets[1] = f"<< /Type /Pages /Count {len(n)} /Kids [{' '.join(f'{i} 0 R' for i in n)}] >>"
    out, positions = b"%PDF-1.4\n", []
    for i, o in enumerate(objets, 1):
        positions.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    table = "".join(f"{x:010} 00000 n \n" for x in positions)
    return out + (f"xref\n0 {len(objets) + 1}\n0000000000 65535 f \n{table}trailer\n<< /Size {len(objets) + 1} /Root 1 0 R >>\n"
                  f"startxref\n{len(out)}\n%%EOF").encode()


@pytest.mark.parametrize("lignes, attendu", [([["Réf.", "Qté"]], False), ([["Réf.", "Qté"], ["VIS-1", "10"]], True)])
def test_tableau_pdf_reduit_a_son_en_tete(tmp_path, monkeypatch, lignes, attendu):
    """Sans bordures, seul l'en-tête coloré est vu comme un tableau : l'ajouter ferait croire à une facture vide."""
    import pdfplumber
    f = tmp_path / "facture.pdf"
    f.write_bytes(_pdf(["VIS-1 10"]))
    monkeypatch.setattr(pdfplumber.page.Page, "extract_tables", lambda self: [lignes])
    md = "\n".join(conversion._pdf(f, [], 100))
    assert "VIS-1 10" in md and ("Tableau :" in md) == attendu


def test_pdf_et_page_scannee(tmp_path):
    (tmp_path / "a.pdf").write_bytes(_pdf(["Facture F-12", ""]))
    md, (perte,) = convertir(tmp_path / "a.pdf")
    assert "## Page 1" in md and "Facture F-12" in md and "2" in perte and "image" in perte


@pytest.mark.parametrize("nom, remede", [("a.xls", ".xlsx"), ("a.doc", ".docx"), ("a.docx", "illisible"), ("a.zip", "non converti")])
def test_fichier_impossible_a_lire(tmp_path, nom, remede):
    (tmp_path / nom).write_bytes(b"abc")
    with pytest.raises(ConversionImpossible, match=remede):
        convertir(tmp_path / nom)


def test_word_parties_cachees(tmp_path):
    from docx.oxml import parse_xml
    d = docx.Document()
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    d.element.body.insert(0, parse_xml(f"<w:sdt {ns}><w:sdtContent><w:p><w:r><w:t>dans un contrôle</w:t></w:r></w:p></w:sdtContent></w:sdt>"))
    t = d.sections[0].header.add_table(1, 1, docx.shared.Cm(5))
    t.cell(0, 0).text = "tableau d'en-tête"
    p = d.add_paragraph("texte")
    d.add_comment(p.runs, "à vérifier", "x")
    d.save(tmp_path / "a.docx")
    md, _ = convertir(tmp_path / "a.docx")
    assert "dans un contrôle" in md and "tableau d'en-tête" in md and "à vérifier" in md


def test_gros_classeur_lu_vite_et_coupe(tmp_path, monkeypatch):
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("Export")
    for i in range(3000):
        ws.append([f"code {i}", i])
    wb.save(tmp_path / "a.xlsx")
    monkeypatch.setattr(conversion, "OCTETS_MAX", 1000)
    md, pertes = convertir(tmp_path / "a.xlsx")
    assert md.count("| code") == 200 and "volumineux" in pertes[0] and "plus de 200 lignes" in pertes[1]


# --- dans le parcours ------------------------------------------------------------------------
def classer(p, *chemins):  # noqa: F811
    cadrer(p)
    c = json.loads((p / "modele" / "cadrage.json").read_text(encoding="utf-8"))
    c["sources"] = [{"id": f"SRC-{i:03}", **f} for i, f in enumerate(controles.fichiers_entrees(p), 1)]
    ecrire(p, "cadrage", c)


def deposer(p, chemin):  # noqa: F811
    f = p / "entrees" / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    return f


def test_conversion_dans_le_parcours(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    monkeypatch.setattr(commun, "RACINE", p.parents[1])
    for lot in ("lot1", "lot2"):
        d = docx.Document()
        d.add_paragraph(f"Prix du {lot}")
        d.save(deposer(p, f"documents/{lot}/a.docx"))
    classeur(deposer(p, "documents/a.xlsx"))
    assert pilote.main(["convertir", "livres"]) == 1 and not (p / "markdown").exists(), "pas avant l'anonymisation confirmée"
    classer(p)
    assert etape(p) == "convertir"
    assert pilote.main(["convertir", "livres"]) == 0 and etape(p) == "extraire"
    assert len(list((p / "markdown").rglob("*.md"))) == 3, "même nom, deux dossiers : deux Markdown"
    extraire(p)
    sources = {s["chemin"]: s["id"] for s in commun.charger(p, "cadrage")["sources"]}
    x = {"id": "ATT-001", "sources": [{"type": "source", "ref": sources["entrees/documents/a.xlsx"], "citation": "| P1 | 2 | 1.5 |"}]}
    assert controles._sources(p, [x], *controles._references(p)) == []
    x["sources"][0]["citation"] = "inventé"
    assert "introuvable" in controles._sources(p, [x], *controles._references(p))[0]
    md = p / "markdown" / "documents" / "a.xlsx.md"
    md.write_text(md.read_text(encoding="utf-8") + "inventé", encoding="utf-8")
    assert etape(p) == "convertir" and "à la main" in pilote.statut(p)["problemes"][0]
    pilote.main(["convertir", "livres"])
    (p / "entrees/documents/lot1/a.docx").unlink()
    d = docx.Document()
    d.add_paragraph("autre")
    d.save(p / "entrees/documents/lot2/a.docx")
    classer(p)
    pb = " ".join(pilote.statut(p)["problemes"])
    assert "périmé" in pb and "sans document" in pb, "recopier la nouvelle empreinte ne suffit pas"
    pilote.main(["convertir", "livres"])
    assert len(list((p / "markdown").rglob("*.md"))) == 2 and etape(p) != "convertir"


def test_fichiers_mal_places_ou_illisibles(p):  # noqa: F811
    deposer(p, "documents/~$a.docx").write_bytes(b"x"), deposer(p, "documents/Thumbs.db").write_bytes(b"x")
    assert len(controles.fichiers_entrees(p)) == 1
    deposer(p, "cahier.docx").write_bytes(b"x")
    cadrer(p)
    assert "non classé" in pilote.statut(p)["problemes"][0] and etape(p) == "cadrer"
    (p / "entrees/cahier.docx").unlink()
    deposer(p, "documents/vieux.doc").write_bytes(b"x"), deposer(p, "ecrans-cibles/e.png").write_bytes(b"x")
    classer(p)
    conversion.convertir_projet(p, commun.charger(p, "cadrage")["sources"])
    s = pilote.statut(p)
    assert s["etape"] == "cadrer" and len(s["problemes"]) == 1 and ".docx" in s["problemes"][0]


def test_page_scannee_se_cite_par_son_lieu(p):  # noqa: F811
    deposer(p, "documents/mixte.pdf").write_bytes(_pdf(["Facture F-12", "", "Conditions", ""]))
    deposer(p, "documents/scan.pdf").write_bytes(_pdf([""]))
    deposer(p, "documents/scans.pdf").write_bytes(_pdf(["", ""]))
    deposer(p, "documents/texte.pdf").write_bytes(_pdf(["Facture F-13"]))
    classer(p)
    conversion.convertir_projet(p, commun.charger(p, "cadrage")["sources"]), extraire(p)
    ids = {s["chemin"].split("/")[-1]: s["id"] for s in commun.charger(p, "cadrage")["sources"]}
    for nom, lieu, ok in (("mixte.pdf", None, False), ("mixte.pdf", "page 2", True), ("mixte.pdf", "p. 4, en bas, 3 lignes", True),
                          ("mixte.pdf", "pages 2 et 4", True), ("mixte.pdf", "Page 1", False), ("mixte.pdf", "page 3", False),
                          ("mixte.pdf", "page 12", False), ("mixte.pdf", "pages 2 à 4", False), ("mixte.pdf", "en bas à droite", False),
                          ("mixte.pdf", "étape 2", False), ("texte.pdf", "page 1", False), ("texte.pdf", "page 2", False),
                          ("scan.pdf", None, False), ("scan.pdf", "page 1", True), ("scan.pdf", "en bas", True), ("scan.pdf", "page 2", False),
                          ("scans.pdf", "en bas", False), ("scans.pdf", "page 2, en bas", True)):
        s = {"type": "source", "ref": ids[nom], "citation": "Total TTC", **({"lieu": lieu} if lieu else {})}
        assert (controles._sources(p, [{"id": "ATT-001", "sources": [s]}], *controles._references(p)) == []) == ok, (nom, lieu)


def test_generer_refuse_avant_la_validation(p, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), approuver(p), poser_mcd(p)
    assert etape(p) == "valider-mcd" and pilote.main(["generer", "livres"]) == 1 and not (p / "sortie").exists()
    capsys.readouterr()
    pilote.main(["statut", "livres"])
    assert json.loads(capsys.readouterr().out)["phase"] == "generation"
