"""Los servos de «Servos y mandos» para esos diseños (unos 75 s con 2 procesos): python auto.py RAIZ disenos.json auto.json"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
R, D, O = map(os.path.abspath, sys.argv[1:4]); sys.path.insert(0, R)
def uno(a):
    from mech3d import radio_links as rl
    c = rl.auto_response(a[1], a[2])["check"]; f = lambda q: json.loads(json.dumps(q, default=lambda x: None))
    return a[0], a[2], {"servos": f(c["servos"]), "links": f([{x: l.get(x) for x in ("id", "servo", "control", "ok", "rod", "geo", "len")} for l in c["links"]]), "masses": f(c["masses"])}
if __name__ == "__main__":
    T = {}
    with ProcessPoolExecutor(2) as ex:
        for i, k, r in ex.map(uno, [(o["id"], o["d"], k) for o in json.load(open(D)) for k in ("print3d", "foamboard")]): T.setdefault(i, {})[k] = r
    json.dump(T, open(O, "w"))
