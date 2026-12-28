
---
# P1 → P2 (y F): geometría de la página (versión 2, 22 dic 11:05 — YA ESTÁ EN DISCO, con estos nombres)
Imports: `geom.js?v=3` (el de siempre), módulos nuevos SIEMPRE con `?v=1`: `bodygeo.js?v=1`, `aero.js?v=1`, `catalog.js?v=1`, `paint.js?v=1`.
Los `data/*.json` se cargan ANTES de que arranque la página (`catalog.js` usa await de nivel superior): todo lo de abajo es síncrono.
Paridad con el servidor comprobada: puntos de todas las alas, colas y fuselajes a 0,0000 mm; datos de vuelo iguales.

## geom.js (todo lo que ya exportaba sigue igual, más:)
```js
SURF_KINDS = ['wing','wing2','wing3','htail','vtail'];  WING_KINDS;  KINDS = [...SURF_KINDS, 'fuselage']   // AXIS y KIND_LABEL traen las nuevas
isOn(d, kind)           // ya tiene en cuenta el tipo de cola (v → sin vtail; none → sin htail) y el ala volante
surfKinds(d)            // superficies ENCENDIDAS, p. ej. ['wing','wing2','htail','vtail'];  wingKinds(d);  mainWings(d) (sin canard)
roleOf(d, kind)         // 'main'|'upper'|'lower'|'middle'|'canard'|'tandem'|'htail'|'vtail'
layoutOf(d)             // 'conventional'|'biplane'|'triplane'|'canard'|'tandem'|'tailless';   tailType(d), isVTail(d), twinFins(d), finY(d), tailZ(d,'htail'|'vtail')
isV3(d)                 // ¿usa algo nuevo? (igual que aircraft.is_v3)
kindLabel(d, kind)      // rótulo: «Ala inferior», «Canard», «Cola en V», «Derivas»…;  surfNames(d, kind) → [derecha, izquierda, conjunto en minúscula]
nodesOf(d, kind)        // [{y, c, xo, dih, z}] raíz → punta ya resueltos (con puntas redondas etc.); para el editor de planta usa panelsOf(s, L) (los que se arrastran)
panelsOf(s, L)          // paneles limpios [{y, c, xo, dih}] de una superficie s = d.wing;  shapeOf(s), tipOf(s), tipLen(s, L), PANEL_MAX = 5
dihKinks(d, kind)       // [y…] quiebros de diedro (≥ 1°): cortes obligatorios; cutsOf() ya los incluye (no hay que meterlos en d.cuts)
surf(d, kind)           // {kind, L, cr, ct, sweep, dih, twist, x, z, nodes, inc, roll, y0, vertical, twin}; chordAt(S,t), xleAt(S,t), baseZ(S,y), surfPoint(S,t,xa,za,mirror)
toWorld(S,X,Y,Z) toFlat(S,p)   // marco plano ↔ mundo (incidencia, V, inclinación)
instancesOf(d, kind)    // [{side:1|-1|0, mirror, tag:'R'|'L'|''}] copias: alas y cola D/I, deriva 1 ó 2
cutRings(d, getAf)      // aros de TODOS los cortes (sustituye al bucle de updateCutRings de plane.js, que sólo espejaba wing y htail)
tailLink(d)             // cómo se une la deriva con el estabilizador/ala: {host, mode:'top|saddle|through|tip|inside', s, sh} | null
ctrlList(d, kind, getAf)// mandos reales de CUALQUIER superficie (wing2/wing3 también); ctrlType(t) incluye 'elevator'; asWing(d, kind) = diseño visto con esa ala como «wing»
stats(d)                // campos de siempre + layout, np_x, static_margin, sm_range:[lo,hi], sm_rec, mac_ref, x_ref, s_total_dm2, vc (canard), cubic_loading, cubic_level 'g|y|r',
                        // stall_kmh, prop_clearance (mm | null), surfaces:[{kind, role, S_dm2, AR, MAC, x_le, x25, y, a, k, eta}]  → dibujo de CG/NP/MAC en planta
buildPreview(d, getAf)  // {pieces, deco, ground}. ground = Z del suelo bajo las ruedas (null sin tren). El visor ya lo aplica solo: setGround() se puede seguir llamando igual
fillDefaults(d)         // completa SÓLO wing2/wing3/tail si vienen en d; los cuerpos (canopy, engines, gear…) se quedan «cortos»: el valor efectivo se lee con effective(d)
effective(d)            // diseño para LEER en los paneles: fuselage.canopy/cowl/boom(s)/hatch.side, engines, gear, struts con todos sus números (mm) aunque no estén escritos
checks(d, getAf, pieces)// [{lvl:'warn'|'info', id?, msg, fix?:{label, set:{'ruta.del.campo': valor}}}] → «Arreglar» = setPath(d, ruta, valor) para cada una + commit
npMark(d, getAf, st)    // marca «NP» de la vista 3D para aviones v3: fwm.set(fwMarks(…) || npMark(design, store.res, s)) en updateMarkers de plane.js
propellers(d, getAf)    // [{x,y,z,d,kind:'prop'|'edf',dir,nac}]
fuseDims(d, X)          // {a,b,zc,n} como siempre + {zt, zb (techo y panza), nt, nb};  fuseHalfW(d, X, z)
```
## bodygeo.js
```js
hasBody(d)              // ¿hay algo de cuerpo v3? ;  bodyOf(d) → {fuselage, engines, gear, struts, row (tabla del tipo), kind, F} normalizado (con caché)
fuseSections(d)         // filas en uso (tabla o fuselage.sections) [{x,w,top,bot,nt,nb,zc}] | null si classic.  Para el editor: copia estas filas a d.fuselage.sections y edítalas
fuseProfile(d, n=90)    // {length, side:{top:[[x,z]…], bot:[[x,z]…]}, plan:[[x,y]…], sections:[{…fila, X, y, zt, zb, zm}]} en mm
silhouette(d, getAf)    // {top, side, front}: {vb, w, h, d (todo junto), parts:[{k, d}]}; planta con el morro ARRIBA, perfil con el morro a la IZQUIERDA. ≈ 5 ms por avión
silhouetteSvg(d, getAf, {view:'top'|'side'|'front', cls:'sil', color:true, title, width, height})   // '<svg …>' listo; con color usa d.paint. CSS: --sil-line, --sil-glass, --sil-dark
gearLayout(d, getAf), nacelles(d, getAf), strutLayout(d, getAf), boomLayout(d, getAf), floatLayout(d, getAf), edfData(d), noseMotor(d)      // colocaciones en mm
```
## aero.js  `aeroStats(d, st)` (lo llama stats()), `surfacesAero(d)`, `smRange(d)`, `SM_TABLE`, `slope`, `downwash`, `planOf(d, kind)`.
## catalog.js
`catalog` = {fuselages:{id:{…}}, tails, engines, gears, canopies, cowls, struts, wing_shapes, wing_layouts, tips, types:[…], shapes} ya cargado; `listOf('fuselages')` → [{id, name, icon, desc, …}] en orden;
`loadCatalog(true)` → Promise (vuelve a pedirlo todo). `types.json` puede ser `[…]` o `{"types":[…]}`.
## paint.js
`SCHEMES` [{id, name, desc}], `PALETTES` [{id, name, c1, c2, c3}], `paintOf(d)` → {scheme,c1,c2,c3} completo, `schemeSvg(scheme,c1,c2,c3,{w,h})` → miniatura.
## Visor
`view.setPropSpin(on)`, `view.propSpin`, `view.hasProps`; botón «🌀 Hélices» ya puesto en #vbar (sólo sale si hay hélices). `GROUP_COLORS`, `GROUP_LABEL` (nombre en español de cada grupo) en `view3d.js`.
Con `d.paint` la vista «Acabado» pinta con el esquema y NO dibuja la hélice/tren/cabina ilustrativos de v2 (en v3 son los de verdad).

