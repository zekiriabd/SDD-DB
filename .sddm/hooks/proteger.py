"""Hook avant outil : refuse (code 2) ce que l'agent n'a pas le droit de faire.

Protège les validations humaines, les fichiers calculés des projets et les mots de passe, et réserve
l'accès aux bases au moteur. C'est un garde-fou, pas une barrière étanche : quelques règles courtes sur les commandes
et le texte des scripts évitent les gestes ordinaires, pas un nom composé, un encodage ou un langage inattendu.
Une validation se fait dans le chat : la commande qui l'enregistre ne passe que si la conversation contient un vrai « Oui » de
l'utilisateur à la question qui porte son repère. Une validation forgée quand même est détectée après coup (moteur/authenticite.py) ; un mot de passe lu ne l'est pas :
donner à SDD-DB un compte de base en lecture seule.
L'application elle-même (.sddm/, bootstrap.py…) n'est pas bloquée : l'agent la modifie quand l'utilisateur le demande.
"""
from __future__ import annotations

import json
import os
import re
import sys
from fnmatch import fnmatch
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
# L'application : son code nomme les fichiers protégés sans y toucher, son texte n'est donc pas examiné comme celui d'un script de passage.
APPLICATION = (".sddm", ".claude", ".gemini", ".codex", ".agents", "tests", "bootstrap.py")
PRIVE = Path.home() / ".sddm"       # clé et registres des validations, connexions.env
ECRITURE = re.compile(r">|\b(rm|mv|cp|tee|del|move|copy|touch|truncate|(sed|perl)\s+(-\S+\s+)*(-\w*i|--in-place)|set-content|add-content|"
                      r"out-file|remove-item|move-item|copy-item|new-item|rename-item|expand-archive|unzip|tar\s+(-\S+\s+)*-?\w*x\w*|tar\s.*--extract)\b|"
                      # json.tool avec un second fichier : il y écrit.
                      r"\bjson\.tool(\s+--?[\w-]+(\s+\d+)?)*\s+(?!-)[^\s|;&]+\s+(?![-|;&>])\S", re.I)
# Dans du code : écrire, déplacer ou supprimer. Un `open` sans mode, ou en mode r, est une lecture.
ECRITURE_CODE = re.compile(r"\bopen\([^)\n]*,(?!\s*(encoding|errors|newline|buffering|(mode\s*=\s*)?[\"']r[bt]?[\"']))|\bopen\([^\n]*,\s*(mode\s*=\s*)?[\"'][rbt]*[wax+][bt+]*[\"']|"
                           r"\.open\(\s*(mode\s*=\s*)?[\"'][rbt]*[wax+]|\bO_(WRONLY|RDWR|CREAT)\b|\b(write_text|write_bytes|rmtree|removedirs|copytree|extractall)\b|"
                           r"\b(writeall|appendall|writefile|appendfile|createwritestream)\w*|\bshutil\.(copy|move)|\b(rm|unlink|rename|copyfile)(sync)?\(|"
                           r"\.(unlink|rename|rmdir|touch)\(|\.replace\((?!\s*(?P<q>[\"']).*?(?P=q)\s*,)|\bos\.(remove|rename|replace|truncate)\b", re.I)
# Les autres façons de supprimer, vider, renommer ou écraser, alias de cmd et de PowerShell compris.
ECRITURE_AUTRE = re.compile(r"(?<![\w./-])(rm|mv|del|move|rmdir|rd|ri|ren|rni|mi|ci|cpi|ni|sc|ac|clc|cli|erase|shred|dd|ln|rsync|xcopy|robocopy|unlink)(?![\w./-])|"
                            r"\b(remove-item|rename-item|move-item|clear-content|clear-item|set-item|rmtree|removedirs|write_bytes)\b|\.(unlink|rename|replace|rmdir)\(|"
                            r"\bos\.(remove|rename|replace|truncate)\b|\s-delete\b|\bgit\s+(clean|checkout|restore|reset|stash)\b", re.I)
RESERVES = (r"/sortie/|/markdown/|/brouillon/|sceaux\.json|/versions\b|\bversions/|"
            r"mpd-(relationnel|documents)\.json|(?<![\w-])\.sys(?![\w-])")
