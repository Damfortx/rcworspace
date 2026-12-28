# Todos los aviones en balsa (24 dic 2026)

Amplía `balsa_spec.md` y `balsa_biplano.md`. En el proyecto será `docs/avion/specs/balsa_todos.md`.
**Todo son cuentas sobre valores típicos. Nadie ha cortado, armado ni volado ninguno.** En la página: beta, faltan pruebas.

Marcas: **[P]** probado con números o con el programa · **[D]** decisión de diseño, se afina cuando alguien corte · sin marca: lo que hay que hacer.
Guiones de los números: `tmp_spec/cuentas.py` (alas), `cuentas2.py` (colas, vigas, motores), `margen.py` (tamaños).

**Resultado de las cuentas**: ninguno de los 28 tipos queda fuera por el ala; a tamaño normal salen los 28 [P]. Sólo tres pierden su tamaño más pequeño (§2.4). Cuerpos, góndolas, turbina y agua no tienen todavía cuenta completa: la hace quien los programa, y si alguno no sale, lo demuestra con números.

---
## 1. Los 28 que faltan

### 1.1 Qué lleva cada uno y con qué familias se hace
Medidas del tamaño normal. «Raíz» = alto del ala en el larguero, en el centro. Las familias (en `letra de código`) están en §1.2.

| Tipo | cm / g | Ala | Cola | Cuerpo, motor, tren |
|---|---|---|---|---|
| `aero3d` | 100 / 1090 | `media`: recta, atraviesa el cuerpo. Raíz 24,5 | `chapa` | `caja_tubo` |
| `pylon` | 95 / 730 | `media`. Raíz 17,6 | `v` 32° | `caja_tubo` |
| `profile3d` | 95 / 1320 | `pasante`: de una pieza, entra por una ventana. Raíz 31 | `chapa`, un grueso más | `perfil`, `alambre_perfil` |
| `warbird` | 110 / 1200 | `eliptica`, baja. Raíz 26 | `chapa` elíptica | `caja` de hoy |
| `golden_racer` | 100 / 1050 | `eliptica`, baja. Raíz 25 | `chapa` elíptica | `caja` de hoy |
| `gull` | 115 / 1190 | `tramos`: 15° hasta 14 cm, luego casi plana. Raíz 21 | `chapa` | `caja_tramos`: asiento con 15° |
| `warbird_gull` | 115 / 1270 | `tramos`: −10° hasta 15 cm, luego sube. Raíz 26 | `chapa` | `caja_tramos`: asiento con −10° |
| `easy_pusher` | 130 / 930 | `tramos`: quiebro a 36 cm. Raíz 14 | `chapa` | `caja` + `pilon`, patín |
| `sailplane_v` | 180 / 910 | `tramos` con tapas de carbono. Quiebro a 50 cm. Raíz 11,9 | `v` 39° | `caja` |
| `sailplane_t` | 190 / 920 | `tramos` con tapas de carbono. Quiebros a 40 y 72 cm. Raíz 12,3 | `t` | `caja` sin motor, patín |
| `survey` | 170 / 1730 | `peine` con tapas de carbono, sobre 160 cm. Raíz 18,6 | `v_inv` en dos vigas | `gondola` + `empuje` + `vigas` de 16 mm |
| `twin_boom` | 120 / 1250 | `peine`. Raíz 21 | `vigas` con dos derivas | `gondola` + `empuje` + `vigas` de 11 mm |
| `twin` | 130 / 1390 | `peine`, baja | `doble` en H | `caja` + `gondolas` (2) |
| `cargo` | 160 / 1950 | `peine`, alta, hasta 220 cm | `chapa` | `caja` + `gondolas` (4) |
| `airliner` | 145 / 2070 | `flecha` 22°. Raíz 38 | `chapa` en flecha | `caja_tubo` + `turbinas_ala` (50 mm) |
| `jet_edf` | 90 / 1940 | `flecha` 25°, media. Raíz 36 | `chapa` en flecha | `caja_turbina` 70 mm |
| `delta_edf` | 80 / 2030 | `delta`, elevones. Raíz 542 de cuerda | `deriva` | `caja_turbina` 70 mm |
| `jet_twin_tail` | 90 / 2720 | `flecha` 29°, media. Raíz 53 | `doble` a 22°, estabilizador | `caja_turbina` 80 mm |
| `delta_prop` | 80 / 1190 | `delta`, elevones. Cuerda 567 | `deriva` | `caja_delta`: el ala es más larga que el sitio que deja la caja |
| `fw_zagi` | 90 / 570 | `volante` 19°. Raíz 19,5 | `aletas_punta` | `cajon` + empuje en el cajón |
| `fw_glider` | 120 / 590 | `volante` 20°. Raíz 19 | `aletas_punta` | `cajon` sin motor |
| `canard` | 100 / 1000 | `flecha` 23°, media, atrás | `aletas_ala` + alita `canard` | `caja_empuje` |
| `tandem` | 85 / 1020 | `peine` + `peine_tandem` detrás | `deriva` | `caja_doble`: dos asientos |
| `parasol` | 110 / 1220 | `peine_alto` sobre cabaña + `alita_baja` de 40 cm | `chapa` | `caja` + `cabana` |
| `triplane` | 85 / 1570 | `peine` abajo + `peine_alto` + `en_medio` | `chapa` | `caja` + `cabana_tres` |
| `floatplane` | 130 / 1740 | `peine`, alta | `chapa` | `caja` + `flotadores` |
| `seaplane` | 125 / 1350 | `peine`, alta | `cruz` | `casco` + `pilon` |
| `amphibian` | 125 / 1590 | `peine`, alta | `t` | `casco` + `pilon` empujando |