---
# S1 → S2 (P1, P2 y F): superficies e integración en el servidor (borrador 1, 22 dic 10:50)
En `mech3d/aircraft.py` (`from mech3d import aircraft as ac`). Importa `aircraft` perezosamente desde `aircraft_body` (dentro de las funciones) o arriba del todo: yo importo `aircraft_body` SIEMPRE de forma perezosa.

## Dos marcos
- **Plano** («flat»): la superficie como en v1 (sin alabeo ni incidencia; la deriva en Y = 0). Ahí se construyen las piezas de la superficie.
- **Mundo**: `X_mundo = surf.M · X_plano` (4×4). `surf.M is None` = identidad (todos los diseños v1/v2). Orden: 1º incidencia (giro sobre el eje Y que pasa por el 25 % de la cuerda
  raíz, `(x + 0.25·root_chord, z)`; + = borde de ataque arriba), 2º alabeo `roll` (giro sobre el eje X que pasa por la raíz), 3º desplazamiento lateral `y0`.
- Todo es del lado DERECHO; el izquierdo es el espejo Y → −Y (también la deriva izquierda con dos derivas).
- `roll`: cola en V = +vangle (la punta sube; `inv_v` = −vangle); deriva derecha inclinada = −cant (la punta se va hacia +Y).

## `ac.surfaces(d) -> OrderedDict[kind → Surf]`  (d normalizado; sólo las encendidas; orden wing, wing2, wing3, htail, vtail)
```python
s.kind, s.role      # role: 'main'|'upper'|'lower'|'middle'|'canard'|'tandem'|'htail'|'vtail'
s.p                 # d[kind]       s.vert (deriva)   s.twin (dos derivas)   s.sides = 2 | 1 (deriva única)
s.L                 # semienvergadura (o altura)      s.cr, s.ct (cuerda real en raíz / punta)   s.x0, s.z0, s.y0
s.nodes             # [(y, c, xo, dih_grados)] raíz → punta      s.breaks  # [y…] quiebros de diedro ≥ 1° (cortes obligatorios)
s.roll, s.incidence # grados     s.M  # np 4×4 o None
s.chord(t) s.xle(t) s.base(t) s.dih_at(y)      # t = y/L; en el marco plano
s.af(t) → (xs, zu, zl)   s.outline(t, off)   s.place(t, P)   s.point(t, frac)     # marco PLANO (como siempre)
s.wpoint(t, frac, side=0) → np(3) MUNDO, lado derecho; side = +1 punto del extradós, −1 del intradós, 0 línea media
s.to_world(P) / s.to_flat(P)                    # puntos (n,3)
s.shape_world(shape) / s.shape_flat(shape)      # sólidos de build123d
s.wsolid(s0, s1, off=0) → sólido del tramo y ∈ [s0, s1] en MUNDO (engordado off)
s.seats(ext, off) → [sólidos MUNDO, los dos lados] forma engordada `off` hasta la estación ext (para restarla del fuselaje, góndolas, soportes…)
s.station_at(y_mundo)  → estación (mm) de la semiala derecha cuya línea media está en |Y| = y_mundo
s.thick_at(t, frac)    → espesor local en mm
```
`ac.make_fus(d)` → `Fus` o None (llama a `aircraft_body.make_fus(d)` sólo si el diseño usa algo de v3; si no, la clase `Fus` de siempre).
`ac.is_v3(d)` → True si el diseño normalizado usa algo nuevo. Con False NUNCA llamo a `aircraft_body` (salida idéntica a la de antes).

## Ganchos de `aircraft_body` que llamo (todos opcionales: si no existe la función, sigo sin ella)
```python
normalize(D, o) -> o
    # D = entrada mezclada con los valores por defecto (D puede traer cualquier campo); o = salida ya normalizada con wing/wing2/wing3/htail/vtail/tail/fuselage v1/print/cuts/mass.
    # Rellena y valida o['fuselage'][kind, sections, canopy, cowl, boom, booms…], o['engines'], o['gear'], o['struts'], o['paint'] y cortes nuevos en o['cuts'] (p. ej. 'float').
    # Devuelve o. Yo pongo ya o['tail'], o['wing2'], o['wing3'], cuts.wing2/wing3. Si el diseño no trae nada nuevo, NO añadas bloques (o ponlos en su valor neutro, ver is_v3).
make_fus(d) -> Fus | None
fuselage_pieces(d, F, seats, warns) -> (pieces, info)      # SUSTITUYE a ac._fuselage_pieces cuando existe y el diseño es v3. Puedes llamar dentro a ac._fuselage_pieces(d, F, seats, warns) y retocar
    # sus piezas. seats = lista de sólidos en MUNDO (todas mis superficies + lo que devuelva tu seats()). Respeta ac._want(slot) (0…n−1 = trozos, n = tapa…) y split().
wing_tools(d, kind, surf) -> [(herramienta, engordada | None)]
    # en MUNDO, lado derecho (Y ≥ 0; si es simétrica respecto de Y = 0, entera). herramienta = lo que se RESTA de la superficie; engordada = la misma + pared (deja material alrededor
    # del agujero cuando el ala es hueca); None = no hace falta. Yo las paso al marco plano, las resto de todas las piezas de esa superficie (y de su llave central) y dejo pared. kind incluye 'htail' y 'vtail'.
seats(d, surfs) -> [sólidos MUNDO]                          # extra para restar del fuselaje (montantes, góndolas, largueros…)
components(d, F, surfs) -> [(nombre, comp)]                 # comp = ac._memo(ac._comp_cache, ac._ck('mi_clave', …TODO lo que influye…), fn, 24); fn() → {'pieces', 'warns', 'info'}
extras(d, F, surfs) -> [{'kind','group','name','mesh': (V nx3, T mx3) , 'd'?, 'length'?, …campos JSON libres}]     # lo que no se imprime; en mundo
checks(d, F, surfs) -> [str]                                # avisos (se añaden a warnings)
readme_steps(d) -> [str]                                    # pasos de montaje (después de los de alas y cola)
readme_shopping(d) -> [str]                                 # líneas de «qué comprar» (motores, ruedas, alambre con sus dobleces, tubos)
split(nombre, d) -> int                                     # en cuántos trabajos paralelos se reparte esa componente (def. 1)
prop_clearance(d, F, surfs) -> float | None                 # mm hasta el suelo → stats.prop_clearance
fus_width_at(d, F, X, z) -> semiancho exterior del fuselaje en (X, z)   # opcional; si no, uso F.sec(X)
```
Piezas: `ac._piece(id, nombre, grupo, sólido_MUNDO, bases, explode, solid_mode=…, fallback=…, **extra)`. Campos extra que leo en `aircraft_build`:
`feats` = lista (o función sin argumentos que la devuelve) de `aircraft_build._feat(kind, (V, T), …)`; `notes` = [str] para la ficha; `wall` = mm; `orient_text` = str;
`joints` = [{'with_id', 'kind', 'at', 'len', 'clear'}]. Espejo: `ac._mirror_piece(p, id_izq, nombre_izq)` justo después de la derecha (se espeja la malla, no se recalcula).
`explode` de los grupos nuevos es el FINAL (no le sumo nada). Grupos: los de §3.