CLIENTS = {"sqlcmd", "osql", "sqllocaldb", "invoke-sqlcmd", "bcp", "psql", "pg_dump", "pg_restore", "mysql", "mysqldump", "mysqladmin", "mariadb", "sqlplus",
           "mongosh", "mongo", "mongoimport", "mongodump", "mongorestore"}
MOTEUR = re.compile(r"\.sddm/(moteur/projet|reverse/reverse_base)\.py$", re.I)
PILOTES = re.compile(r"\b(import|from)\s+([\w., ]+,\s*)?(pyodbc|psycopg2?|pymysql|oracledb|cx_oracle|pymongo|sqlalchemy|boto3|firebase_admin|mysql)\b|"
                     r"\b(__import__|import_module|require)\(\s*[\"'](pyodbc|psycopg2?|pymysql|oracledb|cx_oracle|pymongo|sqlalchemy|boto3|firebase_admin|"
                     r"mysql2?|pg|mssql|mongodb)\b", re.I)
# Du code qui lance une commande, et un client de base en tête d'une de ses chaînes.
LANCE = re.compile(r"\b(subprocess|popen|os\.(system|exec\w*|spawn\w*)|child_process|start-process|processstartinfo)\b", re.I)
CHAINE_CLIENT = re.compile(rf"[\"']([^\"'\s]*/)?({'|'.join(sorted(CLIENTS))}|docker\s+(exec|run|cp))(\.exe)?[\"'\s]", re.I)
# Les fichiers secrets par leur nom, et les motifs qui les visent : conn*, connex?ons…, *.env, con[n]exions.local.env. Puis tout ~/.sddm.
SECRETS = re.compile(r"connexions(?!\.exemple)[.*?\[]|\bcon(n(e(x\w*)?)?)?[*?]|[*?\]][^\s;|&]*\.env\b|\blocal\.env\b|cle-validation|\bsdd_db_conn\b|"
                     rf"(~|\bhome(\(\))?\}}?|\buserprofile[%}}]?|{re.escape('/'.join(PRIVE.parent.parts[-2:]))})[/\s]+\.sddm\b|\.sddm/+c(le|on)?[*?\[]", re.I)
NOMS_SECRETS = ("connexions.local.env", "connexions.env", "cle-validation")
SECRET = "ce fichier contient un secret : seul l'utilisateur l'ouvre"
SHELLS_FICHIERS = (".ps1", ".psm1", ".sh", ".bash", ".bat", ".cmd")
SCRIPTS = (*SHELLS_FICHIERS, ".py", ".pyw", ".ipynb", ".js", ".mjs", ".cjs", ".ts", ".vbs", ".pl", ".rb", ".txt")

# --- découpage d'une commande ----------------------------------------------------------------------
JETON = re.compile(r"""((?:"[^"]*"|'[^']*'|\$\{[^}]*\}|[^\s;|&(){}`"'])+)|([;|&(){}`\n])""")
SHELLS = {"bash", "sh", "zsh", "dash", "pwsh", "powershell", "cmd", "eval", "iex", "invoke-expression", "wsl"}
ENVELOPPES = {"sudo", "env", "time", "timeout", "nohup", "exec", "command", "xargs", "winpty", "start", "start-process", "call", "if", "then", "do", "else",
              "elif", "while", "until", "!"}
CHERCHEURS = {"grep", "egrep", "fgrep", "rg", "ag", "ack", "findstr", "select-string", "sls"}
LISTEURS = {"ls", "dir", "find", "gci", "get-childitem"}
LECTEURS = re.compile(r"\b(cat|gc|get-content|type|xargs|sls|select-string|grep|foreach-object)\b|-exec\b|%\s*\{", re.I)
FILTRES = {"--include", "-g", "--glob", "--iglob", "-filter", "-include", "-name", "-iname"}


def nom(mot: str) -> str:
    return re.sub(r"\.(exe|cmd|bat)$", "", mot.lower().rsplit("/", 1)[-1])