### 1.2 La solución en madera de cada cosa
Lo que se mira en internet confirma el método, no los números: en flecha hay que inclinar las ranuras del larguero y poner cartelas que eviten que el forro enderece el ala ([alas de un reactor a escala](https://www.ffscale.co.uk/f84d.htm)); los bordes curvos se laminan de tiras finas ([ejemplo](https://library.modelaviation.com/article/wing-ding-ii)); en turbina, entrada de 95–110 % del área de la turbina y salida de 75–90 % ([foro](https://www.rcuniverse.com/forum/8882325-post5.html), [otro](https://www.hobbysquawk.com/forum/rc-airplanes/rc-jets/190223-edf-ducting-and-edf-efficiency?p=193625)); el escalón del flotador, del CG a 25 mm por detrás ([foro](https://www.rcuniverse.com/forum/seaplanes-176/2118200-float-design.html)). Son foros y revistas: punto de partida, no norma. No encontré fuente para la resistencia del tubo de carbono: 400 N/mm² es [D].

**Alas (A)**
| Familia | Cómo se hace |
|---|---|
| `peine` + tapas de carbono | Lo de hoy, con tiras de carbono de 1 × 3 a 1 × 10 en vez de pino cuando el pino no deja 7 mm de alma. Primero siempre pino. Da para veleros y alas muy finas. |
| `media` | Dos semialas sueltas, ensartadas en un **tubo de carbono a escuadra con el cuerpo** que lo atraviesa, más un pasador detrás para que no giren y un tornillo de nailon M4 que las sujeta. El tubo va pegado al cuerpo o suelto, nunca al ala. |
| `flecha` | No exige que el larguero vaya entre el 25 y el 35 % de cuerda (en `airliner` se sale por el quiebro de la planta): mide el alto que hay. Costillas en el sentido del vuelo, como hoy; larguero en peine a 12–35°. La ranura crece: a 25°, 4,2 mm para un alma de 3 con costilla de 2 [P]. El alma toca en dos esquinas y queda a su ángulo sola; el hueco (0,9 mm a 25°, 1,4 a 35°) se rellena con epoxi y tiritas de balsa. Cartelas de contrachapado en la raíz y la punta. Unión: tubo, como `media`. |
| `delta` | Larguero **recto y a escuadra con el cuerpo**, en la X del 30 % de cuerda de la punta. Así las ranuras son rectas y la unión es la de hoy. En `delta_prop` cae al 69 % de la raíz, con 39 mm de alto; en `delta_edf`, al 79 %, con 26 [P]. En `jet_twin_tail` caería al 83 %, con 18: por eso va en `flecha`, donde tiene 53. Todo chapado de 1 mm. Un listón por el borde de ataque. Elevones = el alerón de hoy, de punta a cuerpo. Las costillas de más de 37 cm se parten (§2.1). |
| `eliptica` | El peine de hoy. El borde de ataque no es un listón: segmentos de balsa curvos en planta, cortados a láser, pegados en dos o tres capas con las juntas alternadas. Igual el de salida. Chapas con una estación cada 25 mm como mucho fuera del 60 % de la semiala. |
| `tramos` | Cada tramo es un panel plano con su larguero, hecho en la mesa. En el quiebro, dos costillas de contrachapado a la mitad del ángulo y **escuadras de abedul** a las dos caras del alma (2 o 4). Si no caben (velero, 7 mm de alma), un **alambre de acero doblado** de 3 a 5 mm, que además deja las puntas desmontables. |
| `volante` | `flecha` con cajón central (el cuerpo) y elevones. Torsión del diseño, como hoy: la dan los pies. |
| `peine_alto` · `en_medio` · `alita_baja` | Arriba: `balsa_bi` tal cual. En medio (triplano): dos semialas con tubo que atraviesa las placas de la cabaña. Alita del parasol (40 cm, raíz 11): costillas en un tubo de 6, sin alma, chapada. |
| `pasante` | Ala de una pieza con las varillas de hoy. Entra de lado por la ventana del perfil y se pega. |

**Cuerpos, motores, tren y agua (B)**
| Familia | Cómo se hace |
|---|---|
| `caja_tubo` | La caja de hoy sin asiento: el lateral sigue entero y lleva los agujeros del tubo y del pasador, con un refuerzo de contrachapado por dentro entre dos cuadernas (el «cofre»). Por fuera, una costilla de raíz pegada que marca el sitio. |
| `caja_doble`, `caja_empuje`, `caja_delta`, `caja_tramos` | La misma caja con una lista de asientos en vez de uno, el cortafuegos detrás, o el asiento con diedro o más largo. |
| `gondola` + `vigas` | Cuerpo corto y dos tubos de carbono que atraviesan el ala por costillas de contrachapado (dos por viga, más un taco) y llegan a la cola. |
| `caja_turbina` | Caja con cuadernas en anillo. La turbina se atornilla a dos cuadernas y sale por una trampilla de la panza. Conducto de lámina de poliéster de 0,35 mm enrollada entre anillos. Tomas a los lados: 0,95 a 1,10 del área de la turbina; salida 0,85 a 0,90. Las áreas de las tomas ya las da `aircraft_body.edf_data`. La batería va delante. |
| `perfil` | Plancha de 12: tres capas de balsa de 4, la de en medio con la veta cruzada, y contrachapado por las dos caras del morro al borde de salida. Equipo por fuera, a los lados. |
| `cajon` (de A) | Para alas volantes: dos costillas centrales de contrachapado alargadas por delante y por detrás, con piso, tapa y cortafuegos. Medidas de `d["pod"]`. |
| `gondolas` | Dos costillas de contrachapado con el morro alargado, cortafuegos de abedul entre ellas, piso y tapa. Las costillas las pide el motor (§3.3) y el ala las hace en su sitio. |
| `pilon` | Placa de abedul de dos o tres capas que baja por el centro del ala hasta las cuadernas. El empuje la dobla: es la cuenta que manda. |
| `turbinas_ala` | Anillo partido de contrachapado y un pilón corto con lengüetas a dos costillas. |
| `casco` | Caja con fondo en V suave y escalón: cuadernas con esa forma, quilla de contrachapado, fondo de contrachapado de 3 delante y balsa de 3 detrás. Fibra de 25 g y epoxi por fuera. Flotadores de punta de bloque de balsa. |
| `flotadores` | Dos cajas de balsa de 3 con cuadernas de contrachapado, quilla, escalón y dos alambres. Medidas de `gear_layout()["float"]`. |

Los cuerpos redondos salen como caja con las esquinas lijadas, igual que hoy el `bush`. Un lomo de cuadernas y listones encima de la caja queda para después: no hace falta para que salgan.

**Colas y mandos (C)**
| Familia | Cómo se hace |
|---|---|
| `chapa` | La de hoy. Lo nuevo: si a su grueso no aguanta, el siguiente (3 → 4 → 5). Le pasa a `profile3d`, `jet_edf` y `jet_twin_tail` [P]. |
| `t`, `cruz` | Deriva de balsa de 5, que a flexión va al 22–55 % [P], con dos varillas de carbono de 4 embutidas que bajan hasta dos cuadernas: ellas la agarran al cuerpo. Arriba, el estabilizador con lengüetas y dos cartabones de abedul; en cruz, atraviesa la deriva por una ranura. |
| `v`, `v_inv` | Dos chapas sobre una cuña de contrachapado con el ángulo cortado, unidas por una varilla doblada o dos cartelas. |
| `doble`, `vigas`, `aletas_ala`, `aletas_punta` | Derivas de chapa con lengüetas al estabilizador, a un taco sobre el tubo, o a una costilla de contrachapado del ala. |
| `deriva` | Una deriva sin estabilizador, con lengüetas al techo y a dos cuadernas. |
| `canard` | Alita de balsa de 4 o 5 lijada, de una pieza, sobre un rebaje. Es una cola puesta delante: misma cuenta. |
| `peine_tandem` | `balsa_wing` con el elevador contado como alerón de punta a punta. |
| `varillas` | Un servo por mando, varilla de 2 mm recta con guías. Con dos derivas o cola en V, una varilla por lado. |

---
## 2. Reglas y cuentas

### 2.1 Qué cambia de `balsa.json`
- `rules` y `support()` de los 9 **no cambian**. Lo que no pase por ahí se mira con las familias (§3).
- Nuevo: `familias`, `tubes` (6 × 4 a 20 × 18), `load_n` (8 g: reactores, deltas y cazas; `profile3d` pasa a 10 g), materiales `tube`, `steel`, `block`. [D]
- Envergadura: cada familia de ala lleva su `span`. El tope de 80 a 160 cm sigue sólo para `peine` y los biplanos.
- Grosores: los mismos. No se añade contrachapado de otro grueso: cambiaría la prueba de corte de los 9. Lo que pida más, por capas.
- **Costillas largas**: las deltas tienen costillas de 40 a 57 cm y en una cama de 38 no caben [P]. Corte recto lejos del alma, de la varilla y de los pies, con un cubrejuntas de contrachapado de 40 mm en una cara. Se registra en `balsa_sheets.SPLITS`.

### 2.2 Cargas (a rotura, N y mm; `balsa_calc.py`)
```
L  = 1,5·n·W·g·k          n = 6, 8 o 10 g · k = parte del ala (su superficie × 1,10 si hay varias)
Mr = L·b/8                la regla de hoy, en el centro
M(y) = Mr·∫(η−y)c dη / ∫η c dη          en un quiebro o una góndola
cola = 0,25·L             estabilizador o canard; deriva, 0,6 de eso     [D]
```

### 2.3 Cada solución y su límite
| Solución | Cuenta (función) | Límite |
|---|---|---|
| Tapa de carbono | `Mr/(h·área)`, h = alto entre tapas | 400 |
| Tubo | `32·D·M/(π(D⁴−d⁴))` (`tube_pick`) | 400, y D + 3 ≤ alto del ala |
| Costillas que cogen el tubo | `F = Mr/brazo`; apoyo `F/(D·t·n)`; con flecha, además flexión `F·e`, `e = brazo·tan θ/2` (`tube_joint`) | chopo 10 y 18, abedul 20 y 35 |
| Escuadras de quiebro | `M(y)/(n·t·h²/6)` y cola `1,5·M/brazo` (`brace`) | 18, 35; cola 1,5 |
| Alambre de quiebro | `32·M/(π·D³)` | 1500 |
| Viga | `L_cola/2 × brazo`, y que no baje más del 4 % del brazo | 400 |
| Chapa de cola | `carga/2·0,45·semi ÷ (c·t²/6)`; deriva, la carga entera (`tail_sheet`) | 10 |
| Cola en T o cruz | `M = 0,105·C·semi + 0,27·C·alto`: C, carga de cola; semi, medio estabilizador con un lado cargando un 25 % más; alto, el de la deriva. A la chapa y, en el cuerpo, a las dos varillas | 10; 600 |
| Varilla de mando | pandeo con 15 N, entre guías (`pushrod`, `guides`) | × 1,5 |
| Góndola y pilón | empuje = 2 × el peso ÷ motores, y motor suelto a 15 g de lado | los de la madera |
| Cortafuegos de turbina | empuje = el peso del avión, a 10 g | abedul |
| Cofre del cuerpo (`caja_tubo`) | `F` del tubo a cada lateral, a dos cuadernas; aplastamiento en el refuerzo | chopo, abedul |
| Agua | los dos flotadores ≥ 1,8 × el peso; casco con el agua ≥ 25 mm bajo la puerta de la batería; caída de 3 g sobre la quilla [D] | |

Se prueba de menos a más madera (chopo, abedul, dos capas) y se coge lo primero que da ≤ 1. **Toda familia publica sus cuentas en `z["use"]`: {nombre: parte de lo que aguanta}.** Con más de 1, `bad`; nunca un plano.

### 2.4 Tamaños que salen por el ala [P]
De 5 en 5 cm, con larguero, unión y quiebros. Falta sumar servo, lateral, cuerpo y cola: el tope final puede bajar.

| | sale (cm) | |
|---|---|---|
| `easy_pusher` | 95–190 | a 90, 9,1 mm de ala en la raíz: el larguero no llega |
| `sailplane_v` | 140–250 | a 130–135, 8,8 a 9,2 mm |
| `sailplane_t` | 145–240 | a 140, 9,2 mm |
| los otros 25 | todo su recorrido | `jet_twin_tail`, con larguero en flecha; recto, a 115 no llega |

Los más justos a su tamaño normal: `canard` 0,91 y `airliner` 0,92 (costillas que cogen el tubo), `warbird_gull` 0,89 (escuadras), `sailplane_t` 0,98 con escuadras en el primer quiebro (con alambre de 4 sobra), `jet_twin_tail` 0,79.

Las vigas del diseño aguantan (18 a 51 %), pero la de `survey` a 240 cm baja 78 mm en 911: pide tubo de 20 × 18 o más (§2.3).

---
## 3. Arquitectura

### 3.1 La idea
Un avión = **alas + cuerpo + motor + tren + cola + unión entre alas + mandos**. Cada hueco (`de`) lo llena una **familia**: una fila en una tabla y un módulo. Ningún código pregunta por el tipo de avión. Hecho en `tree/` y probado:

| Archivo | Qué es |
|---|---|
| `mech3d/balsa_kit.py` | rasgos del avión, elección de familias, orquesta (`Kit`) |
| `mech3d/balsa_calc.py` | cuentas de §2 |
| `data/balsa.json` («familias») | las de siempre: `peine caja nariz alambre chapa sola` |
| `data/balsa_alas.json`, `balsa_cuerpos.json`, `balsa_colas.json` | las nuevas, una tabla por encargo. Hoy vacías |
| `balsafam.js` | los mismos rasgos y tablas, en la página |
| `balsa_geo` | `BPart.stage/pre/peso`, `Stick.d_in` (tubo), `Bulk` (bloque, conducto, turbina, rueda) |
| `balsa_fold`, `balsa_pdf`, `balsa_mass`, `balsa_sheets` | varias alas, pasos y hojas nuevas, equipo donde diga cada uno, `SPLITS` |

`balsa._shape` prueba primero las reglas de hoy; si el avión no pasa, `balsa_kit.plan`. Los 7 de un ala ya se construyen con el Kit; los 2 biplanos siguen por `balsa_bi.build`.

### 3.2 Una familia
```json
{"id": "flecha", "de": "wing", "on": false, "mod": "balsa_ala_tubo", "fn": "flecha",
 "if": {"fw": false, "role": ["main"], "breaks": [0, 0], "theta": [12, 35], "dih": [0, 7]},
 "da": ["bayoneta"], "pide": {"body": ["bayoneta"]}, "span": [700, 1700]}
```
- `if`: todas a la vez. `[a, b]` de números = entre los dos; lista = uno de ésos; `{"no": […]}` = ninguno.
- Rasgos de cada ala: `role shape breaks dih dih0 theta band seat air inc span chord`. `seat` = `alta | baja | media | aire | sin`. Del avión: `fw wings tail fins engine engine_on motors body booms twin gear`.
- `da` / `pide`: con qué encaja. Palabras acordadas: `asiento bayoneta pegada cabana rebaje nariz tren vigas gondola pilon cola turbina agua perfil cajon deriva aleta`.
- Manda la primera que encaja, en el orden de las tablas; si no aguanta, se prueba la siguiente mezcla.
- `on: false` hasta que pase el repaso. `msgs` y `size_codes` propios, en la misma tabla.

### 3.3 Las funciones de un módulo (con `fn` delante, si lleva)
| Función | Quién | Qué |
|---|---|---|
| `size(d, S, F, b, acro)` | alas | medidas, `use`, `bad` = `(código, cifra)` o `None`. Con `kit` y `comp` en la firma, también los recibe |
| `check(kit, comp, b, acro)` | los demás | lo mismo |
| `stations(kit, comp, b)` | quien lo necesite | costillas que pide en un ala: `{"wing": [Y, …]}` |
| `build(d, b, SS, F, ctx)` | alas | `(piezas, listones, uniones, info)` |
| `build(d, b, SS, F, wi, ctx)` | cuerpo | `wi` = info del ala principal |
| `build(d, b, SS, F, bi, ctx)` | motor, tren, unión, cola, mandos (en ese orden) | `bi` = info del cuerpo |
| `finish(kit, comp, m, b, ctx)` | quien lo necesite | agujeros en piezas de otro, al final |
| `resumen(kit, comp, pasos)` | quien lo necesite | pasos cortos del PDF |

`ctx["kit"]`, `ctx["comp"]`, `ctx["size"]` están siempre. Cola → cuerpo: el cuerpo llama a `kit.call(kit.one("tail"), "needs", kit, comp, b)` y recibe `{"X1": dónde acaba o None, "rebaje": {"x0", "z"} o None, "cuadernas": [X, …]}`; sin función, como hoy.

### 3.4 Lo que publica cada uno en `info`
- **Ala**: lo de hoy (`mode dz yc face seat x_le x_te panel ribs stations…`) y `union`:
  `{"kind": "asiento"}` · `{"kind": "bayoneta", "tubo": {x, z, d, d_in, L}, "pin": {x, z, d}, "tornillo": {x, z}, "y": cara de la raíz, "raiz": [(X, Z)…]}` · `{"kind": "pasante", "raiz": …}`. Con varias alas, el cuerpo las lee de `kit.wings`. Los ids de las otras alas llevan `w2_` y `w3_`.
- **Cuerpo**: lo de hoy. `balsa_maniqui.body_build` es la lista completa y ejecutable.
- **Todos**, si toca: `pasos` (paso nuevo del armado: `key title wait text after dir far`; las piezas lo llevan en `p.stage`), `figs` (hoja del plano: `title note ids view ghost solo`), `equipo` (`que: motor | variador | servo | servo_ala | receptor`, `x`, `k`), `lamina`, `herrajes`, `sin_pasos` (alas), `servos` (`{id, xyz, brazo}`) y `mandos` (`{id, pieza, cuerno: [x, y, z], lado}`).

---
## 4. Contrato

Tres encargos a la vez en el mismo `tree/`, cada uno en sus archivos. Ids de pieza sin repetir. Nada en `mech3d/` con nombre de avión.

| | **A · Alas** | **B · Cuerpos, motores, tren, agua** | **C · Colas, canard, tándem, mandos** |
|---|---|---|---|
| Suyos | `balsa_wing.py`, `balsa_bi*.py`, `data/balsa_alas.json` | `balsa_body.py`, `data/balsa_cuerpos.json` | `balsa_tail.py`, `data/balsa_colas.json` |
| Nuevos | `balsa_ala_tubo.py` (media, flecha, en_medio, alita), `balsa_ala_delta.py`, `balsa_ala_eli.py`, `balsa_ala_tramos.py`, `balsa_volante.py` (ala, cajón y empuje de las volantes) | `balsa_caja.py`, `balsa_gondola.py`, `balsa_turbina.py`, `balsa_agua.py`, `balsa_perfil.py` | `balsa_cola.py`, `balsa_canard.py`, `balsa_mandos.py` |
| Huecos | `wing`, `link`; `body`, `power` y `tail` sólo con `fw` | `body`, `power`, `gear` | `tail`, `control`; `wing` con papel `canard` o `tandem` |
| Pruebas | `test_balsa_alas.py` | `test_balsa_cuerpos.py` | `test_balsa_colas.py` |
| Textos | `textos_a.txt` | `textos_b.txt` | `textos_c.txt` |
| Temporales, puertos | `tmp_alas`, 8561–8569 | `tmp_cuerpos`, 8571–8579 | `tmp_colas`, 8581–8589 |

**Nadie toca** (son los cimientos): `balsa.py balsa_kit.py balsa_calc.py balsa_geo.py balsa_mass.py balsa_fold.py balsa_pdf.py balsa_sheets.py balsa_laser.py balsa.json balsaui.js balsafam.js balsabi.js`, `balsa_maniqui.py balsa_repaso.py test_balsa_kit.py`. Lo que falte se apunta en `pedidos.md` con el porqué; lo hace quien revise. Tampoco `aircraft_body.py`, `foam*.py`, `bodygeo.js`.
`balsa_wing`, `balsa_body` y `balsa_tail` hacen los 9 de hoy: se pueden ampliar, pero `test_balsa_igual.py` tiene que decir IGUALES después de cada cambio.

**Orden dentro de cada encargo** (lo que más aviones abre, primero)
- **A**: 1) tapas de carbono en `peine` y `span` hasta 240 → 2) tubo: `media`, `flecha` → 3) `delta` y partir costillas → 4) `eliptica` → 5) `tramos` → 6) `volante` → 7) `cabana` para parasol y triplano, `en_medio`, `alita_baja`.
- **B**: 1) `caja_tubo` → 2) `gondolas` → 3) `gondola` + `vigas` + `empuje` → 4) `pilon` → 5) lista de asientos (`caja_doble`, `caja_delta`, `caja_tramos`) → 6) `caja_turbina`, `turbinas_ala` → 7) `flotadores`, `casco` → 8) `perfil`.
- **C**: 1) grueso que sube en `chapa` y `varillas` → 2) `v`, `t`, `cruz` → 3) `doble`, `deriva` → 4) `vigas`, `v_inv` → 5) `canard`, `aletas_ala` → 6) `peine_tandem`.