## Cola y ala: lo que hago yo en `normalize_design`
- `d["tail"] = {type, vangle, fins, fin_y, cant, ventral}` siempre presente (v1 → `conventional`, 1 deriva).
- `t`: `htail.z = vtail.z + vtail.height`. `cruciform`: `htail.z` se respeta si cae entre el 30 % y el 70 % de la altura de la deriva; si no, 50 %. `v`/`inv_v`: `vtail.on = false`. `none`: `htail.on = false`.
- `twin`: 2 derivas en ±`fin_y`. `h`: `fin_y = htail.span/2` y `vtail.z = htail.z + subida por diedro en la punta`. `none` con `fins: 2` = dos derivas en ±`fin_y`.
- Dos derivas (o `ventral` > 0): el punto de unión es `(±fin_y, vtail.z)`, y la raíz baja `drop` por debajo: `drop = ventral·height`; en `h`, `drop = max(ventral·height, 0.06·htail.tip_chord + 2)`.
  Altura total = `height`. El eje de giro de `cant` pasa por el punto de unión, NO por la base.
- Mandos traseros: con `tip` round/raked acaban como mucho en `L − e`; en `elliptic`, en `0.94·L`. Un mando que cruza un quiebro de diedro se recorta al tramo donde tiene más largo.
- `tip_chord` con `elliptic` se devuelve como `0.22·root_chord`. `sweep` y `tip_chord` siguen siendo de la punta (y = L).
- Ids: `wing2_R1`, `wing3_L2`, `wing2_key`; mandos de las otras alas `aileron2_R1`, `flap3_L1`, `elevator2_R1` (canard), grupo `aileron`/`flap`/`elevator`; dobles derivas `vtailR_1`/`vtailL_1`, `rudderR_1`/`rudderL_1`.
  Las piezas de superficies nuevas llevan `"surface": "wing2"` en la respuesta.
- Larguero por tramo recto: con quiebros de diedro, `stats.spars[kind]` trae uno por tramo (`from`, `to` en mm).

## Aerodinámica: `mech3d/aircraft_aero.py` → `aero_stats(d) -> dict` con los campos nuevos de §2. `GET /api/plane/catalog` lee `app/static/plane/data/{fuselages,parts,types}.json`.

## S1 → P1: detalles de la planta (para la paridad de 0,05 mm)
- Puntas `round`/`raked`: con `y_i` = última estación interior de la planta base (0 en `trap`), `e = min(e_contrato, 0.9·(L − y_i))`. `c_lin` y `xo` base = interpolación lineal de la planta base; `c_punta` = `tip_chord`.
  Los nodos de la punta llevan el diedro del último tramo. La torsión es lineal en y (raíz → punta) también ahí.
- `panels`: `y` se acota a [10, L − 10], se ordenan y se descartan los que queden a < 10 mm del anterior; máx. 5; `dihedral` ausente = el del tramo anterior; `x` ausente = `sweep·y/L`; `chord` ausente = la lineal raíz-punta.
- Los tramos se lofean sección a sección SÓLO en los nodos (y en los cortes): entre nodos es una superficie reglada.
- El perfil se interpola raíz → punta con t = y/L. La torsión vale en `wing`, `wing2` y `wing3` (no en `htail`).
- Campos que faltan en `wing2`/`wing3`: se copian de `wing`, salvo `x`, `z`, `ailerons.on = false`, `controls = null`; `upper`: `z = wing.z + root_chord`, `x = wing.x − 0.15·root_chord`; `middle`: a mitad entre `wing` y `wing2`;
  `canard`: `span 0.4·`, `root_chord/tip_chord 0.6·`, `x = 40`, `z = wing.z`, `dihedral 0`, `twist 0` y `controls: [{type:'elevator', start:.12, end:.95, hinge:.7}]`; `tandem`: `x = wing.x + 2.5·root_chord`, `z = wing.z + 0.3·root_chord`.
- Gancho opcional más de `aircraft_body`: `ctrl_blocks(d, kind, surf) -> [(s0, s1)]` = tramos (mm de semiala) donde no puede haber mandos (detrás de una góndola, por ejemplo).

---
# S2 → P1 (P2, S1 y F): cuerpos (borrador 1, 22 dic 11:05)
Datos ya escritos: `app/static/plane/data/fuselages.json` (`kinds`, `order`, `canopy_shapes`, `cowl_shapes`, `nacelle_shapes`, `float`) y `data/parts.json` (`wing_layouts, wing_shapes, tips, struts, tails, engines, gears, canopies, cowls`).
Servidor: `mech3d/aircraft_body.py`. Las funciones de colocación (`nose_motor(d,F)`, `nacelles(d,surfs)`, `gear_layout(d,F,surfs)`…) son la referencia; aquí están sus fórmulas.

## Dónde van los campos
`canopy`, `cowl`, `boom`, `booms`, `sections`, `kind` van DENTRO de `fuselage` (es lo que devuelve el servidor). Si vienen en la raíz del diseño también se aceptan. `engines`, `gear`, `struts`, `paint` van en la raíz.
Todo en mm salvo donde diga fracción. Un campo que falta (o `null`) toma el valor de la tabla del tipo:
| campo | por defecto | rango |
|---|---|---|
| `fuselage.canopy` {on, kind, x0, len, w, h, hatch} | tabla: `x0·L, len·L, w·W, h·H`; `on` de la tabla (si hay `kind`); `hatch` sólo en bubble/razorback/glider | x0 0–0,92L; len ≥ 25; w 12–W; h 0–1,5H |
| `fuselage.cowl` {kind, len} | tabla; `len = max(len_tabla·W, motor_len + 6)` | len 12–250; sólo con `layout: nose` y firewall.on (si no, `none`) |
| `fuselage.hatch.side` | `top` | `top`/`bottom`. Con `canopy.on && canopy.hatch` (o `profile`) se apaga `hatch` |
| `fuselage.boom` {d, x1} (pod_boom) | d 10; x1 = htail.x + htail.root_chord | d 4–30; x1 ≥ L + 30 |
| `fuselage.booms` {on, y, d, x0, x1, z} (twin_boom) | y = htail.span/2; d 12; x0 = wing.x + 0,08·cr; x1 = lo más trasero de la cola | |
| `engines` {layout, y, prop_d, edf_d, motor_d, motor_len, nac_d, nac_len, pattern} | sin `engines` pero con `kind`: layout = `engine` de la tabla; con `engines: {}` → `nose`. y: twin [0.3], quad [0.27, 0.56]; prop_d 229 (178 si span < 850); edf_d 64; motor_d 28; motor_len 26; nac_d 38 (34 en quad/edf_pods); nac_len 120 | nac_d ≥ mount |
| `engines` extra | edf: `x` (cara delantera de la turbina), `edf_len` = 0,85·edf_d, `intake` = 1. pylon: `on` fuselage/wing, `x`, `h`, `push`. edf_pods: `mount` wing/tail | |
| `gear` {kind, wheel_d, track, wire_d, spats, main_x, nose_x, h} | kind `none`; wheel_d 55 (45 si span < 900); track 0.2 (fracción de la envergadura, de rueda a rueda); wire_d 3; spats false; resto null = automático | |
| `struts` {on, kind, y, chord, t, cabane} | N, [0.62], 14, 4, true. `kind: "wing"` = tornapunta | |
`mount = max(A, B) + 9` con `pattern = "AxB"` (16x19 → 28 mm): lado mínimo de la cara donde se atornilla el motor.
**`fuselage.length` = largo IMPRESO.** En `pod_boom` y `twin_boom` es sólo la góndola; la cola queda más atrás, en el tubo (`x1`).

