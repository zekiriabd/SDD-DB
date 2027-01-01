"""Génère et teste la référence pour les bases données en argument."""
import json,pathlib,sys,time
sys.stdout.reconfigure(encoding="utf-8")
ICI=pathlib.Path(__file__).resolve().parent; sys.path.insert(0,str(ICI.parents[3]/".sddm"))
from moteur import generation
P=ICI/"projet-essai"; f=P/"modele"/"decisions.json"
for m in sys.argv[1:]:
    d=json.loads(f.read_text(encoding="utf-8")); d["moteur"]["nom"]=m; f.write_text(json.dumps(d,ensure_ascii=False,indent=1),encoding="utf-8")
    t=time.time(); r=generation.generer(P); print(m,r["verdict"],r["cas_joues"],"cas",round(time.time()-t,1),"s",r["raison"] or "",*r["problemes"][:8],sep=" | ")
