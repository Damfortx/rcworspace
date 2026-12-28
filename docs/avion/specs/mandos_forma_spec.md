# Mandos con la forma del ala (alerón, flap, flaperón, elevón) en foamboard y balsa

Pedido de la persona (23 dic): «solo veo un problema, tanto en foam como en balsa: no sé por qué se pone como escalones cuando hay un alerón o flap, no tiene sentido; muy buen trabajo en general, sólo ese detalle».

**Vinculante.** Dos encargos sin archivos en común: **F** (foamboard) y **B** (balsa). Lo que aquí no se nombra no se toca. El avión impreso no cambia. Nadie ha cortado ni volado nada de esto: los números salen de la geometría y los pesos son estimados; los textos no pueden decir otra cosa.

## 0. Decisión, en corto
- **Los dos materiales**: el mando es una **cuña cerrada** que sigue el perfil desde la bisagra hasta el borde de salida. **La bisagra va ARRIBA**: la cara de arriba pasa lisa y la ranura para girar queda **por debajo**.
- **Foamboard**: la cara de arriba del ala ya no acaba en la bisagra: **sigue hasta atrás**, con un corte en V por dentro (el papel de fuera es la bisagra). La cara de abajo del mando es un rectángulo suelto que se pega en su hueco con el ala ya cerrada. Desaparece la «tapa del mando» en cuña. Mismas piezas que hoy, algo menos de peso.
- **Balsa**: fuera la pila de capas. **Chapa de abajo + listón de delante + costillitas en triángulo + chapa de arriba**, todo cortado con láser. Sin esculpir y sin plantilla de lijar.
- **KFm y placa**: se quedan como están; el escalón de KFm es su perfil y se explica. **Plegada antigua**: planos idénticos byte a byte; sólo se corrige su dibujo 3D, que enseñaba una pared que no existe.

## 1. Qué se veía en realidad
1. **Foamboard, imagen con la pared de toda la altura**: no son las piezas de verdad. Es el **dibujo provisional** de `foamgeo.js` (`foamModel`), que sale mientras Python calcula. En la web publicada dura varios segundos. Además es el dibujo **definitivo** de los diseños clásicos guardados con método antiguo (no tienen `wing3d`).
2. **Foamboard, ala de verdad** (técnicas nuevas): mejor, pero con una zanja abierta arriba, detrás de la bisagra (3 a 9 mm de ancho, hasta el papel de abajo), porque la bisagra estaba abajo.
3. **Balsa**: la escalera es real; así se cortaba (de 2 a 6 capas) y había que lijarla.

Medido hoy sobre 130 mandos (36 tipos en mínimo, normal y máximo, más clásicos y alas volantes): alto del ala en la bisagra, de 2,4 a 28 mm.

## 2. Cómo se hace de verdad (consultado el 23-12-2026)
- Flite Test, «Better depron wing build»: el ala se cierra entera, se libera el mando, se bisela a 45° **por debajo** «para que pueda bajar» y la cinta de la otra cara es la bisagra. flitetest.com/articles/depron-wing-build
- Instructables, «How to Make a Foam Board RC Airfoil»: cortar la espuma por debajo, **dejar entero el papel de arriba** como bisagra, bisel de 45°. (La página no se dejó leer: es lo que resume el buscador.) instructables.com/How-to-Make-a-Foam-Board-RC-Airfoil
- Balsa, «Boogie Man 60 Wings Part 2»: chapa de 1/16" en la mesa, costillitas, una de contrachapado para el cuerno, chapa de arriba. balsaworkbench.com/?p=8437
- Balsa, «Flit!» de Stefan Vorkoetter: un solo bisel en el frente del alerón y bisagra de cinta **arriba**. stefanv.com/rcstuff/flit.html
- Listón en cuña comercial (1/4×1", 3/8×1½"): existe, pero sus medidas no siguen nuestros perfiles y habría que comprarlo y lijarlo. **Descartado**, igual que la tabla maciza: con h ≤ 5 mm también vale la cuña de chapas, y así hay un solo método.