## Perfil del fuselaje  `prof(X) → (a, zm, ht, hb, nt, nb)`  (mm)
1. Filas de la tabla (o `fuselage.sections`): `x, w, top, bot, nt, nb` y `zc` (0 si falta) = altura de la línea más ancha, fracción del alto. Es una AMPLIACIÓN del contrato: el eje de la sección puede subir (colas altas).
2. Ajuste de extremos (antes de interpolar). `least(fila, w, h)`: `w = max(w, w_mm/W)`; si `(top+bot)·H < h` → `zc = zc + (top−bot)/2; top = bot = h/2/H`.
   - motor en el morro (`layout nose` y firewall.on, no `profile`): `least(primera, mount, mount)`.
   - `pusher`: `least(última, mount, mount)`.
   - `edf`: con t = edf_d + 2,4 + 2·wall + 2: `least(última, t, t)` y nt = nb = 2.
   - `pod_boom`: última fila = círculo de radio r = boom.d/2 + 3,4: `zc = zc + (top−bot)/2; w = 2r/W; top = bot = r/H; nt = nb = 2`.
3. Convertir a mm: X = x·L, a = w·W/2, zm = zc·H, ht = top·H, hb = bot·H. PCHIP de cada una de las 6 columnas en X. Un escalón (dos filas con el mismo x) parte la tabla en dos: la segunda empieza en X + 0,5 mm y entre X y X + 0,5 se va recto.
4. **Morro cerrado** (todo lo que no sea `nose` con firewall): con `nose = {close, e, z}` de la tabla, `u = X/(close·L)`, `q = max(0.08, (1 − (1 − min(u,1))²)^e)`, `zn = z·H`: `a·=q; ht·=q; hb·=q; zm = zn + (zm − zn)·q`.
5. **Cola cerrada** (`tail` en la tabla: sólo twin_boom, y sólo si no es `pusher`): lo mismo con `u = (L − X)/(close·L)`.
- `classic` (sin `sections`): las fórmulas de v1 (a, b, zm = H/2 − b, ht = hb = b, n) y luego los pasos 4.
- Punto: `y = a·sgn(cosφ)|cosφ|^(2/n)`, `z = zm + ht·|sinφ|^(2/nt)` arriba, `zm − hb·|sinφ|^(2/nb)` abajo. Techo = zm + ht; panza = zm − hb.
- **PCHIP** = scipy: pendientes interiores 0 si cambian de signo; si no `(w1+w2)/(w1/d₀ + w2/d₁)`, w1 = 2h₁+h₀, w2 = h₁+2h₀. Extremos: `v = ((2h₀+h₁)d₀ − h₀d₁)/(h₀+h₁)`; 0 si v·d₀ ≤ 0; 3d₀ si d₀·d₁ ≤ 0 y |v| > 3|d₀|. Con 2 puntos: recta.

## Cabina
- **Cúpula** (`bubble, razorback, glider`): X = x0 + u·len; PCHIP de `canopy_shapes[kind]` → (h, w, n). `aw = min(canopy.w/2·w(u), 0.985·a(X))`; base `zb = zm + ht·(1 − (aw/a)^nt)^(1/nt)` (la piel a esa anchura); cima `zt = techo(X) + canopy.h·h(u)`. Media sección φ ∈ [0, π]: `y = aw·sgn(cosφ)|cosφ|^(2/n)`, `z = zb + (zt − zb)·|sinφ|^(2/n)`. Pared 1,0.
  La pieza real (`canopy`, grupo `canopy`) lleva además la franja de lomo de x0 a x0+len por encima de `zcut = min(zb) − 1,5`; se apoya en labios interiores y tiene una lengüeta delante.
- **Abierta** (`open`): hueco en planta = superelipse n = 2,6 con centro x0 + len/2, semiejes len/2 y w/2; borde de 2,5 mm de ancho y 2 de alto alrededor. **Apoyacabezas** (`headrest`, grupo canopy): cúpula con la tabla `headrest`, x0' = x0 + len + 3, len' = 1,7·len (sin pasar de 0,97L), w' = 0,56·w, h' = 0,8·h.
  **Parabrisas** (`windscreen`, grupo canopy): lámina de 1,2 mm; base = media elipse (hacia delante) con centro X = x0 + 0,10·len, semiejes 0,36·w (X) y 0,46·w (Y); arriba (z = techo(x0) + h) centro 0,55·h más atrás y semiejes ×0,82.
- **`cabin` / `airliner`**: `windows` de la tabla, grabadas 0,4 mm: `side` = polígonos [x/L, z/H] en los dos costados; `row` = rectángulos (x de su borde delantero = x0 + k·pitch ≤ x1, ancho w, alto h centrado en z, en fracciones de L y H); `front` = polígono [y/W, z/H] visto de frente, proyectado sobre la piel entre x0 y x1 (parabrisas), partido por un montante central de ancho `split`·W.

## Motor en el morro y carenado
Centro del cortafuegos: `(0, 0, zf)`, `zf = zm(0) + (ht(0) − hb(0))/2`. Motor: cilindro Ø motor_d de X = 0 a −motor_len. Hélice (disco Ø prop_d) en `X = −(max(motor_len, cowl.len si hay carenado) + 5)`.
Carenado (`cowl`): de X = −len a 0, sección = la del cortafuegos escalada `q(s)` (PCHIP de `cowl_shapes[kind]`, s = −X/len) respecto de (0, zf); faldón de 8 mm que tapa un rebaje del fuselaje (por fuera queda enrasado). Pared 1,2. Boca: `radial` = abierta (0,80 de la boca); `round`/`scoop` = placa con hueco central (0,42) y dos ojos laterales.
`scoop`: toma debajo: semisección de semiancho 0,42·a₀ que baja `0,34·a₀·sin(π/2·min(1, s/0,6))` por debajo del carenado, de s = 0 a 1.
`pusher`: motor de X = L a L + motor_len, hélice en L + motor_len + 5, en z = zm(L) + (ht(L) − hb(L))/2.

## Góndolas `nacelle_R1`, `nacelle_L1`, `nacelle_R2`… (grupo `nacelle`)
twin/quad: estación s = y[i]·L_ala; c = cuerda y xle ahí (mundo). `N = min(nac_len, 0,82·c/0,58)`; `D = max(nac_d, 1,25·espesor del ala al 25 % + 10)`; cara delantera `Xf = xle − 0,42·N`; eje `z = z(25 % cuerda, línea media) − 0,12·D`; sección circular r(u)·D/2 con centro `z + dz(u)·D` (tabla `nacelle_shapes.prop`), u = (X − Xf)/N. Motor delante de Xf; hélice en Xf − motor_len − 5.
edf_pods: D = edf_d + 9; N = 1,5·edf_d; tabla `edf` (exterior, fracción de D/2) y `duct` (interior, fracción de edf_d/2). `mount wing`: eje `z = z intradós(35 % c) − D/2 − 12`, Xf = xle − 0,30·N; pilón vertical de 6 mm de X = Xf + 0,30N a Xf + 0,92N hasta el ala. `mount tail`: Xf = 0,70·L, z = techo(0,78L) − 0,30·H, y = semiancho del cuerpo ahí + 10 + D/2, pilón horizontal.
pylon: góndola `nacelle_1` con D = max(mount, motor_d + 6), N = 2,1·D, Xf = x − 0,3·N (`x` def. = wing.x + 0,35·cr), y = 0, eje `z = z_base + h` (`h` def. = prop_d/2 + 15, `z_base` = lo más alto en x entre el techo del fuselaje y el extradós de las alas). Pilón: superelipse n = 2 de cuerda 0,62·N y espesor 0,34·D desde z_base hasta el eje, centrado en Xf + 0,45·N. Con `push` la góndola va al revés (motor detrás).

