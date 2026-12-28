# Tercera forma de hacer el avión: BALSA (láser o cúter)

Especificación de construcción, vinculante. 23 dic 2026. **Ya está programada y conectada** (E1–E6); el contrato resumido está en `interfaz_balsa.md`.

**Cómo leerla.** «Manda» lo que dice este archivo; los informes de investigación (código, balsa, láser) son el porqué. Marcas:
- **[P]** lo comprobé hoy con un prototipo de números (CPython en el PC, no Pyodide). Guiones en `/tmp/rcworkshop-scratch/balsa/`: `proto_ala.py`, `proto2.py`, `proto_cuerpo.py`, `proto_encaje.py`, `proto_sup.py`, y los de la revisión: `rev_num.py`, `rev_final.py` (unión, lengüeta, bisagras), `rev_barrido.py` (tamaños), `rev_cg.py` (peso y batería). Son temporales: **copiarlos a `docs/avion/tests/balsa/proto/` antes de empezar**, y también `laserfmt.py` y `t.py` de `/tmp/rcworkshop-scratch/laser/`.
- **[D]** decisión de diseño mía. Va como constante con nombre en `balsa.RULES`, para afinarla cuando alguien corte de verdad.
- **[R]** corregido en la revisión, con números. Si contradice a un prototipo, manda [R].
- Sin marca: regla que viene de los informes.

**Nadie ha cortado ni volado nada de esto.** La página lo dice: «Beta». Ningún texto puede prometer que el avión está probado.

---
## 1. Qué sale en la primera versión

### 1.1 Sí
Un avión completo de **ala con costillas y larguero en peine, cuerpo de caja y cola de chapa**, con todas sus piezas en planchas, archivos para láser, plantillas de papel, plano a escala real, vista 3D de la estructura y armado paso a paso.

Sirve cuando el diseño cumple TODO esto (`support(d)`; se mira la forma, no el nombre del tipo, así un avión modificado también se juzga bien):

| Regla | Valor |
|---|---|
| Familia | no es ala volante |
| Alas | una sola (`wing`; sin `wing2` ni `wing3`) |
| Planta | `trap` o `panels`, sin quiebros de diedro (`Surf.breaks` vacío), diedro de 0 a 7° |
| Línea del larguero (30 % de cuerda) | menos de 12° respecto de la perpendicular al cuerpo |
| Altura del ala | alta o baja. `g = min(techo − extradós, intradós − panza) / alto del cuerpo` en la raíz; **g ≤ 0,16** |
| Cola | `conventional` |
| Motor | `nose` o `none` |
| Cuerpo | cualquiera salvo `profile`, `twin_boom`, `pod_boom`, `flying_boat` |
| Tren | cualquiera salvo `floats` y `hull` |
| Envergadura | 800 a 1600 mm |
| Larguero | el alma mide ≥ 7 mm de alto en la raíz y sigue ≥ 7 mm hasta el 35 % de la semiala, como mínimo |
| Unión | las varillas caben y aguantan: las dos condiciones de §3.5 [R] |

**Resultado en los 36 tipos a su tamaño normal [P]: salen 7**, los más normales y los que más conviene hacer en balsa: `trainer`, `trainer_low`, `sport`, `stol`, `glider`, `motoglider`, `bush`. Los otros 29 dicen por qué no. Si alguien le quita los flotadores al `floatplane`, pasa a salir solo.

Por tamaños de los 7 (`designs/*.json`, mín / normal / máx) [P]: **14 casos salen** (los 7 normales; máximo de `trainer`, `trainer_low`, `sport`, `stol`, `bush`; mínimo de `trainer_low`, `bush`) y **7 no** (mínimo de `trainer`, `sport`, `stol`, `glider`, `motoglider`; máximo de `glider`, `motoglider`). Estos 21 son la matriz fija de pruebas.

### 1.2 No, y qué se dice
| Fuera de la v1 | Orden para después |
|---|---|
| Quiebros y cola en V (`sailplane_v`) o en T (`sailplane_t`) | 1.º |
| Tres alas (`triplane`) y ala alta con alita abajo (`parasol`). Los biplanos (`biplane`, `bipe_aero`) ya salen: `balsa_biplano.md` | 2.º |
| Ala media (`aero3d`, `pylon`) | 3.º |
| Doble viga, empujador, pilón (`twin_boom`, `easy_pusher`, `survey`) | 4.º |
| Puntas elípticas, cuerpos redondos con larguerillos, cola en celosía, guía PDF con dibujos | 5.º |
| Turbinas, deltas, avión plano `profile3d`, alas volantes, hidros, varios motores | no previsto: en foamboard son mejores |

Tampoco en la v1: flaps y spoilers (van fijos, con aviso), montantes (el ala aguanta sola; no salen), carenado de motor, cabina y ruedas dibujadas como pieza, servos puestos a mano desde el taller de servos (**ese taller se esconde en balsa**), decoración grabada, varias maderas a la vez, corte por servicio con presupuesto.

`support()` devuelve `{ok, why:[{code, msg, fix?}]}`. Los mensajes hablan claro y traen salida:
- Tamaño: «Así de pequeño, la madera queda demasiado fina. Desde 95 cm sí.» con botón «Hacerlo de 95 cm» (`fix: {span: 950}`). Tamaño sugerido [R]: **se busca, no se calcula con una fórmula**: `support()` sobre el mismo diseño escalado (medidas ∝ envergadura, peso ∝ su cuadrado), de 50 en 50 mm entre 800 y 1600, empezando por el más cercano al actual; se ofrece el primero que pasa, y se vuelve a comprobar cuando la página ya ha rehecho el diseño a ese tamaño. Si no pasa ninguno, sin botón. La fórmula anterior ofrecía tamaños que no salían: 145 cm en `glider` con brazo corto, o 160, donde el alma fina no llega. Barrido (`rev_barrido.py`, diseño normal escalado): `trainer`, `trainer_low`, `stol` y `bush`, 80 a 160 cm; `sport`, 80 a 145 (más grande pide varilla de más de 8); `motoglider`, 125 a 160; **`glider`, sólo 145 a 155**. El mensaje dice «Desde X cm sí» si hay que crecer y «Hasta X cm sí» si hay que encoger.
- Forma: «Este avión tiene dos alas y en balsa todavía no sabemos hacerlo bien.» con los 7 que sí, como botones.
- **Nunca** se generan piezas de un avión con `ok:false`, ni se cae en silencio a impresora 3D.

### 1.3 Método, en una frase
El alma del larguero es una tira larga de contrachapado con ranuras; las costillas entran en ella como en un peine; todo lleva pies que apoyan en la mesa, así que la torsión y la escuadra salen solas. El cuerpo es una caja con lengüetas. La cola son tablas planas.

---
## 2. Medidas y materiales (`balsa.RULES`, `balsa.MATS`)

| Clave | Material | kg/m³ | Se usa en |
|---|---|---|---|
| `balsa` | balsa media, veta a lo largo | 130 | costillas, chapas, laterales, mandos, cola |
| `ply` | contrachapado de chopo | 400 | alma, cuadernas, costillas del centro, bandejas |
| `birch` | contrachapado de abedul | 680 | cortafuegos, tren, tornillos del ala |
| `pine` | listón de pino o abeto | 480 | tapas del larguero, unión del elevador |
| `carbon` | varilla maciza | 1500 | unión de las alas |

**Grosores de plancha (los únicos que puede pedir la v1), mm → pulgadas** si `units:"in"`:

| mm | 1 | 1,5 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| pulgadas | 1/32 (0,8) | 1/16 (1,6) | 3/32 (2,4) | 1/8 (3,2) | 5/32 (4,0) | 3/16 (4,8) |

`ply` y `birch` sólo de 3 (1/8). Un avión no debe pedir más de **4 grosores de balsa + 2 de contrachapado**.

Tapas del larguero, `alto × ancho`: mm `2×5, 2×8, 2×10, 3×3, 3×5, 3×8, 3×10, 4×10, 5×10, 6×12`; pulgadas `1,6×6,4 · 1,6×9,5 · 1,6×12,7 [E1] · 3,2×3,2 · 3,2×6,4 · 3,2×9,5 · 4,8×9,5 · 6,4×12,7`. Varillas: Ø 3, 4, 5, 6, 8 en los dos sistemas.

**Grosor nominal, real y ranura** (la cadena que hace que encaje):
```
t_nom   el de la tabla               → calcula pesos y formas
t_real  lo que la persona midió, o lo que dijo el cupón; si no, t_nom
s(A,B)  ancho NOMINAL de una ranura en A donde entra B, a escuadra = t_real(B) + hol(A)      hol: balsa 0 · ply/birch 0,05
        si B cruza con ángulo θ:  s = t_real(B)/cos θ + t_real(A)·|tan θ| + hol(A)           (θ ≤ 12°)
dibujo  = contorno nominal desplazado kerf/2 (§6.3). Sólo aquí entra el kerf.
```
Las piezas (`BPart`) guardan siempre medidas **nominales, sin kerf**. Todo lo que depende de un grosor usa `t_real`.

---
## 3. Geometría por pieza

Eje X hacia la cola, +Y derecha, Z arriba, mm (como todo el proyecto).

### 3.1 Marco del panel (ala)
Cada semiala se construye plana sobre la mesa. Trabajar en `(s, x, n)`: `s` = estación, `x` = X del avión, `n` = altura **sin diedro pero con torsión**. La costilla se calcula ya girada (`twist·t` sobre el 25 % de cuerda) y **las ranuras se cortan verticales en ese marco**, no en el del perfil. Función de referencia: `panel(S,t)` en `proto_ala.py`.
- La diferencia entre costilla perpendicular al panel y vertical es < 0,4 % con 5°: se ignora. `s = y / cos γ`.
- Al mundo: `X = x`, `Y = s·cos γ − n·sin γ`, `Z = z0 + s·sin γ + n·cos γ`, y después `Surf.M` si existe (incidencia).
- Los perfiles son 80 puntos por cara; `U(x)`, `L(x)` como funciones interpoladas; hacia dentro `e` mm por la normal (`off()` del prototipo) + `ac._mono`.

### 3.2 Ala: medidas generales
```
b envergadura (mm) · c cuerda de raíz · W = mass.target_g/1000 · tc = espesor relativo
acrobático = assist.type del diseño crudo en {sport, aero3d, pylon} → n = 10 g; resto n = 6 g.   Mr = 1,5·n·W·9,81·b/8   (N·mm, rotura)
e  chapa      1,0 si b ≤ 1000, o si tc < 0,105 y b ≤ 1700; si no 1,5
tr costilla   2 si c < 240; si no 3                (balsa)
tw alma       3 (ply)
```
**Tapa (hc × wc).** Entre las de la tabla valen las que cumplen `hc·wc ≥ max(9, Mr/(33·h) − 0,25·e·0,3·c)`, con `h = H0 − hc`, y `H0 − 2hc ≥ 7`. De ellas, la que lleva el alma ≥ 7 mm más lejos (se cuenta hasta el 60 % de la semiala; más allá da igual) y, a igualdad, la de menos madera. Resultado [P]: 3×3 en `trainer`, `trainer_low`, `sport` y `stol`; 2×10 en `glider`; 2×8 en `motoglider`; 3×5 en `bush`.

**Línea del larguero:** recta, del 30 % de cuerda en la raíz al 30 % en la última costilla. θ = su ángulo. En los 7 tipos sale entre −2,6° y +1,2° [P]. En plantas `panels` tiene que caer entre el 25 % y el 35 % de cuerda en todas las estaciones; si no, `ok:false`.

**Estaciones de costilla**
1. Fijas: `0` (R0), `yc` = semiancho exterior del cuerpo en el ala (R1), **`Rv` = donde acaban las varillas (§3.5)** [R], `sa − 2` y `sb + 2` a los lados del alerón, y `Le` (última) = `L` menos la punta redondeada (`ac.tip_len`) si `tip:"round"`.
2. Relleno a partes iguales entre fijas con `sep ≤ limitar(40 + 0,02·b, 50, 75)`, y ≤ 55 con chapa de 1 mm.
3. Dos costillas a menos de 12 mm se funden en una (gana la fija; `R1` y `Rv` no se funden nunca con otra ni entre sí). El hueco del servo pide ≥ 36 mm libres: si no hay, se corre la costilla de relleno.

