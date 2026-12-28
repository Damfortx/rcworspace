p="/tmp/rcworkshop-scratch/balsa/balsa_spec.md"; t=open(p).read()
def r(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:60]); t=t.replace(a,b)
r("alcance por lado  = min(0,075·b, (H0 − d − 1)/tan γ)                 y ≥ la posición de R1 + 3 mm; si no llega → support ok:false",
  "alcance por lado  = min(0,075·b, (Hv − d − 1)/tan γ)                 y ≥ la posición de R1 + 3 mm; si no llega → support ok:false\nHv = alto interior (dentro de la chapa) más pequeño en todo el recorrido, medido en la X de CADA varilla, no en la del larguero")
r("en `glider` (5° y perfil del 9 %), 93 mm por lado. Con una sola varilla de 0,075·b en `glider` **no cabía**: por eso son dos y el alcance se recorta.",
  "con ellas R1 queda siempre dentro del alcance en los 14 casos. En `glider` (5° y perfil del 9 %) el alcance se queda en unos 79 mm por lado: con 0,075·b (112 mm), o midiendo el alto sólo en el larguero (93 mm), **no cabía**.")
r("entre 800 y 1600; `T0`","entre 800 y 1600 (si el avión es demasiado grande se ofrece 1600); `T0`")
r("un `glider` de 90 cm pide 145, no 130.) Se vuelve","un `glider` de 90 cm pide 145, no 130; `motoglider`, 125; los demás, 80 [P].) Se vuelve")
r("Guiones en `scratchpad/balsa/`: `proto_ala.py`, `proto2.py`, `proto_cuerpo.py`, `proto_encaje.py`.","Guiones en `/tmp/rcworkshop-scratch/balsa/`: `proto_ala.py`, `proto2.py`, `proto_cuerpo.py`, `proto_encaje.py`, `proto_sup.py`.")
r("también `scratchpad/laser/laserfmt.py`","también `laserfmt.py` y `t.py` de `/tmp/rcworkshop-scratch/laser/`")
open(p,"w").write(t)