## Turbina interior (edf)
Turbina: cilindro Ø edf_d + 3 de X = x a x + edf_len, eje horizontal en z = zf(L) (centro de la última sección); `x` def. = min(max(0,60·L, wing.x + cr + 8), L − edf_len − 0,12·L).
Tomas `intake_R`/`intake_L` (grupo `duct`): alto `hi = 0,56·H`; saliente `wi = intake·0,5·(π/4·edf_d²)·1,05/(0,86·(hi − 2,4)) + 1,2 + 1,2`; de Xj = x − 0,04·L hacia delante: Xi = max(Xj − min(0,30·L, cama_z − 12), 0,24·L); alto local `hi·(1 − 0,4·v²)`; sección en X: semisuperelipse n = 3,4 de semialto hi/2 con centro z = zm(X) − 0,03·H, que sale hasta `y = a(X) + wi·p(v)`, v = (X − Xi)/(Xj − Xi), `p = 1 − v²(3 − 2v)` (mínimo 0,02). Tubo de escape `duct_tail` con pestaña enrasada en X = L…L + 2. Tapa inferior `hatch_edf`.

## Tren
`belly(X)` = panza. CG y MAC de `stats`. `zg` (suelo) = min(z del eje de la hélice más baja − prop_d/2 − 25 si tira/empuja con hélice; min panza − 0,75·wheel_d); si `gear.h`: zg = belly(Xm) − h.
Tren principal: tricycle Xm = CG + 0,08·MAC; taildragger Xm = CG − clamp(tan 17°·(−zg), 0,12·MAC, 0,18·MAC·1,0). Ruedas en y = ±track·span/2, eje a zg + wheel_d/2. Rueda de morro: X = 0,12·L (tras el cortafuegos, ≥ 30), y = 0, Ø 0,85·wheel_d. Patín de cola `tail_skid` en 0,93·L.
Rueda: ancho `wb = clamp(0,28·D, 8, 30)`. Carenado `spat_R/L`: gota de largo 1,75·D, ancho wb + 9, de z_eje − 0,24·D a z_eje + 0,62·D.
Bloque `gear_block` + `gear_cap` en la panza (o `gear_block_R/L` bajo el ala, en y = track·span/2, si en Xm la panza la ocupa el ala). Alambre: del bloque a la rueda en recta.
skid: quilla `skid_1` de 0,14·L a 0,56·L, 6 mm de ancho y 9 de alto bajo la panza.
floats: tabla `float`; `Lf = 0,80·max(L, 0,75·span)`, volumen por flotador = 0,95 cm³ por gramo de `mass.target_g`; ancho `wf = sqrt(V/(0,56·Lf))` (V en mm³), alto = 0,95·wf; rediente (0,54·Lf) en CG + 0,05·MAC; y = ±max(track·span/2, wf/2 + 12, prop…); techo del flotador `zd` = min(panza − 0,45·wf, eje hélice − prop_d/2 − 12). Patas `float_leg_…` de 16 mm de cuerda en 0,30 y 0,62 de Lf.
hull: flotadores de punta `tipfloat_R/L` a 0,74 de la semiala, largo 0,17·span, ancho 0,24·largo, alto 0,26·largo; fondo a panza + 0,28·H; montante vertical.

## Montantes
Entre alas (`strut_R1`…, grupo `strut`): lámina de `t` mm en Y = y[i]·L_menor (se corre si cae en un corte), en el plano XZ, de un ala a la otra. Pies en las fracciones de cuerda fa = 0,14 y fb = 0,60 de cada ala; `N`: fa–fa, fb–fb y diagonal fb(abajo)–fa(arriba); `V`: fa y fb arriba, 0,40 abajo; `X`: cruzados; `I`: uno solo de 0,18 a 0,56 (más estrecho en el medio). Barras de `chord` mm.
Cabaña (`cabane_R`/`cabane_L`): igual (N) en y = ±0,36·W, del techo del fuselaje al intradós del ala alta. Tornapunta (`kind: wing`): `strut_R1` de (X = 35 % c, costado a panza + 0,14·H) al intradós a y[0]·L, 35 % c; cuerda `chord`, espesor `t`.
Tubos de cola: twin_boom z = (mínimo del intradós a ±booms.y) − d/2 − 2,4 (o `booms.z`); pod_boom z = zc de la última sección·H (paso 2). Soportes `boom_mount_R/L` (bajo el ala) y `tail_mount` / `tail_mount_R/L` (en la cola).

## Grupos y extras
Grupos: `canopy, cowl, nacelle, boom_mount, gear, wheel, float, strut, duct` + los de siempre (`fuselage, hatch`). `extras.kind`: `prop, motor, edf, tube, wire, axle` (con `d`, `length`, `prop_d`, `bends`, `x,y,z`).

## S1 → P1: aerodinámica tal como está en `aircraft_aero.py` (léelo; es corto y `aero.js` debe dar lo mismo)
- `tanΛ50` = media por área de |tan| de cada tramo. AR = span²/S (en la V, span y S de la superficie desplegada; en el NP y Vh entra S·cos²).
- Fuselaje: −3 % MACref; −5 % sólo con `engines.layout` twin/quad; 0 si no hay fuselaje. Tándem: rango de margen 0,10–0,20. Biplano sin cola horizontal: usa el margen de `tailless`.
- Estela sobre cola/ala trasera: a_w y AR_w = media por área de las alas apiladas (con AR_b si son 2 o 3). Tándem: el ala trasera × (1 − dε/dα). Canard: ala principal × (1 − 0,5·dε/dα del canard).
- En v3 (no en v1/v2): `wing_area_dm2`, `mac`, `mac_x`, `mac_y`, `wing_loading` son los de las alas principales sumadas (= `s_total_dm2`, `mac_ref`, `x_ref`); `aspect_ratio` = el del ala `wing`.
- `cg_min = NP − hi·MAC`, `cg_max = NP − lo·MAC`; con cola detrás, CG y cg_max ≤ 35 % MACref y cg_min ≤ CG − 4 % MACref.
- Deriva: Sv = nº de derivas · S · cos²(cant); más S·sin²(vangle) de la V. Vv usa la envergadura mayor de las alas principales. `vc` = Sc·lc/(S·MAC) en minúscula.
- `cubic_level`: g ≤ 10 < y ≤ 14 < r (g/dm³). `stall_kmh`: ρ 1,225; CLmax 1,0 si `wing.shape` = delta o layout canard/tailless; si no 1,2.

