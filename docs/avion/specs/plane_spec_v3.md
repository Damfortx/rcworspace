# Taller de aviones v3: aviones de verdad, por partes (contrato servidor ↔ página)

Pedido del usuario (22 dic 2026): «vuelve a los aviones y mejóralo un montón, biplanos, diferentes tipos de fuselaje, diferentes tipos de aviones, etc., que no sea tan básico».

Hasta v2 un avión «clásico» era: 1 ala trapecial + 1 cola horizontal + 1 deriva + 1 fuselaje superelíptico con motor en el morro. v3 lo vuelve **modular**: alas, colas, fuselajes, motores y tren se eligen por separado y se combinan; encima hay una **galería de tipos** que ya los trae combinados y calculados.

Este anexo se suma a `plane_spec.md` y sus anexos (flyingwing, viewer, ctx, assist, foam). Lo que no se menciona aquí no cambia.

## 0. Reglas que mandan
1. **Compatibilidad:** un diseño v1/v2 (sin campos nuevos) da las mismas piezas, los mismos ids, los mismos stats y la misma vista previa que antes. Todo campo nuevo es opcional y su valor por defecto es «como antes». `version` sigue en 1. Los diseños guardados en localStorage deben abrir.
2. **Una sola fuente para las tablas:** las tablas que usan los dos lados van en JSON dentro de `app/static/plane/data/`. La página los pide por HTTP y Python los lee del disco. Nadie copia números a mano.
3. **Fórmulas iguales:** la vista previa (JS) y las piezas reales (Python) usan las fórmulas de este documento. Tolerancia de paridad: 0,05 mm.
4. **Nada de adornos falsos:** si algo se ve en la vista previa, o se genera como pieza, o es un «extra» comprado (rueda, tubo, alambre, hélice) que sale en la lista del LEEME. Si una combinación no se puede construir, se avisa en español y se ofrece la alternativa; nunca se ignora en silencio.
5. **Diseños genéricos y originales:** los tipos se inspiran en familias de aviones (biplano de los años 30, caza de hélice, reactor), sin copiar un modelo, nombre comercial ni insignia concretos.
6. Todo el texto visible va en español, para un principiante.

## 1. Diseño JSON: campos nuevos

### 1.1 Forma en planta del ala (vale para `wing`, `wing2`, `wing3`, `htail`)
```json
"shape": "trap",            // "trap" (como antes) | "panels" | "elliptic" | "delta"
"panels": [{"y": 250, "chord": 190, "x": 10, "dihedral": 6}],
"ell_ref": 0.3,
"tip": "square"             // "square" (como antes) | "round" | "raked"
```
Todas las formas se reducen a una lista de **nodos** `(y, c, xo, dih)`, con y desde 0 hasta L = span/2, `xo` = retraso del borde de ataque respecto de la raíz y `dih` = diedro del tramo que EMPIEZA en ese nodo. Entre nodos todo es lineal.
- `trap`: `(0, root_chord, 0, dihedral)`, `(L, tip_chord, sweep, –)`.
- `panels`: raíz + cada panel ordenado por y (10 ≤ y ≤ L − 10, separación ≥ 10) + punta `(L, tip_chord, sweep)`. Hasta 5 paneles. Con esto salen el diedro en V, el poliedro, el ala de gaviota (primer tramo positivo, resto 0) y la gaviota invertida (primer tramo negativo), el ala de doble flecha y la media luna.
- `elliptic`: nodos en t = 0, .2, .4, .55, .7, .8, .88, .94, .975, .99, 1 con `c = root_chord · max(√(1 − t²), 0.22 − 4·max(0, t − 0.975))` (cambiado al integrar, 22 dic: antes el suelo era 0.22 fijo y la punta acababa en un muñón cuadrado) y `xo = ell_ref·(root_chord − c) + sweep·t`. `tip_chord` se ignora y se devuelve como `0.12·root_chord`.
- `delta`: como `trap`; la página calcula `sweep` y `tip_chord` a partir de un ángulo de flecha y sólo cambia los controles visibles.
- `tip: "round"`: en los últimos `e = min(0.35·c_punta, 0.2·L)` mm, con u = (y − (L − e))/e, la cuerda pasa a `c_lin·(0.35 + 0.65·√(1 − u²))` y `xo += 0.4·(c_lin − c)`; nodos en u = 0, .35, .6, .8, .93, 1. En `elliptic` no se aplica.
- `tip: "raked"`: en los últimos `e = min(0.6·c_punta, 0.25·L)` mm, `c = c_lin·(1 − 0.5·u)` y `xo += 0.5·u·c_lin`; nodos en u = 0 y 1.
- Altura: `z(y) = z + Σ tan(dih_k)·Δy`. Torsión lineal de raíz a punta, como antes.
- Área, MAC y centro: S = 2·Σ Δy(c0+c1)/2 ; MAC = (2/S)·Σ Δy(c0²+c0c1+c1²)/3 ; X25 = (2/S)·∫ c·(x + xo + 0.25c) dy, exacto por tramos. Con `trap` da lo mismo que las fórmulas viejas.
- **Quiebro de diedro** (cambio ≥ 1° entre tramos) = corte obligatorio, como el `kink`, aunque no esté en `cuts`. El larguero se corta ahí: cada tramo lleva el suyo, y la junta es una espiga o llave impresa con el ángulo exacto. Los mandos no cruzan un quiebro (se recortan al tramo con más mando y se avisa).

