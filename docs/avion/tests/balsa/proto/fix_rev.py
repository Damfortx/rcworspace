p="/tmp/rcworkshop-scratch/balsa/balsa_spec.md"; t=open(p).read()
def r(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:80]); t=t.replace(a,b)
r("`proto_encaje.py`, `proto_sup.py`. Son temporales","`proto_encaje.py`, `proto_sup.py`, y los de la revisión: `rev_num.py`, `rev_final.py` (unión, lengüeta, bisagras), `rev_cg.py` (peso y batería). Son temporales")
r("- Sin marca: regla que viene de los informes.","- **[R]** corregido en la revisión, con números. Si contradice a un prototipo, manda [R].\n- Sin marca: regla que viene de los informes.")
r("| Larguero | el alma mide ≥ 7 mm de alto en la raíz y sigue ≥ 7 mm hasta el 35 % de la semiala, como mínimo |",
  "| Larguero | el alma mide ≥ 7 mm de alto en la raíz y sigue ≥ 7 mm hasta el 35 % de la semiala, como mínimo |\n| Unión | las varillas caben y aguantan: las dos condiciones de §3.5 [R] |")
# estaciones
r("`sa − 2` y `sb + 2` a los lados del alerón, y `Le`","**`Rv` = donde acaban las varillas (§3.5)** [R], `sa − 2` y `sb + 2` a los lados del alerón, y `Le`")
r("se funden en una (gana la fija).","se funden en una (gana la fija; `R1` y `Rv` no se funden nunca con otra ni entre sí).")
# costilla
r("del frente al borde trasero de la tapa, y en los últimos 20 mm.","del frente al borde trasero de la tapa, y en los últimos 20 mm delante de su final si ahí el alto interior es ≥ 2,0 mm.")
r("Sin alerón: acaba donde el grosor interior baja a 2,0 mm.",
  "Sin alerón: acaba donde el grosor interior baja a 2,0 mm (de 15 a 29 mm antes del borde de salida [R]).\n  **Alas finas [R]:** en la bisagra del alerón, `glider` y `motoglider` sólo tienen de 3,0 a 1,8 mm interiores. Donde baje de 2,0, esa zona va **sin** `skin_te` ni encogida: la costilla llega entera al larguero trasero y la lámina apoya en él.")
r("- Material: `ply` 3 en R0, R1 y todas las que cruza la varilla;","- Material: `ply` 3 en R0, R1, Rv y todas las que cruza la varilla;")
r("prolongación rectangular de 12 mm de largo × 10 de alto que atraviesa el listón y entra en la cuaderna F2.",
  "prolongación rectangular de `le + 8` mm de largo × `min(10, alto del frente − 1)` de alto (mínimo 4), que atraviesa el listón y la cuaderna F2 y asoma 1 mm [R]. (Con 12 × 10 fijos no atravesaba F2 en cuatro de los 14 casos, y era más alta que la propia costilla en `glider`, `motoglider`, `stol`, `bush` y `trainer_low`: salen de 4,5 a 10 mm.)")
# alma
r("Al pegar R0 contra ese corte, las dos semialas forman solas el diedro.",
  "Al pegar R0 contra ese corte, las dos semialas forman solas el diedro. El alma empieza en la cara exterior de R0 (3 mm menos), no en Y = 0.\n- **Refuerzos `web_pack`** [R]: tiras de `ply` 3 pegadas a las **dos** caras del alma, una por bahía, de R0 a Rv, del alto del alma menos 0,2. El mismo extremo oblicuo en la raíz. Son lo que lleva la fuerza de la varilla al larguero (§3.5): no son opcionales.")
r("listón del borde de ataque → mitad de la tapa, de R1 a la última |","listón del borde de ataque → **borde trasero** de la tapa (si no, queda un escalón de `e` bajo la lámina). Arriba, de R0 a la última; abajo, de **Rv** a la última [R] |\n| `skin_d0_bot` | lo mismo, abajo, de R0 a Rv: se pega después de unir las semialas, porque tapa las varillas [R] |")
r("20 mm finales (sin alerón: hasta el borde de salida, 8 mm más allá de la costilla, donde se pegan arriba y abajo)",
  "20 mm delante del final de la costilla y, sin alerón, **hasta el borde de salida del diseño** [R]: la de abajo entera, lijada en cuña por dentro desde donde el perfil mide `2e`; la de arriba se pega encima. Con «8 mm más allá» el ala perdía de 7 a 21 mm de cuerda")
