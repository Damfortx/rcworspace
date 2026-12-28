p="/tmp/rcworkshop-scratch/balsa/balsa_spec.md"; t=open(p).read()
def r(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:80]); t=t.replace(a,b)
a=t.index("Tamaño sugerido: `span"); b=t.index("- Forma: «Este avión tiene dos alas")
t=t[:a]+'''Tamaño sugerido [R]: **se busca, no se calcula con una fórmula**: `support()` sobre el mismo diseño escalado (medidas ∝ envergadura, peso ∝ su cuadrado), de 50 en 50 mm entre 800 y 1600, empezando por el más cercano al actual; se ofrece el primero que pasa, y se vuelve a comprobar cuando la página ya ha rehecho el diseño a ese tamaño. Si no pasa ninguno, sin botón. La fórmula anterior ofrecía tamaños que no salían: 145 cm en `glider` con brazo corto, o 160, donde el alma fina no llega. Barrido (`rev_barrido.py`, diseño normal escalado): `trainer`, `trainer_low`, `stol` y `bush`, 80 a 160 cm; `sport`, 80 a 145 (más grande pide varilla de más de 8); `motoglider`, 125 a 160; **`glider`, sólo 145 a 155**. El mensaje dice «Desde X cm sí» si hay que crecer y «Hasta X cm sí» si hay que encoger.
'''+t[b:]
r("a ≥ 40 mm    y    1,5·F / (9·h_alma) ≤ 5 N/mm²     (9 = alma 3 + dos refuerzos de 3)",
  "a ≥ 40 mm    y    1,5·F / (9·h_alma) ≤ 5 N/mm²     (9 = alma 3 + dos refuerzos de 3)\n             con los refuerzos `web_pack` de abedul en vez de chopo:   a ≥ 35 mm   y   ≤ 6 N/mm²   (sólo si con chopo no llega)")
r("la varilla sólo cruzaba R0 y R1: más allá colgaba en el aire. Toda la fuerza del ala (Mr de 5.700 a 41.000 N·mm) pasaba por 20–60 mm de brazo y por la mitad de alma que queda en cada ranura: de 11 a 29 N/mm² en contrachapado de chopo, que rompe hacia 5–8.",
  "la varilla sólo cruzaba R0 y R1 (en todos menos `motoglider`): más allá colgaba en el aire. Toda la fuerza del ala (Mr de 5.700 a 41.000 N·mm) pasaba por un brazo de 31 a 75 mm, con R0 pegada sólo a tope, y por la mitad de alma que queda en cada ranura: **aun con el brazo nuevo**, sin refuerzos serían de 11 a 29 N/mm² en contrachapado de chopo, que rompe hacia 5–8 (valor típico, no ensayado).")
r("no atravesaba F2 en cuatro de los 14 casos","no atravesaba F2 en cinco de los 14 casos")
r("proto_sup.py`, y los de la revisión: `rev_num.py`, `rev_final.py` (unión, lengüeta, bisagras),","proto_sup.py`, y los de la revisión: `rev_num.py`, `rev_final.py` (unión, lengüeta, bisagras), `rev_barrido.py` (tamaños),")
r("| Así de pequeño, la madera queda demasiado fina. Desde {} cm sí. | At this size the wood gets too thin. From {} cm up it works. |",
  "| Así de pequeño, la madera queda demasiado fina. Desde {} cm sí. | At this size the wood gets too thin. From {} cm up it works. |\n| Así de grande, la estructura no aguanta. Hasta {} cm sí. | At this size the frame isn't strong enough. Up to {} cm it works. |\n| En balsa el morro va {} cm más corto, para que equilibre sin añadir peso. | In balsa the nose is {} cm shorter, so it balances without extra weight. |\n| Sin tren: aterriza en hierba. | No landing gear: land on grass. |")
r("pero la unión del ala de abajo pasa un poco el límite (5,2 de 5 N/mm²)","pero la unión del ala de abajo sólo pasa con refuerzos de abedul (5,2 N/mm²)")
open(p,"w").write(t)
