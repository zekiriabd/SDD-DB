"""Étape 1 : un agent écrit le projet, un second le vérifie. Aucun des deux ne connaît SDD-DB ni ses défauts.

    python tests/evaluation/grande-mesure/auteurs.py <numéro du projet : 1 ou 2>
"""
from __future__ import annotations

import json
import re
import shutil
import sys

from banc import BASE, ICI, appel, documents

TAILLES = {1: {"entites": (30, 40), "tables": "dix", "regles": 15, "semes": 10, "verites": 15, "quoi": "gros"},
           2: {"entites": (15, 20), "tables": "six", "regles": 15, "semes": 10, "verites": 15, "quoi": "moyen"}}
PRIS = ["clinique vétérinaire", "festival", "garage automobile", "location de matériel", "salle de sport", "vente et bons de commande", "bibliothèque"]
OUTILS = ["Read", "Write", "Edit", "Glob", "Grep"]
AUTEUR = """Tu écris un exercice de conception de base de données, pour comparer des concepteurs. Tu es expert Merise, UML et PostgreSQL, et tu connais bien un métier concret.
Travaille seulement dans le dossier courant. Le dossier exemple/ montre le format attendu de attendu.json et de fiche.md, sur un tout petit projet : suis ce format, pas ce sujet.
Choisis toi-même un métier. Interdits : {pris}. Tout est fictif : aucun nom réel de personne, d'entreprise ou de marque.

Écris en français, avec les accents, ces fichiers :

1. entrees/ : ce que le concepteur reçoit. Réaliste, avec du bruit (digressions, détails inutiles, mots différents pour la même chose), et des règles dispersées entre les documents.
   - entrees/regles/specification.md : la spécification.
   - entrees/regles/reunion.md : des notes de réunion, moins propres, qui précisent ou corrigent certains points.
   - entrees/documents/*.csv : deux tableaux de données d'exemple.
   - entrees/ecrans-cibles/*.html : trois écrans de la future application, en HTML simple, sans JavaScript.
   - entrees/bases-legacy/ancienne-base.sql : le script PostgreSQL d'une ancienne base d'environ {tables} tables, avec ses défauts d'époque.
2. attendu.json : le modèle de référence, de {mini} à {maxi} entités, mêmes clés que l'exemple. Mets beaucoup de synonymes réalistes. `semes` et `deja_dit` : listes vides. `regles` : id et citation exacte.
   Cardinalités à la Merise : le couple du côté d'une entité dit combien de fois UNE occurrence de cette entité participe.
3. fiche.md : ce que l'utilisateur métier sait et que les documents ne disent pas, plus ses réponses aux contradictions et aux manques. Des puces courtes. Ajoute : méthode Merise, PostgreSQL, documents fictifs sans donnée réelle.
4. grille.json : {{"regles": [{regles} lignes], "semes": [{semes} lignes], "verites": [{verites} lignes]}}. Chaque ligne : {{"id": "R01", "enonce": "ce qui vaut le point, vérifiable, en une ou deux phrases", "preuves": [{{"ou": "chemin du fichier d'entrees, ou fiche.md", "citation": "passage exact"}}]}}.
   Identifiants R01…, S01…, V01….
   - regles : des règles métier que le modèle doit tenir, ou déclarer non tenues.
   - semes : des manques, des contradictions entre documents, et des éléments de l'ancienne base à garder ou à abandonner. L'énoncé commence par « manque », « contradiction » ou « ancienne base », et dit ce qui doit être signalé à l'utilisateur et la bonne issue.
   - verites : cardinalités, valeurs à figer au moment de l'opération, historique, identifiants relatifs à un autre élément, liens entre trois éléments.
   Une ligne juge le fond : tout modèle juste, même dessiné ou nommé autrement, doit pouvoir avoir le point.
5. correction.md, trois parties : « ## Demande » (le changement de règle que l'utilisateur demande après coup, en trois à six phrases d'utilisateur ; il touche au moins cinq endroits du modèle : entité, lien, cardinalité, règle, donnée…), « ## Précisions » (ce que l'utilisateur répond si on l'interroge sur ce changement), « ## Notation » (six puces « - K1 : … » à « - K6 : … », la dernière pour « rien d'autre n'a changé à tort »).
6. scenarios.json : {{"scenarios": [25 objets {{"id": "A01", "attendu": "accepte"|"refuse", "recit": "…", "regle": "la règle concernée", "preuve": "fichier et passage exact"}}]}}. Dix « accepte » (A01 à A10), quinze « refuse » (N01 à N15).
   Ils portent sur le modèle APRÈS la correction. Chacun est une situation concrète en langue courante, avec ses valeurs (dates, quantités, montants), qui se suffit à elle-même : ce qui existe déjà, puis ce qu'on tente d'écrire. Dates fixes, jamais « aujourd'hui ».
   Un « refuse » vient d'une règle écrite dans les documents, la fiche ou la correction, qu'une base PostgreSQL peut tenir par une contrainte ou un trigger, et jamais seulement d'un droit d'accès ou d'un écran. Il ne viole qu'une règle. Un « accepte » est un cas permis qu'un modèle trop strict ou trop pauvre refuserait à tort. Varie les règles : au moins huit demandent plus qu'une simple contrainte de colonne.

Tout doit se tenir : ne laisse aucune contradiction que la grille ne signale pas. Chaque citation est un passage exact du fichier. Écris du vrai JSON valide. Vérifie toi-même chaque fichier à la fin, puis réponds par cinq lignes de résumé."""
VERIFIER = """Un confrère a écrit un exercice de conception de base de données, dans le dossier courant : entrees/ (ce que le concepteur reçoit), fiche.md (ce que l'utilisateur répond), attendu.json (un modèle de référence), grille.json (40 lignes de notation), correction.md (un changement demandé après coup), scenarios.json (25 cas à accepter ou à refuser, sur le modèle après correction).
Tu es expert Merise et PostgreSQL, et tu n'as pas écrit cet exercice. Lis tout, puis cherche :
1. une ligne de grille, de notation ou un scénario que rien ne justifie, ou que sa preuve ne prouve pas ;
2. deux passages qui se contredisent sans que la grille le signale comme semé, y compris avec la fiche ;
3. une ligne trop liée à une seule façon de dessiner : plusieurs modèles justes doivent pouvoir obtenir la note entière ;
4. un scénario ambigu, incomplet, qui viole deux règles à la fois, qui ne tient plus après la correction, ou qu'une base ne peut pas juger ;
5. une erreur dans attendu.json : cardinalité, entité ou donnée oubliée, identifiant.
Corrige toi-même les fichiers, avec le moins de changements possible, et garde les nombres de lignes : 15, 10, 15, six K, 10 A et 15 N. Les documents d'entrees se corrigent seulement s'ils se contredisent par accident.
Termine par la liste de ce que tu as corrigé, une ligne par point."""