**Probar por separado**
```
P=./.venv/bin/python            (desde tree/, con docs/avion/tests/heavy.sh delante)
$P -B docs/avion/tests/balsa_repaso.py jet_edf:def --con flecha --maniqui body,power,gear,tail,link
$P -B docs/avion/tests/balsa_repaso.py jet_edf:def --con caja_tubo,turbina --maniqui wing,tail,link
$P -B docs/avion/tests/test_balsa_kit.py        cimientos, tablas, página = Python
$P -B docs/avion/tests/test_balsa_igual.py      los 9, iguales (2 min)
```
El maniquí llena con piezas de mentira los huecos de los otros. El ala de mentira publica una `bayoneta` con el tubo de verdad para ese peso. El repaso mira ZIP, encajes, choques, armado, plano, peso, plomo, `use` ≤ 1 y, con `--ingles`, los textos.

**Una familia está lista** cuando pasa el repaso en sus aviones a tamaño mínimo, normal y máximo, en mm y pulgadas, y con cama de 30 × 20 (K40); cuando se han mirado el plano y el armado con los ojos; y cuando rompe bien: con el doble de peso dice que no, con palabras. Entonces `on: true`.

**Guardar**: `python3 guardar.py` pasa `tree/` a `ganchos.py` + `nuevos/` + `archivos.txt` + `textos.txt` y comprueba ida y vuelta. `montar.sh` rehace `tree/` sobre el proyecto de ese día: **borra lo que no esté guardado**.