r("centro, de R0 a R1 (+ media costilla), de la chapa D al final |","centro, de R0 a R1 (+ media costilla), del borde trasero de la tapa al final |")
r("hacia arriba al medio mm; `Stick`","se compra el listón de balsa siguiente de 6, 8, 10, 12 o 15 mm (1/4, 3/8, 1/2, 5/8 in) en cada lado y se lija, o se pega de tiras de balsa sobrante [R]; `Stick`")
r("Punta `square` o `raked`: segunda costilla de balsa 3 por fuera.",
  "Punta `square` o `raked`: segunda costilla de balsa 3 por fuera.\n\n**Cunas `cradle`** [R]: 3 piezas de balsa 3 (R1, mitad y última costilla), con el extradós exterior del 8 al 65 % de cuerda y base plana en un mismo plano de `n`, a ≥ 15 mm del punto más alto. Al cortar los pies el ala todavía está abierta por abajo y no sujeta la torsión: sin cunas se cierra torcida y el avión alabea solo. El ala se apoya boca abajo en ellas mientras se pega la chapa de abajo. Sirven para las dos semialas dándoles la vuelta. No cuentan en el peso.")
# union
a=t.index("```\nd ≥ (32·Mr"); b=t.index("Dato para el plano y los pasos: «con una")
t=t[:a]+'''```
d ≥ (32·Mr / (2·π·600))^(1/3)  → siguiente de 3, 4, 5, 6, 8         (600 MPa: margen sobre catálogo)
Hv = alto interior (dentro de la chapa) más pequeño en todo el recorrido, medido en la X de CADA varilla, no en la del larguero
alcance por lado  l = min( (Hv − d − 1)/tan γ ,  max(0,075·b, R1 + 3 + max(50, 0,045·b)) )
Rv = costilla de ply con la cara exterior en l;   brazo a = l − 3 − R1
F = Mr / a                    fuerza de palanca entre R1 y Rv, por semiala
condiciones (si no → support ok:false):   a ≥ 40 mm    y    1,5·F / (9·h_alma) ≤ 5 N/mm²     (9 = alma 3 + dos refuerzos de 3)
agujero en la costilla de la estación s:  centro n = n0 − s·tan γ;  ancho d + 0,2;  alto d + 0,2 + t·tan γ (ojal)
n0 se elige para que la varilla quede a ≥ 0,5 mm de las dos caras interiores en todo su largo
x = x_larguero ± (max(tw/2 + 3,2 ; wc/2 + 1,5) + d/2)    por fuera del refuerzo y de la tapa; y a ≥ 3 mm del hueco del servo y de otros agujeros
```
**La varilla se pega con epoxi a lo largo del refuerzo**, no sólo en los agujeros. Con tapas de 8 o 10 mm queda un hueco de 1 a 2 mm entre las dos: lo llena una tira de balsa sobrante de 1, 1,5 o 2.

**Por qué cambió [R].** Con el alcance de antes (`0,075·b`) y las costillas a su paso normal, la varilla sólo cruzaba R0 y R1: más allá colgaba en el aire. Toda la fuerza del ala (Mr de 5.700 a 41.000 N·mm) pasaba por 20–60 mm de brazo y por la mitad de alma que queda en cada ranura: de 11 a 29 N/mm² en contrachapado de chopo, que rompe hacia 5–8. **El ala se partía por la raíz.** Con la costilla Rv, los refuerzos y el alcance nuevo:

| | alcance | brazo | F | esfuerzo en alma + refuerzos |
|---|---|---|---|---|
| `trainer` 1 m, Ø5 | 88 | 50 | 163 N | 1,8 |
| `sport` 1 m, Ø6 | 93 | 50 | 368 N | 3,2 |
| `glider` 1,5 m, Ø5 | 80 (tope: 5° y perfil del 9 %) | 43 | 293 N | **4,8**, el más justo |
| `motoglider` 1,3 m, Ø5 | 98 | 58 | 181 N | 2,9 |
| `bush` 1,2 m, Ø6 | 117 | 54 | 343 N | 4,3 |

Los 14 casos cumplen. Peso añadido, unos 5–15 g. Son cuentas, no ensayos.

'''+t[b:]
r("Si en esa bahía el perfil tiene < 14 mm interiores: se prueba hacia la raíz; si no hay, aviso «usa servos planos de ala de 8 mm».",
  "Si en esa bahía el perfil tiene < 14 mm interiores: se prueba hacia la raíz, sin salir del alerón; si no hay, la bahía más cercana con ≥ 8,5 mm, hueco 24 × 24 y aviso «usa servos planos de ala de 8 mm» [R] (`glider`: 9,4 mm como mucho; `motoglider`: 10,4; `bush` mínimo: 12,1; `trainer_low` mínimo: 13,6). Sin sitio tampoco para ése: `ok:false`.")
