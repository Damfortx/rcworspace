p="/tmp/rcworkshop-scratch/balsa/balsa_spec.md"; t=open(p).read()
def r(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:60]); t=t.replace(a,b)
r("x = x_larguero ± (tw/2 + 1 + d/2)    y a ≥ 3 mm del hueco del servo y de cualquier otro agujero",
  "x = x_larguero ± (max(tw, wc)/2 + 1,5 + d/2)    por fuera de las tapas, no sólo del alma; y a ≥ 3 mm del hueco del servo y de otros agujeros")
r("Fórmula del tamaño sugerido: `span · 11 / H0`, hacia arriba de 50 en 50, donde `H0` = alto interior del perfil en el larguero de la raíz; nunca menos de 800 ni más de 1600.",
  "Tamaño sugerido: `span · (11 + 2e) / (T0 − 0,35·(T0 − T1))`, hacia arriba de 50 en 50, entre 800 y 1600; `T0` y `T1` = espesor exterior del perfil en el larguero, en la raíz y en la última costilla. (Con la raíz sola se quedaba corto: un `glider` de 90 cm pide 145, no 130.) Se vuelve a pasar `support` al resultado antes de ofrecerlo.")
r("con 5°: se ignora.","con 5°: se ignora. `s = y / cos γ`.")
r("`birch` 3; dos capas si W > 1,0; tres si W > 2,0.","`birch` 3; dos capas si W > 1,0.")
r("una pieza por hueco, ≤ 94 mm de largo en X;","una pieza por hueco; su largo en X no pasa del ancho útil de la tabla (94 mm en tabla de 100, 69 en la de 75);")
r("acrobático = categoría o tipo sport/aero3d → n = 10 g; resto n = 6 g.","acrobático = assist.type del diseño crudo en {sport, aero3d, pylon} → n = 10 g; resto n = 6 g.")
r("Tramo de tabla: `n = ceil(largo / cama)`, tramos iguales de `largo/n`.","Tramo de tabla: `n = ceil(largo / cama)`, tramos iguales de `largo/n`. En contrachapado, la misma cuenta en los dos sentidos.")
r("- Aprovechamiento mínimo [D]","- Aprovechamiento mínimo buscado [D]")
open(p,"w").write(t)
