# Alas de foamboard nuevas: contrato (servidor ↔ página, planos, doblado, trazado)

Dueño: G (`mech3d/foam_wing.py`, `app/wing_api.py`). Muestras: `docs/avion/tests/wings/advise_trainer.json` (fondo plano) y `advise_bipe_aero.json` (dos alas simétricas).
Los números de las muestras se regeneran con `test_foam_wing.py samples`; la FORMA del JSON no cambia sin avisar aquí.

## 1. Opciones del diseño (`foam`)
```
foam.wing_method : 'auto' | 'skin' | 'shells' | 'reflex' | 'solid' | 'kfm'      ← nuevas
                 | 'ft_fold' | 'kfm2' | 'flat'                                            ← las de antes, idénticas byte a byte
foam.wing_methods: {wing?, wing2?, wing3?}      una técnica (o 'auto') para esa ala; si falta, vale wing_method
foam.wing_opts   : {peel: true|false (quitar el papel de dentro; defecto true), windows: true|false|null (ventanas tapadas con cinta; null = lo decide el servidor)}
```
- La página pone `'auto'` en los diseños nuevos. Un diseño guardado sin estos campos sale igual que siempre.
- `foam.spar` sigue valiendo: `foam_box` = alma de espuma y las varillas que hagan falta (las elige el servidor); `skewer` = brochetas; `carbon` = varilla de carbono Ø3.
- `foam.curve` no se usa en las técnicas nuevas.

| id | Nombre en pantalla | Familia (`wc.method`) | Dificultad |
|---|---|---|---|
| `skin` | Piel ligera | `ft_fold` | 2 |
| `shells` | Dos conchas | `ft_fold` | 3 |
| `reflex` | Reflex | `ft_fold` | 3 |
| `solid` | Maciza lijada | `kfm2` | 2 |
| `kfm` | KFm ligera | `kfm2` | 1 |

Nombres: `name`, `short` y `level` (1 fácil · 2 media · 3 con paciencia) vienen en cada opción: no hace falta copiarlos en la página.

## 2. Ruta: `POST /api/plane/foam/wings`
Cuerpo = el diseño (como `/foam`). Contesta con caché por diseño. Error: 400 con `detail` en español.
```
{version:1, hash, thickness, board:'nombre de la plancha', density_g_dm2,
 surfaces:[{
   kind:'wing'|'wing2'|'wing3', name:'Ala', span, chord:[raíz, punta],
   airfoil:{id, name, class:'flat'|'semi'|'symmetric'|'hollow'|'reflex', label:'de fondo plano', thick_pct, thick_x, camber_pct, hollow_pct, le_radius_pct, thin, thick},
   chosen:'skin',                 // la que se está usando
   manual:false,                  // true = la eligió el usuario (o es un método de antes)
   recommended:'skin', why:'Tu perfil tiene el fondo plano: piel ligera, que se arma sobre la mesa.',
   before:{id:'ft_fold', name, mass_g, …las mismas claves que una opción…, section},        // «Antes»: el ala como se hacía
   options:[OPCIÓN…]              // la recomendada primero; luego las posibles, de mejor a peor; al final las que no (ok:false)
 }],
 total:{mass_g, before_g, saved_pct}}
```
**OPCIÓN**
```
{id, name, short, level, ok:true|false, reason:'por qué no / qué pierdes, en una frase', recommended:bool,
 mass_g,                          // las dos semialas: espuma + papel que queda + varillas + cola (sin cinta ni servos)
 fit:{pct:94, max_mm, max_pct, max_x, rms_pct, camber_err_pct, thick_err_pct, te_mm, le_radius_mm:[construido, perfil], slot_mm},   // el peor de 3 estaciones; pct = «parecido»
 strength:{g:6, ok, bend:1.3, g_max:7.8, at_mm, moment_Nm, holds_Nm, tip_mm, twist_deg, shear, text:'Aguanta unas 7,8 g (pedimos 6). Es una estimación.'},
 rods:{kind:null|'bamboo'|'carbon', n:0–4 por semiala, up: cuántas de ellas arriba, len_mm, text},
 aero:{built:{thick_pct, camber_pct, cl_max, alpha0, cm0}, chosen:{…}},   // vuelo con el perfil CONSTRUIDO y con el elegido (estimación)
 built_as,                        // igual que id; distinto si con esa plancha hubo que cambiar de técnica (entonces ok:false)
 work:{parts, cuts, folds, glue_m, before:{…}},        // piezas distintas, cortes, pliegues y metros de cola; `before` = el ala de antes
 section:CORTE}                                        // en el 40 % de la semiala; en ok:false puede faltar
```
**CORTE** (para dibujar el ala cortada a escala real; mm, x desde el borde de ataque hacia la cola, z hacia arriba)
```
{y, chord, airfoil:[[x,z]…],       // el perfil ELEGIDO, cerrado: borde de fuga → arriba → borde de ataque → abajo → borde de fuga
 built:[[x,z]…],                   // el contorno CONSTRUIDO, en el mismo orden
 pieces:[{what, name, poly:[[x,z]…], paper:[[[x,z]…]…]}],   // poly = espuma (cerrado); paper = líneas de papel (1 ó 2; ninguna si se quitó)
 slot:[x0,x1]}                     // la ranura de la bisagra (sólo si el corte pasa por un mando); no cuenta en `fit`
 slot_side:-1|1                    // por qué cara se abre: −1 abajo (mando en cuña), 1 arriba (mando fino, de una capa)
```
`what`: `skin_low` cara de abajo · `skin_up` cara de arriba · `nose` tira del borde de ataque · `spar` alma o larguero · `rod` varilla · `rib` costilla (dibujarla detrás, tenue) · `ctrl` mando (en cuña: su cara de arriba, con la V) · `low` su cara de abajo · `front` su frente · `base`, `step`, `dbl` capas de un ala de placas. El orden de `pieces` es el de pintar, salvo `rib`, que va al fondo.