## 3. Regla de giro, común
Eje en la cara de fuera de arriba, en `xh`. Un punto del mando a profundidad `p` bajo el eje libra 25° hacia abajo si está a `x − xh ≥ p·tan 25° = 0,47·p`. Hacia arriba todo se aleja: no hay tope.
- Foamboard: bisel de 45° (`x = p`) en la cara de arriba y frente recto de la de abajo en `0,5·h + 0,5`. Balsa: frente inclinado 27° (`x = 0,51·p`).
- Parte fija: pared vertical en `xh` (foamboard) o en `xh − 1` (balsa, como hoy).
- Extremos: 1,5 mm de aire por lado.

---
## 4. FOAMBOARD (encargo F)

### 4.1 Qué pasa con cada método
| Método | Qué se hace |
|---|---|
| `skin`, `shells`, `reflex` (los que elige `auto`) | **Cambia**: §4.2. Reflex, igual: la cuña sigue la cola levantada |
| Las mismas, mando «fino» (§4.2) | Sin cambios de piezas: la cara de abajo sola ya tiene la forma y el salto es ≤ 1 mm. 20 de 130 (planeadores, zagi pequeña) |
| `solid` | Sin cambios: donde se recomienda, el salto es ≤ 0,1 mm. Se deja de **ofrecer** (`_ok`) si en la bisagra faltaría más de 1 mm de grueso; un diseño guardado con ella sigue saliendo |
| `kfm`, `kfm2` | Sin cambios. **El escalón se queda y se explica**: es su perfil, está delante de la bisagra; el mando es la misma placa de abajo |
| `flat` | Sin cambios: mando y ala son la misma placa |
| `ft_fold` (guardados) | Planos sin cambios (`test_foam.py old`, byte a byte): así es ese método, la capa de arriba acaba en bisel y el mando es de una capa. Sólo el 3D (§4.5). Quien quiera la forma nueva tiene «Mejorar el ala» |

### 4.2 Geometría (`foam_wing.py`)
Una sola función nueva, `ctl(wc, y)`; todo lo demás (sección, piezas, 3D, corte, doblado, radio) pregunta ahí. Nadie repite la cuenta.
```
t grosor · xh bisagra · xf donde la cara de arriba queda afilada (ya existe) · xb = x_be(y)
doble(mando)  = max(xf − xh) ≥ 1,5 mm en 13 estaciones del mando.  Se decide UNA vez por mando entero (no por tramo) y se guarda.
si doble:
  xt = min(max(xf, xh + 10), xb − 3)       final de la cara de arriba
       donde pasa de xf: 0,8 mm de espuma (FEATHER) sobre la de abajo; abulta ≤ 0,8 mm
  h  = alto construido en xh
  xl = xh + 0,5·h + 0,5                    frente de la cara de abajo del mando, corte RECTO.
       Se calcula en los dos extremos, se redondea a 0,5 hacia arriba y se une con una recta
  hueco = lo que queda entre las dos caras en xl
si no doble ("fino"): todo como hoy (bisagra en el papel de abajo, bisel por arriba)
```
Medido con estas reglas: 110 dobles y 20 finos; en los 37 aviones normales de un solo tipo de mando, 31 y 6.

**Parte fija, delante de la bisagra** (doble): la cara de abajo acaba en `xh − 0,5`; si el hueco es ≥ 3 mm la cierra el larguerillo `rear` de hoy, con su cara de atrás en `xh − 0,5`; con menos, cordón de cola. **Ojo**: `rear_h`, `rib_shapes`, el `xr` del larguerillo, `foam_fold_wings.upright` (406) y `foamboard.servo_slot` usan `x_top_end` como «fin del ala fija», y ahora la cara de arriba sigue detrás. Crear `x_fix(wc, y)` = lo que hoy devuelve `x_top_end` y usarla en esos sitios.

