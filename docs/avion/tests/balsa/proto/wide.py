"""Piezas de los 36 tipos con foam_v3.build / _plans: numero de cuadernas, laterales, etc. y tiempos (sin OCC)."""
import sys, os, json, time, glob
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..'))
sys.dont_write_bytecode=True; sys.path.insert(0,R); os.chdir(R)
from app import browser as B
class Block:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split(".")[0] in ("scipy","PIL","fastapi","ezdxf"): raise ModuleNotFoundError(name, name=name)
sys.meta_path.insert(0, B._Finder); sys.meta_path.insert(0, Block); B.start()
from mech3d import aircraft as ac, foamboard as fb, foam_v3 as v3, aircraft_fw as fw
import collections, numpy as np

for typ in ("trainer_low","biplane","cargo","jet_edf","warbird"):
    raw=json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"]["def"]
    raw=dict(raw,build={"method":"foamboard"},foam={"thickness":3,"sheet":[100,1000],"paper":False,"material":"depron"})
    d,foam=fb.design_and_foam(raw); ctx=fb._ctx(); parts,tr,info=v3.build(d,foam,ctx)
    big=[(p.id,[round(float(x)) for x in (np.asarray(p.bbox()[1])-np.asarray(p.bbox()[0]))]) for p in parts if min(np.asarray(p.bbox()[1])-np.asarray(p.bbox()[0]))>90 and p.group in ("former","fuselage","htail","vtail","rib","hatch")]
    print(typ,"mas anchas de 90 mm:",big)
