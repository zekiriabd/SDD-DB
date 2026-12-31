"""Inventaire des écrans : chaque champ a une destination, chaque écran sert à quelque chose."""
from __future__ import annotations

from pathlib import Path

from moteur import conversion
from moteur.commun import charger

ACTIONS = {"creer": "C", "lire": "L", "modifier": "M", "supprimer": "S"}


def _sources(projet: Path) -> dict[str, dict]:
    return {s["id"]: s for s in charger(projet, "cadrage")["sources"] if s["nature"].startswith("ecran")}


def tous(projet: Path) -> list[dict]:
    return (charger(projet, "ecrans") or {"ecrans": []})["ecrans"]


def libelles_html(texte: str, normal) -> tuple[set[str], set[str]]:
    """(textes que l'écran montre, libellés de champs et de boutons à inventorier)."""
    from lxml import html
    if not texte.strip():
        return set(), set()

    def net(x: str | None) -> str:
        return normal(x or "").rstrip(" :*").strip()
    vus, attendus = set(), set()
    for e in html.fromstring(texte).iter():
        if not isinstance(e.tag, str) or e.tag in ("script", "style", "title"):
            continue
        # Texte propre à l'élément, sans celui des champs qu'il contient.
        propre = net(" ".join([e.text or "", *(x.tail or "" for x in e)]))
        entier = net(" ".join(e.itertext())) if e.tag not in ("form", "body", "html", "table", "div") else ""
        attributs = {net(e.get(a)) for a in ("placeholder", "aria-label", "title", "alt")}
        if e.tag == "input" and (e.get("type") or "").lower() in ("submit", "button", "reset"):
            propre = net(e.get("value"))
        vus |= {propre, entier} | attributs
        if e.tag in ("label", "button") or e.tag == "th" or e.tag == "input" and propre:
            attendus.add(propre or entier)
        elif e.tag in ("input", "select", "textarea") and (e.get("type") or "").lower() != "hidden" and not e.get("id") \
                and not any(p.tag in ("label", "td") for p in e.iterancestors()):
            attendus |= {net(e.get("aria-label")) or net(e.get("placeholder"))}
    return vus - {""}, attendus - {""}


def inventaire(projet: Path, textes: dict[str, str | None], normal, lieu_accepte=lambda lieu, source: False) -> list[str]:
    """`textes` : texte vérifiable de chaque source, None pour une image. `normal` : la même mise en forme."""
    sources, liste = _sources(projet), tous(projet)
    dico, questions = charger(projet, "dictionnaire"), charger(projet, "questions")["questions"]
    donnees, concepts = {a["id"]: a for a in dico["donnees"]}, {c["id"] for c in dico["concepts"]}
    connues = {q["id"] for q in questions}
    pb = [f"écran non inventorié : {i} ({s['chemin']}) ; décris ses champs et ses actions dans ecrans.json"
          for i, s in sources.items() if i not in {e["source"] for e in liste}]
    for e in liste:
        s = sources.get(e["source"])
        if s is None:
            pb.append(f"{e['id']} : {e['source']} n'est pas un écran")
            continue
        ecrit = projet / s["chemin"]
        vus, attendus = libelles_html(conversion.texte_brut(ecrit), normal) if ecrit.suffix.lower() in (".html", ".htm") else (None, set())
        cites = {normal(x["libelle"]).rstrip(" :*").strip() for f in liste if f["source"] == e["source"] for x in f["champs"] + f["actions"]}
        if e is next(f for f in liste if f["source"] == e["source"]):
            if oublis := sorted(attendus - cites):
                pb.append(f"{e['id']} : dans {e['source']} mais pas dans l'inventaire : {', '.join(f'« {x} »' for x in oublis)}")
        texte, legacy = textes[e["source"]] and normal(textes[e["source"]]), s["nature"] == "ecran-legacy"
        for c in e["champs"]:
            ici, d = f"{e['id']}, champ « {c['libelle']} »", c["destination"]
            nu = normal(c["libelle"]).rstrip(" :*").strip()
            present = any(nu in v for v in vus) if vus is not None else texte is None or normal(c["libelle"]) in texte
            if not present and not lieu_accepte(c.get("lieu"), e["source"]):
                pb.append(f"{ici} : libellé introuvable dans {e['source']} ; remplace-le, et retire celui-ci en lui donnant null")
            if texte is None and not c.get("lieu"):
                pb.append(f"{ici} : précise le lieu sur l'image")
            if d["type"] == "donnee" and d["ref"] not in donnees:
                pb.append(f"{ici} : donnée inconnue {d['ref']}")
            if d["type"] == "question" and d["ref"] not in connues:
                pb.append(f"{ici} : question inconnue {d['ref']}")
            if legacy and "reprise" not in c:
                pb.append(f"{ici} : dis s'il faut le garder, le changer ou l'abandonner (`reprise`, null tant que l'utilisateur n'a pas répondu)")
            if c.get("reprise") == "abandonner" and d["type"] == "donnee":
                pb.append(f"{ici} : abandonné, il ne peut pas alimenter {d['ref']}")
        for a in e["actions"]:
            if a["type"] == "aucune":       # quitter, imprimer, aide : rien ne change dans la base
                continue
            if a["type"] != "transition":
                pb += [f"{e['id']}, action « {a['libelle']} » : concept inconnu {a['concept']}"] if a["concept"] not in concepts else []
            elif a["donnee"] not in donnees:
                pb.append(f"{e['id']}, action « {a['libelle']} » : donnée inconnue {a['donnee']}")
            elif a["vers"] not in (donnees[a["donnee"]].get("valeurs") or [a["vers"]]):
                pb.append(f"{e['id']}, action « {a['libelle']} » : {a['donnee']} n'a pas la valeur « {a['vers']} »")
    return pb