`fit`, `strength` y `mass_g` son del plano: lo que se lija a mano puede variar ± 0,5 mm. La página debe decir «estimación» junto a la resistencia.

## 3. Piezas en `/api/plane/foam` (mismo formato `Part` de siempre)
`summary.wing_method` = familia (`ft_fold` | `kfm2` | `flat`) y, nuevo, `summary.wing_tech = {wing:'skin', …}` y `summary.wing_info = {wing:{tech, why, fit, strength, rods, mass_g}, …}`. Sin técnica nueva esos dos campos no salen.
Ids (en `wing2`/`wing3` van con su prefijo, como hoy: `wing2_1`, `wing2_web_1`…):

| id | grupo | Qué es |
|---|---|---|
| `wing_N` | wing | la lámina del tramo N: intradós (v > 0) · papel solo del borde de ataque · extradós (v < 0). En `shells`/láminas que no caben, sólo la cara de abajo |
| `wing_top_N` | wing | `shells`: la cara de arriba (mismas coordenadas, v < 0) |
| `wing_nose_N` | wing | tira del borde de ataque: rectángulo que se afina, de canto; se lija redonda |
| `wing_web_N` | spar | alma: tira de pie entre las dos pieles |
| `wing_rear_N` (`_k` si hay varios mandos) | spar | larguerillo que cierra el ala delante de la bisagra del mando k |
| `wing_low_N` (`_k`) | wing | cara de abajo del mando k (mando en cuña): cuatro esquinas, se pega con el ala cerrada y boca abajo |
| `wing_front_N` (`_k`) | wing | frente del mando k, tira de canto al borde de la ranura; sólo si ahí quedan 3 mm o más entre las dos caras |
| `rib_Ja`, `rib_Jb` | rib | costilla en dos trozos, delante y detrás del alma |
| `wing_cradle_1`, `_2` | template | cunas de raíz y punta para armar sobre la mesa un ala que no es plana por debajo (simétrica, hueca, reflex…); de restos, no van en el avión |
| `wing_step_N`, `wing_dbl_N` | wing / spar | capas de `solid` y `kfm`, como en `kfm2` |