### 1.2 Más de un ala
```json
"wing2": {"on": true, "role": "upper", "...": "los mismos campos que wing"},
"wing3": {"on": false, "role": "middle", "...": "ídem"},
"struts": {"on": true, "kind": "N", "y": [0.62], "chord": 14, "t": 4, "cabane": true}
```
- `role`: `upper` / `lower` / `middle` (biplano, triplano), `canard` (plano delantero), `tandem` (segunda ala detrás).
- `wing` es SIEMPRE el ala principal: en un biplano, la inferior; en un canard, la grande de atrás; en tándem, la delantera.
- En biplano: **decalaje** = `wing2.x − wing.x` (positivo hacia atrás), **separación** = `wing2.z − wing.z` (≥ 0,7 cuerdas, si no se avisa), incidencia `wing2.incidence` (grados, def. 0; también vale en `wing`, `wing3` y `htail`: giro de toda la superficie sobre el 25 % de su cuerda raíz, positivo = borde de ataque arriba).
- El ala alta de un biplano va entera sobre el fuselaje: une sus dos mitades con la llave central y se apoya en los montantes de cabaña.
- `struts`: montantes entre alas en las fracciones `y` de la semiala MENOR. `kind`: `I`, `N`, `V`, `X`. Son piezas impresas planas con espiga en cada extremo que entra en un hueco de las costillas reforzadas. `cabane`: montantes del fuselaje al ala alta. En un ala alta simple, `struts.kind: "wing"` = un montante a cada lado, del fuselaje bajo al ala (avión tipo monte).
- Mandos: cada ala tiene su `ailerons`/`controls`. En un canard el timón de profundidad es el del `canard` (`controls` tipo `elevator`).
- `cuts.wing2`, `cuts.wing3`.

### 1.3 Cola: `tail.type`
```json
"tail": {"type": "conventional", "vangle": 38, "fins": 1, "fin_y": 0, "cant": 0, "ventral": 0}
```
| type | significado | cómo se construye |
|---|---|---|
| `conventional` | como antes | htail + vtail |
| `t` | cola en T | htail encastrado arriba de la deriva (`htail.z` = `vtail.z + vtail.height`) |
| `cruciform` | cruz | htail a media altura de la deriva |
| `v` | cola en V | dos superficies = las semialas de `htail` giradas `vangle` alrededor del eje X; sin `vtail`; timones mezclados («ruddervators») |
| `inv_v` | V invertida | igual con ángulo negativo, colgada de los largueros de cola |
| `twin` | dos derivas | `vtail` ×2 en `±fin_y`, con inclinación `cant` hacia afuera |
| `h` | derivas en las puntas del estabilizador | `twin` con `fin_y = htail.span/2`; `ventral` = parte de la altura que queda por debajo (0–0,5) |
| `none` | sin cola horizontal (delta, canard) | sólo derivas; el cabeceo va en elevones o en el canard |
- **Giro `roll`:** las superficies en V y las derivas inclinadas se modelan planas y luego se gira la superficie entera alrededor del eje X que pasa por su raíz. Las secciones giran con ella: el espesor no se deforma.
- Áreas efectivas de la V: Sh = S·cos²(vangle), Sv = S·sin²(vangle).

### 1.4 Fuselaje: `fuselage.kind`
Tabla en `data/fuselages.json`: `{id: {name, icon, desc, for:[…], defaults:{…}, sections:[…], canopy, …}}`.