### 4.3 Piezas (por tramo y mando doble)
| Pieza | id · `role` | Qué es |
|---|---|---|
| Cara de arriba | la de siempre (`skin` o `top`) | Llega a `xt`. Lleva el `bevel` en `xh` (V de 45° por dentro, deja el papel de fuera) y los dos `cut` de los extremos, de `xh` a `xt`. Sin papel de dentro, como hoy |
| Cara de abajo del ala | la de siempre | En el mando acaba en `xh − 0,5` (contorno con hueco). Pierde su `bevel`, su letrero y sus dos cortes |
| **Cara de abajo del mando** (sustituye a la tapa) | `wing_low_<tramo>[_<mando>]` · `low` | Cuatro esquinas: de `xl` a `xb`, 1,5 mm más corta por lado. Espuma y los dos papeles (no se quita nada). Cuña de atrás hasta `te_min` (línea `ref` «cuña»). `mirror` |
| **Frente del mando**, sólo si `hueco ≥ 3` | `wing_front_<tramo>[_<mando>]` · `front` | Tira de canto (`_strip`), alto = hueco, cara de delante en `xl`. Sale en 27 de 130 mandos (deltas, acrobáticos 3D, tamaños grandes) |

- Se eliminan `cap_at`, el papel `cap` y su texto («líjala en cuña hasta que muera en él»).
- Un mando que cruza dos tramos se parte en la misma unión que el ala, como hoy. No se añade nada.
- Sin papel (Depron): 1 mm de espuma en vez de papel y cinta por fuera, como ya dice el resto.
- **Peso**: el mando pasa de 356 a 332 g sumando los 37 aviones normales (ala entera: 5 079 g). Por avión, de −1,2 a +0,2 g. En `trainer`, 8,9 → 7,9 g los dos alerones.
- **Planchas**: no más que hoy; se admite una más en 4 de los 36 tipos como máximo.

### 4.4 Varilla, servo y cuerno
- Servo donde hoy, en la cara de abajo. **El cuerno, por debajo**, pegado a `wing_low`, con la base desde `xl + 1` (no desde la bisagra: ahí está la ranura). La varilla va por fuera, por debajo, sin atravesar nada.
- `radio_links.py`: `Ctl.hinge_pt` devuelve la cara de **arriba** en un mando doble y la de abajo en lo demás; `FoamBase.thick` devuelve `fw.face(±1)` en las técnicas nuevas (hoy da una placa de un grosor detrás de la bisagra). El brazo se mide desde el eje nuevo: crece `h`, y el recorrido que se enseña tiene que salir de ahí.
- `radio_build.py`: la marca del cuerno pasa a `wing_low_*`.

### 4.5 Vista 3D
- **De verdad** (`_skin_sols`, `wing3d`, `model3d`): la cara de arriba, de `xn` a `xh − 0,2` (grupo del ala) y de `xh + 0,2` a `xt` (grupo `ctrl`). La V se dibuja: `z0(x) = arriba(x) − min(tu, x − xh)`, con un nodo de malla en `xh + tu`. `low` y `front`, grupo `ctrl`. Arriba sólo se ve la línea fina de la bisagra y la orilla de 0,8 mm en `xf`, que sigue recta con la del ala de al lado.
- **Provisional** (`foamgeo.js`, `foamModel`):
  - Técnicas nuevas y `auto`: `B.ctrl` = cuña cerrada; arriba `max(T(x), 1,5 mm)` de `xh` a la cola, abajo 0 desde `xh + 0,5·T(xh)`. Ni placa ni pared a la vista.
  - `ft_fold` antiguo (es su dibujo definitivo): la cara de arriba baja en recta desde el máximo grueso hasta `2t`, acaba con bisel de 45° en `bisagra más adelantada − (t + 2)` **en toda la envergadura**, y detrás sigue la placa de `t`. Son las cuentas de `fold_section` y `x_top_end`. Fuera `B.wall`.
  - `kfm`, `kfm2` y `flat`: igual que hoy.
