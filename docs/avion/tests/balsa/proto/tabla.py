import sys, os, json, glob
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..'))
sys.dont_write_bytecode=True; sys.path.insert(0,R); os.chdir(R)
from mech3d import aircraft as ac, aircraft_fw as fw
T={t["id"]:t for t in (lambda j: j if isinstance(j,list) else j["types"])(json.load(open("app/static/plane/data/types.json")))}
for f in sorted(glob.glob("docs/avion/tests/designs/*.json")):
    typ=os.path.basename(f)[:-5]; d=ac.normalize_design(json.load(open(f))["designs"]["def"]); w=d["wing"]
    t=T.get(typ,{}); st=ac.flight_stats(d)
    a=ac.get_airfoil(w["airfoil"]); th=float((a["zu"]-a["zl"]).max())
    if fw.is_fw(d): print(typ,"FW",w["span"],w["root_chord"],w["airfoil"],round(th,3)); continue
    surfs=ac.surfaces(d); F=ac.make_fus(d)
    print(typ,t.get("span",{}).get("def"),"b%d cr%d ct%d %s dih%s tw%s tip=%s br%d t%.2f"%(w["span"],w["root_chord"],w["tip_chord"],w.get("shape"),w["dihedral"],w.get("twist"),w.get("tip"),len(surfs["wing"].breaks),th),
      "alas",[k for k in surfs if k.startswith("wing")],d["wing"].get("mount"),"cola",(d.get("tail") or {}).get("type"),"L%d W%d H%d %s"%(F.Ln if F else 0,F.W if F else 0,F.H if F else 0,(d["fuselage"].get("kind"))) ,(d.get("engines") or {}).get("layout"),(d.get("gear") or {}).get("kind"),"viga" if (d.get("boom") or {}).get("on") or (d.get("booms") or {}).get("on") else "", "AUW",round(st.get("mass_g") or st.get("auw_g") or 0), "wz%.0f"%(w["z"]), "round",d["fuselage"].get("round"))
print(list(st)[:60])
print(json.dumps(T["trainer"],ensure_ascii=False)[:1500])