def commandes(c: str) -> list[tuple[list[str], bool]]:
    """Les commandes d'une ligne, mots sans guillemets, et si chacune lit la sortie de la précédente. Celles d'un `bash -c` ou d'un `$(…)` comptent aussi."""
    out, mots, tube, avant = [], [], False, ""
    for m in [*JETON.finditer(c), None]:
        if m and m[1]:
            for x in re.findall(r"\$\(([^()]*)|`([^`]*)`", m[1]):
                out += commandes(x[0] or x[1])
            mots.append(re.sub(r"[\"'^]", "", m[1]))
            continue
        if mots:
            while mots and re.match(r"\w+=", mots[0]) or mots[1:2] == ["="]:      # VAR=x commande, $r = commande
                mots = mots[2 if mots[1:2] == ["="] else 1:]
            for i, x in enumerate(mots if mots and nom(mots[0]) in ENVELOPPES else mots[:1]):
                if nom(x) in SHELLS:
                    out += commandes(" ".join(y for y in mots[i + 1:] if not re.fullmatch(r"-\w+|/\w", y)))
            out.append((mots, tube))
            mots = []
            tube = False
        if m:
            tube = m[2] == "|" and avant != "|"
            avant = m[2]
    return [x for x in out if x[0]]


def ouvre_une_base(mots: list[str]) -> bool:
    for i, x in enumerate(mots if nom(mots[0]) in ENVELOPPES else mots[:1]):
        if MOTEUR.search(x):        # la suite, ce sont les arguments du moteur : une connexion peut s'appeler « mysql »
            break
        if nom(x) in CLIENTS or nom(x) in ("docker", "docker-compose", "podman") and {"exec", "run", "cp"} & {y.lower() for y in mots[i + 1:]}:
            return True
    return nom(mots[0]) not in CHERCHEURS and bool(PILOTES.search(" ".join(mots)))


def vise_approbations(mots: list[str]) -> bool:
    """`cp faux.json …/modele/a*.json` : le dernier chemin est un motif qui désigne approbations.json."""
    dossier, _, fichier = next((m for m in reversed(mots) if not m.startswith("-")), "").lower().lstrip(">").rpartition("/")
    return bool(re.search(r"[*?\[]", fichier)) and fnmatch("approbations.json", fichier) and (
        fnmatch("modele", dossier.rsplit("/", 1)[-1]) if dossier else fichier.strip("*.") not in ("", "json"))


# --- recherches et motifs qui liraient un secret sans le nommer ------------------------------------
def _chemin(base: Path, texte: str) -> Path:
    texte = re.sub(r"^(~|\$\{?home\}?|\$env:(userprofile|home)|%userprofile%)(?=/|$)", lambda m: Path.home().as_posix(), texte, flags=re.I)
    if os.name == "nt":
        texte = re.sub(r"^/([a-z])(?=/|$)", r"\1:/", texte, flags=re.I)
    return Path(os.path.abspath(os.path.join(base, texte)))


def _secrets() -> list[Path]:
    """Le dossier privé, présent ou non, et l'ancien fichier du projet s'il existe encore : sans lui, chercher dans tout le projet est sans danger."""
    ancien = RACINE / "connexions.local.env"
    return [*(PRIVE / x for x in NOMS_SECRETS[1:]), *([ancien] if ancien.is_file() else [])]


def _filtre_sur(filtres: list[str]) -> bool:
    """Un filtre comme *.py écarte les secrets."""
    voulus = [f.lower().rsplit("/", 1)[-1] for f in filtres if not f.startswith("!")]
    return bool(voulus) and not any(fnmatch(n, f) or "{" in f and "env" in f for f in voulus for n in NOMS_SECRETS)


def balaye(dossier: Path, filtres: list[str]) -> bool:
    return not _filtre_sur(filtres) and any(s == dossier or s.is_relative_to(dossier) for s in _secrets())


def motif_atteint(base: Path, mot: str) -> bool:
    """`cat c*`, `cat *local*`, `cat */*` : le motif couvre-t-il un secret présent ?"""
    parts = mot.split("/")
    k = next((i for i, x in enumerate(parts) if re.search(r"[*?\[]", x)), None)
    if k is None:
        return False
    dossier = _chemin(base, "/".join(parts[:k]) or ("/" if mot.startswith("/") else "."))
    return any(fnmatch(s.name.lower(), parts[-1].lower()) and (s.parent == dossier if k == len(parts) - 1 else s.is_relative_to(dossier)) for s in _secrets())