- **Corte del ala** (`foam_wing.cut` y `foamwinggeo.js`, las mismas cuentas en los dos): piezas `ctrl` (parte de arriba, con su bisel), `low`, `front`; sale `cap`. En `foamwings.js`, cambiar `cap` en FILL, TAG y las dos listas de posición. `slot` = `[xh − 0,5, xl]` y pasa a estar **abajo**: `built_outline`, `fidelity`, `fitOf` y `aero` no cuentan esa ranura en el contorno de abajo y dejan de perdonarla en el de arriba. Campo nuevo `slot_side: -1` (1 en los finos).

### 4.6 Doblado (`foam_fold.py`, `foam_fold_wings.py`)
- El mando es ahora una cara (`pc.ctrl`) de la mitad de **arriba**: `_ctrl_paths` y `cut_ctrl` valen con el signo contrario (texto de la bisagra: «el papel de arriba y cinta»; nueva entrada en `HOW`).
- `cap()` → `low()`: pieza plana que viaja con la cara `ctrl` de arriba (`rides`, `on_ctrl`); `front`, igual, por `upright`. `split_id`, `parts_of`, `ROLES` y el reparto de `foam_fold.py` (~1689) cambian `cap` por `low|front`. `te_joint` no cuenta el mando.
- El título del paso empieza por `{lab}: ` (lo exige `foldblocks.js`).

### 4.7 Trazar con regla, guía, planos y compra
- **Trazar**: sin código nuevo; cada `wing_low` son 4 puntos. Comprobar que las piezas del ala no piden más medidas que hoy (±4) y que la V sale como «bisagra».
- **Guía PDF**: el dibujo «Así es una bisagra (vista de canto)» (`foam_guide.py` ~1598) necesita la versión de arriba. Lo demás sale de los pasos.
- **Compra**: nada nuevo. La cinta ya se cuenta por el largo del `bevel`; sumar una segunda pasada para el borde de atrás del mando.
- El hash del plan cambia: quien estuviera trazando verá «Esto es otro plan», y es verdad.

### 4.8 Textos (español en el código; inglés con `dict.py add`)
1. Preparar: «En cada mando, abre la bisagra: corte en V a 45° por dentro, sin tocar el papel de fuera. Corta también sus dos extremos.»
2. Cerrar, añadir: «El mando queda suelto por detrás: todavía le falta su cara de abajo.»
3. Paso nuevo `{lab}: cara de abajo de los mandos`: «Con el ala boca abajo, pega la cara de abajo de cada mando en su hueco. Alinéala con el borde de atrás del ala. Junto a la bisagra queda una ranura libre: sin cola ahí, es la que deja bajar el mando.» Con `front`, antes: «Pega primero el frente del mando, de pie, al borde de la ranura.»
4. Al final: «Pon una cinta a lo largo de la bisagra, por arriba, y mueve el mando: tiene que bajar 25° sin tocar.»
5. KFm, en su tarjeta y en su paso: «El escalón de arriba es a propósito: así es este perfil. El mando es la misma placa de abajo.»
6. Plegada antigua, en su tarjeta: «Aquí el mando es una sola capa. Para que siga la forma del ala, pulsa «Mejorar el ala».»

---
## 5. BALSA (encargo B)

### 5.1 Construcción única para todos los aviones
Vale de h = 3,8 mm (`motoglider`, por fuera) a 17,3 mm (`trainer_low` máximo). `e` = chapa del ala (1 o 1,5), β = 27° (`ail_bevel`), `xh(s)` = `A["x"](s)`, `h(s)` = alto del perfil en la bisagra.