### 3.3 Costilla
Contorno nominal, de delante a atrás:
- **Frente** vertical en `x = BA + le`, `le = max(5, 0,035·cuerda)`. Delante va el listón del borde de ataque.
- **Encogida `e`** arriba y abajo donde haya chapa: del frente al borde trasero de la tapa, y en los últimos 20 mm delante de su final si ahí el alto interior es ≥ 2,0 mm. En medio, sin encoger (la lámina va directa sobre la costilla). El cambio es un **escalón vertical** en el contorno.
- **Costillas del centro** (`s ≤ yc`): encogida `e` en toda la cuerda; ahí el ala va chapada entera.
- **Muescas de las tapas** arriba y abajo: ancho `max(wc + 0,1 ; ranura del alma)` [E1: con tapa de 3 mm la ranura del alma, 3,05 a 3,2, es más ancha que 3,1 y el contorno se doblaba sobre sí mismo; y entre la muesca y la ranura no queda un escalón de menos de 0,07 por lado: o la muesca mide lo mismo que la ranura, o 0,14 más], fondo `hc` medido desde el contorno encogido en `x_larguero`; fondo plano.
- **Ranura del alma**, desde el fondo de la muesca de abajo hasta la mitad de la altura del alma, `s(costilla, alma)`. Sólo donde el alma mide ≥ 7 mm.
- **Final.** Con alerón detrás: corte vertical en `x_bisagra − 1 − 3` (delante va el larguero trasero de balsa de 3). Sin alerón: acaba donde el grosor interior baja a 2,0 mm (de 15 a 29 mm antes del borde de salida [R]).
  **Alas finas [R]:** en la bisagra del alerón, `glider` y `motoglider` sólo tienen de 3,0 a 1,8 mm interiores. Donde baje de 2,0, esa zona va **sin** `skin_te` ni encogida: la costilla llega entera al larguero trasero y la lámina apoya en él.
- **Dos pies** de 12 mm de ancho hasta el plano `n = −h0`, con `h0 = 8 − min(L)` en toda la semiala: el delantero centrado al 14 % de cuerda (a ≥ 8 mm de la muesca), el trasero al 58 %. Una línea `mark` marca por dónde cortarlos después. No llevan cortes abiertos ni puentes.
- **Agujeros:** varillas (§3.5); paso de cable Ø 10 detrás del alma, a media altura, donde quede ≥ 5 mm de marco arriba y abajo.
- **Aligerado** sólo si `cuerda ≥ 180`: un hueco redondeado entre el 38 % y el 55 % de cuerda con marco ≥ 6 mm, separado ≥ 6 mm del paso de cable; en las de contrachapado, nunca.
- Material: `ply` 3 en R0, R1, Rv y todas las que cruza la varilla; `balsa tr` en las demás. Veta = cuerda = x local.

R0 además lleva la **lengüeta delantera**: prolongación rectangular de `le + 8` mm de largo × `min(10, alto del frente − 1)` de alto (mínimo 4), que atraviesa la cuaderna F2 y asoma unos 4 mm (se lija) [E1: el listón del borde de ataque empieza en la cara de fuera de R0, así que no hay que agujerearlo]. (Con 12 × 10 fijos no atravesaba F2 en cinco de los 14 casos, y era más alta que la propia costilla en `glider`, `motoglider`, `stol`, `bush` y `trainer_low`: salen de 4,5 a 10 mm.) Las dos R0 quedan pegadas cara con cara en Y = 0 y suman 6 mm. **R0 es la excepción**: va inclinada γ, pegada a tope contra el extremo oblicuo del alma, sin ranura del alma y sin pies; sus agujeros de varilla son redondos.

### 3.4 Alma, tapas y chapas
**Alma** (`ply` 3, una por semiala, contorno en el plano `(s, n)`):
- Borde de arriba y de abajo = contorno encogido en `x_larguero(s)` menos `hc`. Entre costillas, recto.
- Ranura en cada costilla, **desde arriba** hasta la mitad de la altura, `s(alma, costilla)`. Fondo de las dos ranuras en la misma cota: `h_alma/2`.
- Llega hasta la última costilla con alma ≥ 7 mm. Ahí acaba a ras de la cara exterior.
- **Extremo de la raíz oblicuo**: recta girada γ respecto de la vertical del panel. Al pegar R0 contra ese corte, las dos semialas forman solas el diedro. El alma empieza en la cara exterior de R0 (3 mm menos), no en Y = 0.
- **Refuerzos `web_pack`** [R]: tiras de `ply` 3 pegadas a las **dos** caras del alma, una por bahía, de R0 a Rv, del alto del alma menos 0,2. El mismo extremo oblicuo en la raíz. Son lo que lleva la fuerza de la varilla al larguero (§3.5): no son opcionales.
- Tres pies de 12 mm (15 %, 50 %, 85 % de su largo, siempre a media bahía) hasta `n = −h0`, con su `mark`.

Las costillas entran **desde arriba**: su ranura abre por abajo y la del alma por arriba.

**Tapas**: listón de pino, dos por semiala. Terminan en la última costilla donde quedan ≥ 3 mm entre las dos muescas; más afuera la costilla va sin muescas. No van en las planchas: son `Stick`.

**Chapas** (balsa `e`, planas, desarrolladas): medir el largo de curva sobre el contorno **exterior menos e/2**.
| Pieza | Desde → hasta |
|---|---|
| `skin_d_top`, `skin_d_bot` | listón del borde de ataque → **borde trasero** de la tapa (si no, queda un escalón de `e` bajo la lámina). Arriba, de R0 a la última; abajo, de **Rv** a la última [R] |
| `skin_d0_bot` | lo mismo, abajo, de R0 a Rv: se pega después de unir las semialas, porque tapa las varillas [R] |
| `skin_te_top`, `skin_te_bot` | 20 mm delante del final de la costilla y, sin alerón, **hasta el borde de salida del diseño** [R]: la de abajo entera, lijada en cuña por dentro desde donde el perfil mide `2e`; la de arriba se pega encima. Con «8 mm más allá» el ala perdía de 7 a 21 mm de cuerda |
| `skin_c_top`, `skin_c_bot` | centro, de R0 a R1 (+ media costilla), del borde trasero de la tapa al final |
Entre estaciones, cuadriláteros desarrollados seguidos; se comprueba que la suma de anchos coincide a 0,3 mm.

**Borde de ataque**: listón de balsa `le + 1` × (alto del frente + 2e + 1), se compra el listón de balsa siguiente de 6, 8, 10, 12 o 15 mm (1/4, 3/8, 1/2, 5/8 in) en cada lado y se lija, o se pega de tiras de balsa sobrante [R]; `Stick` + pieza `gauge_le` (dos plantillas de lijado, `ply`, con el hueco del perfil en R1 y en la última). **Punta** `tip:"round"`: placa horizontal de balsa 3 con la planta redondeada, pegada a la última costilla en la línea media, más 2 cartabones. Punta `square` o `raked`: segunda costilla de balsa 3 por fuera.

**Cunas `cradle`** [R]: 3 piezas de balsa 3 (R1, mitad y última costilla), con el extradós exterior del 8 al 65 % de cuerda y base plana en un mismo plano de `n`, a ≥ 15 mm del punto más alto. Al cortar los pies el ala todavía está abierta por abajo y no sujeta la torsión: sin cunas se cierra torcida y el avión alabea solo. El ala se apoya boca abajo en ellas mientras se pega la chapa de abajo. Sirven para las dos semialas dándoles la vuelta. No cuentan en el peso.

### 3.5 Unión de las dos semialas y diedro
**Dos varillas de carbono iguales, rectas y horizontales, una a cada lado del alma.** Pegadas con epoxi; el ala queda de una pieza.
```
d ≥ (32·Mr / (2·π·600))^(1/3)  → siguiente de 3, 4, 5, 6, 8         (600 MPa: margen sobre catálogo)
Hv = alto interior (dentro de la chapa) más pequeño en todo el recorrido, medido en la X de CADA varilla, no en la del larguero
alcance por lado  l = min( (Hv − d − 1)/tan γ ,  max(0,075·b, R1 + 3 + max(50, 0,045·b)) )
Rv = costilla de ply con la cara exterior en l;   brazo a = l − 3 − R1
F = Mr / a                    fuerza de palanca entre R1 y Rv, por semiala
condiciones (si no → support ok:false):   a ≥ 40 mm    y    1,5·F / (9·h_alma) ≤ 5 N/mm²     (9 = alma 3 + dos refuerzos de 3)
             con los refuerzos `web_pack` de abedul en vez de chopo:   a ≥ 35 mm   y   ≤ 6 N/mm²   (sólo si con chopo no llega)
agujero en la costilla de la estación s:  centro n = n0 − s·tan γ;  ancho d + 0,2;  alto d + 0,2 + t·tan γ (ojal)
n0 se elige para que la varilla quede a ≥ 0,5 mm de las dos caras interiores en todo su largo
dx = max(tw/2 + 3,2 ; wc/2 + 1,75) + d/2                   [E1: 1,75 y no 1,5, para que queden 1,5 mm entre agujero y muesca]
x_detrás = max(x_larguero(0), x_larguero(l)) + dx ;  x_delante = min(x_larguero(0), x_larguero(l)) − dx      [E1: el larguero va girado θ y la
           varilla no; con x_larguero(0) ± dx, en Rv de `trainer` (θ −2°, l 88) se acercaba 3 mm y entraba en el refuerzo]. Por fuera del refuerzo y de la tapa; y a ≥ 3 mm del hueco del servo y de otros agujeros
```
**La varilla se pega con epoxi a lo largo del refuerzo**, no sólo en los agujeros. Con tapas de 8 o 10 mm queda un hueco de 1 a 2 mm entre las dos: lo llena una tira de balsa sobrante de 1, 1,5 o 2.

**Por qué cambió [R].** Con el alcance de antes (`0,075·b`) y las costillas a su paso normal, la varilla sólo cruzaba R0 y R1 (en todos menos `motoglider`): más allá colgaba en el aire. Toda la fuerza del ala (Mr de 5.700 a 41.000 N·mm) pasaba por un brazo de 31 a 75 mm, con R0 pegada sólo a tope, y por la mitad de alma que queda en cada ranura: **aun con el brazo nuevo**, sin refuerzos serían de 11 a 29 N/mm² en contrachapado de chopo, que rompe hacia 5–8 (valor típico, no ensayado). **El ala se partía por la raíz.** Con la costilla Rv, los refuerzos y el alcance nuevo:

| | alcance | brazo | F | esfuerzo en alma + refuerzos |
|---|---|---|---|---|
| `trainer` 1 m, Ø5 | 88 | 50 | 163 N | 1,8 |
| `sport` 1 m, Ø6 | 93 | 50 | 368 N | 3,2 |
| `glider` 1,5 m, Ø5 | 80 (tope: 5° y perfil del 9 %) | 43 | 293 N | **4,8**, el más justo |
| `motoglider` 1,3 m, Ø5 | 98 | 58 | 181 N | 2,9 |
| `bush` 1,2 m, Ø6 | 117 | 54 | 343 N | 4,3 |

Los 14 casos cumplen. Peso añadido, unos 5–15 g. Son cuentas, no ensayos.

Dato para el plano y los pasos: «con una semiala plana en la mesa, la otra punta queda a `b·sin γ` mm».

### 3.6 Mandos y servo del ala
- Alerón: clásico `ac._ctrl_params("wing", d, S, F, None, warns)`; v3 `ac._ctrl_v3("wing", d, S, F, surfs, warns)`. Los dos funcionan en los 7 [P]. Sin alerones en el diseño: ala sin ellos y sin servos.
- **Larguero trasero** `rear_spar`: balsa 3, vertical, a tope contra las costillas cortadas; veta a lo largo.
- **Alerón = cuña cerrada** (23 dic, sustituye a la pila de capas; detalle en `mandos_forma_spec.md` §5): `ail_bot` y `ail_top` (chapas del grueso de las del ala, juntas en el borde de salida), `ail_spar` (listón de balsa 3 inclinado 27°), `ail_rib_1`… (costillitas en triángulo, una en cada extremo y las demás a ≤ 55 mm con chapa de 1 o ≤ 75 con 1,5) y `ail_horn` (la misma en `ply` 3, frente al brazo del servo; no sale si mide < 12 mm). Con menos de 3 mm de alto detrás del listón (`glider`, `motoglider`) no lleva costillitas y el cuerno se pega con epoxi. Bisagra arriba, con cinta de tela; la ranura para bajar 25° queda por debajo. Huelgo con el ala 1 mm; en los extremos 1,5. Sin plantilla de lijar.
- **Servo tumbado** en `servo_frame` (`ply` 3), a ras de la cara de abajo, entre dos costillas, detrás de la varilla o del alma + 8 mm; lengüetas de 8 mm en ranuras de las dos costillas. Hueco 33 × 24 mm. Estación: la bahía más cercana al centro del alerón. Si en esa bahía el perfil tiene < 14 mm interiores: se prueba hacia la raíz, sin salir del alerón; si no hay, la bahía más cercana con ≥ 8,5 mm, hueco 24 × 24 y aviso «usa servos planos de ala de 8 mm» [R] (`glider`: 9,4 mm como mucho; `motoglider`: 10,4; `bush` mínimo: 12,1; `trainer_low` mínimo: 13,6). Sin sitio tampoco para ése: `ok:false`.

### 3.7 Cuerpo de caja
Sólo `ab(X)`, `zc(X)`, `Ln` de `ac.make_fus(d)`: valen igual en clásicos y v3. `top = zc + b`, `bot = zc − b`, `half = a`.