def lit_un_secret(c: str, base: Path) -> bool:
    for mots, tube in commandes(c):
        tete, args = nom(mots[0]), mots[1:]
        if tete in ("cd", "pushd", "set-location", "sl") and args:
            base = _chemin(base, args[-1])
            continue
        filtres, libres, i = [], [], 0
        while i < len(args):
            option, _, valeur = args[i].partition("=")
            if option.lower() in FILTRES:
                i += not valeur
                filtres.append(valeur or (args[i] if i < len(args) else ""))
            elif re.match(r"(-t\w*|--type)$", option) and tete == "rg":
                i += option in ("-t", "--type") and not valeur
                filtres.append("*.type")
            elif not re.match(r"-|/\w{1,2}(:.*)?$", args[i]) and not args[i].isdigit():
                libres.append(args[i])
            i += 1
        bas = [a.lower() for a in args]
        if tete in CHERCHEURS:
            recursif = tete in ("rg", "ag", "ack") or any(re.match(r"-[a-z]*r|--(dereference-)?recursive|/s\w?$", a) for a in bas) and tete not in ("select-string", "sls")
            if not any(re.match(r"-e$|-f$|--regexp|-pattern$", a) for a in bas):
                libres = libres[1:]         # le texte cherché n'est pas un chemin
            if recursif and (libres or not (tube and tete != "grep")) and any(balaye(_chemin(base, re.sub(r"/?\*[.*]*$", "", x) or "."), filtres) for x in libres or ["."]):
                return True
        elif tete in LISTEURS:
            lu = LECTEURS.search(c) and (tete == "find" or len(commandes(c)) > 1)
            if lu and any(balaye(_chemin(base, x), filtres) for x in libres[:1] or ["."]):
                return True
            continue
        if tete not in ("echo", "git") and any(motif_atteint(base, x) for x in libres):
            return True
    return False


def refus_lecture(outil: str, entree: dict, base: Path) -> str | None:
    """Read, Grep et leurs équivalents Gemini."""
    if outil in RECHERCHES:
        filtres = [str(entree[k]) for k in ("glob", "include") if entree.get(k)] + (["*.type"] if entree.get("type") else [])
        chemins = [entree.get("path") or entree.get("dir_path") or "."]
        if any(balaye(_chemin(base, str(x).replace("\\", "/")), filtres) for x in chemins):
            return BALAYAGE
    else:
        seul = entree.get("file_path") or entree.get("absolute_path") or entree.get("path")
        chemins = [*([seul] if seul else []), *(entree.get("paths") or []), *(entree.get("include") or [])]
    for x in (str(x).replace("\\", "/") for x in [*chemins, *([entree["glob"]] if entree.get("glob") else [])]):
        p = _chemin(base, x)
        if p.name.lower() in NOMS_SECRETS or p.is_relative_to(PRIVE) or SECRETS.search(p.name) or motif_atteint(base, x):
            return SECRET
    return None


LECTURES = {"Read", "read_file", "read_many_files"}
RECHERCHES = {"Grep", "search_file_content", "grep_search"}
BALAYAGE = ("cette recherche lirait un fichier de mots de passe : précise un dossier (.sddm, tests, projets/<projet>…) ou un filtre comme *.py. "
            "Si connexions.local.env est encore dans le projet, l'utilisateur peut le déplacer en ~/.sddm/connexions.env")


def refus_ecriture(chemin: str) -> str | None:
    p = Path(chemin)
    p = (p if p.is_absolute() else RACINE / p).resolve()
    if SECRETS.search(p.name) or p.is_relative_to(PRIVE):
        return SECRET
    try:
        rel = p.relative_to(RACINE).as_posix().lower()
    except ValueError:
        return None
    if rel.endswith("/sceaux.json"):
        return "sceaux.json est écrit par le moteur"
    if rel.endswith("/approbations.json"):
        return VALIDE
    if rel.endswith(("/mpd-relationnel.json", "/mpd-documents.json")):
        return "le schéma physique est calculé par le moteur, à partir du modèle"
    if re.match(r"projets/[^/]+/(sortie|markdown|brouillon)/", rel):
        return "les dossiers sortie, markdown et brouillon sont réservés au moteur"
    if re.match(r"projets/[^/]+/versions(/|$)", rel):
        return "l'historique des validations est réservé au moteur"
    if re.match(r"projets/[^/]+/\.sys(/|$)", rel) and not re.fullmatch(r"projets/[^/]+/\.sys/db-context\.hypotheses\.json", rel):
        return "le dossier .sys est réservé au moteur de reverse"
    return None