| Pieza | id | Material | Medidas |
|---|---|---|---|
| Chapa de abajo | `ail_bot` | balsa `e` | De `xh + h·tan β` al borde de salida, de `s0` a `s1`. Lleva **grabadas por dentro** las líneas de las costillitas y del listón, con sus números |
| Listón de delante | `ail_spar` | balsa 3 | Tira inclinada β entre las dos chapas: ancho `(h − 2e)/cos β` (de 2 a 16 mm), con el ancho de cada extremo |
| Costillitas | `ail_rib_1`… | balsa `rib_size` | Triángulo entre las caras interiores: frente inclinado β, apoyado en el listón; acaba donde quedan 1,5 mm. Una en cada extremo y las demás a ≤ 55 mm con `e` = 1, ≤ 75 con 1,5. **Si detrás del listón hay < 3 mm de alto no lleva costillitas** (`glider`, `motoglider`): bastan listón y chapas |
| Costillita del cuerno | `ail_horn` | `ply` 3 | La misma forma, frente al brazo del servo (`self.servo["y"]`). Si cae a < 10 mm de otra, la sustituye. Se omite si saldría de menos de 12 mm de largo (`glider`, `motoglider`): ahí el cuerno se pega con epoxi a la chapa y al listón, y el paso lo dice |
| Chapa de arriba | `ail_top` | balsa `e` | De `xh` al borde de salida |

- Las chapas salen de `self.skin(…, te=True)` con `xa`, `xb` del mando: ya desarrolla, sigue el perfil y junta las dos en el borde de salida. Luego `group = "ctrl"`. Se construye plana sobre la mesa: la cara de abajo se aparta de una recta ≤ 0,27 mm en los 7 tipos.
- **Grosores**: ninguno nuevo. El máximo de 4 grosores de balsa se mantiene.
- Salen `aileron_1…N` y `gauge_ail_1`, `2`. `info["aileron"]`: `layers` → `pieces` (lista de ids).
- **Sin cambios**: larguero trasero `rear_spar` (cierra el ala fija), chapa de delante, huelgo de 1 mm, 1,5 en los extremos, cinta de tela por arriba, servo.
- Cuerno: por debajo, atravesando la chapa y pegado a `ail_horn`; la base, detrás del listón. Varilla por debajo, como hoy.

### 5.2 Peso, un alerón (estimado, sin cola)
| | hoy, ya lijado | nuevo |
|---|---|---|
| `trainer` | 6,7 g | 3,6 g |
| `sport` | 9,9 | 4,9 |
| `stol` | 7,2 | 3,9 |
| `trainer_low` | 8,7 | 5,4 |
| `bush` | 7,7 | 4,7 |
| `glider` | 2,6 | 2,2 |
| `motoglider` | 2,9 | 2,5 |

Pesa menos detrás: el centro de gravedad se recalcula solo (`balsa_mass`); comprobar que no cambia ningún aviso.

### 5.3 Dónde tocar
- `balsa_wing.py`: `aileron()` y la parte `gauge_ail` de `gauges()`, `info()`. Las uniones son `ail_spar`–chapas (`edge`), costillitas–chapas (`edge`), costillitas–listón (`edge`), chapa–chapa en el borde de salida (`face`) y la bisagra `ail_top`–`rear_spar`.
- `balsa_fold.py` `RULES`: **`(r"^ail", "ail")` tiene que ir la primera**; si no, `ail_rib_1` cae en `rib` y se manda a las costillas del ala. Orden: abajo, costillitas, listón, arriba. Dirección de entrada, desde arriba. Quitar `gauge_ail`.
- Página: nada. El grupo `ctrl` ya se dibuja opaco: se verá una cuña cerrada, y en el paso a paso, su interior.
- Planos, PDF, SVG/DXF y ZIP salen solos; comprobar que las costillitas (≥ 12 mm) no se pierden en la plancha y llevan número.
- `balsa.py` (~322), resumen: «Alerones: pega las chapas, el listón y las costillitas; ponlos con cinta de tela.»
- Compra: sin entradas nuevas; bajan las tablas de 3 mm.
- `balsa_spec.md`: §3.6 (alerón), precisiones del ala (ids y la línea «Alerón»), §7 paso 9.