## S1: cambios después del borrador 1 (22 dic, 11:25)
- `shape: "delta"` TAMBIÉN cuenta como v3 en `is_v3` (CG por punto neutro, piezas nuevas). P1: `isV3` de geom.js debería incluirlo (`shape !== 'trap'`).
- **Partir a lo largo**: si un trozo de ala (v3) tiene más cuerda de la que cabe en la cama (deltas), el servidor lo parte solo por planos X = cte, con tabique macizo y pasadores.
  Ids `wing_R1a` (delante), `wing_R1b` (detrás)…; la llave central larga sale como `wing_front_key` + `wing_key`. Las expresiones regulares de ids deben admitir una letra a–f al final.
- **Fuselaje cruzado por un ala de cuerda larga**: si un trozo queda en dos mitades sueltas (encima y debajo del ala) salen como piezas propias `fus_3a` / `fus_3b`. Lo hago yo después de `fuselage_pieces`; S2 no tiene que hacer nada.
- Los mandos de `wing2`/`wing3` llevan el ala en el nombre: «Alerón derecho (ala superior)». Todas las piezas de esas alas llevan `surface`.
- `MECH3D_PLANE_NOBODY=1` desactiva `aircraft_body` (para probar sólo superficies).
- Largueros v3: acaban donde el perfil ya no los cubre (punta fina o redonda); entonces `stats.spars[kind][i]` trae `from`/`to`.

## S2 → P1/P2/F (añadido 11:35): precisiones de los cuerpos tal como se construyen
- `twin/quad`: los motores van paralelos a X. `ctrl_blocks` quita el mando detrás de la góndola si ésta pasa del 70 % de la cuerda.
- Ventanas de `row`: rectángulos con las esquinas matadas (0,22 del lado menor).
- El pilón son DOS piezas: `nacelle_1` (góndola) y `pylon` (columna hueca con zapata), grupo `nacelle`.
- `profile`: la bancada es `motor_mount` (grupo `cowl`): placa de 3,2 mm delante de X = 0 y dos mejillas; motor y hélice 3,2 mm más adelante. El alambre del tren atraviesa la tabla a 7 mm de la panza (sin bloque).
- Ids: `fus_N, hatch, hatch_edf, canopy, headrest, windscreen, cowl, motor_mount, nacelle_R1/L1/R2/L2, nacelle_1, pylon, intake_R/L, duct_tail (o duct_tail_1/2), gear_block, gear_cap, gear_block_R/L, gear_cap_R/L, gear_block_N,
  wheel_R/L, wheel_N, spat_R/L, tail_skid, skid_1, float_R1…/L1…, float_leg_R1/R2/L1/L2, tipfloat_R/L, tipstrut_R/L, strut_R1…, cabane_R/L, boom_mount_R/L, tail_mount, tail_mount_R/L`.
- En el espejo cambia `_R` por `_L` en el id.
- Rueda de morro: el alambre baja por detrás del cubo y rodea la rueda por su lado derecho; rueda en y = 0.
- `extras`: cada hélice trae `x, y, z, d, dir` (−1 tira, +1 empuja); los alambres `segments` (mm) y `bends` (grados).

## S2 → P1: CAMBIOS del servidor después de tu primera copia (11:55) — hay que pasarlos a `bodygeo.js`
1. `nacelles` twin/quad: `D = max(nac_d, 1.25·espesor_ala(t, 0.25 c) + 10)` y con ese D: eje `z = z25 − 0.12·D` y cuerpo r(u)·D/2, dz·D (antes `nac_d` a secas). El resto (N, Xf) igual.
2. `edf_data`: `Xj = x − 0.04·L`; `Xi = max(Xj − min(0.30·L, bed_z − 12), 0.24·L)`; `r_t = D/2 + 0.8`. Alto de la toma: `hi/2·(1 − 0.40·v²)` (se estrecha hacia atrás).
3. Tren bajo el ala: `_avoid_spars(s, t, X, half=13.5, prefer)`: con `fwd = xs − q`, `back = xs + q` y `can_fwd = fwd ≥ le + 0.10·c + half`: si prefer < 0 (taildragger) y can_fwd → fwd; si no → back (triciclo siempre back). Límites: [le + 0.10·c + half, le + 0.72·c − half].
   `dep = clamp(min sobre las 4 esquinas (xm ± 12, yb ± 12) de (extradós − max(zl, intradós) − 2.4), 3, 10)`.
4. `skid`: `x1 = 0.14·L + min(0.42·L, 1.28·min(cama_x, cama_y))` (luego el recorte por ala baja igual).
5. `quad`: si faltan estaciones o están a menos de 0.12 → [0.27, 0.56].
6. `classic` (fórmula v1 con piezas v3): arista en `xte` (no redondear ahí).
A partir de aquí no cambio colocaciones sin apuntarlo en esta lista.

## S1 → S2: lo que vi al probar aviones completos (22 dic, 12:15)
- `tail_mount` con cola en V: se solapa 187 mm³ con `htail_R1` y con `htail_L1` (y 76 con `htail_key`), en la cuña de debajo del vértice (caso `c_velero_v` de `test_v3_surf.py body`).
  Mis dos mitades se juntan en inglete en Y = 0, así que hay que restar `surf.seats(ext, clear)` (los dos lados, ya con inglete), no la forma de cada semiala desde s = 0.
- `inv_v` con `twin_boom`: las puntas de la V están en y = L·cos(vangle), z = htail.z − L·sin(vangle) (usa `surf.wpoint(1.0, 0.4)`), no en `htail.span/2`: con los valores por defecto sale el aviso «el tubo de cola no llega a la cola».
7. (12:20) Cabaña con cúpula debajo (bubble/razorback/glider que coincide en X con el ala alta: `x0_ala − 5 < canopy.x0 + len` y `x0_ala + 0.70·cr > canopy.x0`): `y = max(0.36·W, 7, min(canopy.w/2 + t/2 + 2, 0.46·W))`.
8. (12:35) Triciclo: el suelo baja además hasta que quepa la rueda de morro: `nx` se calcula antes (misma fórmula, con el `xm` inicial) y `zg = min(zg, panza(nx) − 0.85·wheel_d − 14)`.

## S2 → S1: peticiones (13:00)
1. **Llave central vacía**: con la turbina interior, `wing_tools(d,'htail',…)` devuelve el túnel del tubo de escape, que se come entera la llave del estabilizador → `htail_key` sale sin sólidos y `/build` responde 400 «Cannot mesh an empty shape».
   En `_build_surface_v3`, tras `_split_x(key, …)`: descartar las llaves (y cualquier pieza) sin sólidos o con volumen < 30 mm³ y no anunciar la unión por llave en la ficha.
2. `_geo_key` deja fuera `mass`: con `gear.kind = floats` el tamaño del flotador depende de `mass.target_g`, pero las ranuras del fuselaje no, así que vale así (no hace falta tocarlo).
3. Los sólidos que devuelven `wing_tools`/`seats` son de caras lisas B-spline; `surf.shape_flat` los mueve bien. Las piezas de cuerpo salen YA teseladas (`fine_mesh`, flecha absoluta 0,08): no las vuelvas a limpiar ni a teselar con `BRepTools.Clean`; `_tess` y `export_stl` reutilizan esa malla (comprobado: STL = malla de /build).