# --- l'accord de l'utilisateur, relu dans la conversation -------------------------------------------
ACCORDS = r"valider|adopter|importer-reponses|livrer-evolution|accepter"
AVEC_REPERE = re.compile(rf"(?:python3?|py)(?:\.exe)?\s+\S*\.sddm/moteur/projet\.py\s+(?:{ACCORDS})\s+[\w.-]+\s+([0-9a-f]{{8}})(?:\s+\d+)?")
# Toute la réponse est un accord : « oui, corrige d'abord le nom » ou « ok, montre-moi le dessin » n'en sont pas un.
_DIT = r"oui|ok|okay|yes|d'accord|je valide|validé|j'accepte|je confirme|(?:c'est|tout est) (?:bon|parfait|ok)|parfait|très bien"
_AVEC = r"merci|pas de (?:souci|problème)|bien sûr|vas-y|allez-y|tu peux (?:valider|continuer|y aller)|continue|conseillé|recommandé|(?:ce|le) modèle|ces (?:choix|conséquences)|tout|repère|[0-9a-f]{8}"
OUI = re.compile(rf"\W*(?:(?:{_AVEC})\b\W*)*(?:{_DIT})(?!\w)\W*(?:(?:{_DIT}|{_AVEC})(?!\w)\W*)*", re.I)
NON = re.compile(r"\W*(non|no|stop|attends|annule)\b", re.I)


def _texte(contenu: object) -> str:
    if isinstance(contenu, list):
        return "\n".join(str(b.get("text") or "") for b in contenu if isinstance(b, dict) and b.get("type") == "text")
    return contenu if isinstance(contenu, str) else ""


def _accepte(texte: str, corrige: bool) -> bool:
    """`corrige` : devant le tableau, corriger des lignes vaut réponse, et les autres sont acceptées ; un refus, non."""
    x = texte.replace("’", "'").strip()
    return bool(x) and not NON.match(x) and not re.fullmatch(r"je corrige( des lignes)?\W*", x, re.I) if corrige else OUI.fullmatch(x) is not None


def accord(conversation: Path, repere: str, corrige: bool = False) -> bool:
    """La dernière réponse de l'utilisateur est-elle un « Oui » à la question qui montre ce repère ?

    Compte : la réponse choisie dans AskUserQuestion à une question qui cite le repère, ou un message écrit par une personne juste après un texte de
    l'agent qui le cite. Le repère vu dans une sortie de commande ne compte pas : l'utilisateur ne la voit pas. Ce que l'agent, un sous-agent ou le
    harness écrit ne compte jamais.
    """
    vu, oui, questions = False, False, set()
    with open(conversation, encoding="utf-8", errors="replace") as lignes:
        for ligne in lignes:
            if repere not in ligne and not (vu or oui or questions):
                continue
            try:
                x = json.loads(ligne)
            except ValueError:
                continue
            contenu = (x.get("message") or {}).get("content")
            blocs = [b for b in contenu if isinstance(b, dict)] if isinstance(contenu, list) else []
            if x.get("type") == "assistant":
                questions |= {b.get("id") for b in blocs if b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion"
                              and repere in json.dumps(b.get("input"), ensure_ascii=False)}
                vu = vu or not x.get("isSidechain") and repere in _texte(contenu)
            elif x.get("type") != "user":
                continue
            elif resultats := [b for b in blocs if b.get("type") == "tool_result"]:
                r = x.get("toolUseResult")
                if isinstance(r, dict) and any(b.get("tool_use_id") in questions and not b.get("is_error") for b in resultats):
                    dites = [str(v) for q, v in (r.get("answers") or {}).items() if repere in q]
                    oui = bool(dites) and all(_accepte(v, corrige) for v in dites)
            elif (x.get("origin") or {}).get("kind") == "human" and not x.get("isMeta") and not x.get("isCompactSummary"):
                oui, vu = vu and _accepte(_texte(contenu), corrige), False
    return oui


def _commande_d_accord(cmd: str) -> re.Match | None:
    """La commande entière, un `cd` permis devant : c'est la seule forme vérifiée, donc la seule qui reçoit un jeton."""
    c = re.sub(r"[\"'`^]", "", cmd.replace("\\", "/"))
    return AVEC_REPERE.fullmatch(re.sub(r"^\s*cd\s+[^;&|\n]+\s*(&&|;)\s*", "", c).strip())