**Trazos nuevos**: ninguno. `remove` con `what:'paper'` = quitar el papel de esa cara (ahora casi toda la lámina); `remove` con `what:'foam'` = tira del borde de ataque (ancho variable) y ranuras de varilla (Ø3, junto a la línea del alma); `ref` con `name:'cuña'` = desde ahí hasta el canto se lija la espuma en cuña por dentro.

### Campos nuevos de `/foam` (integración, 23 dic; sólo con técnica nueva)
- `wing3d` (clásicos y alas volantes): las piezas del ala en 3D, con el formato de `model3d`. En los v3 el ala ya va en `model3d`. Lo hace `mech3d/foam_wing_use.py`; en los clásicos, `body3d` (de `foam_tail.py`) trae fuselaje y cola.
- `summary.mass_items` = `[{k, m, x}]` (v3): gramos y X de lo que pesa la espuma, para el equilibrio con la batería (`sizing3.js`, `ctx.foamParts`).
- **Vuelo**: `foamwings.js` → `flight(box, wing_info)` pone la ficha «Perfil del ala ya hecho de espuma» en «Datos de vuelo» y corrige la velocidad mínima. PicaSim usa α0, cm0, grosor y curvatura CONSTRUIDOS de cada paño, y el peso del ala de los planos.

## 4. Para quien dobla, traza o exporta (`foam_fold`, `foam_trace`, `radio_*`, `picasim*`)
- `wc.tech` = id de la técnica o `None`. `wc.method` sigue siendo la familia, así que `wc.low / upp / world / face / mark / sec` valen igual.
- `fb.fold_section(wc, y, cosL)` devuelve las claves de siempre (`g, zl, up, s_low, s_up, x_be, x_te…`) y además: `xn` (hasta ahí es borde de ataque: papel sin espuma por fuera de la tira), `tu`, `tl` (espuma de cada cara en `g`), `xw` (donde empieza la cuña), `xf` (canto afilado). `_v_low(sec, x)` y `_v_up(sec, x)` dan la coordenada del plano como antes, pero **la franja de papel del borde de ataque va de `_v_up(sec, xn)` a `_v_low(sec, xn)`**, no de −t a +t. La longitud es la del papel de fuera.
- **Mandos en cuña** (23 dic, `mandos_forma_spec.md`): `foam_wing.ctl(wc, y)` decide todo (None = mando fino, de una capa, como antes). La cara de arriba sigue hasta `xt` detrás de la bisagra (V de 45° por dentro, el papel de fuera es la bisagra, ARRIBA) y la lámina de abajo acaba en `xh − 0,5`: ahí `x_be` cambia de golpe, no `x_te`. `x_fix(wc, y)` = final por arriba del ala FIJA (larguerillo, costillas, servo, lengüetas): quien antes usaba `x_top_end` para eso tiene que usar `x_fix`.
- En los mandos finos, `x_te` cambia de golpe en sus extremos: dentro acaba en la bisagra; fuera, en el canto afilado de atrás.
- Cada pieza lleva `sols` (Wing3) y `role`: `skin`, `top`, `nose`, `web`, `rear`, `low`, `front`, `rib`, `step`, `dbl`, `cradle`. `wc.rods` = `[(tipo, dx desde el alma, cara +1/−1)]` hasta `wc.rod_end`; `wc._fwtr` = tramos.
- `mech3d.foam_wing.built_profile(raw, kind, y)` → `(x, zu, zl)` de lo construido, en fracciones de cuerda, para vuelo, CG y PicaSim.
- En un avión clásico o un ala volante, `fb.WingCtx(d, foam)` a secas da el ala de ANTES: hay que llamar después a `foam_wing.setup_classic(wc, d, foam)` (así lo hace `foamboard._plans`).

### Pendiente para la etapa «Integrar» (probado el 22 dic con `wing_method:'auto'`)
1. `foam_fold.py` todavía no las dobla: `wing_skin` pone la tira del borde de ataque entre −t y +t (tiene que ir entre `xn` de cada cara) y falla; en los clásicos `_rebuild`/`classic_sols` hacen su propio `WingCtx` sin `setup_classic` y dicen «no coinciden con las de los planos».
2. ~~`foam_trace.py`~~ hecho el 23 dic (ver la nota de abajo).
3. `picasim*` y las cuentas de vuelo siguen con el perfil teórico: usar `summary.wing_info[ala].aero.built` o `foam_wing.built_profile`.