**Al unir los tres** (quien revise): `types_ok` y los recuentos de `test_balsa.py`, `test_balsa_support.py`, `test_balsa_ui.py` y `test_balsa_muestra.py`; el botón «Balsa» de la portada en `docs/avion/home/P.json` y `build.mjs`; este archivo a `docs/avion/specs/balsa_todos.md`; `deploy/precompute.py`.
Se acepta cuando los 28 pasan el repaso entero sin maniquí a tamaño normal, y cada tamaño que no salga tiene su cuenta.

---
## 5. El avión de dos cuerpos (`gemelos/spec.md`): qué haría falta
Sin construir. Hoy dice «Lleva dos cuerpos. En balsa sólo sale con uno» (código `twin`, ya puesto en Python y en la página), y sus seis cuerpos nuevos están en `bodies_no`, como pidieron.
- **Cuerpo**: `caja` del avión «medio» (`aircraft_twin.half(d)`) dibujada en Y = 0 y puesta dos veces. Falta que `BPart.put`, `Stick` y `Shell` acepten un traslado en Y además del espejo; las piezas salen con el doble de cantidad.
- **Ala**: `peine` recta con dos asientos en ±y. Las dos costillas que hoy van en `yc` irían a los dos lados de cada cuerpo, y el centro pasa a ser un tramo que trabaja: la varilla de unión no sirve, hace falta tubo entero de cuerpo a cuerpo.
- **Cola**: `doble`, con el estabilizador de un cuerpo al otro y la deriva en cada uno.
- **Motor**: `nariz` × 2, dos baterías; `balsa_mass.elec` tiene que saber de `nm` y `nb`.
- **Cuenta nueva**: caer sobre un solo cuerpo, 3 g.