def refus_accord(cmd: str, conversation: str | None) -> str | None:
    """Enregistrer un accord : la commande s'écrit en clair, seule, avec le repère auquel l'utilisateur a dit « Oui »."""
    c = re.sub(r"[\"'`^]", "", cmd.replace("\\", "/"))
    if re.search(r"projet\.py\s+[$%(]", c):
        return "l'action du moteur s'écrit en toutes lettres"
    if not re.search(rf"projet\.py\b[^\n]*\b({ACCORDS})\b", c):
        return None
    m = _commande_d_accord(cmd)
    if m is None:       # demander un repère, ou relire un fichier de réponses, n'enregistre encore rien
        return "cette commande se lance seule, telle que le moteur l'a rendue" if re.search(r"(?<![\w.])[0-9a-f]{8}(?![\w.])|[$%]\w", c) else None
    if conversation is None:        # harness qui ne donne pas la conversation : le README le dit
        return None
    if not Path(conversation).is_file() or not accord(Path(conversation), m[1], "accepter" in m[0]):
        return f"l'utilisateur n'a pas répondu « Oui » à la question qui porte le repère {m[1]} : pose-la, et attends sa réponse"
    return None


def transmettre_accord(cmd: str, conversation: str | None) -> None:
    """La commande passe, et la conversation a été lue : le moteur, qui ne la voit pas, reçoit un jeton signé qui sert une fois."""
    if (m := _commande_d_accord(cmd)) and conversation:
        sys.path.insert(0, str(RACINE / ".sddm"))
        from moteur import authenticite
        authenticite.deposer_accord(m[1])


def refus_texte(c: str) -> str | None:
    """Ce qui est refusé partout, dans une commande comme dans un script."""
    nu = re.sub(r"[\"'`^]", "", c)      # ils ne changent pas la commande que le shell exécute
    if SECRETS.search(nu):
        return SECRET
    if re.search(r"approuver|approbations|\bappr\w*[*?\[]|\b(import|from|import_module|run_path|run_module)\b[^\n;]*\b(authenticite|validation)\b", nu, re.I):
        return VALIDE
    if re.search(r"\b(import|from|import_module|run_path|run_module)\b[^\n;&|]*\b(reverse_base|conn_string)\b|\b_chaines\b", nu, re.I):
        return "le reverse se lance par sa commande : l'importer donnerait les chaînes de connexion"
    if LANCE.search(c) and CHAINE_CLIENT.search(c):
        return "l'accès aux bases passe par le moteur"
    return None


VALIDE = "une validation s'enregistre seulement par projet.py, après le « Oui » de l'utilisateur"
SANS_LANCER = CHERCHEURS | {"ls", "dir", "cat", "head", "tail", "wc", "diff", "cd", "echo", "git", "rm"}


def nomme_seulement(c: str, toutes: list[tuple[list[str], bool]]) -> bool:
    """Chercher, lire, enregistrer dans git ou retirer du code : la validation est nommée, ni lancée ni écrite."""
    return all(nom(mots[0]) in SANS_LANCER for mots, _ in toutes) and not (
        (ECRITURE.search(c) or ECRITURE_AUTRE.search(c)) and re.search(r"\bappr(?!ouver)", re.sub(r"[\"'`^]", "", c), re.I))


def refus_commande(cmd: str, base: Path = RACINE) -> str | None:
    c = cmd.replace("\\", "/")
    toutes = commandes(c)
    if (raison := refus_texte(c)) and not (raison == VALIDE and nomme_seulement(c, toutes)):
        return raison
    if any(ouvre_une_base(mots) for mots, _ in toutes):
        return "l'accès aux bases passe par le moteur"
    if (ECRITURE.search(c) or ECRITURE_AUTRE.search(c)) and any(vise_approbations(mots) for mots, _ in toutes):
        return VALIDE
    if lit_un_secret(c, base):
        return BALAYAGE
    if re.search(r"\bgit\s+clean\b", c, re.I):
        return "git clean supprimerait des fichiers du projet, dont l'historique des validations"
    c = re.sub(r"\d?>&\d|\d?>\s*/dev/null|2>\$null", "", c)
    if not LANCE.search(c) and not any(nom(x) in SHELLS for mots, _ in toutes for x in mots):
        # Entre guillemets, un « > » compare ou se cherche : il n'écrit rien.
        c = re.sub(r"\"[^\"]*\"|'[^']*'", lambda m: m[0].replace(">", " "), c)
    # Après un `cd`, le dossier réservé se nomme seul ; « projet.py versions » n'est qu'une action.
    seul = re.search(r"(?<![\w.-])(versions|sortie|markdown|brouillon)(?![\w.-])", re.sub(r"projet\.py\s+\w+", "", c), re.I)
    c = re.sub(r"\bpython\S*\s+\.sddm/(moteur/projet|reverse/reverse_base)\.py\b", "python", c)       # lancer le moteur n'est pas y écrire
    ecrit = ECRITURE.search(c) or ECRITURE_AUTRE.search(c) or ECRITURE_CODE.search(c)
    if ecrit and copie_ailleurs(c, toutes):
        return None
    if ecrit and re.search(RESERVES, c, re.I) or ECRITURE_AUTRE.search(c) and seul:
        return RESERVE
    return None