# cuerpo
r("**Extremos.** `X0 = 0` (cortafuegos).",'''**Morro [R].** `X0` = cortafuegos = 0, salvo que la batería no quepa donde hace falta para equilibrar. El morro del diseño está calculado para una cola **impresa**, que pesa mucho más (`sizing.js` lo alarga a propósito); con cola de balsa el avión queda pesado de morro. `balsa_mass.nose()` busca el primer `X0`, de 5 en 5 mm, con la batería dentro de su zona (§8), hasta `min(0,45·x_BA, x_BA − 0,6·c)`. Sale 0 en 8 de los 14 casos; `trainer_low` 5 (máximo 65), `stol` máximo 40, `bush` 35 / 95 / 120. Aviso `info`: «En balsa el morro va N cm más corto, para que equilibre sin añadir peso.» Motor, cortafuegos, bandeja y tapa salen de `X0`.

**Extremos.**''')
r("| `F2` | delante del ala (cara trasera en `x_BA − 1`), `ply` 3; agujero de la lengüeta 6,3 × 10,4 |","| `F2` | delante del ala (cara trasera en `x_BA − 1`), `ply` 3; agujero de la lengüeta 6,3 × (alto de la lengüeta + 0,4); y debajo (ala baja: encima), ventana de al menos la batería + 6 mm por lado, para que pase [R] |")
r("| `battery_tray` | `ply` 3 de F1 a F2, a 0,25·alto de la panza (mín. 10), con lengüetas y 2 pares de ranuras 3×20 para la correa |",
  "| `battery_tray` | `ply` 3 de F1 **hasta el 60 % de la cuerda del ala, pasando por F2** [R] (la batería va casi siempre bajo el borde de ataque, no en el morro). Ala alta: a 0,25·alto de la panza (mín. 10). Ala baja: 3 mm por encima del ala. Lengüetas y ranuras 3×20 para la correa cada 25 mm |")
r("| `servo_tray` | `ply` 3 bajo el ala; dos huecos","| `servo_tray` | `ply` 3 del 62 % de la cuerda a F3 [R] (sobre el ala si es baja), sin pisar la zona de la batería; dos huecos")
r("| `wing_plate` | `birch` 3 entre laterales bajo el 85 % de cuerda, con 2 tuercas de garra M4 en `y = ± yc/2`;","| `wing_plate` | `birch` 3 entre laterales, en el punto más atrasado ≤ 85 % de cuerda con ≥ 4 mm interiores [R] (`glider` 79 %, `motoglider` 77 %, `bush` mínimo 81 %: al 85 % la `clamp_plate` no cabía), con 2 tuercas de garra M4 en `y = ± yc/2` y tornillos de **nailon** (en un golpe rompe el tornillo, no el ala);")
r("| Tren | `ac` `body.gear_layout`;","| Cortafuegos, fijación [R] | triángulos de balsa de 10 mm en las 4 esquinas por detrás, epoxi y 2 palillos de 3 mm por lateral |\n| Sin tren | `trainer`, `sport`, `stol`, `glider` y `motoglider` aterrizan de panza: cinta con fibra a lo largo de `deck_bot`, de F1 a F3, bajo la lámina, y aviso «aterriza en hierba» [R] |\n| Tren | `ac` `body.gear_layout`;")
# cola
r("- **Elevador** en dos mitades unidas por un listón de pino 5×5 encajado en su borde.",
  "- **Bisagra del elevador recta** [R], en `X` constante = la del diseño a media semienvergadura de la cola. En el diseño va inclinada de 2 a 4° por lado; con las dos mitades unidas por un listón rígido, a 25° la punta se separaría de la bisagra de 2,4 a 8,7 mm: se traba o se despega. El área casi no cambia. El mando acaba donde le quedan 12 mm de cuerda; lo de fuera es estabilizador. `X1` sale de esta bisagra.\n- **Elevador** en dos mitades unidas por un listón de pino 5×5 encajado en su borde.")