Sección: `{"x": 0–1 (fracción del largo), "w": fracción del ancho máx., "top": fracción del alto, "bot": fracción del alto, "nt": exponente de arriba, "nb": exponente de abajo}`.
- Punto de la sección, con φ ∈ [0, 2π): y = (w·width/2)·sgn(cosφ)|cosφ|^(2/n), z = +top·height·|sinφ|^(2/nt) si sinφ ≥ 0, y z = −bot·height·|sinφ|^(2/nb) si no; n = nt arriba y nb abajo. El eje z = 0 es el del fuselaje.
- Entre secciones: interpolación cúbica monótona (PCHIP, Fritsch-Carlson) en cada campo, igual en los dos lados. Donde dos secciones tengan el mismo `x` hay un **escalón** (rediente de un casco de hidroavión).
- `fuselage.sections` en el diseño sustituye a las de la tabla (fuselaje libre: el usuario arrastra los puntos).
- Sin `kind` (o `"classic"`) → la fórmula de v1.

Tipos mínimos: `classic` (el de antes), `cabin` (cabina cuadrada de avioneta, con parabrisas), `sport` (deportivo esbelto), `warbird` (caza de hélice: morro redondo y panza), `barnstormer` (biplano antiguo: panza plana, lomo redondo, cabina abierta), `racer` (carreras: fino, con cabina atrasada), `glider` (velero: vaina y cola fina), `pod_boom` (góndola + tubo de carbono como cola), `twin_boom` (góndola corta; la cola va en dos largueros), `airliner` (tubo con morro y cono), `cargo` (carguero: panza ancha y cola alta), `jet` (reactor con tomas laterales y tobera), `flying_boat` (casco con rediente), `profile` (perfil plano para 3D, 10–14 mm).

Piezas del fuselaje:
- `canopy: {"on", "kind": "bubble|razorback|cabin|open|glider|airliner", "x0", "len", "w", "h"}`. `bubble`, `razorback` y `glider`: pieza aparte (para imprimir en transparente o pintar), que encaja en un rebaje y sirve de **tapa de batería** si `canopy.hatch: true`. `open`: cabina abierta recortada con borde, y parabrisas y apoyacabezas como piezas. `cabin` y `airliner`: ventanas grabadas 0,4 mm (relieve real en la pieza).
- `cowl: {"kind": "none|round|radial|scoop", "len"}`: carenado del motor, pieza aparte atornillada, con entradas de aire abiertas.
- `boom: {"d", "x1"}` en `pod_boom`: el tubo de carbono es un extra; el fuselaje impreso termina en un casquillo; la cola se monta en un soporte impreso abrazado al tubo.
- `booms: {"on", "y", "d", "x0", "x1"}` en `twin_boom`: dos tubos que pasan por el ala en alojamientos impresos.

### 1.5 Motores: `engines`
```json
"engines": {"layout": "nose", "y": [0.3], "nac_d": 38, "nac_len": 120, "prop_d": 229, "edf_d": 64}
```
| layout | qué genera |
|---|---|
| `nose` | como antes (cortafuegos en el morro) |
| `none` | morro cerrado redondeado (planeador) |
| `twin` / `quad` | góndolas en el ala en las fracciones `y` de la semiala: pieza con cortafuegos propio, canal para cables por el ala, morro del fuselaje cerrado |
| `pusher` | motor detrás de la góndola (`twin_boom`, canard) |
| `pylon` | motor en un pilón sobre el ala o el fuselaje (hidroavión, planeador fácil) |
| `edf` | turbina dentro del fuselaje: dos tomas laterales abiertas, asiento para la turbina de Ø `edf_d` con 4 tornillos, conducto liso y tobera abierta; tapa inferior para montarla |
| `edf_pods` | turbinas en góndolas bajo el ala o a los lados de la cola |
- La hélice se dibuja como disco translúcido (extra) y se comprueba que no toque el suelo, el fuselaje, las alas ni otra hélice; si toca, se avisa con los mm que faltan.
- Área de tomas del EDF ≥ 0,9 × área de la turbina; si no, se avisa.

