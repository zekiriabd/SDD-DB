"""Écrit le MCD de référence validé (mcd-reference.md) aux formats de l'outil. À ne jamais montrer à son IA."""
import json, pathlib, shutil, sys
sys.stdout.reconfigure(encoding="utf-8")
ICI=pathlib.Path(__file__).resolve().parent; OUTIL=ICI.parents[3]
sys.path.insert(0,str(OUTIL/".sddm")); from moteur import controles, commun
X=ICI/"modele"
def w(n,d): (X/f"{n}.json").write_text(json.dumps(d,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n")
def rg(*n): return [{"type":"regle","ref":f"RG-{i:03}"} for i in n]
def q(*n): return [{"type":"question","ref":f"Q-{i:03}"} for i in n]
enonces=[l.split(". ",1)[1] for l in (OUTIL/"tests/commandes/entrees/regles/regles.md").read_text(encoding="utf-8").splitlines() if l.startswith("- RG")]
dest={1:["not_null","unique"],2:["cle_etrangere","not_null"],3:["cle_etrangere","check","application"],4:["not_null","unique"],5:["check"],6:["trigger"],7:["check"],8:["application"],9:["unique","application"],10:["trigger"],11:["check"],12:["cle_etrangere","application"]}
expl={3:"« au moins une ligne » est contrôlé à la validation de la commande (D16)",8:"réservation, libération et sortie du stock dans la même transaction que le changement de statut (D8, D9, D18)",9:"création de la facture en brouillon à la validation, suppression si la commande est annulée avant (D17)",12:"archivage si le client a des commandes, puis refus de nouvelles commandes (D3, D20)"}
w("regles",{"regles":[{"id":f"RG-{i:03}","enonce":e,"compris":"Référence validée : "+e,"destination":dest[i],**({"explication":expl[i]} if i in expl else {}),"sources":[{"type":"source","ref":"SRC-001","citation":e}]} for i,e in enumerate(enonces,1)]})
def a(i,nom,c,t,src,ob=True,df=None,lg=None,p=None,e=None,fig=False,perso=False): return {"id":f"ATT-{i:03}","nom":nom,"definition":nom,"concept":f"CPT-{c:03}","type":t,"longueur":lg,"precision":p,"echelle":e,"obligatoire":ob,"defaut":df,"calculee":False,"figee":fig,"donnee_personnelle":perso,"sources":src}
adr=lambda d,c,f,src:[a(d+k,n,c,"texte",src,ob=not f,lg=l,fig=f,perso=True) for k,(n,l) in enumerate([(f"rue{'_figee' if f else ''}",200),(f"code_postal{'_fige' if f else ''}",20),(f"ville{'_figee' if f else ''}",100),(f"pays{'_fige' if f else ''}",60)])]
w("dictionnaire",{"concepts":[{"id":f"CPT-{i:03}","nom":n,"definition":n,"synonymes":s,"sources":r} for i,(n,s,r) in enumerate([("client",["tiers","compte"],rg(1)+q(4)),("commande",[],rg(2)),("produit",[],rg(4)),("facture",[],rg(9))],1)]+[{"id":"CPT-005","nom":"ligne de commande","definition":"produit commandé et sa quantité","synonymes":["ligne"],"sources":rg(3)+[{"type":"source","ref":"SRC-002","citation":"Bon de commande"}]}],
"donnees":[a(1,"numero_client",1,"texte",rg(1),lg=20),a(2,"nom",1,"texte",rg(1),lg=150,perso=True),a(3,"email",1,"texte",rg(1),lg=254,perso=True),*adr(4,1,False,rg(1)),a(8,"archive_le",1,"date_heure",q(3),ob=False),
a(10,"numero_commande",2,"texte",q(13),lg=20),a(11,"date_commande",2,"date",q(13)),a(12,"statut",2,"texte",rg(5),df="brouillon",lg=20),a(13,"taux_remise",2,"decimal",rg(11)+q(1,2),df=0,p=5,e=2),
a(20,"reference",3,"texte",rg(4),lg=30),a(21,"libelle",3,"texte",rg(4),lg=200),a(22,"prix_ht",3,"decimal",rg(4),p=12,e=2),a(23,"taux_tva",3,"decimal",rg(4),p=5,e=2),a(24,"stock_physique",3,"entier",rg(7),df=0),a(25,"stock_reserve",3,"entier",rg(8),df=0),
a(30,"numero_facture",4,"texte",q(17),ob=False,lg=20),a(31,"date_facture",4,"date",q(17),ob=False),a(32,"statut",4,"texte",q(17),df="brouillon",lg=20),a(33,"nom_client_fige",4,"texte",q(5),ob=False,lg=150,fig=True,perso=True),*adr(34,4,True,q(5)),
a(38,"total_ht",4,"decimal",q(12),ob=False,p=14,e=2,fig=True),a(39,"total_tva",4,"decimal",q(12),ob=False,p=14,e=2,fig=True),a(40,"total_ttc",4,"decimal",q(12),ob=False,p=14,e=2,fig=True),
a(50,"quantite",5,"entier",rg(3)),a(51,"libelle_fige",5,"texte",q(5),ob=False,lg=200,fig=True),a(52,"prix_ht_fige",5,"decimal",q(5),ob=False,p=12,e=2,fig=True),a(53,"taux_tva_fige",5,"decimal",q(5),ob=False,p=5,e=2,fig=True)],"ignores":[]})
suj={1:"contradiction",2:"calcul",3:"suppression",4:"synonymes",5:"historisation",6:"cardinalite",7:"perimetre",8:"cycle_de_vie",9:"acces_simultanes",10:"cycle_de_vie",11:"cycle_de_vie",12:"calcul",13:"identification",14:"cardinalite",15:"identification",16:"cardinalite",17:"cycle_de_vie",18:"calcul",19:"historisation",20:"suppression"}
D=[l.split("|") for l in (ICI/"mcd-reference.md").read_text(encoding="utf-8").splitlines() if l.startswith("| D") and l[3].isdigit()]
def qu(i,serie,s,t,r): return {"id":f"Q-{i:03}","serie":serie,"sujet":s,"question":t,"bloquante":s=="contradiction","statut":"repondue","reponse":r,"auteur":"référence","date":"2026-12-28"}
qs=[qu(i,"metier",suj[i],d[2].strip(),d[3].strip()) for i,d in enumerate(D,1)]; assert len(qs)==20
NA="cas pilote fictif, hors du sujet mesuré"
qs+=[{"id":f"Q-{i:03}","serie":"metier","sujet":s,"question":s,"bloquante":False,"statut":"non_applicable","justification":NA} for i,s in enumerate(("droits","donnees_personnelles","formats"),21)]
qs+=[qu(i,"technique",s,s,r) for i,(s,r) in enumerate([("cle_primaire","BIGINT auto"),("nommage","snake_case"),("transactions","validation et réservation du stock"),("tracabilite","aucune"),("volumes","faibles"),("moteur","à chaque essai"),("version","courante"),("exports","tous")],50)]
w("questions",{"questions":qs}); w("relecture",{"remarques":[]})
A=lambda *n:[f"ATT-{i:03}" for i in n]
def E(i,n,nat,ids,atts,s): return {"id":f"ENT-{i:03}","nom":n,"definition":n.lower(),"identifiant":{"nature":nat,"attributs":ids},"attributs":atts,"sources":s}
P=lambda e,mi,ma:{"entite":f"ENT-{e:03}","min":mi,"max":ma}
C=lambda i,t,j,**k:{"id":f"CTR-{i:03}","type":t,"justifie_par":j,**k}
FIN=["validée","expédiée","annulée"]
w("mcd",{"entites":[E(1,"CLIENT","metier",A(1),A(*range(1,9)),rg(1)),E(2,"COMMANDE","metier",A(10),A(10,11,12,13),rg(2)),E(3,"PRODUIT","metier",A(20),A(*range(20,26)),rg(4)),E(4,"FACTURE","technique",[],A(*range(30,41)),rg(9)+q(17))],
"associations":[{"id":"REL-001","nom":"PASSER","pattes":[P(1,0,"n"),P(2,1,"1")],"attributs":[],"phrases":["Une commande appartient à un seul client.","Un client peut n'avoir aucune commande."],"sources":rg(2)},
{"id":"REL-002","nom":"CONTENIR","pattes":[P(2,1,"n"),P(3,0,"n")],"attributs":A(50,51,52,53),"phrases":["Une commande contient au moins un produit dès sa validation.","Un produit peut n'être dans aucune commande."],"sources":rg(3)+q(14,16)},
{"id":"REL-003","nom":"FACTURER","pattes":[P(2,0,"1"),P(4,1,"1")],"attributs":[],"phrases":["Une commande a au plus une facture.","Une facture concerne une seule commande."],"sources":rg(9)+q(6)}],
"contraintes":[C(1,"intervalle",["RG-011","Q-001"],attribut="ATT-013",min=0,max=20),C(2,"intervalle",["RG-003"],attribut="ATT-050",min=0,max=None,min_exclu=True),C(3,"intervalle",["RG-007"],attribut="ATT-025",min=0,max=None),C(4,"comparaison",["RG-007"],gauche="ATT-025",operateur="<=",droite="ATT-024"),
C(5,"transitions",["RG-005","RG-006","Q-010","Q-011"],attribut="ATT-012",initiales=["brouillon"],transitions=[["brouillon","validée"],["brouillon","annulée"],["validée","expédiée"],["validée","annulée"]],interdit_si=[{"vers":"annulée","association":"REL-003","attribut":"ATT-032","valeurs":["validée"]}]),
C(6,"valeurs",["Q-017"],attribut="ATT-032",valeurs=["brouillon","validée"]),C(7,"unique",["Q-017"],attributs=A(30)),C(8,"verrou",["RG-010"],attribut="ATT-032",valeurs=["validée"],cible="ENT-004"),
C(9,"verrou",["Q-019"],attribut="ATT-012",valeurs=FIN,cible="ENT-002",sauf=A(12)),C(10,"verrou",["Q-019"],attribut="ATT-012",valeurs=FIN,cible="REL-002")]})
def ins(e,al,v): return {"inserer":e,"alias":al,"valeurs":v}
mod=lambda al,v:{"modifier":al,"valeurs":v}; sup=lambda al:{"supprimer":al}
cli=lambda al,n,**k:ins("ENT-001",al,{"ATT-001":n,"ATT-002":"Dupont","ATT-003":"a@exemple.test","ATT-004":"1 rue de l'Essai","ATT-005":"75000","ATT-006":"Paris","ATT-007":"France",**{x.replace("_","-"):y for x,y in k.items()}})
cde=lambda al,n,**k:ins("ENT-002",al,{"ATT-010":n,"ATT-011":"2026-01-15","REL-001":"c1",**{x.replace("_","-"):y for x,y in k.items()}})
pr=lambda al,r,**k:ins("ENT-003",al,{"ATT-020":r,"ATT-021":"Stylo","ATT-022":2.5,"ATT-023":20,"ATT-024":10,**{x.replace("_","-"):y for x,y in k.items()}})
lig=lambda al,c,p,n:ins("REL-002",al,{"ENT-002":c,"ENT-003":p,"ATT-050":n})
st=lambda s:mod("o1",{"ATT-012":s}); fac=ins("ENT-004","f1",{"REL-003":"o1"}); fv=mod("f1",{"ATT-032":"validée","ATT-030":"F1","ATT-038":10})
cas=[("Deux clients avec le même numéro",0,["RG-001"],[cli("c2","C1")]),("Un client sans email",0,["RG-001"],[cli("c2","C2",ATT_003=None)]),("Deux clients avec le même email",1,["Q-015"],[cli("c2","C2")]),
("Une commande sans client",0,["RG-002"],[cde("o2","O2",REL_001=None)]),("Une quantité nulle",0,["RG-003"],[lig("l2","o1","p2",0)]),("Le même produit deux fois dans une commande",0,["Q-014"],[lig("l2","o1","p1",1)]),("Un brouillon vide",1,["Q-016"],[cde("o2","O2")]),
("Deux produits avec la même référence",0,["RG-004"],[pr("p3","P1")]),("Un statut inconnu",0,["RG-005"],[st("perdue")]),("Une commande créée directement validée",0,["RG-005"],[cde("o2","O2",ATT_012="validée")]),
("Valider puis expédier",1,["Q-010"],[st("validée"),st("expédiée")]),("Expédier un brouillon",0,["Q-010"],[st("expédiée")]),("Annuler une commande expédiée",0,["RG-006"],[st("validée"),st("expédiée"),st("annulée")]),("Annuler une commande validée",1,["Q-010"],[st("validée"),st("annulée")]),
("Annuler une commande dont la facture est validée",0,["Q-011"],[st("validée"),fac,fv,st("annulée")]),("Un stock négatif",0,["RG-007"],[mod("p1",{"ATT-024":-1})]),("Réserver plus que le stock",0,["RG-007","Q-009"],[mod("p1",{"ATT-025":11})]),("Réserver tout le stock",1,["RG-008"],[mod("p1",{"ATT-025":10})]),
("Deux factures pour une commande",0,["RG-009","Q-006"],[st("validée"),fac,ins("ENT-004","f2",{"REL-003":"o1"})]),("Deux factures en brouillon sans numéro",1,["Q-017"],[fac,cde("o2","O2"),ins("ENT-004","f2",{"REL-003":"o2"})]),("Supprimer une facture en brouillon",1,["Q-017"],[fac,sup("f1")]),
("Modifier une facture validée",0,["RG-010"],[fac,fv,mod("f1",{"ATT-038":1})]),("Supprimer une facture validée",0,["RG-010"],[fac,fv,sup("f1")]),("Une remise de 20 %",1,["RG-011"],[mod("o1",{"ATT-013":20})]),("Une remise de 30 %",0,["RG-011","Q-001"],[mod("o1",{"ATT-013":30})]),
("Changer la remise d'une commande validée",0,["Q-019"],[st("validée"),mod("o1",{"ATT-013":5})]),("Ajouter une ligne à une commande validée",0,["Q-019"],[st("validée"),lig("l2","o1","p2",1)]),("Modifier une ligne d'une commande validée",0,["Q-019"],[st("validée"),mod("l1",{"ATT-050":9})]),
("Supprimer un client qui a des commandes",0,["Q-003"],[sup("c1")]),("Supprimer un client sans commande",1,["RG-012"],[cli("c2","C2"),sup("c2")]),("Archiver un client qui a des commandes",1,["Q-003"],[mod("c1",{"ATT-008":"2026-02-01 10:00:00"})]),("Changer le prix d'un produit déjà commandé",1,["Q-005"],[st("validée"),mod("p1",{"ATT-022":3})])]
w("exemples",{"preparation":[cli("c1","C1"),pr("p1","P1"),pr("p2","P2"),cde("o1","O1"),lig("l1","o1","p1",2)],"cas":[{"id":f"CAS-{i:03}","phrase":f"{p} : {'accepté' if ok else 'refusé'}","attendu":"accepte" if ok else "refuse","justifie_par":j,"etapes":e} for i,(p,ok,j,e) in enumerate(cas,1)]})
w("decisions",{"cle_primaire":{"strategie":"bigint_auto","exceptions":{}},"nommage":"snake_case","moteur":{"nom":"sqlserver","saisi":None,"version":None},"suppressions":[{"association":"REL-002","action":"cascade"}],"index":[],"exports":["html","drawio","dbml","mermaid","plantuml"],"choix_par_defaut":[]})
P_=ICI/"projet-essai"; shutil.copytree(OUTIL/"tests/commandes/entrees",P_/"entrees",dirs_exist_ok=True); shutil.copytree(X,P_/"modele",dirs_exist_ok=True)
src=[{"id":f"SRC-{i:03}",**f} for i,f in enumerate(sorted(controles.fichiers_entrees(P_),key=lambda f:f["nature"]!="regle"),1)]
c={"objectif":"gestion de commandes","hors_perimetre":"avoirs","methode":"merise","type_base":"relationnelle","moteur_evoque":None,"mode":"complet","anonymisation_confirmee":True,"sources":src}
for d in (X,P_/"modele"): (d/"cadrage.json").write_text(json.dumps(c,ensure_ascii=False,indent=1),encoding="utf-8")
for n,f in (("cadrage",controles.cadrage),("extraction",controles.extraction),("mcd",controles.mcd),("decisions",controles.decisions)): print(n,f(P_) or "ok")