### 5.4 Paso a paso (`ail`)
«Pon la chapa de abajo del alerón sobre la mesa, con las líneas hacia arriba.» · «Pega las costillitas en sus líneas. La de contrachapado es la del cuerno.» · «Pega el listón de delante, apoyado en los frentes inclinados.» · «Lija fino, por dentro, el borde de atrás de la chapa de abajo.» · «Pega la chapa de arriba, con peso encima.» · «Cuando seque, lija a ras el frente y los extremos.» · «Ponlo con cinta de tela por arriba: la ranura queda por debajo.»
Sin costillitas, se omite su frase.

### 5.5 Como quedó [B, 23 dic]
- **Medido en las 28 vistas 3D** (`mandos_balsa.py`; 7 tipos en los tamaños que salen, mm y pulgadas): X ≤ 0,38 mm (peor, `glider` y `motoglider`), Y ≤ 0,07, escalón ≤ 0,11, borde de salida ≤ 0,82 (en pulgadas son 0,8 justos, media plancha de 1/16; el resto es el redondeo a 0,1 de la vista). Al 10 % de la cuerda, por abajo, cae la ranura: ahí no hay cara que medir (salvo en `glider` y `motoglider`, donde sí se mide).
- **Listón**: se corta recto y se lija su canto de arriba (asomaría 1,4 mm). Mide 0,2·e más de lo que decía §5.1, para que llegue a la chapa.
- **Costillitas**: se reparten entre los extremos y la del cuerno, así ninguna separación pasa del límite. La del cuerno mide 14 mm en `bush` mínimo, así que sí sale.
- **Armado**: el texto de §5.4 no cabía en un paso (320 letras). Son tres: el derecho por dentro, el izquierdo en espejo y cerrarlos. En `glider` y `motoglider`, uno solo.
- **Morro**: el alerón pesa menos y en 10 de los 28 casos el cortafuegos cambia de 0,5 a 1,5 cm (el aviso «el morro va … más corto» cambia de cifra; en `stol` normal, en mm, aparece con 0,5 cm). En `bush` máximo en pulgadas sale además un aviso informativo de que la unión del lateral cae cerca de una cuaderna.

---
## 6. Aceptación (medible)
Prueba nueva `docs/avion/tests/test_mandos_forma.py {foam|balsa} [i/n]`, que mide sobre las **mallas del 3D** (`model3d` o `wing3d`), no sobre las funciones que las hacen. F escribe la parte `foam` y crea el archivo; B escribe `balsa` en `docs/avion/tests/mandos_balsa.py`, que el primero sólo llama. Casos: 36 tipos × mín/normal/máx, clásicos y alas volantes en foam; los 7 tipos × mín/normal/máx, mm y pulgadas, en balsa. Tres estaciones de envergadura por mando.

