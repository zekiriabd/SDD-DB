"""Joué dans une copie d'un essai SDD-DB, avec le moteur de cette copie : calcule ce que l'outil montrerait, ou réunit le script. Rien n'est validé ni livré.

    python outil_c.py montre <copie> <projet>      tables, et ce que l'étape de validation afficherait avant l'accord
    python outil_c.py part <copie> <projet>        la consigne de la casquette dba
    python outil_c.py assembler <copie> <projet>   {script, refuses, ecarts}
"""
import json
import sys
from pathlib import Path

action, copie, nom = sys.argv[1], Path(sys.argv[2]).resolve(), sys.argv[3]
sys.path.insert(0, str(copie / ".sddm"))
sys.stdout.reconfigure(encoding="utf-8")

from moteur import controles, hypotheses, lectures, neutre, relecture, remise, sens, suppositions  # noqa: E402
from moteur.commun import charger  # noqa: E402

projet = copie / "projets" / nom
if action in ("montre", "part") and (pb := neutre.calculer(projet)):
    print(json.dumps({"problemes": pb}, ensure_ascii=False))
    sys.exit(1)
if action == "montre":
    mpd = neutre.schema(projet)
    # Les mêmes listes que projet._presenter, qui demande d'abord l'accord sur les hypothèses.
    avertissements = (lectures.avertissements(projet) + controles.avertissements(projet) + suppositions.rien_releve(projet) + sens.choix_discrets(projet) + relecture.ecartees(projet)
                      + hypotheses.alertes_ecartees((charger(projet, "questions") or {"questions": []})["questions"]) + mpd["avertissements"])
    print(json.dumps({"tables": neutre.texte(mpd), "laisse_a_l_application": mpd["hors_base"], "avertissements": avertissements}, ensure_ascii=False))
elif action == "part":
    print(json.dumps({"schema": neutre.texte(neutre.schema(projet)), **remise.part_agent(projet, "postgresql")}, ensure_ascii=False))
else:
    a = remise.assembler(projet, "postgresql")
    refuses = remise.dangers("postgresql", a)
    print(json.dumps({"script": "\n".join(a["textes"].values()), "ajout": a["ajout"], "refuses": refuses, "ecarts": [] if refuses else remise.ecarts("postgresql", a)[0]}, ensure_ascii=False))