# partir piezas
r("Antes del acomodo, `fit_parts()`:","Antes del acomodo, `fit_parts()`. **Partir sólo afecta a planchas y plantillas** [R]: la `BPart` sigue entera para uniones, 3D, peso y armado, y guarda sus trozos en `pieces` (en la plancha, «7a», «7b»; en el JSON, `piece`). Los tapajuntas son `BPart` nuevas que añade `fit_parts`; los números se ponen después.")
r('    split: "no"|"butt"|"zig"|"splice";','    pieces: [(letra, out, holes, marks)]   # sólo si no cabe; lo llena fit_parts\n    split: "no"|"butt"|"zig"|"splice";')
r("gauge, coupon`;","gauge, coupon` (`web_pack` va en `web`; `cradle`, en `gauge`);")
r('"num":7,"name":"…","qty":2,"mirror":false,"copy":1,"group":"rib"','"num":7,"piece":"","name":"…","qty":2,"mirror":false,"copy":1,"group":"rib"')
# archivos
r("sólo `LWPOLYLINE`, mismas capas","sólo `LWPOLYLINE`, medidas en mm (el LÉEME: «si sale 25,4 veces más grande o más pequeño, elige milímetros al importar DXF») [R], mismas capas")
r("- Las muescas y ranuras abiertas forman parte del contorno exterior. Cortes siempre cerrados.",
  "- **Eje Y** [R]: la geometría y el DXF van con Y hacia arriba; el SVG, `y_svg = alto − y`. Sin eso el SVG sale en espejo: números al revés y piezas R y L cambiadas. Prueba: SVG y DXF, vistos en pantalla, iguales.\n- Las muescas y ranuras abiertas forman parte del contorno exterior. Cortes siempre cerrados; única excepción, las 9 rayas interiores de la fila del cupón.")