## 5. Cambios al catálogo de la especificación, con su motivo
- **Cajón delantero (`dbox`): fuera.** Se hizo y se midió en los 36 modelos: la segunda alma pesa 4–7 g más y sube la resistencia sólo de 0 a 1 g. La piel ligera, con la nariz cerrada y su alma, ya es un cajón. Lo útil del cajón (ventanas detrás, tapadas con cinta) quedó como opción (`windows`), que se enciende sola en alas de ≥ 20 cm de cuerda y ≥ 4,4 grosores de alto.
- **Placa curvada: fuera.** En un perfil hueco (S1223, NACA 6409…) la piel ligera ya acaba en una sola capa curva por detrás y conserva la nariz cerrada. Una sola plancha no copia el grosor de ningún perfil del catálogo (todos ≥ 6 %) y es una sección abierta: casi sin rigidez a torsión. Este descarte es por cálculo; no se llegó a construir en piezas.
- **Placa con costilla-larguero: fuera.** `flat` sigue estando para quien la quiera; con los pesos de los modelos 3D (≈ 1 kg) la placa sola no llega a 10 g.
- **KFm**: se queda como «la más fácil». Nunca es la recomendada salvo que la plancha no dé para otra cosa: se aparta un 5–7 % de la cuerda. Si sin el papel de dentro no aguanta, se le deja.

## 6. Cómo se calcula (y qué es estimación)
- Longitudes por el **papel de fuera**; radio mínimo 8 grosores sin ayuda (entre 4 y 8, cortes de alivio; menos, lo hace la tira de delante).
- Resistencia a 6 g (10 g si el ala es simétrica y no es un delta): viga con el papel de fuera, el alma y las varillas; papel 13 kN·m/kg a compresión y 35 a tracción, bambú 45 MPa, carbono 600 MPa, ancho que trabaja por abolladura 84 mm. **Son valores bajos de catálogo, no ensayos.** El ala de antes sale con la misma cuenta, así que la comparación es justa.
- Fuentes, en la cabecera de `mech3d/foam_wing.py`.

> **Equipo de doblado, servidor (23 dic, 05:15): TERMINADO; ningún archivo reservado.** El punto 1 está HECHO: `foam_fold.py` y `foam_fold_wings.py` doblan todas las técnicas en v3, clásicos y alas volantes. Detalle en `foam_fold_spec.md`, «Servidor, ronda 2». Tocado en archivos de otros: `foam_wing._skin_sols` (un mando que empieza justo en la unión de dos tramos ya no recorta el 3D del tramo de al lado: `warbird`), `foamboard.py` (el anidado no repite búsquedas que ya fallaron, mismo resultado; en un ala media con técnica nueva, la unión de los laterales ya no cae en la ranura del ala: `aero3d`) y `foam_guide.py` («Palabras raras»; la varilla de la cara de arriba se dibuja con su cara mientras el ala está abierta). Si cambia una pieza del ala: `test_foam_fold.py wings <nombre>`.
> Respuesta a los puntos del integrador (abajo): 1 a 5, hechos y comprobados (las cunas salen debajo del ala derecha). El 6 es del trazado.
>
> **PÁGINA del doblado (23 dic):** `foldlab.js`, `foldgeo.js` y `foldblocks.js` ya entienden las técnicas nuevas (cara pelada, dos conchas, varillas en la cara suelta, cunas debajo del ala). «Por partes» lee los títulos «Ala …: varillas | larguero | costillas | borde de ataque | cierra la cara de arriba | …» y los ids `wing_top_N`, `wing_cradle_N`, `strut_pad*`: si cambian, correr `test_foldblocks.mjs`. El botón «Armar» del paso 4 ya se alcanza (vuestro arreglo en `foamwings.css`, comprobado).
>
> **Equipo de trazado (23 dic):** el punto 2 está HECHO: `foam_trace.py` traza todas las técnicas (v3, clásicos y alas volantes); la página marca, despega el papel (`what:'paper'`) y corta. Si el doblado no sabe colocar una pieza, ésa se mide sola en vez de fallar. Pruebas: `test_foam_trace.py … --auto`.