**Altura del ala** [P en los 7]: alta si `techo − extradós < intradós − panza`; si no, baja. El ala se mueve en vertical lo justo para quedar a ras: alta `dz = max(0, techo − extradós)`; baja `dz = −(intradós − panza)`. Sale de −13 a +1 mm. Se avisa como `info` si |dz| > 3. Lateral que queda junto al ala ≥ 25 mm; si no, `ok:false`.

**Morro [R].** `X0` = cortafuegos = 0, salvo que la batería no quepa donde hace falta para equilibrar. El morro del diseño está calculado para una cola **impresa**, que pesa mucho más (`sizing.js` lo alarga a propósito); con cola de balsa el avión queda pesado de morro. `balsa_mass.nose()` busca el primer `X0`, de 5 en 5 mm, con la batería dentro de su zona (§8), hasta `min(0,45·x_BA, x_BA − 0,6·c)`. Con las piezas de verdad [E2] sale 0 en 7 de los 14 casos; `trainer_low` 15 / 25 / 60, `stol` máximo 20, `bush` 40 / 85 / 90 (en pulgadas, hasta 15 más). `nose()` ya no es una estimación: arma el cuerpo y la cola con cada `X0` que prueba y los pesa, así no puede dar algo distinto de `sum_up` (3 a 6 pruebas de unos 30 ms). Aviso `info`: «En balsa el morro va N cm más corto, para que equilibre sin añadir peso.» Motor, cortafuegos, bandeja y tapa salen de `X0`.

**Extremos.** `X1 = min(bisagra del elevador, bisagra del timón en su base) − 3`: el cuerpo acaba delante de los mandos y así no hay nada con lo que choquen.

| Pieza | Regla |
|---|---|
| `side` ×2 | balsa 3 (2 si b < 1000), veta a lo largo. Contorno `top/bot`, mínimo `half ≥ ts + 1,5` y alto ≥ 20. Se dibuja **desarrollado** con `foam_v3.Bent` |
| Asiento del ala | el borde sigue el contorno exterior del ala en `y = half − ts/2`, ya con `dz` y diedro, + 0,3 mm; alta por arriba, baja por abajo |
| `F1` cortafuegos | `birch` 3; dos capas si W > 1,0. Taladros de la cruz del motor (`firewall.pattern`), eje y paso de cables Ø 8. Sin motor (`none`): igual, sin taladros. Si va justo en el extremo del lateral, sus ranuras quedan abiertas por delante: o van como muesca, o el lateral sale 3 mm más. **[E2] El lateral empieza en `X0` y la cara de delante del cortafuegos va en `X0 + 3`**: con la ranura cerrada, el tirón del motor lo aguanta la madera y no sólo el pegamento |
| `F2` | delante del ala (cara trasera en `x_BA − 1`), `ply` 3; agujero de la lengüeta 6,3 × (alto de la lengüeta + 0,4); y debajo (ala baja: encima), ventana de al menos la batería + 6 mm por lado, para que pase [R] |
| `F3` | detrás del ala, `ply` 3 |
| Otras cuadernas | `ply` 3, repartidas con hueco ≤ 120 mm; marco de 8 mm con hueco grande. Bajo el ala, medias cuadernas hasta 2 mm del asiento. Última en `X1 − 3`, maciza |
| Lengüetas | 12 mm de largo, salen `ts` (a ras); 2 por lado si el alto ≥ 45 mm, 1 si no. Ranura en el lateral: 12,2 × `s(balsa, ply)` corregida por la inclinación del lateral |
| `longeron` | listón de balsa 5×5 en las 4 esquinas (interrumpido en el ala); esquina de cada cuaderna con muesca de 5,1 |
| `deck_top`, `deck_bot` | balsa 2, **veta atravesada**, entre laterales y encima de los listones (los laterales suben 2 mm); una pieza por hueco; su largo en X no pasa del ancho útil de la tabla (94 mm en tabla de 100, 69 en la de 75); las uniones caen en cuaderna o llevan tapajuntas |
| `battery_tray` | `ply` 3 de F1 **hasta el 60 % de la cuerda del ala, pasando por F2** [R] (la batería va casi siempre bajo el borde de ataque, no en el morro). Ala alta: a 0,25·alto de la panza (mín. 10). Ala baja: 3 mm por encima del ala. Lengüetas y ranuras 3×20 para la correa cada 25 mm |
| `servo_tray` | `ply` 3 del 62 % de la cuerda a F3 [R] (sobre el ala si es baja), sin pisar la zona de la batería; dos huecos 23,5 × 12,8 (servos de 9 g); con W > 1,5 kg, 29 × 13,5. [E2] Con lengüetas en los laterales, como las de la batería |
| `hatch` | techo entre F1 + 10 y F2 − 10, suelto: lengüeta delante, 2 parejas de imanes 6×2 detrás [E2: de 2 mm, como la tapa: quedan a ras]. Pide ≥ 70 mm de largo; si no, todo el hueco |
| `wing_plate` | `birch` 3 entre laterales, en el punto más atrasado ≤ 85 % de cuerda con ≥ 4 mm interiores [R] (`glider` 79 %, `motoglider` 77 %, `bush` mínimo 81 %: al 85 % la `clamp_plate` no cabía), con 2 tuercas de garra M4 en `y = ± yc/2` y tornillos de **nailon** (en un golpe rompe el tornillo, no el ala); su pareja en el ala, `clamp_plate` (`ply` 3), entre R0 y R1 |
| Cortafuegos, fijación [R] | triángulos de balsa de 10 mm en las 4 esquinas por detrás, epoxi y 2 palillos de 3 mm por lateral |
| Sin tren | `trainer`, `sport`, `stol`, `glider` y `motoglider` aterrizan de panza: cinta con fibra a lo largo de `deck_bot`, de F1 a F3, bajo la lámina, y aviso «aterriza en hierba» [R] |
| Tren | `ac` `body.gear_layout`; `gear_plate` de `birch` 3 (6 si W > 2) entre dos cuadernas puestas para eso; abrazaderas compradas |
| Refuerzo `doubler` | sólo b > 1200: balsa 3, veta vertical, por dentro del lateral, de F1 a F3 |

Ojo: `flight_stats` y `gear_layout` se llaman entre sí; llamar a `flight_stats` con el tren apagado, como hace `foam_v3.build` (`_NoLoop`, línea 3322). El ala es `Surf`; no usar `Box.add_wing`: arrastra la cinta y las llaves de la espuma.

### 3.8 Cola
- Chapa de balsa plana, grosor 3 (b ≤ 1000), 4 (≤ 1300) o 5; veta a lo largo de la envergadura; deriva, vertical. Contorno en planta del diseño.
- **Asiento**: rebaje plano en los laterales, de `BA del estabilizador` a `X1`, a la cota `zs = max(z del estabilizador, panza en X1 + 10)`, nunca por encima del techo.
- **Deriva** de pie sobre el estabilizador: su base sigue el escalón (techo delante, estabilizador detrás). Dos lengüetas de 15 × grosor atraviesan ranuras del estabilizador; debajo, triángulos de balsa.
- **Bisagra del elevador recta** [R], en `X` constante = la del diseño a media semienvergadura de la cola. En el diseño va inclinada de 2 a 4° por lado; con las dos mitades unidas por un listón rígido, a 25° la punta se separaría de la bisagra de 2,4 a 8,7 mm: se traba o se despega. El área casi no cambia. El mando acaba donde le quedan 12 mm de cuerda; lo de fuera es estabilizador. `X1` sale de esta bisagra.
- **Elevador** en dos mitades unidas por un listón de pino 5×5 encajado en su borde. Cada mitad se corta por dentro a 30° hacia fuera desde la bisagra, empezando a 4 mm del centro.
- **Timón**: su base queda 8 mm por encima del estabilizador. Los dos mandos se prueban a ±25° sin tocarse.
- Cuernos y varillas se compran; se marca dónde van.

### 3.9 Piezas que no caben
Largo útil = tramo de tabla − 6; ancho útil = ancho de tabla − 6. Antes del acomodo, `fit_parts()`. **Partir sólo afecta a planchas y plantillas** [R]: la `BPart` sigue entera para uniones, 3D, peso y armado, y guarda sus trozos en `pieces` (en la plancha, «7a», «7b»; en el JSON, `piece`). Los tapajuntas son `BPart` nuevas que añade `fit_parts`; los números se ponen después.
| Caso | Solución (`split`) |
|---|---|
| Más ancha que la tabla | se parte por una recta **paralela a la veta** y se pega de canto. Tiras ≥ 15 mm |
| Chapas largas | a 45° |
| Laterales largos | dientes de sierra (paso 12, fondo 12) + tapajuntas interior de 30 mm; nunca bajo el ala ni a menos de 25 mm de una cuaderna |
| Alma larga | corte recto a media bahía + dos tapajuntas `ply` 3 de 40 mm, uno por cara. **Nunca dentro del alcance de la varilla ni en las 2 primeras bahías** ni en una bahía con pie [E1]; si la cama no lo permite, el corte se corre hacia fuera |
| Larguero trasero, alerón, cola | a 45°; las dos chapas del alerón, con la unión en sitios distintos |
| Costillas, cuadernas, bandejas | no se parten: `bad` «no cabe en tu máquina» con la medida mínima de cama que haría falta |

---
## 4. Datos

### 4.1 En el diseño
`build.method = "balsa"` y bloque propio `balsa` (`normalize_design` lo descarta: se lee del diseño crudo, como `foam_params`):
```json
{"cut":"laser", "machine":"diode40", "bed":[380,380], "units":"mm",
 "table":[1000,100], "ply":[600,300],
 "kerf":{"balsa":0.15,"ply":0.15,"birch":0.15}, "real":{"balsa3":3.05,"ply3":2.9}, "coupon":{"balsa3":["D",98.5]},
 "tabs":false, "page":"A4"}
```
`balsa_params(raw)` rellena y acota: `cut` laser|knife; `bed` 200–1500; `table` [500–1300, 60–150]; `ply` [200–1300, 150–900]; `kerf` 0–0,5; `real` ± 20 % del nominal; `page` A4|Letter|Full. Con `cut:"knife"`: kerf 0, sin cama (sólo tabla).

| `machine` | Cama útil | Kerf | Texto |
|---|---|---|---|
| `diode40` (por defecto) | 380×380 | 0,15 | Láser de diodo, 40 × 40 cm (Ortur, Sculpfun…) |
| `xs1` | 498×319 | 0,15 | xTool S1 |
| `xp2` | 600×308 | 0,18 | xTool P2 |
| `gfpro` | 495×279 | 0,20 | Glowforge Pro / Plus |
| `gfaura` | 305×305 | 0,15 | Glowforge Aura |
| `k40` | 300×200 | 0,18 | K40 |
| `service` | 600×300 | 0 | Un taller o servicio de corte (ellos ajustan) |
| `own` | la que escriba | 0,15 | Otra medida |

Tramo de tabla: `n = ceil(largo / cama)`, tramos iguales de `largo/n`. En contrachapado, la misma cuenta en los dos sentidos. En países de `US` (misma lista de `simple.js`): `units:"in"`, tabla 915×100, hoja Carta.

### 4.2 Pieza en Python (`mech3d/balsa_geo.py`, contrato entre encargos)
```python
class BPart:
    # id, name, name_mirror, group, num, where, how: como fb.Part
    mat: "balsa" | "ply" | "birch"
    t: float                 # grosor nominal
    qty: int; mirror: bool   # copias; la izquierda va en espejo
    out: (n,2)               # contorno, antihorario, mm, x local = VETA
    holes: [(n,2)]           # cortes interiores, horario
    marks: [(pts, closed)]   # grabado
    refs:  [(pts, closed)]   # sólo pantalla y papel; NUNCA al láser
    feats: [Feat]            # dónde encaja con otra
    pieces: [(letra, out, holes, marks)]   # sólo si no cabe; lo llena fit_parts
    split: "no"|"butt"|"zig"|"splice";  grain: "strict"|"free"     # free sólo ply/birch
    sols: [...]              # 3D: foam_v3.Sol/Flat/Bent o balsa_geo.Shell (basta con mesh(), both, group)
    place: [(side, M4x4)]    # local (u, v, w), w de 0 a t → avión
class Feat:   id; kind "slot"|"tab"|"notch"|"hole"; pts (n,2) nominal; w (ancho); depth; mate (id de la otra pieza); joint (id)
class Stick:  id, name, mat, sec (a,b) o d, length, qty, P [puntos en el avión], both, group, where
class Model:  parts, sticks, joints, info, warns
```
Grupos: `rib, web, skin, ctrl, side, former, deck, tray, hatch, htail, vtail, gauge, coupon` (`web_pack` va en `web`; `cradle`, en `gauge`); de listón: `spar, le, longeron, rod`.
Números de pieza: 1, 2, 3… en orden de armado; los pone `balsa.build()`, nadie más.

**Uniones** (`joints`), hechas por quien crea la pieza y siempre **las dos caras a la vez, con el mismo cálculo**:
```json
{"id":"j12","kind":"cross|tab|notch|face|edge|rod","a":{"part":"rib_4","feat":"s1"},"b":{"part":"web","feat":"s4"},
 "theta":-2.0,"glue":"blanca|epoxi|ciano|bisagra|seco"}
```