### 1.6 Tren: `gear`
```json
"gear": {"kind": "none", "wheel_d": 55, "track": 0.2, "wire_d": 3, "spats": false}
```
`none` · `tricycle` · `taildragger` · `skid` (patín de panza impreso) · `floats` (dos flotadores con rediente y sus montantes) · `hull` (casco + flotadores de punta de ala; sólo con `flying_boat`).
- Se generan: bloque de anclaje en el fuselaje con ranura para el alambre y su tapita, ruedas impresas (llanta y neumático en una pieza), carenados `spats` opcionales, patín de cola. El alambre y los prisioneros son extras con sus medidas y ángulos de doblado en el LEEME.
- Posición: triciclo = tren principal a CG + 8 % MAC; patín = CG − 12…18 % MAC según la altura (ángulo CG–rueda de 15–20°). Altura suficiente para la hélice + 25 mm.

### 1.7 Aspecto (sólo vista previa y guía de colores)
`"paint": {"scheme": "solid|stripe|scallops|bands|sunburst|checker|camo_simple", "c1": "#…", "c2": "#…", "c3": "#…"}`. Sin insignias reales. En la vista «Acabado» se ve el avión pintado; en el LEEME sale qué piezas van en cada filamento.

## 2. Estabilidad y CG (servidor `aircraft_aero.py`, página `aero.js`, misma fórmula)
- **Avión v1/v2** (un ala + cola detrás, sin campos nuevos): CG recomendado al 28 % de la MAC, como antes. Además se informa `np_x` y `static_margin`.
- **Los demás:** punto neutro por suma de superficies horizontales i:
  - pendiente a = 2π·AR / (2 + √(4 + AR²·(1 + tan²Λ50))), con Λ50 la flecha al 50 % de cuerda (promedio por área);
  - alas apiladas (biplano/triplano): las dos usan AR_b = (1,1·b_max)²/ΣS;
  - estela: la superficie de detrás se multiplica por (1 − dε/dα), con dε/dα = min(0,6 , 2·a_w/(π·AR_w)); en un canard el ala principal usa la mitad de ese efecto calculado con el canard; en T se usa el 80 %;
  - η = 0,9 para la cola convencional y en V, 1,0 para T, canard y alas;
  - NP = Σ ηᵢ aᵢ Sᵢ kᵢ X25ᵢ / Σ ηᵢ aᵢ Sᵢ kᵢ, menos un 3 % de MAC por el fuselaje (5 % si las góndolas o el morro largo van delante);
  - CG = NP − SM·MACref. SM recomendado: 0,12 convencional/biplano (rango 0,08–0,18), 0,18 canard (0,12–0,25), 0,08 delta sin cola (0,05–0,12), 0,15 tándem. En convencional nunca se recomienda por detrás del 35 % de la MACref.
  - MACref y X de referencia = promedio por área de las alas principales (biplano, triplano, tándem); en canard, la del ala grande.
- Vh y Vv con ΣS de las alas principales y MACref. V, T, dobles derivas y canard usan sus áreas efectivas (Vh de canard aparte: `vc`, bien 0,2–0,6).
- `stats` conserva todos sus campos y agrega: `layout` (`conventional|biplane|triplane|canard|tandem|tailless`), `np_x`, `static_margin`, `mac_ref`, `s_total_dm2`, `surfaces:[{kind, S_dm2, AR, MAC, x25, a, k}]`, `prop_clearance`, `cubic_loading` (carga alar cúbica g/dm³ = peso / S^1.5, con su semáforo) y `stall_kmh` (con CLmax 1,2, o 1,0 en delta/canard).
- Batería y equipo: el cálculo de equilibrio que ya existe (`balanceOf`) debe funcionar con todos los tipos y decir si hace falta lastre.

## 3. Piezas, ids y grupos
- Superficies: `wing2_R1`, `wing3_L2`, `htail_R1`, `vtailR_1` / `vtailL_1` (dobles derivas; con una sola sigue siendo `vtail_1`).
- Grupos nuevos: `wing2`, `wing3`, `strut`, `canopy`, `cowl`, `nacelle`, `boom_mount`, `gear`, `wheel`, `float`, `duct`. Cada grupo tiene nombre en español, color, explosión, capa en el visor y ficha `info`, igual que los de v2.
- `extras` nuevos: `prop`, `tube` (tubos de cola), `wire` (con ángulos), `axle`, `edf`, `motor`.
- **Encajes:** todo lo que se cruza se resta con holgura `print.clear`. Ninguna pareja de piezas impresas se solapa más de 1 mm³. Todo lo que se apoya en otra pieza tiene cómo fijarse: espiga, ranura, tornillo o superficie de pegado.
- Toda pieza cabe en la cama tras «Cortar automático», incluidas las alas nuevas, góndolas y flotadores.