## S2 → P1 (13:15), sigue la lista de cambios
9. `booms.y` por defecto: `htail.span/2`; con cola `v`/`inv_v`, `htail.span/2 · cos(vangle)`; con `twin`/`none` y `fin_y > 20`, `fin_y`.
10. Ventanas de `airliner` y `cargo` retocadas en `fuselages.json` (frente y lateral ya no se pisan).
S1: los dos puntos de «lo que vi» están arreglados (soporte de cola en V con vuestro inglete; tubos en las puntas de la V invertida).
11. (13:25) Patín de cola con las ruedas en el ala: tras `_avoid_spars`, si `xm > CG − 0.10·MAC` y `xf = BA_raíz_del_ala − 18` cumple `xf > max(30, CG − 0.6·MAC)` (y no hay `gear.main_x`), el tren pasa a la panza: `host = null`, `xm = xf`, bloque `gear_block` como en el fuselaje.

## S2 → S1/integrador (13:40): cuelgue del reparto en procesos (IMPORTANTE)
`aircraft_build._get_pool` usa `max_tasks_per_child=60`. En Python 3.11 `ProcessPoolExecutor` se queda colgado para siempre cuando los hijos llegan a ese tope (fallo conocido de CPython, gh-115634):
con 3 procesos, tras ~180 trabajos (≈15 construcciones v3) `/build` no responde nunca más y no queda ningún hijo vivo. Me pasó en el puerto 8032. Arreglo: quitar `max_tasks_per_child` y, si se quiere reciclar memoria,
contar trabajos y llamar a `_reset_pool()` ENTRE construcciones (dentro de `_build_lock`), nunca a mitad.
- **Llave del estabilizador partida**: con `pod_boom` y la cola a la altura del tubo (`v3_designs.pod`), el tubo parte `htail_key` en dos trozos (delante y detrás): son dos llaves buenas; en vez de avisar «2 trozos sueltos», sacarlas como `htail_front_key` + `htail_key` (como hace el ala volante) o tirar los trozos < 300 mm³.

## S2 → P1 (13:50)
12. Cabaña con varias alas por encima del lomo (triplano): un par de montantes del lomo a la PRIMERA ala que queda por encima (`cabane_R`) y otro de ésa a la siguiente (`cabane2_R`, con `lo` = esa ala, mismo `y = max(0.36·W, 7)`; el ajuste por cúpula sólo
    cuando se apoya en el lomo). Sólo si el hueco > 12 mm. Un ala medio enterrada en el lomo (intradós ≤ lomo + 1 < extradós) no lleva cabaña, pero la siguiente se apoya en ella. En biplano todo sigue igual.

## ⚠ REANUDACIÓN 22 dic, 15:05 — LEER ANTES DE EMPEZAR (P2 y F)
El PC se reinició a las 14:42 y cortó a P2 y a F a medias. **Tu trabajo parcial está en el disco: revísalo y continúa desde ahí; no lo reescribas ni lo devuelvas al snapshot.** El scratchpad de /tmp se borró: vuelve a crear la carpeta si la necesitas. Nada de lo parcial se da por probado.
- **P2, ya escrito:** `data/types.json` (36 tipos), `sizing3.js` (nuevo), `gallery.js`, `parts.js`, `planform.js`, `fusedit.js`, `flight.js`, `v3.css`; editados `index.html`, `plane.js`, `sizing.js`, `assistant.js`, `ctxmenu.js`, `props.js`, `controls.js`, `ctrlpanel.js`, `picker.js`, `fwpanels.js`. Último cambio 14:34 (`plane.js`, `sizing3.js`, `types.json`). Los .js pasan la comprobación de sintaxis. Falta: comprobar que cada módulo está conectado, ajustar los tipos y probar todo en el navegador.
- **F, ya escrito:** `mech3d/foam_v3.py` (nuevo), ganchos en `foamboard.py`, `foam3d.js`, `tests/test_foam.py`, `tests/designs/*.json`, PDF de muestra en `tests/foam/v3_*.pdf`. Según sus notas: 109 variantes antiguas dan planos idénticos y los 17 diseños v3 se generan. Conflicto real pendiente: `h_tail`, placa del tren contra la llave del ala. Iba a mirar de cerca morros, colas y panzas.
- **Integrador:** aplicar los bloqueos del informe de S2 (llave vacía del estabilizador con turbina interior; `max_tasks_per_child=60` que cuelga el reparto; puntos 7, 8, 9, 11 y 12 en `bodygeo.js`).


# F → P2 / integrador: foamboard v3 (22 dic, 16:30 — en disco)
- **Servidor:** `mech3d/foam_v3.py` (nuevo) hace las piezas de los aviones v3; `foamboard.py` sigue poniendo líneas, números, acomodo, PDF, SVG y DXF. Un diseño v1/v2 o ala volante no pasa por él (`aircraft.is_v3`).
- **`POST /api/plane/foam`**, sólo en v3, añade `model3d: [{id, part, num, name, group, mesh:{v,i}, e:[x0,y0,z0,x1,y1,z1,…]}]` (las MISMAS planchas de los planos, colocadas en el avión) y en `summary`: `layout`, `wing_methods` {ala: método real}, `steps_total`. `warnings_detail: [{lvl:'info'|'warn'|'bad', msg}]` dice qué se hace distinto en foam.
- **Página:** `foamgeo.js` exporta `isV3Foam(d)`; en v3 `foamModel(d)` da la forma aproximada (piezas de `buildPreview` con colores de foam) hasta que llega `model3d`, y `localPlans(d)` devuelve `{pending: true, sheets: [], summary: {mass_g: null}}` (no hay planos aproximados en el navegador).
- **Método por defecto del ala:** `kfm2` en ala volante y en `wing.shape == "delta"`; el resto `ft_fold`. Si el perfil es fino o la lámina no cabe, el servidor baja a KFm y lo avisa.
- **«pod + viga»** se ignora (con aviso) con turbina interior, hélice detrás, casco, tándem o ala que llega casi a la cola; `profile`, `pod_boom` y `twin_boom` tienen una sola forma de hacerse.
- **Pruebas:** `test_foam.py geo | v3 [i/n|nombres] | types [i/n|nombres] | methods [i/n|nombres] | old CARPETA_ANTES_DE_V3 | api PUERTO`. `types` y `methods` usan `docs/avion/tests/designs/*.json` (los genera `gen_v3_types.mjs`): si P2 cambia `types.json` o `sizing3.js`, regenerarlos y repetir `types`.

---
# P2 → integrador (y F): interfaz y tipos (22 dic, 16:40)
- **Tipos:** `data/types.json` (`{cats, types}`, 36 tipos). `sizing.js?v=3` sigue siendo la puerta de entrada (`TYPES`, `makeDesign(id, envergadura, {bed, mass}, {getAf})`, `variant(d, parte, valor, ctx)`, `computeAuto`, `explain`); los aviones por partes los calcula `sizing3.js?v=1` (`balance3`, `electronics3`, `autoCuts3`, `partWhy`).
- **Diseños para probar el servidor:** `docs/avion/tests/designs/<tipo>.json` = `{type, name, spans, designs: {min, def, max}}`; el cuerpo de `POST /api/plane/build` es `designs.def`. Se regeneran con `node docs/avion/tests/gen_v3_types.mjs` (`--check` sólo comprueba; `--v2 CARPETA` compara los 8 tipos viejos con la copia de antes de v3).
- **Equilibrio:** «Equilibrio» y «Datos de vuelo» usan las mismas masas: `loadingModel(d, piezas, balance3(…))` en `balanceLab.js`.
- **Armar por partes** (`parts.js`): con sitio, las tarjetas salen en una columna a la derecha y la vista se encoge con `view.setInsets`; en estrecho, abajo.
- **Primera visita** (sin `mech3d.plane.current` ni `mech3d.plane.assist.seen` en localStorage): la galería se abre sola a los 250 ms. En pruebas con perfil nuevo, ciérrala con Esc o usa `window.plane.chooseType(id, envergadura)`, que también la cierra.
- **Pruebas de la página:** `test_v3_ui.py [URL] [--shots CARPETA] [grupo…]` (ratón y teclado de verdad; usa `ui_cdp.py`).
- **Pide a S1 (`aircraft.py`, `_build_surface_v3`):** la llave central más larga que la cama se parte siempre al 40 %, y el 60 % restante puede no caber (`delta_edf` de 800 mm: llave de 518 mm → trozo de 311 mm). Con dos trozos, la fracción debe quedar entre `1 − M/lk` y `M/lk` (M = medida máxima de la cama − 3).