| Qué | Foamboard (pieles) | Balsa |
|---|---|---|
| **X**: separación entre la superficie del mando y el perfil del ala, arriba y abajo, en **5 estaciones** (10, 30, 50, 70 y 90 % de la cuerda del mando) | **≤ 1,3 mm** | **≤ 0,5 mm** |
| Lo mismo en el borde de salida | ≤ 1,6 mm | ≤ 0,8 mm |
| **Y**: salto de la cara de arriba en la bisagra (0,5 mm delante y detrás en foam; 1,5 y 0,5 en balsa, descontando la pendiente del perfil) | **≤ 0,3 mm**; finos ≤ 1,0 | **≤ 0,3 mm** |
| Escalón mayor en la cara de arriba, de la bisagra atrás | ≤ 1,0 mm | ≤ 0,3 mm |
| Mando cerrado: un rayo vertical en el 30, 60 y 90 % de su cuerda toca material por arriba y por abajo | sí | sí |
| Ala fija cerrada delante de la bisagra: abertura sin tapar | < 3 mm | rear_spar de chapa a chapa |
| Giro de −25° a +25° | `test_foam_mandos.py types`, `classic` y `mutants`: roce ≤ 1,0 mm | bloque 8 de `test_balsa_fit.py`: 0 puntos dentro |
| Ranura de abajo | ≤ 0,5·h + 1,5 mm | ≤ 0,52·h + 1,5 mm |
| Peso del mando | ≤ hoy + 1 g por avión | ≤ hoy lijado |
| Dibujo provisional (`foamModel`): X e Y con el mismo rasero, contra su propio perfil de fondo plano | ≤ 1,6 y ≤ 0,3 mm | no hay |

Los límites de foamboard salen de medir la propuesta: peor caso 1,29 mm en las 5 estaciones, 1,48 en el borde de salida, 0,18 de salto en los dobles y 0,91 en los finos. Los de balsa **no** están medidos en piezas (sí la geometría de partida): si alguno no sale, se dice con su número; no se relaja en silencio.

**Además, siguen pasando:**
- F: `test_foam.py old` (idéntico byte a byte), `test_foam_wing.py`, `test_foam_wing_chain.py` fold, trace, guide y pdf (por partes), `test_foamwings_ui.py geo` (paridad Python y página), `test_foldblocks.mjs`, `test_radio.py`, `test_picasim.py`.
- B: `test_balsa_fit.py` (reescribir el bloque 8: el montón de capas ya no existe), `test_balsa_sheets.py`, `test_balsa_files.py`, `test_balsa_fold.py`, `test_balsa_armar.py`, `test_balsa_nav.py`, `test_balsa.py`.
- Los dos: `test_i18n.py`, y captura del alerón de `trainer` con la cámara de la queja, por arriba **y por debajo**, mirada de verdad. En foamboard, a 1 s (provisional) y a 8 s (definitivo).

## 7. Reparto
| | F: foamboard | B: balsa |
|---|---|---|
| Archivos | `foam_wing.py`, `foam_wing_use.py`, `foamboard.py` (sólo `servo_slot` y la cinta), `foam_fold.py`, `foam_fold_wings.py`, `foam_guide.py`, `radio_links.py`, `radio_build.py`; `foamgeo.js`, `foamwinggeo.js`, `foamwings.js`; `interfaz_wings.md` y sus pruebas | `balsa_wing.py`, `balsa_fold.py`, `balsa.py`; `balsa_spec.md`, sus pruebas y `docs/avion/tests/balsa/muestra.json` (con `hacer_muestra.py`) |
| Puertos | 8171–8174 | 8175, 8178, 8179 |
| Orden | 1) provisional de `foamgeo.js` (es lo primero que ve la persona, y va solo) 2) `ctl()`, piezas y 3D 3) corte y paridad 4) doblado 5) radio 6) guía, textos, inglés | 1) piezas y 3D 2) encajes 3) armado 4) textos, inglés |

- Compartido: sólo `en.json`, con `dict.py add` de una en una y releyendo.
- Ninguno toca `aircraft*.py`, `simple.js`, `simple.css`, `community.js`, `shared.js`, `index.html`, `public.py`, `stats*.py`, `gallery.js`, `build/`, ni ejecuta `precompute` o `freeze`. Todo corre también en Pyodide, sin build123d.
- **Se puede recortar** si no alcanza el tiempo, avisando: dibujo nuevo de la guía (4.7), texto 6 de §4.8, regla de `solid`. **No se puede recortar**: provisional, cuña cerrada, giro, paridad, cuerno en su sitio.