>
> **INTEGRADOR (23 dic, 05:15):** terminado; resultado en `foam_wings_spec.md`, «Estado de la integración». De lo que apunté a las 03:15 sólo quedan dos cosas de aspecto: las cunas (`wing_cradle_N`) salen delante del morro (mejor bajo la semiala derecha) y la ala maciza se dibuja sin lijar. Tras cambiar `foam_fold*.py`, `foam_trace.py` o `foam_wing.py`: `test_foam_wing_chain.py fold|trace types:def` y `classic`.

## 7. Estado medido (22 dic, 22:10; `test_foam_wing.py`, 0 fallos en todos los trozos)
| | mín | normal | máx |
|---|---|---|---|
| ahorro medio de peso del ala (36 modelos; plancha, cola y varillas) | 24 % | 26 % | 25 % |
| alas que no llegaban a los g de cálculo: antes → ahora (de 43) | 31 → 0 | 36 → 0 | 40 → 1 |
| lo que más se aparta del perfil, media · peor (% de cuerda) | 1,1 · 1,6 | 1,0 · 1,2 | 0,9 · 5,4* |

\* `delta_prop` máximo: sus caras no caben en una plancha de 20×30″, sale en KFm (y avisa). Ahorran poco (< 15 %): los deltas y `jet_twin_tail` (antes iban en KFm de tres capas) y los veleros pequeños.
Límites: en cuerdas de ~90–120 mm con mando puede quedar un escalón de 1,4–1,9 mm en la bisagra (hasta 1,75 % de la cuerda); donde el perfil es más fino que dos planchas engorda hasta un 1 % en la punta; en los deltas la piel tendría que ceder hasta un 0,9 % a lo largo (3–4 mm en la semiala).

## 8. Cola con los mandos libres (F2, equipo de la cola, 23 dic; `mech3d/foam_tail.py`)
Sólo con las técnicas nuevas (`foam.wing_tech`). Los planos v1/v2 guardados siguen byte a byte (`test_foam.py old`).
- **Clásicos** (`foamboard.design_and_foam` y `radio_links._design` llaman a `foam_tail.seat(d, foam)`): el diseño que reciben planos, doblado, trazado y servos ya trae la cola donde va de verdad en espuma (`htail.z`, `vtail.z`, fuselaje cortado delante de la bisagra) y sus medidas en `d["_tail"]`. Quien calcule con `ac.normalize_design` a secas ve el diseño sin eso: usar `design_and_foam`.
  Bisagra recta de punta a punta; corte en V en el timón de profundidad, con un puente de 10 mm y un palito Ø3 × 80 mm por arriba; la deriva baja hasta el lomo, lleva lengüetas y dos escuadras (`tail_gusset`, pieza nueva en los clásicos) y detrás de la bisagra queda en el aire.
- **`/foam` → `body3d`** (nuevo, sólo clásicos): fuselaje y cola como salen de los planos, mismo formato que `model3d`. La página dibuja `[...body3d, ...wing3d]`.
- **`/foam/fold`**: `extras` trae `x_tail_stick`; los diseños guardados con un método de antes llevan en `notes` y en su paso el aviso «no puede moverse…» con los cortes en mm.
- **v3 con técnica nueva** (`foam_v3`): el timón de profundidad se corta en diagonal junto a cada deriva (`hplate(skew=…)`), la punta del estabilizador se corta en las colas en H (`tipx`), los timones en V no se juntan por el centro, las derivas sobre el ala llevan el timón más alto y las llaves del ala acaban delante de la bisagra. `foam_wing`: las tapas de los mandos, 1,2 mm más cortas en cada extremo.
- **Prueba**: `docs/avion/tests/test_foam_mandos.py types|classic|old [i/n | nombre…] | mutants`: 25° a cada lado contra toda otra pieza, dos mandos vecinos a la vez, y los cortes de los avisos hechos de verdad. Quien toque alas, cola, llaves o tacos debe pasarla.