---
## 6. Lo que no sé
- Nada está cortado. Los límites de la madera y del tubo son típicos y prudentes, sin ensayo.
- La unión en flecha es lo más dudoso: el alma sólo toca en dos esquinas y el epoxi hace el resto. Lo primero que hay que romper en una prueba.
- 8 g para reactores y cazas y 1,8 × el peso en flotadores son decisiones, no medidas.
- El peso con familias nuevas: los diseños están pensados para impresión 3D. Las cuentas usan el peso del diseño, y el repaso avisa si la madera lo pasa.
- Los biplanos de hoy piden poca lámina en la lista de la compra: no cuentan el ala de arriba (el peso sí). No lo he cambiado, porque los 9 tienen que salir iguales.

---
## 7. Cómo quedó al unirlo (25 dic 2026)
**37 de los 38 tipos salen a su tamaño normal** (el de dos cuerpos, `twin_body`, no: la página ofrece volver a uno). Qué tamaños no, y por qué: `docs/avion/tests/test_balsa_todos.py` (todos × mínimo, normal y máximo). Los 9 de antes salen iguales byte a byte donde ya salían (`test_balsa_igual.py`); además, donde decían que no por tamaño, `balsa._size` prueba ahora las demás familias (carbono, tubos): por eso `sport`, `biplane` y `bipe_aero` salen también en pequeño y los dos planeadores en grande.