## 8. Lo que no sé
- Cuánto aguanta el papel de arriba como bisagra tras quitar el de dentro: por eso la cinta a lo largo es obligatoria, no un consejo.
- Cuánto se tuerce un alerón largo de chapas de 1 mm: cerrado debería ser más rígido que abierto, pero no se ha calculado.
- La ranura de abajo (de 3 a 14,5 mm de ancho en foamboard) resta algo de limpieza al aire. No se cuenta en los datos de vuelo.

## 9. Foamboard, cómo quedó (23 dic, encargo F)
Hecho y medido sobre las mallas (`test_mandos_forma.py foam|local|mutants`): 108 mandos en cuña, 18 finos y 5 de placas en 113 casos. Peor caso: X 1,25 (finos 1,30), borde de salida 1,51, Y 0,21 (finos 0,33), escalón 0,97, ala fija abierta 2,7. `test_foam_mandos.py` types y classic, sin fallos. Lo que se aparta de lo escrito arriba:
- **`xl`**: además de `0,5·h + 0,5`, el aire se mide atravesado a la bisagra: `max(0,5·h + 0,5, (0,47·h + 0,3)/cos flecha)`. Con la bisagra en flecha la regla de arriba rozaba. Por lo mismo, el aire de los extremos (1,5 mm) crece con la flecha.
- **Peso**: sin cola, ningún avión sube más de 0,4 g. Con la cola de pegar la cara de abajo, hasta +3,8 g (`fw_glider` máximo); la suma de los 113 casos baja (19 770 → 19 691 g).
- **Medidas para trazar**: `trainer` +15 y `fw_zagi` +17 (la lámina de abajo lleva ahora un hueco); `aero3d` −12, `delta_edf` −8, `bush` +1.
- **Planchas**: una más en `delta_prop` y `delta_edf`; una menos en `profile3d`.
- **Unión de tramos en deltas** (`_union_trim`): en `delta_edf` y `jet_twin_tail` máximos el mando lleva una esquina recortada (5–6 mm × 25) junto a la bisagra, porque ahí la cara de arriba desarrollada sale 2–3 mm larga y pisaría el tramo de al lado.
- **Servos**: el eje sube a la cara de arriba, así que el agujero del cuerno queda a 18–28 mm de él. `fit_link` busca además que la varilla no trabaje torcida. La firma de `radio.auto` cambia: lo que se colocó solo se vuelve a colocar solo; lo puesto a mano sale con aviso rojo y su botón «Arreglar».
- **Armar paso a paso**: la V se dibuja en la pieza (`facets[].bevels`, ya la entiende `foldgeo.js`); las cuñas de dentro siguen a escalones, como en el resto de las alas.

## 10. Revisión del constructor (24 dic)
Mirados de cerca, contra el avión impreso: `trainer`, `biplane`, `delta_prop`, `fw_zagi`, `glider`, `bush`, `warbird`, `twin_boom` (los de balsa: `trainer`, `glider`, `bush`). Corregido:
- **Orilla de la cara de arriba** (foamboard): acababa en un canto de 0,8 mm que en el 3D seguía pareciendo un escalón, en el mando y en todo el ala. Ahora la vista la enseña alisada (`LIP` = 4 mm, `us()` en `_skin_sols`) y los pasos dicen que se lije. El corte del ala y el armado la siguen dibujando con su canto.
- **Faltaba decir que la cara de abajo del mando se lija en cuña**: sólo lo ponía la plantilla. Sin eso, el borde de salida quedaba de 5 mm. Está en la pieza, en los pasos de los planos y en el armado.
- **«Bisagras»** repetía el corte que en el ala ya estaba hecho: ahora lo dice, y en un ala volante sobra y no sale.
- **Flaps en balsa** (`bush`): van fijos, como dice `balsa_spec.md`, pero nadie lo avisaba. Ahora sale un aviso.
Antes y después: `docs/avion/tests/balsa/shots/mandos_antes_despues_{foamboard,balsa}.png`.