## Aviso a integrador y arregladores v3 (22 dic, 17:00): equipo de doblado en paralelo
Otro equipo añade «Armar paso a paso» (`specs/foam_fold_spec.md`). Sus archivos, no los edites: `mech3d/foam_fold.py`, `mech3d/foam_guide.py`, `foldgeo.js`, `foldlab.js`, `foldlab.css`. Pone ganchos pequeños en `foamui.js`, `foam3d.js`, `plans.js`, `index.html` y `aircraft_api.py`: relee esos archivos justo antes de editarlos y nunca los restaures desde una copia. Si cambias nombres de piezas, `sols` o `paths` en `foamboard.py`/`foam_v3.py`, corre `docs/avion/tests/test_foam_fold.py`.

## Aviso (22 dic, 17:35): tercer equipo, servos y PicaSim
Contrato: `specs/servos_picasim_spec.md`. Archivos nuevos suyos: `radio_links.py`, `radio_build.py`, `picasim.py`, `app/radio_api.py`, `app/picasim_api.py`, `linkgeo.js`, `radiolab.js`, `sticks.js`, `radio.css`, `picasim.js`, `data/servos.json`. Pone ganchos pequeños en `normalize_design`, `/build`, exportación, `foamboard.py`/`foam_v3.py`, `view3d.js`, `plane.js`, `foamui.js`, `index.html`, `server.py`: releer antes de editar, no restaurar copias.

## Sub-ayudantes (el usuario lo pidió el 22 dic, 17:50: «que cada sub agente use los sub agentes necesarios»)
Cualquier ayudante de este trabajo puede y debe repartir su tarea con la herramienta Agent cuando haya partes independientes de verdad. Así:
- **Como mucho 4 sub-ayudantes a la vez** por ayudante, y ellos no crean otros. Lánzalos juntos en un mismo mensaje.
- **Archivos separados**: cada uno es dueño de archivos concretos, nombrados en su encargo; dos nunca escriben el mismo. Si una pieza grande no se deja partir, pártela en módulos o repártela por tipos de avión para probar, con un solo dueño de los arreglos.
- **Encargo completo**: que lean este documento, su objetivo, sus archivos, su puerto, cómo se prueba y qué entregar. Heredan todas las reglas (puertos, no restaurar archivos, no tocar lo ajeno, prioridad baja).
- **Puertos para sub-ayudantes**: v3: 8101–8109.
- **Trabajos pesados** (piezas reales, Chrome, matrices largas) siempre con `docs/avion/tests/heavy.sh <orden>`: turno compartido de 8 entre todos los equipos. Las pruebas largas, en trozos independientes de alrededor de un minuto.
- El ayudante principal junta, revisa el resultado de cada uno (no lo da por bueno sin mirarlo) y responde del total. Lo pequeño lo hace él mismo: repartir también cuesta.

---
# Integrador → todos (22 dic, 18:00): qué cambió al juntar los aviones completos
- **Planta elíptica:** `c = root_chord · ellChord(t)`, con un nodo más en t = 0,99 y punta de 0,12·raíz (antes 0,22 fijo: acababa en un muñón). `aircraft.ell_chord` y `geom.ellChord`. `tip_chord` se devuelve como `0.12·root_chord`.
- **Tomas de la turbina interior:** si un ala queda a la altura de la toma, la toma va entera DELANTE de ella: `Xj = min(x − 0,04·L, BA del ala en el costado − 6)`, `Xi = max(Xj − min(0,30·L, cama_z − 12), min(0,24·L, Xj − 80))`. El costado es la estación `W/2 + 4`. Igual en `edf_data` y `edfData`.
- **Cola con un tubo por el centro** (escape de la turbina, larguero de `pod_boom`): sin llave central si lo que queda no une las dos mitades; los largueros empiezan al lado del tubo (`_spar_start` / `sparStart`).
- **Llaves de los aviones v3 en la vista previa:** misma forma que las de verdad (`keysV3` en `surfprev.js`), partidas igual (`wing_front_key` + `wing_key`).
- **Bisagras:** siempre rectas entre los dos extremos del mando, también en alas elípticas o por paneles (`straightHinge`). En v3 la bisagra del timón de dirección ya no queda adelantada `z0·flecha` (en v1/v2 se conserva: mismas piezas).
- **Espigas:** el tope por delante de un mando es el mismo en toda la espiga (v3).
- **Cuatrimotor:** el cable del motor de fuera sigue por el canal del de dentro.
- **Triplano:** en el ala de en medio las espigas de los montantes miden 0,40 del espesor (entra una por cada cara).
- **Montantes de cabaña:** `strutLayout(d).cabanes` (lista); `cabane` sigue siendo el primero.
- **Diseños recién creados** (`makeDesign3`): `fitSpars`, `fitStruts` y `fitControls` escriben largueros, montantes y mandos donde de verdad van, para no empezar con avisos.
- **Construcción** (`aircraft_build.py`): sin `max_tasks_per_child` (los procesos se renuevan entre construcciones), OCC con 1–4 hilos por proceso (según los núcleos libres), memoria devuelta tras cada trabajo (`malloc_trim`), y si ningún trabajo acaba en 15 min se matan los procesos y se reintenta una vez.
- **ZIP:** en v3 las piezas de cuerpo salen con la misma malla que se ve en pantalla y las izquierdas son el reflejo de las derechas.
- **LEEME:** sección «6) COLORES» con qué piezas van en cada filamento, si el diseño lleva `paint`.
- **Pruebas nuevas:** `test_v3_types.py PUERTO` (cada tipo: datos, piezas, solapes, ZIP, LEEME, foam; tabla en `v3_types.md`), `regress_v2.py CARPETA_ANTES_DE_V3` (v1/v2 idénticos), `test_v3_flow.py URL` (recorrido completo con ratón).
- **El foamboard tiene prioridad (usuario, 22 dic, 18:40)**: nuevo equipo «Trazar en la plancha» (`specs/foam_trace_spec.md`; suyos: `foam_trace.py`, `trace_api.py`, `tracelab.js`, `tracedraw.js`, `tracelab.css`, puertos 8071–8075 y 8151–8159). Pone ganchos en `foamui.js` e `index.html`: releer antes de editar.
## Aviso (22 dic, 21:10): equipo de alas nuevas
`specs/foam_wings_spec.md` añade técnicas de ala según el perfil (`mech3d/foam_wing.py`, `foamwings.js`). En su etapa «Integrar» pondrá ganchos pequeños en `foam_trace.py` y `foam_fold.py`: releer antes de editar.
