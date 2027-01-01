"""Pièges classiques de modélisation : chacun devient une question à l'utilisateur, jamais une correction.

Une alerte n'est pas une erreur : le modèle peut être voulu ainsi. Elle se ferme par une réponse enregistrée
dans questions.json avec le même code dans `alerte`.
Idées de contrôle reprises de merise-modeling (Jules ROGUE, licence MIT), réécrites pour ce format :
https://github.com/JulesROGUE/merise-modeling-skill
"""
from __future__ import annotations

import re
import unicodedata

from moteur import dependances

DERIVE = re.compile(r"^(total|montant_total|moyenne|somme|age|nb|nombre|cumul)(_|$)|_total(e)?$")
# Trop courants pour désigner une autre entité : chaque objet peut avoir son « numéro ».
BANALS = {"numero", "num", "no", "code", "id", "identifiant", "reference", "ref", "nom", "libelle", "type", "date"}
# Se terminent par « s » au singulier, ou désignent un seul texte libre : ce ne sont pas des listes.
SINGULIERS = {"pays", "cours", "temps", "corps", "poids", "fonds", "fois", "mois", "tiers", "sens", "acces", "succes", "exces",
              "proces", "progres", "deces", "congres", "univers", "divers", "discours", "parcours", "concours", "recours",
              "secours", "dans", "sans", "hors", "apres", "dos", "gros", "propos", "repos", "clos", "heros",
              "commentaires", "comments", "remarques", "observations", "notes", "details", "informations", "infos",
              "conditions", "instructions", "consignes", "precisions", "indications", "initiales", "donnees", "coordonnees"}
# « adresse » suivi d'un de ces mots ne se découpe pas.
ELECTRONIQUES = {"mail", "email", "e", "courriel", "electronique", "ip", "ipv4", "ipv6", "mac", "web", "url", "internet",
                 "site", "reseau", "ligne", "ligne1", "ligne2", "ligne3", "complement"}
LIEUX = {"adresse", "ville", "commune", "localite", "lieu"}
COMPOSES = {("nom", "prenom"), ("prenom", "nom"), ("nom", "complet"), ("coordonnees",)}
CODES = {"code", "id", "identifiant", "ref", "reference", "numero", "num", "no", "matricule"}
DECRITS = {"libelle", "nom", "designation", "intitule", "description", "taux"}
# Un numéro de rue ou de téléphone ne détermine pas le nom qui le suit.
NON_CODES = {"rue", "voie", "telephone", "tel", "mobile", "portable", "fax"}
PROFONDEUR = 5      # au-delà, un chemin n'apprend plus rien