r("1. Fila de 10 cuadros de 10 mm con cortes compartidos.","1. Fila de 10 cuadros de 10 mm con cortes compartidos: 9 rayas sueltas en `CUT_IN` (se cortan primero) y un rectángulo de 100 × 10 en `CUT_OUT` [R]. `check(kind=\"test\")` admite sólo esas 9.")
r("en máquinas de universidad el azul puede no cortar;","con «taller o servicio» dice lo contrario: «SIN compensar: hay que añadir el kerf» [R]; el abedul de 3 mm puede no cortarse con un diodo de 5 W: son 2 o 3 piezas, se pueden hacer a mano con segueta usando la plantilla [R]; en máquinas de universidad el azul puede no cortar;")
# orden
r("2. Semiala derecha: alma de pie sobre el plano → costillas desde arriba, en seco → escuadra → cola.","2. Semiala derecha: alma de pie sobre el plano → costillas desde arriba, en seco → escuadra → cola → refuerzos del alma (R0 a Rv) y R0 contra el extremo oblicuo.")
r("5. Levantar, cortar los pies, tapa de abajo, marco del servo y cable.","5. Dar la vuelta **sobre las cunas**, cortar los pies, tapa de abajo, marco del servo y cable, chapa de abajo de Rv a la punta y borde de salida. Secar en las cunas: aquí queda fija la torsión [R].")
r("7. **Unir**: varillas con epoxi, R0 contra R0, una punta levantada a su altura.","7. **Unir**: varillas con epoxi en los agujeros y a lo largo de los refuerzos (se llega por abajo: esa parte sigue abierta), R0 contra R0, una punta levantada a su altura.")
r("8. Placa de tornillos, chapas de abajo y del centro; punta; lijar con las plantillas.","8. Placa de tornillos, `skin_d0_bot` y chapas del centro; tira de fibra de vidrio de 40 mm con epoxi alrededor de la unión [R]; punta; lijar con las plantillas.")
# masa
a=t.index("- Equipo, **estimado** [D]"); b=t.index("- Referencia del ala sola [P]")
t=t[:a]+'''- Equipo [R]: **la misma cuenta que ya enseña la página** en «Electrónica»: `electronics` (`sizing.js`, clásicos) y `electronics3` (`sizing3.js`, v3), pasadas a Python en `balsa_mass.elec(d)` con `data/types.json`. Una prueba compara las dos en los 21 casos (± 1 g). Nada de `0,19·W` y `0,17·W`: daba el doble de motor (141 g en `trainer`; son 58 + 18 de variador) y mandaba la batería detrás del ala. Sitios: motor + hélice en `X0 − 18`; variador junto a F2; receptor y cables bajo el ala; servos en su bandeja.
- **CG**: `ac.flight_stats(d)["cg_x"]` es el objetivo (+0). Se despeja la X de la batería; zona permitida, de `X0 + 15 + largo/2` a `x_BA + 0,60·c − largo/2`. Si no llega ni acortando el morro (§3.7): plomo necesario en el morro o la cola, en gramos. Texto: «La batería va a N mm del cortafuegos».
- **Comprobado en la revisión, avión entero en números [R]** (± 15 %):

| | estructura con lámina | total | meta del diseño | batería: centro en X | antes (bandeja sólo hasta F2) |
|---|---|---|---|---|---|
| `trainer` 1 m | 320 g | 562 g (34 g/dm²) | 740 g | 253 (BA del ala en 243) | pedía 321, tope 212: **no equilibraba** |
| `glider` 1,5 m | 404 g | 608 g (30 g/dm²) | 760 g | 226 (BA en 344) | pedía 350, tope 314: **no** |
| `biplane` 1 m (no sale en la v1) | 668 g | 1093 g (47 g/dm²) | 1630 g | 338, con morro 1 cm más corto | pedía 403, tope 251: **no** |

  Los 14 casos pesan de un 16 a un 33 % menos que la meta: bien, vuelan más despacio. Las cuentas de resistencia siguen usando la meta (del lado seguro).
'''+t[b:]
r("optimista porque no lleva todos los refuerzos:","optimista porque no lleva todos los refuerzos (súmale unos 10–20 g por Rv, `web_pack` y fibra):")
# pruebas
r("8. Mandos a ±25° sin tocar nada.","8. Mandos a ±25° sin tocar nada; bisagra del elevador recta (X constante a ± 0,05).\n9. **Unión [R]**: cada varilla cruza R0, R1 y Rv; brazo y esfuerzo de §3.5 recalculados desde los polígonos; la lengüeta atraviesa F2.\n10. **Cunas [R]**: apoyadas en la mesa, su borde coincide con el extradós a ± 0,1 en las tres estaciones, en las dos semialas.")
r("5. Costilla + chapa = perfil del diseño a ± 0,1 mm (contra `Surf.outline`, no contra `panel()`).","5. Costilla + chapa = perfil del diseño a ± 0,1 mm (contra `Surf.outline`, no contra `panel()`), salvo por detrás de donde el perfil mide `2e`: ahí el borde queda hasta 1 mm por cara más grueso.")
r("batería dentro de la bandeja en los 7 normales.","batería dentro de su zona, sin plomo, en los 14 que salen; `X0` como en §3.7 (± 15 mm).")
# reparto y codigo
r("info: X0, X1, zs, ts, formers, trays","info: X0, X1, zs, ts, formers, trays, hinge_x")
r("balsa_mass.sum_up(model, d, S, F) -> dict","balsa_mass.elec(d) -> dict;  balsa_mass.nose(d, S, F, wing_info) -> X0      # estimación previa, sin el cuerpo hecho: evita el círculo\nbalsa_mass.sum_up(model, d, S, F) -> dict                      # cuenta final, pieza a pieza")
r("| `radiolab.js` | en balsa,","| `shop.js` [R] (ya existe: «Qué comprar») | su última rama es `else` = filamento: en balsa ofrecería una bobina de plástico. Rama propia con tablas, contrachapado, listones, varillas, pegamentos y lámina, desde `summary.buy`; textos en su propio diccionario. El paso 3 usa este panel, no una lista nueva. Avisar a su equipo antes de tocarlo | E4 |\n| `radiolab.js` | en balsa,")
r("| **E2** | Cuerpo, cola y peso |","| **E2** | Cuerpo, cola, peso y equilibrio |")
r("Si una firma o un campo tiene que cambiar,","**Orden de `balsa.build()`** [R]: ala → `nose` → cuerpo → cola → `sum_up` → `fit_parts` → números → `layout`. La muestra lleva también un `web_pack`, una varilla y una pieza partida en «a» y «b». Si una firma o un campo tiene que cambiar,")
r("La rotura con las varillas y la altura de los pies son lo primero que mirar en la primera ala cortada.","La unión de la raíz, las cunas y la altura de los pies son lo primero que mirar en la primera ala cortada. Antes de volar: cargar el ala apoyada por el centro con 3 veces el peso del avión repartido.")
r("- `foldlab.js` con datos de balsa","- **Biplano [R]**: costillas, larguero y peso salen en números, pero la unión del ala de abajo pasa un poco el límite (5,2 de 5 N/mm²) y falta por diseñar lo principal: los montantes que sujetan el ala de arriba. Por eso sigue en «aún no».\n- `foldlab.js` con datos de balsa")
r("Dos o tres alas (`biplane`, `bipe_aero`, `parasol`, `triplane`) | 2.º |","Dos o tres alas (`biplane`, `bipe_aero`, `parasol`, `triplane`): falta el soporte del ala de arriba (§13) | 2.º |")
open(p,"w").write(t)
