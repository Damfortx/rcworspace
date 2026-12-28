"""Prototipo 4: el encaje en peine de verdad. Costilla y alma como polígonos + huecos en 3D: se comprueba que cada ranura coincide con la otra pieza."""
import sys, os, json, math, time
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..')); Q="/tmp/rcworkshop-scratch"
sys.dont_write_bytecode=True; sys.path[:0]=[R,Q+"/balsa",Q+"/laser"]; os.chdir(R)
import proto2 as p, numpy as np
from laserfmt import crosses, offset, area as sarea
from mech3d import aircraft as ac
tot=0; worst=0; bad=[]
t0=time.time()
for typ in ("trainer","trainer_low","sport","stol","glider","motoglider","bush"):
    r,P=p.wing(typ,"def")
    for i,q in enumerate(P):
        q=q[np.hypot(*(q-np.roll(q,1,0)).T)>.02]
        c=crosses(q); o=offset(q,.075); c2=crosses(o); tot+=1
        g=abs(sarea(o))-abs(sarea(q)); per=np.hypot(*(q-np.roll(q,1,0)).T).sum()*.075
        if c or c2 or abs(g-per)>.03*per+.2: bad.append((typ,i,c,c2,round(g-per,2)))
print("costillas",tot,"cruces/área mal:",bad[:12],len(bad),"%.2fs"%(time.time()-t0))
