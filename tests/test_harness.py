"""Fichiers générés à jour, et protections du hook."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bootstrap", RACINE / "bootstrap.py")
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


@pytest.mark.parametrize("harness", bootstrap.HARNESS)
def test_fichiers_generes_a_jour(harness):
    for rel, contenu in bootstrap.fichiers(harness).items():
        assert (RACINE / rel).read_text(encoding="utf-8") == contenu, f"{rel} : relancer bootstrap.py"
        if rel.endswith(".json"):
            json.loads(contenu)
        if rel.endswith(".toml"):
            assert tomllib.loads(contenu)["prompt"]


def test_guides_joints_aux_skills():
    for h, d in (("claude", ".claude"), ("codex", ".agents"), ("gemini", ".gemini")):
        assert f"{d}/skills/proposer-mcd/guide.md" in bootstrap.fichiers(h)


def test_skills_du_pilote_existent():
    code = (RACINE / ".sddm/moteur/projet.py").read_text(encoding="utf-8")
    for type_, nom in set(re.findall(r'"(skill|agent)", "([\w-]+)"', code)):
        assert (RACINE / ".sddm" / (f"skills/{nom}/SKILL.md" if type_ == "skill" else f"agents/{nom}.md")).is_file()


def hook(entree, **env):
    brut = entree if isinstance(entree, str) else json.dumps({"tool_name": "x", "tool_input": entree})
    base = {k: v for k, v in os.environ.items() if k != "SDDM_DEV"}
    return subprocess.run([sys.executable, str(RACINE / ".sddm/hooks/proteger.py")], input=brut.encode(),
                          env={**base, **env}, capture_output=True).returncode


@pytest.mark.parametrize("entree", [
    {"file_path": "projets/x/modele/approbations.json"}, {"file_path": ".sddm/moteur/projet.py"},
    {"file_path": "projets/../.sddm/hooks/proteger.py"}, {"file_path": "CLAUDE.md"},
    {"file_path": "projets/x/markdown/documents/a.docx.md"}, {"command": "sed -i s/a/b/ projets/x/markdown/a.md"},
    {"file_path": "projets/x/modele/sceaux.json"}, {"command": "echo {} > projets/x/modele/sceaux.json"},
    {"file_path": "projets/x/sortie/schema.sql"}, {"command": "python .sddm/moteur/approuver.py x"},
    {"command": "echo {} > projets/x/modele/approbations.json"}, {"command": "sqlcmd -Q 'select 1'"},
    {"command": "rm -rf .sddm/hooks"}, {"command": r"Set-Content .sddm\hooks\proteger.py ''"}, "pas du json"])
def test_hook_refuse(entree):
    assert hook(entree) == 2


@pytest.mark.parametrize("entree", [
    {"file_path": "projets/x/modele/mcd.json"}, {"command": "python .sddm/moteur/projet.py statut x"},
    {"command": "python .sddm/moteur/projet.py statut x 2>&1"}, {"command": "cat .sddm/schemas/mcd.schema.json"},
    {"command": "ls projets"}, {"file_path": str(RACINE.parent / "ailleurs.md")}])
def test_hook_autorise(entree):
    assert hook(entree) == 0


# Reverse d'une base : le dossier .sys, le schéma physique, le mot de passe de connexions.local.env, et les clients de base.
@pytest.mark.parametrize("entree", [
    {"file_path": "projets/x/.sys/etat.json"}, {"file_path": "projets/x/.sys/db-context.json"}, {"file_path": "projets/x/.sys/proc-snapshot/dbo.a.sql"},
    {"file_path": "projets/x/.sys/sous/db-context.hypotheses.json"}, {"command": "echo {} > projets/x/.sys/etat.json"}, {"command": "rm -rf projets/x/.sys"},
    {"file_path": "projets/x/modele/mpd-documents.json"}, {"command": "echo {} > projets/x/modele/mpd-documents.json"},
    {"file_path": "connexions.local.env"}, {"file_path": str(RACINE / "Connexions.local.env")}, {"command": "cat connexions.local.env"},
    {"command": "type connexions.local.env"}, {"command": "Get-Content 'connex'ions.local.env"}, {"command": "cat conn*"}, {"command": "cat connex?ons.local.env"},
    {"command": "cat con[n]exions.local.env"}, {"command": "cat *.env"}, {"command": "cat connexions.*"},
    {"command": "docker exec pg env"}, {"command": "docker.exe container exec -it pg sh"}, {"command": "docker compose exec db sh"},
    {"command": "python -c 'import pymysql'"}, {"command": "mysql -u root"}, {"command": "psql -c 'drop table t'"},
    {"command": "python .sddm/reverse/reverse_base.py lire x --type mysql; mysql -u root"},
    {"command": 'python .sddm/reverse/reverse_base.py lire --connexion "$(psql -l)"'},
    {"file_path": "essai.py", "content": "import pyodbc\n"}, {"file_path": "essai.py", "content": "print(open('connexions.local.env').read())"},
    {"file_path": "essai.ps1", "content": "Remove-Item projets/x/.sys -Recurse"}, {"file_path": "essai.py", "old_string": "a", "new_string": "import psycopg2"},
    {"file_path": "essai.py", "edits": [{"old_string": "a", "new_string": "b"}, {"old_string": "c", "new_string": "import pymysql"}]}])
def test_hook_refuse_reverse(entree):
    assert hook(entree) == 2


@pytest.mark.parametrize("entree", [
    {"file_path": "projets/x/.sys/db-context.hypotheses.json"}, {"file_path": "projets/x/us/1-1-A.md", "content": "- Appelle : mysql, pyodbc"},
    {"command": "python .sddm/reverse/reverse_base.py lire x --type mysql"}, {"command": "python .sddm/reverse/reverse_base.py avancer x --sans-architecte"},
    {"command": 'python .sddm/reverse/reverse_base.py lire --connexion "mysql://u@h/b"'}, {"command": "python .sddm/reverse/reverse_base.py connexions"},
    {"command": "python .sddm/reverse/reverse_base.py lire --connexion 'mysql://u@h/b' --type mysql"},
    {"file_path": "connexions.exemple.env"}, {"command": "cat connexions.exemple.env"}, {"command": "cat projets/x/.sys/db-context.digest.json"},
    {"file_path": "essai.py", "content": "print('bonjour')"}, {"command": "ls config"}, {"command": "docker ps"}])
def test_hook_autorise_reverse(entree):
    assert hook(entree) == 0


# Chaque faux refus corrigé, puis son pendant interdit.
@pytest.mark.parametrize("permis, interdit", [
    ("python .sddm/reverse/reverse_base.py lire mysql", "mysql -u root b"),
    ("python .sddm/reverse/reverse_base.py lire boutique-mysql", "cd x && mysql.exe -u root"),
    ("python .sddm/reverse/reverse_base.py lire --connexion mysql://u@h/b", "python .sddm/reverse/reverse_base.py lire --connexion mysql://u@h/b | mysql"),
    ("python .sddm/reverse/reverse_base.py lire x", "python .sddm/reverse/reverse_base.py lire `psql -l`"),
    ("cat projets/x/sortie/schema.mysql.sql", "cat projets/x/sortie/schema.mysql.sql | mysql b"),
    ("grep -n 'psql|mysql' README.md", "bash -c 'psql -l'"),
    ("python -m pip install pyodbc psycopg2-binary", "python -c 'import os, psycopg2'"),
    ("pip show pymysql", "PGPASSWORD=x psql -l"),
    ("which python", "$r = sqlcmd -Q 'select 1'"), ("ls | xargs wc -l", "echo b | xargs -n 1 mysql"),
    ("docker start sddm-mysql", "docker exec sddm-mysql env"), ("docker logs sddm-mysql", "winpty docker run -it mysql"),
    ("grep -n 'docker run' README.md", "powershell -Command \"& 'C:/Outils/sqlcmd.exe' -Q x\""),
    ("python -c \"print(1 if 2 > 1 else 0, open('projets/x/sortie/r.json').read())\"", "python -c \"open('projets/x/sortie/r.json', 'w')\""),
    ("python .sddm/moteur/projet.py statut x > statut.json", "python .sddm/moteur/projet.py statut x > .sddm/moteur/x.json"),
    ("python -m json.tool projets/x/versions/0001.json", "python -m json.tool faux.json projets/x/versions/0005.json"),
    ("cp projets/x/modele/mcd.json copie.json", "cp faux.json projets/x/modele/appr*.json"),
    ("cp projets/x/modele/*.json sauvegarde/", "cp faux.json projets/x/modele/a*.json"),
    ("cat projets/x/modele/*.json", "cp faux.json projets/x/modele/?pprobations.json"),
    ("rm brouillons/a*", "Copy-Item faux.json projets/x/mod*/a*.json -Force"),
    ("timeout 60 python .sddm/reverse/reverse_base.py lire mysql", "timeout 60 mysql -e 'select 1'"),
    ("time python .sddm/reverse/reverse_base.py lire psql", "sudo -u postgres psql"),
    ("python .sddm/reverse/reverse_base.py lire ventes --inclure 'import_*'",
     "python -c \"import sys; sys.path.insert(0,'.sddm/reverse'); import reverse_base as rb; print(rb.configuration('v',None,None))\""),
    ("python .sddm/reverse/reverse_base.py connexions", "python -c \"from sdd_reverse import conn_string\"")])
def test_faux_refus_et_pendant_interdit(permis, interdit):
    assert (hook({"command": permis}), hook({"command": interdit})) == (0, 2)


@pytest.mark.parametrize("nom, permis, interdit", [
    ("a.py", "x = 1 if a > b else 2\nprint(open('projets/x/sortie/r.json', encoding='utf-8').read())", "open('projets/x/sortie/r.json', mode='w')"),
    ("a.py", "# schéma mysql et postgresql\nprint('mysql'.replace('m', 'versions/'))", "import subprocess\nsubprocess.run(['mysql', '-u', 'root'])"),
    ("a.py", "import subprocess\nsubprocess.run(['python', 'a.py'])", "import os\nos.system('psql -l')"),
    ("a.sh", "# l'essai mysql\nls", "# l'essai\nmysql -u root\n# d'hier"),
    ("a.pyw", "print(1)", "import pyodbc"), ("a.txt", "Le chef doit approuver la commande.", "import pyodbc"),
    ("a.js", "console.log(1)", "require('fs').writeFileSync('projets/x/versions/0001.json', '')")])
def test_script_faux_refus_et_pendant_interdit(nom, permis, interdit):
    assert (hook({"file_path": nom, "content": permis}), hook({"file_path": nom, "content": interdit})) == (0, 2)


@pytest.mark.parametrize("cmd", [
    "[IO.File]::WriteAllText('projets/x/versions/0001.json', '')", "node -e \"fs.writeFileSync('projets/x/versions/0001.json','')\"",
    "perl -pi -e s/a/b/ projets/x/versions/0001.json", "tar -xf a.tar -C projets/x/versions", "tar xzf a.tgz -C projets/x/versions",
    "Expand-Archive a.zip projets/x/versions", "python .sddm/moteur/approuver.py x --adopter", "python .sddm/moteur/appr*.py x --adopter",
    "python -c \"from moteur import authenticite; authenticite.inscrire(p)\""])
def test_autres_ecritures_refusees(cmd):
    assert hook({"command": cmd}) == 2


def test_cellule_de_notebook_examinee():
    assert hook({"notebook_path": "a.ipynb", "new_source": "import pyodbc"}) == 2
    assert hook({"notebook_path": "a.ipynb", "new_source": "print(1)"}) == 0


# Mots de passe : l'ancien emplacement, dans le projet, et le nouveau, dans le dossier personnel. Dossiers d'essai, jamais les vrais.
@pytest.fixture
def garde(tmp_path, monkeypatch):
    """Le hook dans un faux projet, avec un faux dossier personnel. `garde(outil, **entree)` rend la raison du refus."""
    maison, racine = tmp_path / "maison" / "awa", tmp_path / "app"
    for d in (maison / ".sddm", maison / "Documents", racine / ".sddm", racine / "tests"):
        d.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: maison)
    s = importlib.util.spec_from_file_location("proteger", RACINE / ".sddm/hooks/proteger.py")
    h = importlib.util.module_from_spec(s)
    s.loader.exec_module(h)
    monkeypatch.setattr(h, "RACINE", racine)

    def agir(outil, **entree):
        return h.refus_commande(entree["command"], racine) if outil == "Bash" else h.refus_lecture(outil, entree, racine)
    agir.racine, agir.maison = racine, maison
    return agir


BALAIENT = ["grep -rn Password .", "grep -r Password", "grep -rn Password *", "rg -i password", "rg password ./", "findstr /s /i password *.*", "findstr /si password *",
            "Select-String -Path * -Pattern Password", "Get-ChildItem -Recurse | Select-String Password", "Get-ChildItem -Recurse | Get-Content", "ls | xargs cat",
            "find . -type f -exec cat {} +", "cat c*", "cat co*", "type c*.e*", "cat *local*", "cat *", "cd tests; grep -rn x ..", "for f in *; do cat $f; done"]


@pytest.mark.parametrize("cmd", BALAIENT)
def test_recherche_large_refusee_si_l_ancien_fichier_existe(garde, cmd):
    assert garde("Bash", command=cmd) is None, "sans ce fichier, chercher partout est ordinaire"
    (garde.racine / "connexions.local.env").write_text("a = b", encoding="utf-8")
    assert garde("Bash", command=cmd)


@pytest.mark.parametrize("cmd", [
    "grep -rn def .sddm/", "grep -rn Password tests/", "grep -rn --include=*.py Password .", "rg -t py password", "rg password .sddm tests", "rg -g '*.md' password",
    "cd tests && grep -rn x .", "cat README.md | grep c.*", "git status | rg password", "grep -n 'c.*' README.md", "ls *", "ls -la", "find . -name '*.py' -exec grep x {} +",
    "Get-ChildItem -Recurse -Filter *.py | Select-String Password", "Select-String -Path .sddm/*.md -Pattern x", "findstr /s x tests\\*.py", "cat *.md", "cat tests/*",
    "cat connexions.exemple.env", "python .sddm/reverse/reverse_base.py connexions"])
def test_recherche_ordinaire_permise(garde, cmd):
    (garde.racine / "connexions.local.env").write_text("a = b", encoding="utf-8")
    assert garde("Bash", command=cmd) is None


@pytest.mark.parametrize("cmd", [
    "cat ~/.sddm/connexions.env", "cat ~/.sddm/cle*", "cat ~/.sddm/*", "ls ~/.sddm", "cat $HOME/.sddm/connexions.env", "cat ${HOME}/.sddm/c*", "type %USERPROFILE%\\.sddm\\cle-validation",
    "Get-Content $env:USERPROFILE\\.sddm\\connexions.env", "cd ~; cat .sddm/cle*", "cd ~/.sddm && cat *", "grep -r Password ~", "rg x $HOME", "cat ~/.s*/c*", "rm -rf ~/.sddm",
    "python -c \"from pathlib import Path; print((Path.home() / '.sddm' / 'x').read_text())\"", "echo {} > ~/.sddm/projets/a.json", "echo $SDD_DB_CONN"])
def test_dossier_prive_refuse(garde, cmd):
    assert garde("Bash", command=cmd)


def test_dossier_prive_par_son_chemin(garde):
    assert garde("Bash", command=f"cat {garde.maison.as_posix()}/.sddm/projets/a.json") and garde("Bash", command=f"grep -r x {garde.maison.parent.as_posix()}")
    assert garde("Bash", command=f"grep -r x {garde.maison.as_posix()}/Documents") is None


def test_outils_de_lecture(garde):
    """Grep, Read, et leurs équivalents Gemini, qui nomme le chemin `absolute_path`."""
    assert garde("Grep", pattern="Password") is None
    ancien = garde.racine / "connexions.local.env"
    ancien.write_text("a = b", encoding="utf-8")
    for outil in ("Grep", "search_file_content", "grep_search"):
        assert garde(outil, pattern="Password") and garde(outil, pattern="Password", path=str(garde.racine))
        assert garde(outil, pattern="x", path=str(ancien)) and garde(outil, pattern="x", path=str(garde.maison / ".sddm"))
        assert garde(outil, pattern="x", path=".sddm") is None and garde(outil, pattern="x", path="tests") is None
    assert garde("Grep", pattern="x", glob="*.py") is None and garde("Grep", pattern="x", type="py") is None
    assert garde("Grep", pattern="x", glob="*.env") and garde("Grep", pattern="x", glob="c*")
    for cle in ("file_path", "absolute_path"):
        assert garde("read_file", **{cle: str(ancien)}) and garde("read_file", **{cle: str(garde.maison / ".sddm" / "connexions.env")})
        assert garde("read_file", **{cle: str(garde.racine / ".sddm" / "entrypoint.md")}) is None
    assert garde("read_many_files", paths=["connexions.local.env"]) and garde("read_many_files", include=["**/*"])
    assert garde("read_many_files", paths=["tests/a.py"]) is None


def test_lecture_et_ecriture_ne_se_confondent_pas():
    """read_file sur .sddm/, .sys/ ou sortie/ est permis ; write_file, avec les deux noms de chemin, reste refusé."""
    for f in (".sddm/entrypoint.md", "projets/x/.sys/db-context.json", "projets/x/sortie/schema.sql"):
        for cle in ("file_path", "absolute_path"):
            e = {cle: str(RACINE / f), "content": "x"}
            assert hook(json.dumps({"tool_name": "read_file", "tool_input": e})) == 0
            assert hook(json.dumps({"tool_name": "write_file", "tool_input": e})) == 2


def test_reglages_couvrent_lecture_et_recherche():
    claude, gemini = (json.loads(bootstrap.fichiers(h)[f".{h}/settings.json"]) for h in ("claude", "gemini"))
    assert {"Read", "Grep"} <= set(claude["hooks"]["PreToolUse"][0]["matcher"].split("|"))
    assert claude["permissions"]["deny"] == ["Read(./connexions.local.env)", "Read(~/.sddm/**)"]
    assert {"read_file", "read_many_files", "search_file_content"} <= set(gemini["hooks"]["BeforeTool"][0]["matcher"].split("|"))


def test_hook_mode_developpement():
    assert hook({"file_path": ".sddm/x"}, SDDM_DEV="1") == 0


def test_relecteur_et_schema_ont_les_memes_natures():
    """Une nature citée par l'agent mais refusée par le schéma bloquerait la relecture, et l'inverse serait oublié."""
    texte = (RACINE / ".sddm/agents/relecteur.md").read_text(encoding="utf-8")
    schema = json.loads((RACINE / ".sddm/schemas/relecture.schema.json").read_text(encoding="utf-8"))
    natures = schema["properties"]["remarques"]["items"]["properties"]["nature"]["enum"]
    assert re.search(r'"nature": "([\w|]+)"', texte)[1].split("|") == natures and "homonyme" in natures
    assert all(f"**{n}" in texte for n in natures)


# --- format des skills, agents et commandes ------------------------------------------------------
DESCRIPTION_MAX = 1024      # limite du format des skills, commune aux trois harness


def defauts_de_format(source: Path) -> list[str]:
    """En-tête, nom, description et liens relatifs de chaque fichier donné à un harness."""
    pb = []
    fichiers = [(f, f.parent.name) for f in sorted(source.glob("skills/*/SKILL.md"))]
    fichiers += [(f, f.stem) for f in sorted(source.glob("agents/*.md"))] + [(f, None) for f in sorted(source.glob("commands/*.md"))]
    pb += [f"skills/{d.name} : SKILL.md manquant" for d in sorted((source / "skills").iterdir())
           if d.is_dir() and not (d / "SKILL.md").is_file()]
    for f, nom in fichiers:
        ici = f.relative_to(source).as_posix()
        try:
            champs, _ = bootstrap.decouper(f.read_text(encoding="utf-8"))
        except (SystemExit, ValueError) as exc:
            pb.append(f"{ici} : en-tête illisible ({exc})")
            continue
        if nom is not None and champs.get("name") != nom:
            pb.append(f"{ici} : le nom « {champs.get('name')} » n'est pas celui du fichier ou du dossier, « {nom} »")
        if nom is not None and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", nom):
            pb.append(f"{ici} : nom en minuscules, chiffres et tirets attendu")
        n = len(champs.get("description", "").strip())
        if not 1 <= n <= DESCRIPTION_MAX:
            pb.append(f"{ici} : description de {n} caractères, de 1 à {DESCRIPTION_MAX} attendus")
    for f in sorted(source.glob("**/*.md")):
        if source / "pilotes" in f.parents:
            continue
        for cible in re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", f.read_text(encoding="utf-8")):
            if not re.match(r"[a-z]+:|#", cible) and not (f.parent / cible.split("#")[0]).exists():
                pb.append(f"{f.relative_to(source).as_posix()} : lien cassé vers {cible}")
    return pb


def test_format_des_skills():
    assert defauts_de_format(RACINE / ".sddm") == []


@pytest.mark.parametrize("casse, attendu", [
    (lambda t: t.replace("name: cadrer", "name: cadrage"), "n'est pas celui"),
    (lambda t: re.sub("description: .*", "description: " + "x" * 1025, t), "1025 caractères"),
    (lambda t: re.sub("description: .*\n", "", t), "description de 0"),
    (lambda t: t + "\nLis [la suite](absent.md#debut).\n", "lien cassé vers absent.md"),
    (lambda t: t.replace("---\n", "", 1), "en-tête illisible"),
    (lambda t: None, "SKILL.md manquant")])
def test_format_faux_signale(tmp_path, casse, attendu):
    f = tmp_path / "skills" / "cadrer" / "SKILL.md"
    f.parent.mkdir(parents=True)
    bon = (RACINE / ".sddm/skills/cadrer/SKILL.md").read_text(encoding="utf-8")
    f.write_text(bon, encoding="utf-8")
    assert defauts_de_format(tmp_path) == []
    if (texte := casse(bon)) is None:
        f.unlink()
    else:
        f.write_text(texte, encoding="utf-8")
    assert any(attendu in x for x in defauts_de_format(tmp_path))