**Diferencias con lo de arriba**
- Deltas en dos mitades con tubo, no de una pieza. Quiebros con alambre de acero doblado, no con escuadras. Alita del parasol, maciza.
- Familias que no estaban previstas, para las mezclas de «Cambia lo que quieras»: `recta_tubo` y `eliptica_tubo` (ala apoyada en el cuerpo, pero en dos mitades: con turbina dentro no hay sitio para un asiento), `eliptica_pasante`, `eliptica_alto`, `vigas_una` (cola normal sobre dos vigas), `palo` (cuerpo corto con un tubo; `balsa_palo.py`).
- **Peso**: si con madera, equipo y plomo pasa en un 5 % de lo previsto, todo se calcula otra vez con lo que pesa (`equipo_g` guarda el peso con el que se eligió el motor). Si así no aguanta, dice que no.
- **Última mirada** (`balsa.sound`): una mezcla cuyas piezas no se puedan escribir para el láser, o con un agujero en el borde, dice que no. No mira choques entre piezas: eso sólo lo hacen las pruebas (`test_balsa_cruces.py`), porque tarda de 15 a 40 s.
- Batería: con el motor fuera del morro se mide desde la cuaderna de delante, no desde el cortafuegos (`cg["from"] = "frente"`).
- Lo que se pega al ala (`"ala": True` en su paso) viaja con ella en el armado; motores y hélices se dibujan donde van.