## 4. API
- `/build`, `/export`, `/stats`, `/foam*` aceptan los campos nuevos.
- `GET /api/plane/catalog` → `{fuselages, tails, engines, gears, wing_shapes, canopies, types}` (nombre, icono, descripción y para qué sirve), leído de `data/*.json`.
- Límite de tiempo: el tipo más complejo ≤ 25 s con 8 procesos.

## 5. Tipos (`data/types.json`; los usa el asistente y la galería)
Cada uno: `{id, cat, name, noun, short, icon, desc, who, lvl: g|b|y|r, kind, layout, wing_shape, tail, fuselage, engines, gear, canopy, paint, AR, lam, sweep, dih, twist, airfoil, pos, Lb, Vh, Vv, load, fusW, fusH, wkg, prop, thr, minutes, ail/controls, material, span: {min, def, max}, …}`. Los 8 de v2 conservan id y resultados.

| cat | tipos |
|---|---|
| Aprender | `trainer`, `trainer_low` (ala baja con diedro), `easy_pusher` (planeador con motor en pilón), `stol`, `bush` (avión de monte: montantes, ruedas grandes, flaps) |
| Clásicos y biplanos | `biplane` (años 30, cabina abierta), `bipe_aero` (biplano acrobático moderno), `triplane`, `parasol` (ala sobre montantes), `gull` (ala de gaviota), `golden_racer` (carreras, años 30, ruedas carenadas) |
| Planeadores | `glider`, `motoglider`, `sailplane_v` (velero con cola en V), `sailplane_t` (velero grande con cola en T y poliedro) |
| Rápidos | `sport`, `warbird` (caza de hélice, ala elíptica), `warbird_gull` (gaviota invertida), `pylon` (carreras, cola en V), `aero3d`, `profile3d` |
| Reactores | `jet_edf` (reactor con una turbina), `delta_edf` (delta), `jet_twin_tail` (dos derivas inclinadas) |
| Raros | `canard`, `tandem`, `twin_boom`, `delta_prop`, `fw_zagi`, `fw_glider` |
| Trabajo | `twin` (bimotor), `cargo` (cuatrimotor de carga), `airliner`, `seaplane` (hidroavión de casco), `floatplane` (con flotadores), `survey` (góndola y doble larguero para cámara) |

El asistente calcula cada tipo para cualquier envergadura entre `span.min` y `span.max`, y el resultado debe salir en verde: CG dentro de rango, Vh y Vv correctos, hélice libre, peso estimado ≤ objetivo y piezas que caben tras los cortes automáticos.

## 6. Página
1. **Galería «✈ Elegir avión»** (ventana grande, botón destacado en la cabecera y primera pantalla de un diseño nuevo): categorías, buscador, tarjetas con **silueta real** (planta y perfil dibujados desde la geometría de ese diseño, no iconos), nivel de dificultad, y un deslizador de envergadura que recalcula. Al tocar una tarjeta: vista previa 3D, datos clave y «Usar este avión».
2. **«🧩 Armar por partes»**: fila de selectores visuales (Alas · Forma del ala · Fuselaje · Cola · Motor · Tren · Cabina). Cada uno abre tarjetas con un dibujo. Al cambiar uno, el resto se adapta (la cola se recoloca, el CG se recalcula, los cortes se rehacen) sólo en los grupos que estén en automático.
3. **Pasos:** «1 Ala» pasa a «1 Alas», con pestañas por ala y el editor de planta (vista superior donde se arrastran los nodos). «3 Fuselaje» gana el tipo, el editor de secciones de perfil (se arrastran lomo y panza), la cabina y el carenado. Paso nuevo «Motor y tren».
4. **Clic derecho:** «Agregar» ofrece segunda ala, montantes, góndola, cabina, carenado, tren, flotadores y puntas; las piezas nuevas tienen su menú con cambiar, ver y quitar.
5. **Vista 3D:** hélices girando despacio (se puede apagar), pintura, cristales translúcidos, y sombra y suelo a la altura de las ruedas.
6. **Datos de vuelo:** punto neutro, margen, carga cúbica, velocidad de pérdida, y el dibujo de planta con CG, NP y MAC de cada superficie.
7. **Avisos con arreglo:** cada aviso importante trae un botón «Arreglar» cuando hay una corrección clara (separar las alas, alargar el tren, mover el CG…).