def copie_ailleurs(c: str, toutes: list[tuple[list[str], bool]]) -> bool:
    """Copier depuis un dossier réservé est une lecture : seule la destination compte."""
    copies = [mots for mots, _ in toutes if any(x.search(" ".join(mots)) for x in (ECRITURE, ECRITURE_AUTRE, ECRITURE_CODE))]
    return bool(copies) and ">" not in c and all(nom(mots[0]) in ("cp", "copy", "copy-item") and len(mots) == 3 and not any(x.startswith("-") for x in mots)
                                                 and not re.search(RESERVES, mots[2] + "/", re.I) for mots in copies)


RESERVE = ("l'historique, le schéma physique et les dossiers sortie, markdown et brouillon d'un projet sont "
           "écrits par le moteur")


def dans_application(chemin: str) -> bool:
    p = Path(chemin)
    p = (p if p.is_absolute() else RACINE / p).resolve()
    return p.is_relative_to(RACINE) and p != RACINE and p.relative_to(RACINE).parts[0].lower() in APPLICATION


def refus_script(chemin: str, entree: dict) -> str | None:
    """Un script écrit puis lancé ferait ce que la commande n'a pas le droit de faire : son texte suit les mêmes règles."""
    suffixe = Path(chemin).suffix.lower()
    if suffixe not in SCRIPTS or dans_application(chemin):
        return None
    texte = "\n".join(str(x.get(k) or "") for x in (entree, *(entree.get("edits") or [])) for k in ("content", "new_string", "new_source"))
    if suffixe == ".txt":       # souvent un document : « approuver » ou « versions/ » y sont des mots ordinaires
        c = texte.replace("\\", "/")
        return "ce texte ouvrirait une base : l'accès aux bases passe par le moteur" if PILOTES.search(c) or LANCE.search(c) and CHAINE_CLIENT.search(c) else None
    if suffixe in SHELLS_FICHIERS or LANCE.search(texte):
        # Sans les commentaires, dont les apostrophes fausseraient le découpage.
        raison = refus_commande(re.sub(r"(?mi)^\s*(#|::|rem\s).*$", "", texte))
    else:
        raison = None
    if raison is None:
        c = texte.replace("\\", "/")
        raison = refus_texte(c) or ("l'accès aux bases passe par le moteur" if PILOTES.search(c) else
                                    RESERVE if ECRITURE_CODE.search(c) and re.search(RESERVES, c, re.I) else None)
    return raison and f"ce script ferait une action interdite, {raison}"


def main() -> int:
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        appel = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        entree, outil, base = appel["tool_input"], appel.get("tool_name"), Path(appel.get("cwd") or RACINE)
        chemin = entree.get("file_path") or entree.get("notebook_path") or entree.get("absolute_path")
        if outil in LECTURES | RECHERCHES:
            raison = refus_lecture(outil, entree, base)
        else:
            raison = (refus_accord(entree["command"], appel.get("transcript_path")) or refus_commande(entree["command"], base)) if "command" in entree else None
            raison = raison or ((refus_ecriture(chemin) or refus_script(chemin, entree)) if chemin else None)
            if raison is None and "command" in entree:
                transmettre_accord(entree["command"], appel.get("transcript_path"))
    except Exception as exc:  # noqa: BLE001 : une entrée illisible est refusée
        raison = f"entrée du hook illisible ({type(exc).__name__})"
    if raison:
        print(f"[SDDM] Refusé : {raison}.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