- **Los cuerpos nuevos** (`observer`, `whale`, `barrel`, `old_glider`, `duster`, `tube_jet`) siguen en `bodies_no`, que son los que no van «como siempre»; `Kit.classic` lo mira, y por eso pasan por las familias de caja con todos sus arreglos: listones en cuesta, placa del tren inclinada, ranura de los tornillos donde el lateral acaba antes que el asiento.

**La página**: `shapeSupport` mira la forma con `balsafam.js`. Si no sale, `closest()` prueba las partes del taller y ofrece las primeras que sí (`TRY`: qué partes, según el motivo). La fuerza la dice el cálculo.

**Lo que no sale, y no es por una cuenta sino porque no está hecho**: pilón del motor sobre el cuerpo (ala media o baja con casco), turbina dentro con dos o tres alas o con alita delante, ala con quiebros que atraviesa el cuerpo por el medio, ala en flecha o con tubo sobre dos vigas, parasol que no sea recto o elíptico, turbinas pegadas a la cola y flaps que se muevan.

---
## 8. Lo que encontró el intento de romperlo (25 dic 2026)
Un programa aparte (numpy y shapely, sin usar las comprobaciones de aquí) leyó los DXF y los PDF que se bajan, montó otra vez los aviones en 3D (37 tipos × 3 tamaños × láser y cúter, y las mezclas) y echó sus propias cuentas. Con 21 averías puestas a propósito, las cazó todas. Lo que salió, ya arreglado; `docs/avion/tests/test_balsa_romper.py` lo vigila:

- **Equilibrio**: los bloques, conductos, triángulos y varillas (`geo.Bulk`) pesaban en X = 0. En `jet_edf` el centro de gravedad salía 29 mm más atrás de lo que decía el plano; en `canard`, 21. Ahora `balsa_mass.stick_x` los cuenta donde están, y los tapajuntas de lo que se parte también pesan (`Kit.build` parte antes de pesar).
- **Batería**: la tapa se busca encima de la batería (en `delta_edf` quedaba a 25–45 cm); `Caja.bay` sólo la deja donde cabe entre las patas y bajo el techo. Sin sitio, o sin tapa cuando quitar las alas no abre el cuerpo, dice que no (código `bateria`). En el cuerpo de plancha va por fuera, también bajo el ala, y sólo donde hay ranuras para la correa (`bay_at`, `bat_box`).
- **Hélice**: en `easy_pusher` grande el pie del pilón entraba en el disco de la hélice. Quedan 8 mm por lo menos.
- **Archivo sin kerf** (servicio de corte y cúter): `profile3d` y `fw_glider` pequeño decían que no. Era una púa sin ancho al partir la deriva (`_strips(edges=True)`) y una raya marcada encima de un corte (`geo.clear_marks`).
- **Encajes**: chapa de atrás contra los costados de las vigas; pasador y tubo 0,1–0,3 mm fuera de su agujero con diedro (`root_plane`); tubo de través en un lateral en cuesta (`Caja.bore`); muesca en la placa del tren para la lengüeta del ala; tubo de cola por la ventana de las cuadernas de en medio; servo del timón contra una cruceta; ninguna cuaderna en medio de una toma de aire.

- **Larguero**: la cuenta de siempre suma a la tapa de pino toda la chapa de balsa de delante. Comprimida, una chapa de 1 a 1,5 mm entre costillas a 5–7 cm se arruga antes: en alas grandes era más de la mitad de lo que aguantaba. En las familias nuevas sólo cuenta una franja de 40 gruesos (`balsa_wing.skin_help`), y las tapas salen más gruesas. **Los 9 de antes siguen con la cuenta vieja** (tenían que quedar idénticos): en sus tamaños grandes conviene repasarla.

**Dudas que quedan**: Holguras de 1 a 1,5 mm entre alguna placa de morro y su cuaderna: las sujetan los laterales. Mezclas de dos o más cambios: sin recorrer.