## 7. Foamboard
- Biplano, triplano y tándem: planos de todas las alas, montantes en foam con alma de varilla, plantilla de decalaje.
- Colas `t`, `v`, `twin`, `h`, `cruciform`, `none`; fuselajes de caja (`classic`, `cabin`, `barnstormer`, `sport`, `cargo`, `twin_boom`, `profile`) y góndolas de caja plegada.
- Alas `panels` (con plantilla por quiebro) y `delta`; `elliptic` se aproxima con 3 tramos y se avisa.
- Lo que no es razonable en foam (casco, EDF interior, flotadores, morros redondos) se convierte a su versión de caja o se dice claramente que esa pieza es sólo para impresora.

## 8. Reparto de archivos (nadie edita un archivo ajeno; si hace falta, se pide en el informe)
| Dueño | Archivos |
|---|---|
| S1 superficies e integración | `mech3d/aircraft.py`, `aircraft_build.py`, `aircraft_ctx.py`, `aircraft_fw.py`, nuevo `mech3d/aircraft_aero.py`, `app/aircraft_api.py`, `docs/avion/tests/test_v3_surf.py` |
| S2 cuerpos | nuevo `mech3d/aircraft_body.py`, `app/static/plane/data/fuselages.json`, `data/parts.json` (colas, motores, trenes, cabinas: nombre, icono, descripción), `docs/avion/tests/test_v3_body.py` |
| P1 geometría de la página | `geom.js`, `surfprev.js`, `prevfeat.js`, `fwgeom.js`, `view3d.js`, `viewmodes.js`, `finish.js`, `inspect.js`, `assembly.js`, nuevos `bodygeo.js`, `aero.js`, `catalog.js`, `paint.js` |
| P2 interfaz y tipos | `index.html`, `plane.js`, `plane.css`, `sizing.js`, `assistant.js`, `ctxmenu.js`, `props.js`, `controls.js`, `ctrl*.js`, `picker.js`, `ui.js`, `balanceLab.js`, `span.js`, nuevos `gallery.js`, `parts.js`, `planform.js`, `fusedit.js`, `v3.css`, `data/types.json` |
| F foamboard | `mech3d/foamboard.py`, `foam*.js`, `plans.js`, `foam.css`, `docs/avion/tests/test_foam.py` |

### Interfaz S1 ↔ S2 (`mech3d/aircraft_body.py`)
```python
def normalize(D, o) -> dict        # rellena y valida tail(no), fuselage.*, canopy, cowl, engines, gear, struts, paint, boom(s); D = entrada mezclada, o = salida parcial
def make_fus(d) -> Fus              # objeto con la MISMA interfaz que aircraft.Fus (ab, zc, sec, ring_point, stations, loft, side_band, Ln, W, H) + top(X), bot(X)
def wing_tools(d, kind, surf) -> list    # herramientas que se restan de un ala o cola: alojamientos de góndola, montantes, largueros de cola, canal de cable
def seats(d, surfs) -> list         # qué se resta del fuselaje además de las superficies
def fuselage_extras(d, F, ...)      # tapa/cabina/carenado/EDF que cambian las piezas del fuselaje (los llama S1 dentro de _fuselage_pieces, o S2 aporta su propia versión para kinds nuevos)
def components(d, F, surfs) -> [(nombre, comp)]   # góndolas, montantes, cabina, carenado, tren, ruedas, flotadores, soportes de cola: mismo formato que aircraft._components (_memo, _piece, _want)
def extras(d, F, surfs) -> list     # hélices, tubos, alambres, motores, EDF
def checks(d, F, surfs) -> list[str]     # avisos de encaje y holguras
def readme_steps(d) -> list[str]
```
S1 define y publica pronto `Surf` con `roll`, `incidence` y nodos, y la función `surfaces(d) -> OrderedDict[kind → Surf]`; S2 programa contra esa interfaz. Los dos dejan los nombres exactos en `docs/avion/specs/interfaz_v3.md` en cuanto existan.

### Interfaz P1 ↔ P2
P1 exporta desde `geom.js`: `surfKinds(d)` (lista viva de superficies), `nodesOf(d, kind)`, `surf(d, kind)`, `sectionPoint`, `buildPreview`, `stats` (con los campos de §2) y `fillDefaults`; desde `bodygeo.js`: `fuseProfile(d)` (contorno lateral y de planta) y `silhouette(d, getAf) → {top, side}` como rutas SVG; desde `catalog.js`: `loadCatalog()` y `catalog`; desde `paint.js`: `SCHEMES`. P2 no dibuja geometría por su cuenta. Los nombres exactos se dejan en `interfaz_v3.md`.