### 4.3 Respuesta de `POST /api/plane/balsa`
Misma forma que `/foam`, para que `plans.js` y `foam3d.js` la dibujen:
```json
{"version":1,"name":"…","type":"balsa","support":{"ok":true,"why":[]},"balsa":{…parámetros completos…},"hash":"…",
 "sheets":[{"index":1,"w":333.3,"h":100,"mat":"balsa","t":2,"grain":"x","label":"Balsa 2 mm · tramo 1 de 7",
   "parts":[{"id":"rib_4","num":7,"piece":"","name":"…","qty":2,"mirror":false,"copy":1,"group":"rib","rotation":180,
     "paths":[{"type":"cut","pts":[],"closed":true},{"type":"cut","closed":true,"hole":true,"pts":[]},
              {"type":"engrave","closed":false,"pts":[]},{"type":"ref","pts":[]},{"type":"text","role":"num","pts":[[0,0]],"text":"7","size":4}],
     "bbox":[[0,0],[0,0]],"area_mm2":0}]}],
 "parts":[{"id":"rib_4","num":7,"mat":"balsa","t":2,"grain":"x","outline":[],"holes":[],"engrave":[],"qty":2,"mirror":true,
           "size":[170.2,24.1],"mass_g":0.6,"joints":["j12"],"where":"…","how":"…"}],
 "sticks":[{"id":"cap_top","name":"…","mat":"pine","sec":[3,3],"length":498,"qty":2}],
 "joints":[],
 "summary":{"sheets":14,"by":[{"mat":"balsa","t":2,"tables":2,"sheets":5}],"cut_m":31.2,"mass_items":[{"name":"Ala","g":112,"x":305}],
            "mass_total_g":290,"cg":{},"buy":[],"materials":[],"steps":[],"notes":[]},
 "warnings":[],"warnings_detail":[{"lvl":"info|warn|bad","msg":"…"}],"line_types":["cut","engrave","ref","text"],"model3d":[]}
```
Las coordenadas de `paths` son **nominales sin kerf** (lo que se ve en pantalla). Con `support.ok:false`: respuesta 200, `sheets:[]`, `parts:[]`, `model3d:[]`. JSON ≤ 3 MB sin comprimir; curvas con error ≤ 0,03 mm y lados ≥ 0,05 mm.

---
#### Precisiones del esqueleto [E1, 23 dic] (el código ya es así; ejemplo completo en `docs/avion/tests/balsa/muestra.json`)
**Python**
- `RULES`, `MATS` y las tablas viven en `balsa_geo` (`balsa.RULES` es la misma); lo que también usa la página sale de `data/balsa.json`.
- `support(d)`, `plans`, `full` y `fold_json` reciben el diseño **crudo** (hacen falta `assist.type` y `balsa`). `balsa.full(raw) → (planos, Model | None)`, con caché: de ahí sale el `model` de `balsa_pdf.pdf`.
- En los `build(d, b, S, F, …)`: `d` normalizado, `b` = `balsa_params`, **`S = ac.surfaces(d)`** (dict), `F = ac.make_fus(d)`. `ctx` = `fb._ctx()` + `raw`, `acro`, `size` (lo de `balsa_wing.size`: chapa, tapa, varillas, `reach`, `rod_x`, `mode`, `dz`, `yc`, `panel`) y `X0`. Avisos: `ctx["warn"](nivel, texto)`; compras: `ctx["buy"].append({...})`.
- `BPart(id, name, group, mat, size, b, out, …)`: `size` es la plancha «de N» en mm **también en pulgadas** (3 → 3,2). De ahí salen `t` (nominal) y **`tr` (real: encajes y 3D)**. Claves de `real` y `coupon`: `balsa1.5`, `ply3`.
- `put(M, both)` coloca una pieza plana y rellena `place` y los sólidos; `bend(m)` una curvada (`foam_v3.Bent`, sin `place`); `extra` para mallas sueltas (`Shell`). **`sols` se calcula al pedirlo**, así que se pueden añadir ranuras después de colocar. `place` = `("R", M)` y `("L", espejo·M)`, o `("", M)` en el centro; el espejo va dentro de M, como en `foam_fold_spec`.
- `Feat.kind` admite además `face` y `edge` (zonas de pegado, sin corte). `balsa_geo.joint(a, fa, b, fb, kind, glue, theta)` crea la unión y rellena `mate` y `joint` en las dos; con un listón, `fb=None` y `b.feat` sale vacío. El `id` es legible (`rib_4.web+web.r4`), no `j12`.
- `balsa_geo.sheet_part(p, x, y, giro, piece, copy, left, label, size)` hace la pieza puesta en la plancha; `split_poly(P, línea)` parte un contorno.
- Los archivos sin hacer lanzan `NotImplementedError` y la ruta contesta 501; con un avión que no sale, 409 con el motivo; `kind` raro, 400.

**`balsa` en la respuesta**: los parámetros completos más `t_real` (todos los grosores ya resueltos). `coupon` es `{grosor: [ranura, lo que mide la fila]}`. Mandan: kerf → cupón, `kerf`, máquina; grosor → `real`, cupón, nominal. La página puede devolver el bloque tal cual. Al cambiar de máquina tiene que quitar `kerf` y `coupon`. Con cúter: `bed: null` y no cuenta el cupón.
**`support.why[].code`**: por forma `family, wings, shape, breaks, dihedral, sweep, height, tail, engine, body, gear` (pueden salir varios); por tamaño, uno solo: `span, web, spar, rod, joint, servo, side`. Dos reglas más de tamaño, de §3.6 y §3.7: sitio para el servo (≥ 8,5 mm) y lateral junto al ala ≥ 25 mm.
**Piezas**: además `name_mirror, group, t_real, refs, feats [{id, kind, w, depth, mate, joint, pts}], pieces ["a","b"], sheets [nº]`; `engrave` y `refs` son `[{pts, closed}]`. **Listones**: además `d, group, mass_g, where`.
**Piezas en la plancha**: `mirror: true` = esa copia es la izquierda; el número va `7R`, `7L`, `7aL`.
**`model3d`**: `group` es el color (`b_ply`…); además `kind` (grupo de la pieza), `mat` y `tip` («Costilla 4 — balsa de 2 mm»; el número va en `num`).
**`summary.buy`**: `[{kind: board|ply|stick|rod|glue|cover|hardware, mat, t, size, qty, text}]`; `materials` son esos textos; `steps` y `notes`, textos. **`summary.cg`**: `{x, from_le, battery_x, battery_from_firewall, nose_cut, lead_g, lead_at}` (mm y g).

#### Precisiones del ala [E1, 23 dic] (`balsa_wing.build`, ya hecho)
**Piezas** (ids): `web`, `rib_0`…`rib_N`, `web_pack_1`…, `rear_spar`, `skin_d_top`, `skin_te_top_1`…, `cradle_1`…`3`, `servo_frame`, `skin_d_bot`, `skin_te_bot_1`…, `skin_c_top`, `skin_d0_bot`, `skin_c_bot`, `clamp_plate`, `tip_rib` (punta recta) o `tip_plate` + `tip_gusset_1`, `2` (redonda), `ail_bot`, `ail_rib_1`…, `ail_horn`, `ail_spar`, `ail_top`, `gauge_le_1`, `2`. Listones: `cap_top`, `cap_bot`, `le`, `rod_1` (detrás del alma), `rod_2` (delante). `clamp_plate` la hace el ala, no el cuerpo.
- **`BPart.final`**: contorno ya montado (costillas y alma **sin pies**). `out` es lo que se corta. `sols` y `model3d` usan `final`; `p.solids(feet=True)`, la pieza con pies. El armado: `out` hasta que se cortan, `final` después.
- **`BPart.cut_ok`** (sólo `web`): tramos `(u0, u1)` donde se puede partir; ya sin pies, sin las dos primeras bahías y fuera de las varillas. **`p.x0`** en costillas, cunas y plantillas: X del avión (antes de incidencia) del origen local.
- Chapas: curvas, sin `place`; su 3D es un `Shell` en `extra`. `p.at(s, x)` pasa de (estación, X) a la plancha.
- El borde de ataque en 3D ya va lijado (`Stick.shape`); lo que se compra es `sec`. Si pide más de 15 mm de alto, `qty` es 4: dos listones pegados.
- Cada varilla lleva su propia altura: la de delante sale más baja, porque ahí el perfil ya cae.
- Punta recta: la última costilla va 3 mm más adentro, para que con `tip_rib` la envergadura sea la del diseño. `tip_rib` lleva el perfil entero.
- Alerón: `ail_bot` empieza en `x_bisagra + h·tan 27°`, con h = lo que baja ese canto desde el eje; `ail_spar` apoya en ese canto. El listón se corta recto (`(h − 2e)/cos 27°` más 0,2·e) y se lija a ras su canto de arriba: en 3D se dibuja ya lijado, así que es un `Shell` en `extra`, sin `place`, como las chapas. `info["aileron"]["pieces"]` = ids en orden de armado.
- `ail_bot` lleva grabadas por dentro la huella de cada costillita y la línea del listón, con su número al lado: `BPart.notes = [(punto, pieza)]` → `paths` con `type:"text"`, `role:"note"`.
- Números de las piezas muy pequeñas (`balsa_sheets.SMALL`): de 3 a 2 mm y sin la letra del lado (dándoles la vuelta valen para los dos). Van a ≥ 0,5 mm del corte. Con esto llevan número todas las del alerón en los 28 casos.
- Marco del servo: lengüetas en las dos puntas; en esas dos costillas el pie de atrás va en medio del marco. Muesca de 7 mm para el brazo, hacia la punta, si cabe.
- Servo plano: en `glider` quedan 7,85 mm libres y en `motoglider` 8,3; se avisa. Los demás, 12,96 o más con servo de 9 g, y 11 a 12 en `bush` y `trainer_low` mínimos (servo plano).
- Si el marco llega a la chapa de delante del alerón, va por dentro de ella (hundido `e`). 
- Unión de `glider` medida en los polígonos donde el alma es más baja: 5,1 N/mm² (la regla la mide en la raíz: 4,9).
- `face()` ya cuenta el grueso del borde de salida (`e`, hasta 0,75 mm más por cara que el diseño).
- Pruebas: `test_balsa_fit.py [tipos] [mm|in] [corto|raros] [avion]`; `common(m, b, st, skip)` es la parte común para cuerpo y cola.
- Cable del servo: Ø 10 donde caben 5 mm de marco; si no, ojal de 9 × 5 (marco 2,4) o de 9 × 4 (1,9). Sale al cuerpo por un agujero de Ø 10 en la chapa del centro.
- El centro no lleva costilla de relleno si mide hasta 1,3 veces la separación.
- **`info`** además de lo de §11.1: `face(X, Y, up)` → Z de la cara de fuera del ala (con `dz` y diedro; para el asiento y las cuadernas); `seat` = esa curva en `Y = yc`; `tongue {part, feat, x0, x1, z, h, w}` (la unión con F2 la crea el cuerpo); `bolts [{X, Y, z0, z1}]` (lado derecho); `rods [{x, z, y, d}]`; `ribs` (las `BPart`), `stations`, `r1`, `rv`, `web_last`, `cap_last`; `table` y `cradle` (n de la mesa y de la base de las cunas); `lift` = `b·sin γ`; `servo {xyz, big, room, ribs}`; `cable` (dónde sale); `aileron {hinge, layers, skin, s}`; `panel`.

#### Precisiones de planchas y archivos [E3, 23 dic]
- **Trozos de tabla no siempre iguales.** Si algo no cabe en los trozos iguales de §4.1 y la máquina admite uno más largo, se usa ése: lo que no se parte (costilla del centro de `trainer_low` máximo), el lateral si así la unión no cae bajo el ala ni junto a una cuaderna, y el alma si así lleva menos cortes. Las demás piezas rellenan primero esos trozos.
- Por eso cada plancha lleva **`per`** = cuántos trozos así salen de una tabla, y `balsa_sheets.tables(planchas de una misma madera)` dice cuántas tablas enteras hay que comprar. **`balsa.to_plans` cuenta por superficie y se queda corto con los trozos largos: tiene que usar `tables()` (E1).**
- El texto del número puede llevar **`angle: 90`** (pieza estrecha tumbada). Nunca cae en un pie.
- Lo que no cabe ni así no sale en ninguna plancha (`parts[].sheets` vacío), avisa en rojo y el LÉEME lo lista.
- Los tapajuntas se llaman `<pieza>_splice_<n>`, van justo detrás de su pieza y añaden su unión. Una pieza que `fit_parts` deja entera en un trozo largo tiene `pieces` vacío.
- Un agujero de varilla puede quedar a menos de 1,5 mm del borde de la costilla: manda el 0,5 de §3.5 (el más justo hoy, 0,84 mm en `glider`).
- `balsa_pdf.count(plans, model, kind, page)` = cuántas hojas saldrían, para decirlo antes de descargar.