def _simple(nom: str) -> str:
    s = unicodedata.normalize("NFKD", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", nom)).encode("ascii", "ignore").decode()
    return re.sub(r"\W+", "_", s).strip("_").lower()


def alertes(mcd: dict, dico: dict) -> dict[str, str]:
    """{code stable: question à poser}."""
    att = {a["id"]: a for a in dico["donnees"]}
    ents = {e["id"]: e for e in mcd["entites"]}
    out: dict[str, str] = {}

    def nom(i: str) -> str:
        return ents[i]["nom"]

    def est_date(i: str) -> bool:
        """Entité réduite à un identifiant de type date : elle date une association, ce n'est pas un objet."""
        ident = ents[i]["identifiant"]
        return (ident["nature"] == "metier" and len(ident["attributs"]) == 1
                and set(ents[i]["attributs"]) == set(ident["attributs"])
                and att[ident["attributs"][0]]["type"] in ("date", "date_heure"))
    for r in mcd["associations"]:
        p = r["pattes"]
        uns = [x for x in p if x["max"] == "1"]
        entre = ", ".join(nom(x["entite"]) for x in p)
        dates = [att[a] for a in r["attributs"] if att[a]["type"] in ("date", "date_heure")]
        # Une entité date parmi les pattes : la même combinaison peut déjà revenir un autre jour.
        if not uns and dates and not any(est_date(x["entite"]) for x in p):
            out[f"HISTORIQUE:{r['id']}"] = (
                f"{r['nom']} porte une date ({dates[0]['nom']}), mais la base n'acceptera qu'un seul enregistrement par "
                f"combinaison {entre}. La même combinaison peut-elle se reproduire plus tard ?")
        if len(p) > 2 and uns:
            out[f"DEPENDANCE:{r['id']}"] = (
                f"{r['nom']} relie {entre}, mais {nom(uns[0]['entite'])} n'y participe qu'une fois. "
                "Faut-il la remplacer par des associations à deux ?")
        if len(p) == 2 and all((x["min"], x["max"]) == (1, "1") for x in p) and p[0]["entite"] != p[1]["entite"]:
            out[f"FUSION:{r['id']}"] = f"{entre} vont toujours par paire. Est-ce une seule et même chose ?"
    cles = {}
    for e in mcd["entites"]:
        if e["identifiant"]["nature"] == "metier" and len(e["identifiant"]["attributs"]) == 1:
            cles.setdefault(_simple(att[e["identifiant"]["attributs"][0]]["nom"]), e["id"])
    for x in mcd["entites"] + mcd["associations"]:
        for a in x["attributs"]:
            d, n = att[a], _simple(att[a]["nom"])
            if d["calculee"] or d["figee"]:
                continue
            if DERIVE.search(n):
                out[f"DERIVEE:{a}"] = f"{x['nom']}.{d['nom']} : est-ce une valeur saisie, ou calculée à partir d'autres données ?"
            autre = cles.get(n)
            if autre and n not in BANALS and autre != x["id"] and a not in x.get("identifiant", {}).get("attributs", []):
                out[f"RENVOI:{a}"] = (f"{x['nom']}.{d['nom']} répète l'identifiant de {nom(autre)}. Est-ce un lien vers {nom(autre)} ? "
                                      "Si oui, une association suffit." + _inverse(mcd, x["id"], autre, nom))
    for e in mcd["entites"]:
        i = e["identifiant"]
        if i["nature"] == "technique" and not e["attributs"]:
            # Rattachée à deux autres au moins, elle les relie : elle a un sens sans donnée propre.
            if sum(x["entite"] == e["id"] and x["max"] == "1" for r in mcd["associations"] for x in r["pattes"]) < 2:
                out[f"VIDE:{e['id']}"] = f"{e['nom']} n'a aucune donnée. Que faut-il savoir sur elle, ou est-elle inutile ?"
        elif i["nature"] == "herite" and not e["attributs"] and not any(x["entite"] == e["id"] for r in mcd["associations"] for x in r["pattes"]):
            out[f"VIDE:{e['id']}"] = f"{e['nom']} est un sous-type sans donnée ni lien propre. Une donnée « type » dans son parent suffit-elle ?"
        elif i["nature"] == "metier" and set(e["attributs"]) == set(i["attributs"]) and not est_date(e["id"]) \
                and sum(any(x["entite"] == e["id"] for x in r["pattes"]) for r in mcd["associations"]) < 2:     # cité à plusieurs endroits : un vrai objet
            out[f"VIDE:{e['id']}"] = f"{e['nom']} ne contient que son identifiant. Est-ce un vrai objet du métier, ou une simple valeur ?"
    # Une dépendance déclarée remplace la question tirée des seuls noms.
    declarees = {f"TRANSITIVE:{a}" for x in dico.get("dependances") or [] for a in x["determine"]}
    return out | {k: v for k, v in _normalisation(mcd, att).items() if k not in declarees} | dependances.alertes(mcd, dico) | dependances.places(mcd, dico) | _chemins(mcd, nom)


def _normalisation(mcd: dict, att: dict[str, dict]) -> dict[str, str]:
    """Une donnée = une valeur, qui dépend de l'identifiant. Seuls les noms parlent ici : d'où des questions, et peu."""
    uniques = {c["attributs"][0] for c in mcd["contraintes"] if c["type"] == "unique" and "si" not in c and len(c["attributs"]) == 1}
    out = {}
    for x in mcd["entites"] + mcd["associations"]:
        mots = {a: _simple(att[a]["nom"]).split("_") for a in x["attributs"] if not att[a]["calculee"]}
        ident = x.get("identifiant", {"attributs": []})["attributs"]
        noms = {"_".join(m) for m in mots.values()}
        series: dict[str, list[str]] = {}
        for a, m in mots.items():
            if s := re.fullmatch(r"(.*?[a-z])_?\d", "_".join(m)):
                series.setdefault(s[1], []).append(a)
        for souche, l in series.items():
            if len(l) > 1 and not souche.endswith("ligne"):
                out[f"LISTE:{l[0]}"] = (f"{x['nom']} : {', '.join(att[a]['nom'] for a in l)} répètent la même information. "
                                        "Peut-il y en avoir un jour davantage, et faut-il une entité à part ?")
        for a, m in mots.items():
            d, ici = att[a], f"{x['nom']}.{att[a]['nom']}"
            if a in ident or d["type"] not in ("texte", None):
                continue
            if m[0] == "liste" or not d.get("valeurs") and _pluriel(m):
                out[f"LISTE:{a}"] = (f"{ici} semble contenir plusieurs valeurs. Peut-il y en avoir plusieurs à la fois "
                                     f"pour un même élément de {x['nom']} ? Si oui, faut-il une entité à part ?")
            elif not d["figee"] and _compose(m, noms, x["nom"]):
                out[f"COMPOSE:{a}"] = (f"{ici} semble réunir plusieurs informations. Faudra-t-il chercher, trier ou contrôler "
                                       "l'une d'elles séparément, et donc la découper ?")
        for a, m in mots.items():
            if a in ident or att[a]["figee"]:
                continue
            for b, code in mots.items():
                if b != a and b not in uniques and ident != [b] and _determine(code, m, _simple(x["nom"])):
                    out[f"TRANSITIVE:{a}"] = (
                        f"{x['nom']}.{att[a]['nom']} semble dépendre de {att[b]['nom']}, et non de {x['nom']}. Connaître "
                        f"{att[b]['nom']} suffit-il à connaître {att[a]['nom']} ? Si oui, faut-il une entité à part ?")
                    break
    return out


def _pluriel(mots: list[str]) -> bool:
    """Le premier mot est au pluriel : « telephones », « numeros_telephone », mais ni « pays » ni « commentaires »."""
    m = next((x for x in mots if len(x) > 1), "")
    return len(m) > 3 and m not in SINGULIERS and re.search(r"[^aisu]s$", m) is not None


def _compose(mots: list[str], voisins: set[str], porteur: str) -> bool:
    if mots[0] == "adresse":
        # Avec sa ville ou sa rue à côté, l'adresse est déjà découpée.
        decoupee = any(v.split("_")[0] in ("ville", "commune", "localite", "rue", "cp") or v.startswith("code_postal") for v in voisins)
        return not decoupee and not ELECTRONIQUES & set(mots[1:])
    return tuple(mots[:2]) in COMPOSES or tuple(mots[:1]) in COMPOSES or tuple(mots[:3]) == ("nom", "et", "prenom")


def _determine(code: list[str], mots: list[str], porteur: str) -> bool:
    """« code_categorie » détermine « libelle_categorie », sauf dans CATEGORIE ; « code_postal » détermine « ville »."""
    tete = porteur.split("_")[0]
    for prefixe in (["code", "postal"], ["cp"]):
        if code[:len(prefixe)] == prefixe:
            return mots[0] in ("ville", "commune", "localite") and mots[1:] == code[len(prefixe):] and tete not in LIEUX

    def objet(m: list[str], genre: set[str]) -> str | None:
        reste = m[1:] if m[0] in genre else m[:-1] if m[-1] in genre else []
        return "_".join(reste) or None
    o = objet(code, CODES)
    return (o is not None and o == objet(mots, DECRITS) and o not in NON_CODES
            and o not in (porteur, tete, porteur.rstrip("s"), tete.rstrip("s")))


def _inverse(mcd: dict, ici: str, autre: str, nom) -> str:
    """Le renvoi dit « un seul en face » ; l'association dit-elle le contraire ?"""
    for r in mcd["associations"]:
        p = {x["entite"]: x["max"] for x in r["pattes"]}
        if len(r["pattes"]) == 2 and p.get(ici) == "n" and p.get(autre) == "1":
            return f" Attention : les cardinalités de {r['nom']} semblent inversées (pour 1 {nom(ici)}, combien de {nom(autre)} ?)."
    return ""


def _chemins(mcd: dict, nom) -> dict[str, str]:
    """Deux suites de liens « au plus un » entre les mêmes entités : redondance, ou règle que la base ne garantit pas."""
    vers: dict[str, list[tuple[str, dict]]] = {}
    for r in mcd["associations"]:
        p = r["pattes"]
        if len(p) == 2 and p[0]["entite"] != p[1]["entite"]:
            for ici, face in (p, p[::-1]):
                if ici["max"] == "1":
                    vers.setdefault(ici["entite"], []).append((face["entite"], r))
    # Une boucle que le modèle déclare « toujours le même élément » a déjà sa réponse.
    out, boucles = {}, {frozenset([c["lien"], *c["via"]]) for c in mcd.get("contraintes", []) if c["type"] == "meme_lien"}
    for depart in vers:
        trouves: dict[str, list[list[dict]]] = {}

        def suivre(i: str, chemin: list[dict], vus: set[str]) -> None:
            for cible, r in vers.get(i, []):
                if cible not in vus:
                    trouves.setdefault(cible, []).append(chemin + [r])
                    if len(chemin) + 1 < PROFONDEUR:
                        suivre(cible, chemin + [r], vus | {cible})
        suivre(depart, [], {depart})
        for cible, chemins in trouves.items():
            # Deux chemins qui partagent un lien répètent un cas signalé entre des entités plus proches.
            paire = next(((a, b) for n, a in enumerate(chemins) for b in chemins[n + 1:]
                          if not {r["id"] for r in a} & {r["id"] for r in b} and frozenset(r["id"] for r in a + b) not in boucles), None)
            # Deux liens directs qui portent chacun un rôle (« départ », « retour ») sont distincts par construction : rien à demander.
            if paire and all(len(c) == 1 and any(x.get("role") for x in c[0]["pattes"]) for c in paire):
                continue
            if paire and f"CHEMINS:{cible}:{depart}" not in out:
                boucles.add(frozenset(r["id"] for c in paire for r in c))       # la même boucle vue de l'autre bout ne se redemande pas
                a, b = (" puis ".join(r["nom"] for r in c) for c in paire)
                out[f"CHEMINS:{depart}:{cible}"] = (f"{nom(depart)} mène à {nom(cible)} de deux façons : par {a}, et par {b}. "
                                                    f"Est-ce toujours le même élément de {nom(cible)} ?")
    return out


def a_confirmer(mcd: dict, dico: dict, questions: list[dict]) -> list[str]:
    fermees = {q.get("alerte") for q in questions if q["statut"] != "ouverte"}
    return [f"{code} : {texte}" for code, texte in alertes(mcd, dico).items() if code not in fermees]