def a_trancher(projet: Path) -> list[str]:
    """Pour clore les questions métier : plus de champ en suspens."""
    closes = {q["id"] for q in charger(projet, "questions")["questions"] if q["statut"] in ("repondue", "non_applicable", "hypothese")}
    pb = []
    for e in tous(projet):
        for c in e["champs"]:
            ici, d = f"{e['id']} ({e['titre']}), champ « {c['libelle']} »", c["destination"]
            if "reprise" in c and c["reprise"] is None:
                pb.append(f"{ici} : garder, changer ou abandonner ?")
            if d["type"] == "question" and d["ref"] in closes:
                pb.append(f"{ici} : {d['ref']} a sa réponse, donne maintenant la donnée ou la raison de l'ignorer")
    return pb


def destination(c: dict, donnees: dict[str, dict]) -> str:
    d = c["destination"]
    if d["type"] == "ignore":
        return f"ignoré : {d['raison']}"
    if d["type"] == "question":
        return f"en attente de {d['ref']}"
    return f"{d['ref']} {donnees[d['ref']]['nom']}" if d["ref"] in donnees else d["ref"]


def matrice(liste: list[dict], dico: dict) -> dict[tuple[str, str], str]:
    """(écran, concept) -> lettres C, L, M, S. Une transition modifie le concept qui porte la donnée."""
    concept = {a["id"]: a["concept"] for a in dico["donnees"]}
    out: dict[tuple[str, str], set[str]] = {}
    for e in liste:
        for a in (a for a in e["actions"] if a["type"] != "aucune"):
            c = concept.get(a["donnee"]) if a["type"] == "transition" else a["concept"]
            if c:
                out.setdefault((e["id"], c), set()).add("M" if a["type"] == "transition" else ACTIONS[a["type"]])
    return {k: "".join(x for x in "CLMS" if x in v) for k, v in out.items()}


def jamais_crees(liste: list[dict], dico: dict) -> list[str]:
    """Concepts qu'aucun écran ne crée : référentiel, reprise de données, ou écran oublié."""
    m = matrice(liste, dico)
    return [c["id"] for c in dico["concepts"] if not any("C" in v for (_, x), v in m.items() if x == c["id"])] if liste else []