#### Precisiones del cuerpo, la cola y el peso [E2, 23 dic] (`balsa_body`, `balsa_tail`, `balsa_mass`, ya hechos)
**Firmas que cambian**: `elec(d, raw)`, `nose(d, S, F, wing_info, ctx, model)` y `sum_up(model, d, S, F, ctx)`. El tipo de avión (`assist.type`) sólo está en el diseño crudo, y sin él no hay electrónica como la de la página.
**Cuerpo**
- Cuadernas cada 88 mm como mucho (no 120): así cada pieza de techo y piso sale de una tabla de 100 y su unión cae en una cuaderna. Entre la bandeja de la batería y F3 no hay ninguna de relleno (van los servos y la placa del ala): hueco de hasta 124 mm; ahí el piso lleva `deck_splice_N`.
- Tres formas: marco cerrado (detrás de F3); **U abierta por arriba** entre F1 y F2 y, con ala alta, debajo del ala; **U boca abajo** encima del ala baja. Así la batería entra por la tapa y pasa de largo. La última va maciza, 3 mm antes del final del lateral; la del rebaje de la cola, 3 mm antes del escalón: ninguna ranura queda abierta.
- **Bandeja de la batería en dos piezas** (`battery_tray_1` y `_2`), una a cada lado de F2, en un mismo plano **inclinado** (de −4,5° a +1,9°): la recta más baja que pasa a 10 mm de la panza y, con ala baja, a 3 mm del ala. A 0,25 del alto y horizontal, en `trainer` no cabía la batería por F2. Lengüetas en los laterales, muescas para las patas de las U, ranuras de 20 × 3 para la correa. Si la de delante no cabe en la máquina, se parte en una cuaderna (`_1`, `_2`, `_3`).
- F2: con ala alta lleva ≥ 4 mm de madera por encima de la ventana de la lengüeta, porque es lo que sujeta el ala en vuelo; si no caben (`bush`), F2 asoma por el techo en el centro. Con ala baja, F2 llega hasta la cara de fuera del piso.
- Tapa plana (veta a lo largo) en el tramo casi recto del techo, de 70 a 240 mm, lo más cerca posible del ala. Si el techo es curvo, no llena todo el hueco. Piezas `hatch`, `hatch_tab`, `hatch_rest`.
- `doubler_N` (b > 1200): un paño por hueco, entre cuadernas y listones. **E3: en esos huecos el tapajuntas del lateral tiene que ir encima del refuerzo** (3 mm más adentro) o no ponerse: hoy se dibuja en el mismo sitio. `info["doublers"]` = [(X0, X1)].
- Tren: `gear_plate` y `gear_plate_nose` en la panza (1 mm por fuera). **Con ala baja, el tren principal cae bajo el ala**: `gear_plate` son dos placas pegadas por debajo del centro del ala, de R0 a R1. Con W > 2, dos capas de 3 (no hay abedul de 6).
- Sin motor, el morro en punta del diseño se hace romo: una caja no se cierra así.
**Cola**
- El corte de dentro del elevador empieza a 4 mm del centro, o más si la bisagra del timón va más adelante que la del elevador (`trainer_low`, `bush`: el timón girado lo tocaba).
- Las lengüetas de la deriva asoman 6 mm por debajo del estabilizador, para pegar ahí los triángulos.
**Piezas al través** (`deck_*`, `doubler_*`): clase `balsa_body.Across`; sin `place`, curvadas con `p.curve = (curva, w0, w1, espejo)`, y local = largo desarrollado.
**`info` del cuerpo**: `X0, X1, x_h` (rebaje de la cola), `x_last, zs, ts, t_ply, hinge_x, firewall (X de delante, de detrás), formers [{id, x, t, kind}], trays {battery [X, X], z(X), phi, servo {x, z, y, x0, x1, room}}, battery (zona del centro de la batería), gate (ancho y alto libres en F2), servo_x, esc_x, bolt_x, plate_z, hatch, seat, doublers, deck_area`; funciones `half, inner, ztop, zbot, lon`. **De la cola**: `hinge_x, zs, t, y_elev, rudder` (línea de bisagra)`, tabs, size`.
**Peso**: `mass_items` lleva también el equipo, con `kind: "estructura"|"equipo"`; `mass_total_g` es el avión listo para volar, con batería; `sum_up` da además `structure_g`. `battery_from_firewall` se mide de la cara de delante del cortafuegos al centro de la batería. Los servos de flaps no se cuentan (van fijos), aunque `elec()` los trae como la página.
**Resultado** (mm): estructura de 245 a 1217 g (36 a 57 % de la meta), batería en su zona y sin plomo en los 14 casos, en mm y en pulgadas. Un planeador **sin motor** sí puede pedir unos gramos de plomo: se avisa.

#### Precisiones de la página [E4, 23 dic] (`balsaui.js`)
- **`window.plane.balsa`**: `support()`, `check(d)` (sólo la forma), `pick(fn)` (elegir balsa; si no sale, abre la tarjeta), `plans()`, `get(kind)` con `svg|dxf|test|plan|templates`, `fold()`, `buy()`, `params()`, `state()`, `html.make|plan|battery`. `plane.plansView()` vale igual que en foamboard. Avisos: evento `m3d:balsa`. `plane.simple.resize(mm)` es nuevo.
- La página manda el diseño **sin** `foam`, `radio`, `paint` ni `balanceLab`, y rehace las piezas si cambia algo de lo demás menos `name` y `build`.
- **Tamaño**: si por forma sí sale y falla el larguero, se ve al llegar la respuesta de `/balsa`: el método sigue en balsa, el panel enseña el motivo y el botón, y la vista se queda con el avión de siempre. Nunca cae a impresora 3D. Si el único problema son los flotadores, el arreglo es quitarlos.
- **3D** (cambia §11.3): `INNER` += todos los `b_*` menos `b_skin`. Una placa con `soft: true` (chapas y lateral izquierdo; lo pone `balsaui.js`) va al 30 % y desaparece en «Ver por dentro».
- **Visor**: `LINES` lleva `engrave`, `hole` y `out` con `only:'balsa'`; el tipo de las líneas en los datos no cambia (`cut` + `hole`). Tocar una plancha la acerca.
- Pasos de Avanzado: `balsa-build` se llama «Madera» en la barra («Construcción» no cabía en 360 px) y `balsa-files`, «Planchas».
- **Archivos**: `<avion>_laser_svg.zip`, `<avion>_laser_dxf.zip`, `<avion>_prueba_svg.zip`, `<avion>_plano_<papel>.pdf`, `<avion>_plantillas_<papel>.pdf`.
- `share.js` deja pasar las claves `balsa1.5` (con punto): si no, un enlace perdía esa medida.
- En cúter no se dice cuántas hojas de papel salen: la respuesta de `/balsa` no lo trae.

#### Precisiones del constructor [REV2, 23 dic] (avión montado por programa desde los contornos del SVG; `test_balsa_armar.py`)
- **Tapajuntas del lateral**: chocaba con la bandeja de la batería (2 a 2,4 mm) o con el refuerzo. Ahora esquiva bandejas, placa del ala y cuadernas (puede salir en dos trozos, encima y debajo de la bandeja) y **con refuerzo (b > 1200) no se pone**: el refuerzo cruza la unión. `_side_splice` devuelve una lista.
- **Corte del alma**: nunca en la bahía del servo si hay otra.
- **Partir el lateral a lo largo** (`_strips`): no roza la punta de una ranura. Antes `bush` máximo en pulgadas no daba ZIP.
- **Lengüetas de las bandejas** (`Body.tab_spots`): lejos de las patas de las cuadernas y de las juntas del refuerzo; la junta de dos paños, lejos de la placa del ala. Si no, la ranura salía del refuerzo y no había ZIP.
- **Alerones**: (la pila de capas ya no existe: ver §3.6).
- **Listones en cuesta** (`bush`): el eje, la muesca y el refuerzo cuentan lo que el listón crece a plomo. Si la curva pide menos de unos 22 cm de radio, `where` dice que se corte ahí.
- **Contrachapado**: si algo no cabe con la plancha a lo largo y sí a lo ancho (30 × 20 en vez de 30 × 15), se usa a lo ancho (`board_turn`).
- **Unión**: el esfuerzo se mide donde el alma es más baja, no en la raíz: `glider` da 5,3 y pasa a refuerzos de **abedul** (límite 6).
- **Compra**: el 15 % de más va sobre lo que se gasta, no sobre tablas ya redondeadas (pedía dos planchas de abedul para dos piezas).
- **Orden**: la bandeja de la batería entra en las cuadernas en U **antes** de meterlas en el lateral; después ya no puede. Lo dicen el armado y los pasos.
- La tapa del larguero asoma hasta 0,5 mm por una esquina (la cara del ala no es plana): se lija; lo dice el paso.
- Textos nuevos: `docs/avion/tests/i18n/balsa_EN.txt`.