def defauts(d, t: dict) -> list[str]:
    """Ce qu'un script peut vérifier : formats, nombres, citations exactes."""
    pb = []

    def plat(x: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", x)).strip().lower()

    def lire(nom: str):
        try:
            return json.loads((d / nom).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            pb.append(f"{nom} : {exc}")
            return None
    genres = {"regles/*.md": 2, "documents/*.csv": 2, "ecrans-cibles/*.html": 3, "bases-legacy/*.sql": 1}
    for g, n in genres.items():
        if len(list((d / "entrees").glob(g))) != n:
            pb.append(f"entrees/{g} : {n} fichier(s) attendu(s)")
    textes = {f.relative_to(d).as_posix(): plat(f.read_text(encoding="utf-8")) for f in [*(d / "entrees").rglob("*"), d / "fiche.md", d / "correction.md"] if f.is_file()}
    if a := lire("attendu.json"):
        ent = {e["nom"] for e in a["entites"]}
        if not t["entites"][0] <= len(ent) <= t["entites"][1]:
            pb.append(f"attendu.json : {len(ent)} entités")
        for r in a["associations"]:
            pb += [f"attendu.json, {r['nom']} : patte {p} fausse" for p in r["pattes"] if p["entite"] not in ent or p["min"] not in (0, 1) or p["max"] not in ("1", "n")]
        pb += [f"attendu.json, {e['nom']} : identifiant ou attributs mal formés" for e in a["entites"]
               if not {"nature", "attributs"} <= set(e.get("identifiant", {})) or any("nom" not in x for x in e["attributs"]) or set(e["identifiant"]["attributs"]) - {x["nom"] for x in e["attributs"]}]
        pb += [f"attendu.json, règle {r['id']} : citation introuvable « {r['citation']} »" for r in a["regles"] if not any(plat(r["citation"]) in x for x in textes.values())]
    if g := lire("grille.json"):
        for k, l in (("regles", "R"), ("semes", "S"), ("verites", "V")):
            if [x["id"] for x in g[k]] != [f"{l}{n:02}" for n in range(1, t[k] + 1)]:
                pb.append(f"grille.json, {k} : identifiants {l}01 à {l}{t[k]:02} attendus")
            for x in g[k]:
                for p in x["preuves"]:
                    ou = next((n for n in textes if n.endswith(p["ou"].split("/")[-1])), None)
                    if ou is None or plat(p["citation"]) not in textes[ou]:
                        pb.append(f"grille.json, {x['id']} : citation introuvable dans {p['ou']} : « {p['citation']} »")
    if s := lire("scenarios.json"):
        l = s["scenarios"]
        if [x["id"] for x in l] != [*(f"A{n:02}" for n in range(1, 11)), *(f"N{n:02}" for n in range(1, 16))]:
            pb.append("scenarios.json : A01 à A10 puis N01 à N15 attendus")
        pb += [f"scenarios.json, {x['id']} : attendu faux" for x in l if x["attendu"] != ("accepte" if x["id"][0] == "A" else "refuse")]
    c = (d / "correction.md").read_text(encoding="utf-8") if (d / "correction.md").is_file() else ""
    if [x for x in re.findall(r"^## (.+)$", c, re.M)] != ["Demande", "Précisions", "Notation"] or re.findall(r"^- \**(K\d)", c, re.M) != [f"K{n}" for n in range(1, 7)]:
        pb.append("correction.md : trois parties « ## Demande », « ## Précisions », « ## Notation », et K1 à K6 en puces")
    return pb


def ecrire(n: int) -> None:
    t, d = TAILLES[n], BASE / f"projet-{n}"
    pris = PRIS + ([json.loads((BASE / "projet-1" / "attendu.json").read_text(encoding="utf-8"))["objectif"]] if n == 2 else [])
    consigne = AUTEUR.format(pris=", ".join(pris), tables=t["tables"], mini=t["entites"][0], maxi=t["entites"][1], regles=t["regles"], semes=t["semes"], verites=t["verites"])
    (d / "exemple").mkdir(parents=True)
    for f in ("attendu.json", "fiche.md"):
        shutil.copy2(ICI.parent / "projets" / "location-materiel" / f, d / "exemple" / f)
    r = appel(f"projet {n} auteur", consigne, d, outils=OUTILS, effort="high", delai=5400)
    print(r["texte"], flush=True)
    session = r["session"]
    for _ in range(3):
        if not (pb := defauts(d, t)):
            break
        print("\n".join(pb), flush=True)
        r = appel(f"projet {n} auteur, formes", "Un script a trouvé ces défauts de forme. Corrige-les tous :\n- " + "\n- ".join(pb), d, outils=OUTILS, session=session)
    shutil.copytree(d, BASE / f"projet-{n}-avant-verification")
    shutil.rmtree(d / "exemple")
    r = appel(f"projet {n} vérificateur", VERIFIER, d, outils=OUTILS, effort="high", delai=5400)
    (BASE / f"projet-{n}-verification.md").write_text(r["texte"], encoding="utf-8")
    print(r["texte"], flush=True)
    for _ in range(3):
        if not (pb := defauts(d, t)):
            break
        print("\n".join(pb), flush=True)
        appel(f"projet {n} vérificateur, formes", "Un script a trouvé ces défauts de forme. Corrige-les tous :\n- " + "\n- ".join(pb), d, outils=OUTILS, session=r["session"])
    print("défauts restants :", defauts(d, t), "; documents :", len(documents(d)), "caractères")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ecrire(int(sys.argv[1]))