#### Precisiones de la revisión como persona nueva [23 dic] (sólo página)
- **`balsa.balance()`** (`balsaui.js`, lo llama `balanceNow()` de `plane.js`): el equilibrio de `summary.mass_items` y `summary.cg` con la forma de `balance3()`. Sin él, «Equilibrio» ponía la batería del entrenador en X 30 mm (la de verdad va en X 275) y en los aviones por partes sumaba dos veces motor y batería.
- `summary.mass_total_g` es el avión **listo para volar**; el peso de la madera es la suma de `mass_items` con `kind: "estructura"`. `structure_g` no llega en el JSON.
- **«Beta» va arriba** del paso 2, no al final. Con cúter o con un taller de corte dice otra cosa: ahí no hay prueba que descargar.
- **Armar en el teléfono** (`balsa.css`): texto a todo el ancho y entero, flechas abajo con la lista de pasos en medio; «Seguir solo» y «Lenta» no salen en menos de 620 px.
- Un avión que no sale no pide `/balsa/fold` por adelantado ni ofrece «Qué comprar».
- **Diccionario:** en el inglés los huecos son siempre `{}`. Con `{#}` salía escrito «Former {#}» en la página y en los PDF, también en foamboard. `dict.py` lo corrige y `test_i18n.py texts` lo vigila. Las claves que acaban en `″` van con `!` delante; si no, salía `1/32″″`.
- Prueba: `test_balsa_ui.py --real novato`.

---
## 5. Acomodo en planchas (`balsa_sheets.py`)
1. `fit_parts()` (§3.9). 2. Agrupar por `(mat, t)`. 3. Acomodar cada grupo en su tramo. 4. Numerar planchas seguidas: balsa de fina a gruesa, chopo, abedul.

- Copiar la idea de `foamboard._nest`, `_raster` y `_free_positions` **en el módulo nuevo, con parámetros propios**: celda 1 mm, separación 2 mm (3 en contrachapado), margen 3. **No tocar las constantes de `foamboard.py`.** Las funciones puras (`_fast_len`, `_fft_shape`) se pueden importar.
- **Veta:** el largo del tramo es la veta. Balsa: sólo 0° y 180°. Contrachapado `free`: además 90° y 270°. **Si no cabe con su veta, no se gira nunca**: aviso `bad`. La copia izquierda va en espejo.
- Orden por área; primer hueco más abajo y a la izquierda. Aprovechar que muchas costillas son iguales: guardar la transformada por contorno.
- Aprovechamiento mínimo buscado [D]: 45 % de media en los grupos con más de una plancha (con estantes de rectángulos salía 15–35 %).
- Etiqueta en la pieza: número y `R`/`L`, letra de una sola línea, 4 mm (3 en piezas pequeñas). Nunca encima de un corte ni a menos de 1 mm; si no cabe, sólo en la guía. En costillas, además, la línea del larguero y las de cortar los pies.

---
## 6. Archivos (`balsa_laser.py`, `balsa_pdf.py`)

### 6.1 Rutas
| Ruta (POST, cuerpo = diseño) | Devuelve |
|---|---|
| `/api/plane/balsa` | JSON §4.3 |
| `/api/plane/balsa/fold` | JSON de armado (§7) |
| `/api/plane/balsa/svg?kind=test` / `?kind=sheets` | ZIP: cupón / planchas |
| `/api/plane/balsa/dxf?kind=test` / `?kind=sheets` | lo mismo en DXF |
| `/api/plane/balsa/pdf?kind=plan` / `?kind=templates` `&page=` | PDF: plano de montaje 1:1 / plantillas para cúter |

Los nombres `svg`, `dxf`, `pdf` y los parámetros `kind` y `page` no son casuales: `engine.js` (DOCS), `ready.js` y `public.py` (QUERY) ya los dejan pasar. SVG y DXF van en ZIP distintos para que el SVG, el principal, no obligue a bajar ezdxf (2,6 MB) en el navegador.

### 6.2 SVG y DXF: formato exacto
- **SVG**: `width="333.3mm" height="100mm" viewBox="0 0 333.3 100"` (separado por espacios), 1 unidad = 1 mm. Tres `<g>` en este orden: `MARK`, `CUT_IN`, `CUT_OUT`; sin `transform`. Sólo `<path>`, uno por contorno, tres decimales sin exponentes, y en cada uno `style="fill:none;stroke:#RRGGBB;stroke-width:0.025"`.
- **Colores = orden de trabajo**: `MARK #000000` → `CUT_IN #0000FF` → `CUT_OUT #FF0000`.
- **Prohibido**: `<text>`, clases, `<style>`, `<defs>`, rellenos, discontinuas, `<use>`, imágenes, **el borde de la plancha** y las `refs`.
- **DXF**: ezdxf, R2000, `$INSUNITS=4`, `$MEASUREMENT=1`, sólo `LWPOLYLINE`, medidas en mm (el LÉEME: «si sale 25,4 veces más grande o más pequeño, elige milímetros al importar DXF») [R], mismas capas y color ACI 7 / 5 / 1 puesto también en cada entidad.
- **Eje Y** [R]: la geometría y el DXF van con Y hacia arriba; el SVG, `y_svg = alto − y`. Sin eso el SVG sale en espejo: números al revés y piezas R y L cambiadas. Prueba: SVG y DXF, vistos en pantalla, iguales.
- Las muescas y ranuras abiertas forman parte del contorno exterior. Cortes siempre cerrados; única excepción, las 9 rayas interiores de la fila del cupón. Letra propia de una línea: `0-9 A-Z - .` y flecha (el cero lleva raya).
- Punto de partida: `laserfmt.py` (`write_svg`, `write_dxf`, `offset`, `read_svg`, `read_dxf`, `check`).
- **No usar** `foamboard.sheet_svg` ni `sheet_dxf`.

### 6.3 Kerf
`offset(P, k/2)` a inglete: exterior hacia fuera, agujeros hacia dentro del agujero, `MARK` sin tocar. `k` por material. Se aplica **al escribir**, una sola vez. [P] 80 costillas de los 7 tipos con k = 0,15: ningún cruce y el área crece perímetro × k/2. Si un contorno se cruza al desplazarse, error, nunca archivo malo.
Puentes (`tabs`): 2–4 de 0,6 mm; apagado; sólo en Avanzado, y avisando de que abren el contorno.

### 6.4 Cupón de prueba, uno por material y grosor (110 × 45 mm, sin compensar)
1. Fila de 10 cuadros de 10 mm con cortes compartidos: 9 rayas sueltas en `CUT_IN` (se cortan primero) y un rectángulo de 100 × 10 en `CUT_OUT` [R]. `check(kind="test")` admite sólo esas 9. Se juntan y se mide `m`: **`kerf = (100 − m)/10`**, válido de 0 a 0,5.
2. Siete ranuras `A`…`G` de ancho dibujado `t_nom − 0,3 … + 0,3` (paso 0,1) y una lengüeta para probar. «¿Cuál entra justa, sin forzar?»: **`t_real = t_nom + δ + kerf − hol`**.
3. Raya grabada de 100 mm: si mide 133 o 75, el LÉEME dice qué cambiar (96 o 72 ppp).

Sin respuestas se usan los valores de la máquina. Cambiar una respuesta rehace todo: grosor → ranuras → costillas y alma.

### 6.5 ZIP de láser
```
<avion>_laser_svg.zip
  LEEME_PRIMERO.txt   planchas/01_balsa_1mm_333x100_k015.svg …   lista_de_piezas.csv   manifest.json
```
LÉEME (corto): qué madera va con cada archivo; corta primero la prueba; negro marca, azul corta por dentro, rojo corta por fuera, en ese orden; **deja «Kerf offset» en 0: ya está puesto**; con «taller o servicio» dice lo contrario: «SIN compensar: hay que añadir el kerf» [R]; el abedul de 3 mm puede no cortarse con un diodo de 5 W: son 2 o 3 piezas, se pueden hacer a mano con segueta usando la plantilla [R]; en máquinas de universidad el azul puede no cortar; potencia: prueba en un recorte (el archivo no lleva potencias); mide la raya de 100 mm; nunca PVC, vinilo ni foamboard en el láser; no dejes la máquina sola, saca el humo, usa gafas. Nombres ASCII. `manifest.json`: versión, medidas, kerf, trazos por operación, metros de corte, sha256.

Con el ZIP en inglés, carpetas y nombres también (`sheets/`, `test/`, `liteply`, `birch`, `README_FIRST.txt`, `parts_list.csv`): los pone `balsa_laser`, no `i18n.zip_out`, y así los sha256 del manifest valen [E3].

**Antes de entregar un ZIP** se relee lo escrito y se pasa `check()` (§9.3). Si algo falla: error claro, no se entrega.

### 6.6 PDF
Escritor propio en `balsa_pdf.py` con `fb._Canvas`, `fb._pdf_doc`, `fb._tiles`, `fb._row_label`; portada y leyenda nuevas (las de `foamboard` hablan de espuma). Kerf 0, línea de 0,2 mm, regla de 100 mm a lo ancho **y** a lo alto en cada hoja, y el cuadro entero de 100 × 100 en la portada y en las hojas donde cabe sin tapar nada [E3: en cada hoja gastaba un tercio del papel], cruces de unión, solape 10 mm.
- **`kind=templates`** (cúter): **cada pieza entera en una hoja si cabe**, varias por hoja, con nombre, número, cantidad, madera, flecha de veta y ranuras; las que no caben, en mosaico. Una sola plantilla por pieza aunque lleve varias copias.
- **`kind=plan`** (plano de montaje a escala real): (1) semiala derecha en planta: larguero, costillas con número, borde de ataque, chapas, varillas, pies, alerón y servo; (2) la izquierda; (3) cuerpo de lado y en planta, con cuadernas; (4) cola. Una hoja de portada con un dibujo del mosaico, lo que hay que comprar y los pasos en texto.
- `page=Full`: una página por dibujo.

---
## 7. Vista 3D y armado paso a paso

**Vista 3D**: `model3d` con `foam_v3._model3d(parts, extra)`. Clases nuevas: `balsa_geo.Shell` (chapas curvas: rejilla de estaciones × puntos, con grosor). Se dibuja con el **mismo** `createFoam3D` de `foamui.js` (comparte el grupo «alt»; dos instancias se borrarían una a otra). Colores nuevos en `FOAM_COLORS`: `b_balsa 0xe6cfa0, b_ply 0xc79a63, b_birch 0xd9b98a, b_pine 0xe0b070, b_skin 0xf0e2c0, b_ctrl 0xf2a65a, b_rod 0x3a3f47`. Por defecto la chapa y el lateral izquierdo van semitransparentes: lo bonito es la estructura. «Ver por dentro» los quita del todo. Globo: «7 · Costilla 4 — balsa de 2 mm».

**Armado** (`balsa_fold.py`, `/balsa/fold`): el contrato de `foam_fold_spec.md` §2, para usar `foldlab.js`.
- Cada pieza = una cara (`facets:[f0]`, `w:[0,t]`), `hinges:[]`, `strips:[]`. Laterales: hasta 10 franjas verticales unidas por `hinges` de `kind:"curve"`. **Chapas curvas, listones, varillas, motor y batería van en `extras`** (malla ya en su sitio, con su `step`), y el texto del paso dice con qué número de plancha se corresponden.
- `t: 3`. `joints[].kind`: `blanca`, `encaje`, `bisagra` y, nuevos, `epoxi` (0x8fd14f) y `ciano` (0x5bd0e6). Letras como en foamboard.
- **Invariantes**: la pieza + `M` coincide con `model3d` a 0,1 mm; todas las copias salen en un solo paso; cada pieza se une a otra ya puesta (o es la primera de su grupo); la pieza entra por `dir` sin atravesar las que ya están (muestreo como en `foam_fold`).

#### Precisiones del armado [E5, 23 dic] (el código ya es así: `balsa_fold.py`, `foldlab.js`)
- **`balsa_fold.fold(pl, model, raw=None)`** hace la respuesta con lo que da `balsa.full(raw)`; `fold_json(raw)` la guarda en caché por `hash`. Avión que no sale: `ValueError` con el motivo (la ruta ya contesta 409 antes).
- **Qué va en qué paso lo dice el `id` de la pieza** (tabla `RULES` de `balsa_fold.py`; después, el `group`). Una pieza nueva con otro nombre: añadirla ahí. Un `*_splice*` va con la pieza que une. Las costillas sin ranura del alma (la punta de `glider` y `motoglider`) van en el paso de los listones.
- **Tolerancias**: piezas planas 0,1 mm; laterales, techo, piso y refuerzos curvados, 1 mm (10 franjas rectas; sale ≤ 0,63). **El 30 % de `foam_fold` no vale en madera**: una costilla metida por debajo sólo choca en los 3 mm del alma, el 0,7 % de sus puntos. Aquí el límite es 0,4 %.
- **Pies**: en `parts[].strips` y fuera de la cara; `parts[].trim` = paso en que se cortan. `parts[].until` = último paso en que se ve una cuna.
- `steps[].key` = nombre fijo del paso (`web, ribs, root, rear, top, flip, bot, left, join, centre, tips, ail, side1, formers, side2, plates, floor, roof, mount, stab, fin, ctrl, film, gear, balance`). `steps[].slides: [{copies, dir}]` = algo que ya se ve y se acerca (la semiala izquierda, al unirlas). `moves[].name` = cómo se llama el conjunto que espera aparte.
- `joints[].with` = id del `extra` (chapa, listón o varilla) con el que se pega; entonces `a` y `b` son la misma copia. Una letra por familia: todas las costillas con el alma son la misma.
- `extras[]`: `made` (se corta de una plancha), `first` (llega antes que las piezas), `far` (cuánto se aparta al despiezar). `copies[].split` = va en trozos; su `sheet` es el del trozo «a».
- El ala se arma y se ve **ya en su sitio del avión**, no boca abajo: en esos pasos la cámara mira desde abajo y el texto lo dice.
- En `foldlab.js`, `words()` distinto de null deja sólo «Paso a paso»: sin planchas, sin doblar, sin «Pieza por pieza» ni «Por partes».

**Orden fijo** (se saltan los que no tocan):
1. Preparar: pegar de canto lo partido, separar por números.
2. Semiala derecha: alma de pie sobre el plano → costillas desde arriba, en seco → escuadra → cola → refuerzos del alma (R0 a Rv) y R0 contra el extremo oblicuo.
3. Larguero trasero, tapa de arriba, listón del borde de ataque.
4. Chapas de arriba. Secar en la mesa.
5. Dar la vuelta **sobre las cunas**, cortar los pies, tapa de abajo, marco del servo y cable, chapa de abajo de Rv a la punta y borde de salida. Secar en las cunas: aquí queda fija la torsión [R].
6. Semiala izquierda: igual, en espejo.
7. **Unir**: varillas con epoxi en los agujeros y a lo largo de los refuerzos (se llega por abajo: esa parte sigue abierta), R0 contra R0, una punta levantada a su altura.
8. Placa de tornillos, `skin_d0_bot` y chapas del centro; tira de fibra de vidrio de 40 mm con epoxi alrededor de la unión [R]; punta; lijar con las plantillas.
9. Alerones: `ail` (el derecho, por dentro: chapa de abajo, costillitas, listón), `ail_l` (el izquierdo, en espejo) y `ail2` (chapa de arriba y cinta). Sin costillitas, todo en `ail2`.
10. Cuerpo: un lateral sobre la mesa → cuadernas y bandejas → otro lateral, en seco → escuadra → cola.
11. Listones, cortafuegos con epoxi, placa del tren y de los tornillos del ala.
12. Piso y techo; tapa.
13. Cola: estabilizador a escuadra con el ala, deriva a 90°, mandos.
14. Entelar. 15. Servos, motor, batería. 16. Equilibrio.

---
## 8. Peso y equilibrio (`balsa_mass.py`)
- Pieza: área × `t_nom` × densidad, sin aligerados inventados. Cola: 6 % de la madera. Lámina: 36 g/m² (b < 900), 50 (≤ 1300), 70 (más), sobre 2,06 × superficie de ala y cola + caras del cuerpo. Herrajes: 12 g + tren (0,05·W).
- `mass_items`: Ala, Cuerpo, Cola, Lámina, Pegamento, Herrajes, cada uno con su X.
- Equipo [R]: **la misma cuenta que ya enseña la página** en «Electrónica»: `electronics` (`sizing.js`, clásicos) y `electronics3` (`sizing3.js`, v3), pasadas a Python en `balsa_mass.elec(d)` con `data/types.json`. Una prueba compara las dos en los 21 casos (± 1 g). Nada de `0,19·W` y `0,17·W`: daba el doble de motor (141 g en `trainer`; son 58 + 18 de variador) y mandaba la batería detrás del ala. Sitios: motor + hélice en `X0 − 18`; variador junto a F2; receptor y cables bajo el ala; servos en su bandeja.
- **CG**: `ac.flight_stats(d)["cg_x"]` es el objetivo (+0). Se despeja la X de la batería; zona permitida, de `X0 + 15 + largo/2` a `x_BA + 0,60·c − largo/2`. Si no llega ni acortando el morro (§3.7): plomo necesario en el morro o la cola, en gramos. Texto: «La batería va a N mm del cortafuegos».
- **Comprobado en la revisión, avión entero en números [R]** (± 15 %):

| | estructura con lámina | total | meta del diseño | batería: centro en X | antes (bandeja sólo hasta F2) |
|---|---|---|---|---|---|
| `trainer` 1 m | 320 g | 562 g (34 g/dm²) | 740 g | 253 (BA del ala en 243) | pedía 321, tope 212: **no equilibraba** |
| `glider` 1,5 m | 404 g | 608 g (30 g/dm²) | 760 g | 226 (BA en 344) | pedía 350, tope 314: **no** |
| `biplane` 1 m (no sale en la v1) | 668 g | 1093 g (47 g/dm²) | 1630 g | 338, con morro 1 cm más corto | pedía 403, tope 251: **no** |

  Los 14 casos pesan de un 16 a un 33 % menos que la meta: bien, vuelan más despacio. Las cuentas de resistencia siguen usando la meta (del lado seguro).
- Referencia del ala sola [P], optimista porque no lleva todos los refuerzos (súmale unos 10–20 g por Rv, `web_pack` y fibra): `trainer` 116 g (7,0 g/dm²), `sport` 138, `trainer_low` 147, `stol` 100, `glider` 122, `motoglider` 107, `bush` 162. Los 14 casos: 5,7 a 9,9 g/dm².

---
## 9. Pruebas

Cada encargo trae la suya en `docs/avion/tests/`; todas corren con `.venv/bin/python` y `heavy.sh`, salen con error si algo falla y usan los 21 casos de §1.1, en mm y en pulgadas. **Se comprueba lo construido con otra cuenta**, no con la misma función.

### 9.1 Encajes (`test_balsa_fit.py`)
1. Cada `joint` tiene sus dos `feat`, y cada ranura, muesca y lengüeta está en un `joint`. Ninguna huérfana.
2. **Ancho**: medido en el polígono (no en `feat.w`) = `s(A,B)` ± **0,05 mm**.
3. **En 3D**: se llevan las dos piezas al avión con su `M`; en `cross`, la suma de los dos fondos = altura del alma ± 0,05 y los fondos se tocan a ± 0,05; en `tab`, la lengüeta cae dentro de su ranura con 0 a 0,3 mm por lado.
4. **Nada solapado**: muestreo con `Sol.sample/inside` entre todos los pares cercanos; metido como mucho 0,1 mm. Varillas contra alma, servo, tapas y tornillos.
5. Costilla + chapa = perfil del diseño a ± 0,1 mm (contra `Surf.outline`, no contra `panel()`), salvo por detrás de donde el perfil mide `2e`: ahí el borde queda hasta 1 mm por cara más grueso.
6. Todos los pies de una semiala, en un mismo plano a ± 0,05; torsión medida entre la primera y la última = `twist` ± 0,1°.
7. Diedro medido con las dos semialas unidas = el del diseño ± 0,2°.
8. Mandos a ±25° sin tocar nada; bisagra del elevador recta (X constante a ± 0,05).
9. **Unión [R]**: cada varilla cruza R0, R1 y Rv; brazo y esfuerzo de §3.5 recalculados desde los polígonos; la lengüeta atraviesa F2.
10. **Cunas [R]**: apoyadas en la mesa, su borde coincide con el extradós a ± 0,1 en las tres estaciones, en las dos semialas.

### 9.2 Piezas y planchas (`test_balsa_sheets.py`)
Contornos cerrados, antihorarios, sin cruces, sin lados < 0,05; agujeros dentro, a ≥ 1,5 mm del borde y entre sí (los de la varilla, ≥ 0,8 [E1: en `glider` y `motoglider` quedan paredes de 0,84 a 1,2: no hay más alto; los tapa la chapa]); detalle mínimo 1 mm. Copias en planchas = `qty` de la lista. Todo dentro del margen y a ≥ 2 mm. **Veta**: giro 0/180 en balsa, siempre. Ninguna pieza mayor que el tramo. Partidas y vueltas a juntar = pieza original (área ± 0,1 %). Con las 8 máquinas en `trainer` y `bush`.

### 9.3 Archivos (`test_balsa_files.py`)
- Releer SVG (como LaserGRBL: 96 ppp, color sólo en `style`) y DXF (ezdxf `audit()` sin errores, AC1015, mm): mismas piezas y medidas que la geometría + kerf a **0,002 mm**; ranura dibujada + kerf = pedida a 0,01.
- Lista blanca de etiquetas, capas, colores y orden; sin trazos repetidos ni solapes parciales de segmentos alineados.
- Diez fallos provocados (los de `t.py`) y que los detecte los diez.
- Cupón: con `m = 98,4` y ranura `E` da kerf 0,16 y `t_real = t_nom + 0,1 + 0,16 − hol`.
- PDF: rasterizar o leer los trazos, y medir el cuadro de 100 mm y una costilla a ± 0,1 mm; ninguna pieza cortada por el borde en `templates` si cabía.

### 9.4 Peso, tiempo y navegador (`test_balsa.py`)
- Ala entre 4,5 y 11 g/dm²; estructura con lámina entre 25 % y 60 % de `target_g`; batería dentro de su zona, sin plomo, en los 14 que salen; `X0` como en §3.7 (± 15 mm).
- 29 tipos rechazados con motivo; los 21 casos, como dice §1.1.
- `/balsa` ≤ 3 s en el PC; `/balsa/fold` ≤ 3 s más; ZIP ≤ 2 s.
- **Sin OCC ni scipy, PIL, fastapi**: el arranque de `noocc.py`. Y en **Pyodide de verdad**: `test_engine.py` con `?engine=local`; ≤ 15 s en el PC, mismo resultado que el servidor (0,01 mm, salvo empates de acomodo).
- **Los planos viejos no cambian**: `test_foam.py old`, y `mech3d/foam*.py`, `aircraft*.py`, `radio*.py` sin tocar (comparar sha256 con la copia de antes).

### 9.5 Página (`test_balsa_ui.py`, con `ui_cdp.py`)
Recorridos en 390×844, 844×390 y 1366×768, en los dos idiomas: primera visita → balsa → cupón → respuestas → ZIP; cambiar a foamboard e impresora y volver sin perder nada; avión que no sale → botón → uno que sí; armado de principio a fin. Botones ≥ 40 px en móvil, nada tapado ni desbordado, 0 textos sin traducir, 0 errores en consola, 0 peticiones `/balsa` al servidor con el motor del navegador vivo.

### 9.6 Aceptación (todo a la vez)
1. Las cinco pruebas en verde con los 21 casos.
2. Una persona ve en el celular su entrenador en madera, baja el ZIP y entiende qué cortar primero, sin pasar por Avanzado.
3. **A mano, antes de quitar «Beta»**: abrir cupón y una plancha en LightBurn, xTool Studio y LaserGRBL: 3 capas en orden, raya de 100 mm, nada de más. Cortar un cupón y una semiala de `trainer`. Sin esto se puede publicar, pero como beta y diciéndolo.

---
## 10. Pantallas

### 10.1 Elegir (Simple y Avanzado)
Tres botones: `🖨 Impresora 3D · 📐 Foamboard · 🪵 Balsa`. En la ventana de primera visita (`step2`): tres tarjetas; en pantallas < 480 px, **una debajo de otra**, icono a la izquierda y ≥ 64 px de alto. En el panel: tres columnas iguales.
Si `support` dice que no, el botón **sigue ahí, en gris, con «aún no»**. Al tocarlo no cambia de método: abre una tarjeta con el motivo, el arreglo si lo hay y los 7 aviones que sí.
Para que sea inmediato, `support` se calcula también en la página: `balsaui.js` lee las reglas de `data/balsa.json` (archivo único que también lee `balsa.py`); lo del larguero lo confirma el servidor. Prueba: los dos dan lo mismo en los 36 tipos.

### 10.2 Simple
| Paso | Contenido | Botón grande |
|---|---|---|
| 1 Tu avión | como hoy, con tres botones | Siguiente: hacerlo |
| 2 Hacerlo, láser | **¿Cómo vas a cortar?** Láser / Cúter · tu máquina (lista) · cuántas planchas y de qué madera, con «Verlas» · **tarjeta «Corta primero la prueba»**: ① Descargar la prueba ② «¿Cuánto mide la fila de 10 cuadros?» ③ «¿Qué ranura entra justa?» A–G, con dibujo. Se puede saltar | ⬇ Archivos para la láser (ZIP) |
| 2 Hacerlo, cúter | papel · cuántas hojas · aviso «nueva cuchilla, varias pasadas suaves» | ⬇ Plantillas (PDF) |
| 3 Armarlo | plano a escala real (PDF) · qué comprar (madera en tablas enteras + 15 %, herrajes, pegamentos, lámina) · servos · equilibrio | 🪵 Armar paso a paso |
En el teléfono, bajo el botón del paso 2: «💻 Abrir en el computador» (ya existe), con «Los programas de láser son de computador».
Aviso fijo, pequeño, en el paso 2: «Beta: nadie ha cortado todavía estos planos. Empieza por la prueba.»

### 10.3 Avanzado
Pasos 4 y 5 pasan a `balsa-build` «Construcción» y `balsa-files` «Planchas y archivos», como hace foamboard.
- **Construcción**: tabla de lo que decidió el programa con su porqué (chapa, costillas, separación, tapa, varillas, grosor de cola). En la v1 **sólo se lee**: nada que tocar.
- **Planchas y archivos**: máquina o cama propia, tablas, mm/pulgadas, kerf y grosor medido por material, puentes, hoja; visor 2D (`plans.js`), lista de piezas, SVG, DXF, plantillas, plano.
- Se esconden: largueros y costillas de impresión, cortes, cama 3D, «Trazar», «Servos».

### 10.4 Mientras calcula
Sin planos aproximados en JS. La vista se queda con el avión de siempre, atenuado, y el cartel «Haciendo la estructura de madera…» con segundos y «Cancelar». Si falla: motivo y «Reintentar».

### 10.5 Textos (español en el código, inglés en el diccionario)
| Español | Inglés |
|---|---|
| Balsa | Balsa wood |
| Madera ligera, cortada con láser o cúter. | Light wood, cut with a laser or a craft knife. |
| aún no | not yet |
| Este avión todavía no sale en balsa | This plane can't be built in balsa yet |
| Tiene más de un ala. | It has more than one wing. |
| El ala pasa por el medio del cuerpo. | The wing goes through the middle of the body. |
| Su cola tiene otra forma. | Its tail has a different shape. |
| Así de pequeño, la madera queda demasiado fina. Desde {} cm sí. | At this size the wood gets too thin. From {} cm up it works. |
| Así de grande, la estructura no aguanta. Hasta {} cm sí. | At this size the frame isn't strong enough. Up to {} cm it works. |
| En balsa el morro va {} cm más corto, para que equilibre sin añadir peso. | In balsa the nose is {} cm shorter, so it balances without extra weight. |
| Sin tren: aterriza en hierba. | No landing gear: land on grass. |
| Hacerlo de {} cm | Make it {} cm |
| Estos sí se pueden hacer en balsa | These can be built in balsa |
| ¿Cómo vas a cortar? | How will you cut it? |
| Láser / Cúter | Laser / Craft knife |
| Tu máquina | Your machine |
| Un taller o servicio de corte (ellos ajustan) | A shop or cutting service (they adjust it) |
| Haciendo la estructura de madera… | Building the wooden frame… |
| {} planchas en {} tablas | {} sheets from {} boards |
| Corta primero la prueba | Cut the test piece first |
| Descargar la prueba | Download the test piece |
| Junta los 10 cuadros y mide la fila. ¿Cuánto mide? | Push the 10 squares together and measure the row. How long is it? |
| ¿Qué ranura entra justa, sin forzar? | Which slot fits snugly, without forcing? |
| Listo: ajustamos todas las piezas a tu máquina. | Done: every part now matches your machine. |
| Archivos para la láser (ZIP) | Laser files (ZIP) |
| Plantillas para cúter (PDF) | Knife templates (PDF) |
| Plano a escala real (PDF) | Full-size plan (PDF) |
| Marcar · Cortar por dentro · Cortar por fuera | Engrave · Cut inside · Cut outside |
| Veta de la madera | Wood grain |
| Costilla · Larguero · Alma · Cuaderna · Cortafuegos | Rib · Spar · Spar web · Former · Firewall |
| Balsa de {} mm / Contrachapado de chopo / Contrachapado de abedul | {} mm balsa / Lite plywood (poplar) / Birch plywood |
| Beta: nadie ha cortado todavía estos planos. Empieza por la prueba. | Beta: nobody has cut these plans yet. Start with the test piece. |
| Los programas de láser son de computador. | Laser software runs on a computer. |
| Nunca cortes foamboard, PVC ni vinilo con láser. | Never laser-cut foam board, PVC or vinyl. |

Reglas de texto: frases cortas, una idea; la primera vez que sale una palabra rara (costilla, larguero, kerf) se explica al lado. «Kerf» sólo en Avanzado; en Simple, «lo que se come el láser». Medidas en cm, con pulgadas al lado en inglés.

---
## 11. Encaje en el código

### 11.1 Archivos nuevos
```
mech3d/balsa.py          parámetros, support, build (orquesta), plans, plans_json, caché
mech3d/balsa_geo.py      BPart, Feat, Stick, Model, Shell, polígonos
mech3d/balsa_wing.py  balsa_body.py  balsa_tail.py  balsa_mass.py
mech3d/balsa_sheets.py  balsa_laser.py  balsa_pdf.py  balsa_fold.py
app/balsa_api.py
app/static/plane/balsaui.js  balsa.css  data/balsa.json
docs/avion/tests/test_balsa*.py, docs/avion/tests/balsa/
```
Entradas (firmas fijas):
```python
balsa.balsa_params(raw) -> dict;  balsa.support(d) -> dict;  balsa.plans(raw) -> dict;  balsa.plans_json(raw) -> str
balsa_wing.build(d, b, S, F, ctx) -> (parts, sticks, joints, info)      # info: mode, dz, yc, seat [(X,Z)…], x_le, x_te, tongue, bolts, e, rods
balsa_body.build(d, b, S, F, wing_info, ctx) -> (parts, sticks, joints, info)     # info: X0, X1, zs, ts, formers, trays, hinge_x
balsa_tail.build(d, b, S, F, body_info, ctx) -> (parts, sticks, joints, info)
balsa_mass.elec(d, raw) -> dict;  balsa_mass.nose(d, S, F, wing_info, ctx, model) -> X0      # [E2] prueba cada X0 con el cuerpo y la cola hechos; model = el ala ya hecha
balsa_mass.sum_up(model, d, S, F, ctx) -> dict                      # cuenta final, pieza a pieza
balsa_sheets.fit_parts(model, b, ctx);  balsa_sheets.layout(model, b, ctx) -> sheets
balsa_laser.zip_svg(plans, kind) / zip_dxf(plans, kind) -> bytes;  balsa_pdf.pdf(plans, model, kind, page) -> bytes
balsa_fold.fold_json(raw) -> str
```
`ctx` = `fb._ctx()`. Los textos se escriben en español y pasan por `i18n` como en `foamboard`.

`app/balsa_api.py`: `APIRouter(prefix="/api/plane")`, calcada de `wing_api.py` (importa `_foam` de `aircraft_api`) y de las rutas de descarga de foamboard (`doc_lang`, `doc_name`, `i18n.use`, `i18n.zip_out`).

### 11.2 Prohibido tocar
`mech3d/aircraft*.py`, `foam*.py`, `radio*.py`, `app/aircraft_api.py`: obliga a rehacer todo lo precalculado y puede cambiar planos ya publicados. De ellos sólo se importa. Prohibido el prefijo `foam*` o `radio*` en archivos nuevos.
Aparte, para que lo decida el orquestador: el LÉEME de foamboard sugiere «Láser / CNC» (`foamboard.py:2464`); con espuma no conviene. No se arregla en este encargo.

### 11.3 Líneas mínimas en lo que ya existe (releer justo antes; las líneas se mueven)
| Archivo | Cambio | Dueño |
|---|---|---|
| `foamgeo.js` `methodOf` | devolver también `'balsa'`; `isFoam` igual. `LINES`: añadir `engrave` con `only:'balsa'` | E4 |
| `foamui.js` `setMethod`, selector, `prepare` | aceptar `balsa`; tercer botón; al salir de foam, dejar `f3` libre; `api` expone `foam3d` y `plansView` | E4 |
| `foam3d.js` | colores `b_*`; `INNER` += `b_ply, b_rod, b_pine`; si la placa trae `tip`, usarlo en el globo | E4 |
| `plans.js` | `setKind(k)`: título, nota, `LINE_TXT.engrave` y sólo las líneas de ese tipo. Sin llamarla, todo igual que hoy | E4 |
| `plane.js` | crear `balsa` tras `foam`; `designKey` sin `balsa`; `steps()`, `onStep`, `update()` | E4 |
| `simple.js`, `simple.css`, `index.html` | §10.1–10.2; `foam()` pasa a `how()` con tres valores; `.s-two` → `.s-three` | E4 |
| `shop.js` [R] (ya existe: «Qué comprar») | su última rama es `else` = filamento: en balsa ofrecería una bobina de plástico. Rama propia con tablas, contrachapado, listones, varillas, pegamentos y lámina, desde `summary.buy`; textos en su propio diccionario. El paso 3 usa este panel, no una lista nueva. Avisar a su equipo antes de tocarlo | E4 |
| `radiolab.js` | en balsa, `ready` falso (taller de servos escondido) | E4 |
| `parts.js:55`, `community.js:159,185`, `share.js` si hace falta | clave sin `balsa`; pasos `balsa-files` | E4 |
| `foldlab.js`, `foamui.js` (la llamada a `createFoldLab`) | `H.route()`, `H.guide()` (null = sin botón), `H.words()`; `GLUE` += `epoxi, ciano`; `ready: isFoam || isBalsa`; en balsa, abrir por pasos, sin «Por partes» (`foldblocks` conoce sólo piezas de espuma) | E5 |
| `engine.js` `HERE` | `balsa|balsa\/(fold|svg|dxf|pdf)`; el guardado en disco mira también `/balsa` | E6 |
| `engine_worker.js` `prepare` | ezdxf también si acaba en `/balsa/dxf` | E6 |
| `app/browser.py` | `APIS` += `balsa_api`; patrón += `balsa\w*` | E6 |
| `app/public.py` | `ROUTES`: `/balsa` fast 60; `/fold /svg /dxf /pdf` slow 75; `DOCS`; descripción de la página | E6 |
| `app/public_worker.py`, `app/server.py` | router y prefijo `balsa` | E6 |
| `app/stats.py`, `stats_page.py`, `community.js` (la línea que clasifica la descarga) | método `balsa`; descargas `laser`, `test`, `knife`; compras de madera | E6 |
| `app/balsa_api.py`, `i18n.js` | rutas de descarga y nombres `laser_`, `plantillas_`, `plano_`, `prueba_`. **`app/lang.py` no se toca** [E6]: obligaría a rehacer los ZIP de piezas 3D ya hechos | E6 |
| `deploy/precompute.py` y `ready.js` | `slim` **igual en los dos**: quitar `balsa` de la clave de todo lo que no sea `/balsa*`, y `foam` de la de `/balsa*`; y dejar `assist.type` en la de `/balsa*`, que sí cuenta [E6]; `DOCS` += `/balsa/pdf`, `/balsa/svg`; grupo `balsa` = `balsa*.py`, `aircraft*.py`, `foamboard.py`, `foam_v3.py`, `i18n*.py`, `balsa_api.py`, tablas; capturar los 7 tipos | E6 |
| `.dockerignore`, `deploy/check.py`, `deploy/client.js` | `!mech3d/balsa*.py`, `!app/balsa_api.py`; turno en `/balsa` | E6 |

`body.balsa` propio; revisar cada `body:not(.foam)` del CSS. Importar cada módulo con el **mismo `?v=`** que los demás.

#### Precisiones de la conexión [E6, 23 dic]
- El acomodo descarta sin transformadas lo que no puede caber (`_bands`) y desempata igual en todas partes: un 30 % más rápido en los aviones grandes, con las mismas planchas.
- `balsa.to_plans` cuenta las tablas con `balsa_sheets.tables()`: toda plancha lleva `per`.
- El `hash` de la respuesta no depende de los colores.
- En los archivos en inglés, el nombre del avión también se traduce, como en foamboard.
- `engine.js`: si contesta antes el servidor, el cálculo de balsa del navegador sigue (`j.keep`).

### 11.4 Navegador
Sólo biblioteca estándar y numpy (ezdxf, perezoso, en `/dxf`). **Sin shapely ni pyclipper.** Nada de `Surf.solid`, `Fus.loft` ni nada que devuelva sólidos. Sin hilos, sin archivos temporales, sin rutas absolutas. Sin bucles de Python por celda en el acomodo. El plan B del kerf, si algún contorno real se cruza, es pyclipper: se decide con el orquestador.

---
## 12. Reparto

| | Encargo | Dueño de | Depende de |
|---|---|---|---|
| **E1** | Núcleo y ala (**hecho** 23 dic) | `balsa.py`, `balsa_geo.py`, `balsa_wing.py`, `app/balsa_api.py`, `data/balsa.json`; `test_balsa_fit.py` (parte de ala y comprobadores comunes) | — |
| **E2** | Cuerpo, cola, peso y equilibrio | `balsa_body.py`, `balsa_tail.py`, `balsa_mass.py`; `test_balsa_body.py` (reutiliza los comprobadores de E1) | esqueleto de E1 |
| **E3** | Planchas y archivos | `balsa_sheets.py`, `balsa_laser.py`, `balsa_pdf.py`; `test_balsa_sheets.py`, `test_balsa_files.py` | esqueleto de E1 |
| **E4** | Página | `balsaui.js`, `balsa.css` y las líneas marcadas E4; `test_balsa_ui.py` | `muestra.json` de E1 |
| **E5** | Armado paso a paso | `balsa_fold.py` y las líneas marcadas E5; `test_balsa_fold.py` | esqueleto de E1; ala y cuerpo para acabar |
| **E6** | Conexión, público, idiomas y cierre | líneas marcadas E6, `en.json`, `test_balsa.py`, ampliar `test_simple_ui, test_engine, test_ready, test_stats, test_public, test_i18n`; `PROGRESO.md`, `interfaz_balsa.md` | todos |

**Orden**
```
E1 esqueleto ─┬─ E1 ala ──┐
              ├─ E2 ──────┼─ E5 cierre ─┐
              ├─ E3 ──────┤             ├─ E6 ─ revisión ─ (orquestador publica)
              ├─ E4 (con muestra) ──────┘
              └─ E5 (con muestra)
```
**Esqueleto de E1, lo primero y antes que nada**: clases de §4.2, `balsa_params`, `support`, firmas de §11.1 vacías, rutas que ya contestan y `docs/avion/tests/balsa/muestra.json` (respuesta completa de §4.3, con al menos 3 costillas, alma, 2 cuadernas y un lateral, coherentes en 3D). E2, E3, E4 y E5 arrancan con eso. **Orden de `balsa.build()`** [R]: ala → `nose` → cuerpo → cola → `sum_up` → `fit_parts` → números → `layout`. La muestra lleva también un `web_pack`, una varilla y una pieza partida en «a» y «b». Si una firma o un campo tiene que cambiar, se cambia aquí y se avisa; nadie lo cambia por su cuenta.

**Reglas para todos**
- No empezar mientras dure la congelación: lo dice el orquestador. Antes, copia `snapshot-…-antes-balsa.tar.gz` (el proyecto no está en git).
- En archivos existentes, sólo tus líneas, con Edit, releyendo justo antes. `foamui.js` lo tocan E4 y E5: E5 sólo la llamada a `createFoldLab`.
- Textos nuevos: cada quien deja `docs/avion/tests/i18n/balsa_EN.txt` (`español|inglés`; `EN` = su encargo). **Sólo E6 toca `en.json`**, con `dict.py add`.
- La persona usa el PC: `nice -n 15`, por `heavy.sh`, un solo Chrome. Puertos 8171–8179. No tocar el 8000. No abrir `.env`. Cerrar por PID sólo lo propio.
- Sólo el orquestador despliega.

**Si hay que recortar más, en este orden**: puentes · DXF · pulgadas · animación de laterales curvos en el armado · punta redondeada (se deja cuadrada). **No se recorta**: el cupón, los avisos de «aún no», la comprobación antes de entregar el ZIP y la veta.

---
## 13. Lo que no sé
- Resistencia, peso y encaje reales: todo es cálculo. La unión de la raíz, las cunas y la altura de los pies son lo primero que mirar en la primera ala cortada. Antes de volar: cargar el ala apoyada por el centro con 3 veces el peso del avión repartido.
- Tiempo en Pyodide [E6]: medido en este PC, de 2 a 4,4 s los 14 aviones; frenado como un teléfono, de 12 a 27 s más el arranque (`interfaz_balsa.md` §6). La celda se queda en 1 mm. En un teléfono de verdad, sin medir.
- El cuerpo y la cola sólo los comprobé en números (medidas, asiento, alturas), no con piezas dibujadas. El ala sí se dibujó, sin pies ni alerones.
- **Biplano**: ya sale (24 dic): `balsa_biplano.md`, con sus cuentas y lo que falta por saber.
- `foldlab.js` con datos de balsa: probado y funciona [E5]; el plan B no hizo falta. Nadie ha armado un avión siguiendo estos pasos.
- LightBurn, xTool Studio, LaserGRBL y Glowforge: no se ha abierto ningún archivo en ellos.
