# Foamboard: taller de doblado («Armar paso a paso»)

Pedido del usuario: «desdoblar» las piezas, ver cómo se doblan, dónde se pegan, separar y desenvolver. Usuario principiante, visual, en español. Tiene que servir con ratón y con el dedo.

## 0. Reglas
- Otro equipo prueba y corrige los aviones v3 AHORA MISMO en este mismo árbol (sin git). Lo nuevo va en **archivos nuevos**. En archivos existentes sólo ganchos mínimos: relee justo antes, cambia con Edit sólo tus líneas, nunca reescribas ni restaures el archivo entero.
- `POST /api/plane/foam` no cambia: los planos v1/v2 siguen idénticos byte a byte (`docs/avion/tests/test_foam.py old`). El doblado va en rutas nuevas.
- Puertos: sólo el asignado. Nunca tocar 8000, 8077, 8093, 8094 ni 8031–8044. Procesos pesados con `nice -n 15`, como mucho 4 a la vez, un solo Chrome sin ventana. Cerrar sólo los procesos propios, por PID.
- Los módulos de `/static/plane/` se sirven sin caché: no subir `?v=` en importaciones entre módulos (dos direcciones del mismo archivo lo cargan dos veces). Importa con el mismo `?v=` que usan los demás.
- Honestidad física: si algo es aproximado (curva repartida en franjas), se dice en la ayuda; no se inventan pliegues que no están en el plano.

## 1. Archivos
| Dueño | Archivos |
|---|---|
| A servidor | `mech3d/foam_fold.py` (nuevo), rutas en `app/aircraft_api.py`, `docs/avion/tests/test_foam_fold.py`, `docs/avion/tests/fold/*.json` (muestras) |
| B página | `app/static/plane/foldgeo.js` (matemática pura, probable en node), `foldlab.js`, `foldlab.css`, `docs/avion/tests/test_foldgeo.mjs`; ganchos en `foamui.js`, `foam3d.js`, `plans.js`, `index.html` |
| C guía | `mech3d/foam_guide.py` (nuevo), ruta del PDF, `docs/avion/tests/test_foam_guide.py` |

## 2. Contrato: `POST /api/plane/foam/fold` (cuerpo = el diseño, como `/foam`)
Funciona con TODOS los diseños foamboard: clásicos v1/v2 (que hoy no traen `model3d`), alas volantes y v3.
```
{version:1, t, hash, sheets:[{w,h}],
 parts:[{id, num, name, name_mirror, group, foam, root,
   facets:[{id, outline:[[u,v]…], holes:[[[u,v]…]…], w:[w0,w1]}],      // plano local de la pieza = el del plano 2D (mm)
   hinges:[{id, a, b, p:[u,v], q:[u,v], w, angle, kind, gap, order, how}],
   strips:[{outline, what:'foam'|'paper', hinge}],                      // lo que se quita antes de doblar
   copies:[{id, side:'R'|'L'|'', M:[16], sheet:{i,M:[16]}, explode:[x,y,z], step}]}],
 joints:[{id, letter, kind, len_mm, step, what, a:{copy, facet, pts:[[u,v,w]…]}, b:{copy, facet, pts:[[u,v,w]…]}}],
 steps:[{n, title, text, copies:[…], folds:[idPieza…], joints:[…], dir:[x,y,z], wait}],
 extras:[{id, name, group, mesh:{v,i}, step}]}
```
- **facets**: el contorno cortado por sus líneas de pliegue. Unidas dan el contorno del plano (menos huecos y tiras quitadas).
- **hinges**: árbol desde `root`. `a` = cara fija, `b` = la que gira. Eje = recta p→q a la altura `w` (la cara de PAPEL que queda entera). `angle` = giro final en grados, con signo por la regla de la mano derecha sobre p→q. `kind`: `score` (marca y dobla), `bfold` (tira quitada), `bevel` (bisel), `curve` (piel que se curva repartida), `hinge` (bisagra de un mando: ángulo final 0, puede moverse). `gap` = ancho de tira. `order` = en qué orden se dobla.
- **Ala plegada**: la piel curvada se reparte en franjas (`curve`); entre dos `order` iguales se doblan juntas. Líneas en abanico si el ala se estrecha.
- **M** (por filas) lleva la cara `root` ya colocada al avión montado, en coordenadas del avión (X hacia la cola, +Y derecha, Z arriba). El espejo va dentro de M. `sheet.M` lleva la pieza plana a su sitio en la plancha (mm de la plancha, z = 0).
- **ids de copia** = los de `model3d` sin el sufijo de grupo.
- **joints**: las dos partes describen la MISMA línea o zona de pegado, cada una en su cara, para que el pegamento viaje con la pieza al separarla o desdoblarla. `kind`: `caliente`, `contacto`, `blanca`, `cinta`, `bisagra`, `encaje` (ranura, sin pegar) o `brocheta`. Letras A, B… Z, AA…
- **steps**: el orden real de armado, coherente con los pasos y números de `/foam`. `dir` = por dónde entra la pieza.

#### «CAMBIO A→B» (22 dic; todo compatible: son campos nuevos o precisiones)
- **ids de copia**: `spar_1_R`, `spar_1_L`, `htail`. Si una pieza lleva varias capas iguales en el mismo lado, la 2.ª es `former_1.2`, la 3.ª `former_1.3`… `sheet.i` empieza en 0 (índice en `sheets`).
- **Qué cara es cuál**: la cara dibujada (la que se corta) es w = grosor; el papel que queda entero es w = 0. En `sheet.M` la cara dibujada mira hacia arriba (+z).
- **Marcas de 90° (cajas, larguero en U)**: las medidas del plano son las de FUERA, así que el pliegue **cierra** el corte (no lo abre) y la espuma se mata a 45° a los dos lados. `hinges[].miter` = grados de ese bisel en cada cara (medio ángulo); 0 si el pliegue abre o lleva tira. Dibujarlo es opcional: sin él las dos caras se solapan un poco en la esquina. `facets[].bevels: [{p, q, deg, w}]` (si lo hay) = canto libre a inglete; a la altura `w` la cara está entera.
- **Tira del borde de ataque y solapas**: el papel que queda es una cara más, con `w: [0, 0.3]`. Las solapas se pegan por fuera, sólo con el papel; su espuma va en `strips`.
- **`strips[].hinge`** es `""` cuando la tira es una ranura para varilla o tubo (no se dobla nada).
- **`order`**: 90 = bisagra de un mando. En el ala plegada: 1 y 2 el borde de ataque, 3 el intradós, 4 el extradós.
- **`parts[].aux: true`** = plantilla: no va en el avión (la de decalaje sale en su sitio; las demás, delante del morro). Ocultarlas al final. Lo que tiene `foam: false` y no es `aux` (parabrisas, tubo de escape) sí va.
- **Láminas del ala**: su copia llega en un paso y se queda **abierta**; se dobla en un paso posterior («cierra el extradós»), el que la lleva en `folds` y tiene `copies: []`. Hay más pasos con `copies: []` (bisagras, ala en su sitio, equilibrio).
- **`joints[].more: [{a:{facet,pts}, b:{facet,pts}, area?}]`** = más trozos de la misma unión (mismas dos copias). `area: true` = `pts` es el contorno cerrado de una zona, no una línea. La letra es la misma en las dos semialas y en piezas repetidas; `id` es único. Una unión puede tener la misma copia en `a` y en `b` (bisagras, solapas, borde de atrás del extradós).
- **`steps[].dir`**: vale para las copias del lado R y del centro; en las del lado L, con la Y cambiada de signo. `steps[].nums` = números de pieza; `steps[].plan` = nº del paso de `/foam` al que corresponde (0 = ninguno).
- **`extras[].explode`** como el de las copias. **`notes: [texto]`** = avisos para la ayuda. `debug` sólo aparece si algo no cuadra.
- **Tolerancias** que sólo se cumplen así: un tramo con quiebro de cuerda por dentro llega a 5 mm; los extremos de láminas y largueros no se comparan con `model3d` donde éste los corta en vertical y la pieza sale a escuadra (se lijan al montar).

### Invariantes (probar en los 36 tipos × 3 envergaduras y en los clásicos y alas volantes)
1. Doblado 0 = el contorno del plano exacto (0,05 mm). Las caras no se estiran a ningún porcentaje.
2. Doblado 1 + M = la pieza real montada: placas y cajas ≤ 1 mm; piel de ala ≤ 2,5 mm. En v3 se compara con `model3d`; en clásicos, con `foamModel` de `foamgeo.js` o con la geometría del plano.
3. Las dos partes de cada unión quedan a ≤ 1,5 mm al montar, y ninguna pieza de espuma queda sin al menos una unión.
4. La espuma no se mete dentro de sí misma al 100 % (el lado del corte y de `w` es el correcto; una marca abre, una tira o bisel cierra).
5. Todas las piezas y copias del plano están; cada copia sale en un paso y sólo uno. Bisagras: un árbol sin ciclos.
6. JSON ≤ 2 MB comprimido por la compresión habitual; cálculo ≤ 3 s además de los planos, con caché por diseño.

## 3. Página: modo «✂️ Armar paso a paso» (dentro de Foamboard)
Un botón grande y visible en Foamboard. Se dibuja en el visor 3D existente y sustituye a la vista montada mientras está activo; al salir todo queda como estaba.
1. **Barra maestra abajo**, un solo deslizador con 4 paradas: **Plancha** (piezas en su plancha) → **Separar** (cortadas y repartidas) → **Doblar** → **Pegar** (avión montado). ▶/⏸, velocidad, y botones «Desdoblar todo» / «Armar todo». Movimiento fluido y con curvas suaves; piezas escalonadas, no todas a la vez.
2. **Paso a paso**: «Paso 4 de 18 · título», ◀ ▶, texto corto, lo ya montado en tenue, lo nuevo en color; primero se dobla y luego entra por `dir`. Casilla «Hecho» que se recuerda en el navegador por diseño.
3. **Separar**: deslizador 0–100 % que aleja las piezas montadas según `explode`, también con las piezas ya dobladas.
4. **Pegamento**: interruptor; líneas y zonas de pegado de colores según el tipo, con su letra en las DOS piezas. Tocar una unión enciende las dos piezas y dice «A: el larguero con el intradós, pegamento caliente, 440 mm». Leyenda siempre legible.
5. **Mesa de trabajo de una pieza**: tocarla → «Ver sola»: deslizador de doblado propio, pliegues numerados en orden, con ángulo y qué hacer («corta hasta el papel de abajo y dobla 90° hacia arriba», «quita la tira rayada»), «Doblar uno por uno», la tira que se quita desapareciendo, y a qué piezas se pega. Botones «Ver en el plano», «Volver al avión».
6. **Clic derecho o pulsación larga** en una pieza: Ver sola · Desdoblar/Doblar · Separar · ¿Con qué se pega? · Ver en el plano · Ocultar · Mostrar todas.
7. **Papel y espuma distinguibles**: papel claro por las dos caras, canto de espuma con otro tono, línea de corte visible en el pliegue abierto.
8. Botones ≥ 40 px, sirve con un dedo, no tapa el avión, se ve bien desde 1024 px y no se rompe a 777 px. Respeta `prefers-reduced-motion`. Esc sale de una pieza y luego del modo.
9. **Fluidez**: 120 copias sin tirones; no rehacer geometrías por fotograma (matrices por cara). Avisar si el servidor tarda; error claro en español.
10. Ganchos de prueba: `window.plane.fold` = `{open, close, stage(0..3), step(n), separate(x), glue(bool), solo(id), foldPart(id, f), state()}`.

`foldgeo.js`: `buildPart(part)`, `facetMatrices(part, f|{hinge:f})`, `copyMatrix(part, copy, stage, opts)`, `selfTest(data)`; sin DOM ni three.js.

## 4. Guía de armado en PDF: `POST /api/plane/foam/guide`
Descarga aparte (no cambia el PDF de planos): portada con el avión, lista «qué se pega con qué» por letras, y por paso un dibujo 3D de líneas (ocultas quitadas) con la pieza plana, medio doblada y doblada, flechas de giro y ángulo, y el sitio donde entra en el avión con la unión marcada. A4/Carta. Numeración y letras iguales a las de la página. Botón «Guía de armado (PDF)».

NOTA B→A: en `mini_ala.json` (17:24) las piezas CON pliegues tienen `M` y `sheet.M` de distinta «mano» (det(M)·det(sheet.M) < 0): wing_1_R, wing_1_L, spar_1_R. Físicamente la pieza cortada así saldría la del lado contrario. La página lo aguanta (da la vuelta a la pieza en la plancha), pero `selfTest` de foldgeo.js lo marca como error: comprobad que en los datos reales sheet.M lleva el espejo igual que M (en placas sin pliegues da igual). Prueba rápida: `node docs/avion/tests/test_foldgeo.mjs respuesta.json`.

## Sub-ayudantes (el usuario lo pidió el 22 dic, 17:50: «que cada sub agente use los sub agentes necesarios»)
Cualquier ayudante de este trabajo puede y debe repartir su tarea con la herramienta Agent cuando haya partes independientes de verdad. Así:
- **Como mucho 4 sub-ayudantes a la vez** por ayudante, y ellos no crean otros. Lánzalos juntos en un mismo mensaje.
- **Archivos separados**: cada uno es dueño de archivos concretos, nombrados en su encargo; dos nunca escriben el mismo. Si una pieza grande no se deja partir, pártela en módulos o repártela por tipos de avión para probar, con un solo dueño de los arreglos.
- **Encargo completo**: que lean este documento, su objetivo, sus archivos, su puerto, cómo se prueba y qué entregar. Heredan todas las reglas (puertos, no restaurar archivos, no tocar lo ajeno, prioridad baja).
- **Puertos para sub-ayudantes**: doblado: 8111–8119.
- **Trabajos pesados** (piezas reales, Chrome, matrices largas) siempre con `docs/avion/tests/heavy.sh <orden>`: turno compartido de 8 entre todos los equipos. Las pruebas largas, en trozos independientes de alrededor de un minuto.
- El ayudante principal junta, revisa el resultado de cada uno (no lo da por bueno sin mirarlo) y responde del total. Lo pequeño lo hace él mismo: repartir también cuesta.

NOTA B→A (17:55, con la ruta real; ¡las manos ya están bien, gracias!): (1) `dir` = lado DESDE el que llega la pieza (la página la coloca en M + dir·distancia y la acerca). En el larguero del ala plegada (`trainer` paso 2) sale (0,0,−1): entraría atravesando el intradós; con el ala abierta debe llegar por arriba (+Z), igual que las costillas. (2) `node docs/avion/tests/test_foldgeo.mjs` da uniones a más de 1,5 mm en biplane: j17, j18 (J) 2,4 mm; j20, j22 (K) 1,8; j66, j67 (AG) 2,4. (3) La página ya entiende el ala que se pega abierta en un paso y se dobla en otro (`folds` de un paso posterior al de sus copias).
- **PRIORIDAD (usuario, 22 dic, 18:40): el foamboard va primero.** Los trabajos pesados de este equipo, con `MECH3D_PRIO=foam docs/avion/tests/heavy.sh <orden>`.
- Un cuarto equipo hace «📏 Trazar en la plancha» (`specs/foam_trace_spec.md`; suyos: `foam_trace.py`, `trace_api.py`, `tracelab.js`, `tracedraw.js`, `tracelab.css`). Los números y letras de pieza deben coincidir con los de aquí.
- **NOTA C (guía en PDF, 22 dic, 19:35):** hecha en `mech3d/foam_guide.py` + `POST /api/plane/foam/guide?page=A4|Letter` (otros tamaños → A4). Sólo consume la respuesta de `/foam/fold`: si cambian pasos, letras o `dir`, la guía los sigue sola. Lee de los pasos dos cosas por texto: «nhebra/nhébra» (el lateral entra por la punta del ala) y el título «… en su sitio». Prueba: `docs/avion/tests/test_foam_guide.py geo | types [i/n] | classic [i/n] | api PUERTO | ui URL | mutants`.

## CAMBIOS PEDIDOS POR EL USUARIO tras probarlo (22 dic, 19:40; ya hechos en `foldlab.js` y `foldlab.css`): NO deshacer
«Es difícil con tanta cosa; que se puedan ocultar las letras, la animación más lenta, y poder ir paso a paso o con una pieza que yo quiera, no necesariamente todo solo. Buen trabajo.»
- **🔤 Letras**: botón aparte de «Pegamento». En «Todo el avión» empiezan APAGADAS; al tocar una pieza salen sólo las suyas. En pasos y pieza, encendidas. Se recuerda (`mech3d.plane.fold.view`).
- **Velocidad**: 🐌 Muy lenta 0,2 · 🐢 Lenta 0,4 (por defecto) · Normal 1 · Rápida 2. Se recuerda. Pruebas: `plane.fold.speed(4)`.
- **▶ ya no corre todo**: en «Todo el avión» va hasta la próxima parada («Armar todo» va hasta el final); en «Paso a paso» hace sólo ese paso, salvo con «⏩ Seguir solo».
- **🧩 Pieza por pieza** (modo nuevo, `S.mode === 'piece'`): sólo la elegida va de su plancha a su sitio, con el avión tenue; tocar otra pieza la cambia. También en la ficha y el menú: «🎬 Ver cómo se hace esta».
- Ganchos nuevos: `showLetters(on)`, `speed(v)`, `piece(id, v)`; `state()` trae `letters`, `speed`, `piece`, `v`.
- Mismo criterio para lo que falte: **menos cosas a la vez en pantalla** y que el usuario marque el ritmo.

## Estado (22 dic, 20:30): taller de doblado integrado y probado
**Funciona** con los 36 tipos (min, def, max), los clásicos y las alas volantes. Muestra: `docs/avion/foam-doblado.png`.

**Campos nuevos de `/foam/fold`** (opcionales; quien no los lea sigue igual):
- `copies[].dir`: por dónde entra ESA copia, ya con su lado (no hay que cambiarle el signo). Manda sobre `steps[].dir`.
- `copies[].on: [copia, cara]`: va pegada a esa cara y viaja con ella mientras el ala está abierta (tacos del extradós).
- `steps[].moves: [{copies, dir}]`: subconjunto ya armado (un ala) que llega ENTERO en ese paso. Hasta entonces la página lo esconde y dice «🧺 Aparte, ya hecho: ala».
- `extras[].with`: copia con la que se mueve esa varilla.

**Orden de armado corregido**: los tacos de los montantes van antes que el larguero; la placa del tren que queda dentro del fuselaje se pega antes de cerrarlo («Placa del tren por dentro»); en los clásicos con el ala por un hueco cerrado, los laterales se enhebran por la punta; el ala baja entra por abajo.

**Invariante 7 (nuevo)**: ninguna pieza está metida en otra (≤ 30 % de sus puntos, margen 1,2 mm) ni atraviesa al entrar lo ya puesto (≤ 30 %). El 30 % admite roces de ranuras y enhebrados; con la dirección al revés sale entre 31 y 100 %.

**Pruebas**
- `test_foam_fold.py types|classic|methods [i/n]`, `mutants` (12 errores a propósito, los 12 detectados), `mini`, `samples`, `same`, `api PUERTO`.
- `test_foam_fold_ui.py [URL] --gpu`: 18 aviones variados de punta a punta con ratón de verdad. `--hoja` rehace la muestra. `--gpu` dibuja con la tarjeta (`gl-egl`; con `vulkan` el Chrome sin ventana pierde el lienzo y sale en blanco).
- `test_fold_ui.py`: tamaños de pantalla, dedo, recordar y errores.

**Resultado (22 dic, 21:30)**: geometría, 424 309 comprobaciones y 0 fallos (108 tipos×envergadura, 98 clásicos, 108 métodos). Página, 18 aviones y ningún fallo de funcionamiento. Fluidez en una RTX 3070 Ti: 16,7–20 ms por fotograma con carga ~20 en 16 núcleos; con carga 25–47 sube a 22–47 ms de media (un caso, 125). Dibujar un biplano son ~350 llamadas: si hiciera falta más margen, unir papel y espuma en una sola malla. Cálculo del servidor: hasta 3,7 s de CPU con la máquina llena (survey:max); en reposo no se ha medido.

**Choques que vienen de los PLANOS** (no del doblado; aquí sólo se avisa en el paso; arreglarlos toca a `foam_v3.py`/`foamboard.py`):
1. Tacos de montante donde ya está el larguero o donde el ala es más fina que el taco (biplanos y triplanos sobre todo): sobran.
2. Llave del piso sobre una cuaderna (aero3d, glider, sport, trainer, motoglider) y llave central contra los costados (motoglider).
3. `fw_zagi`: la cápsula de la batería y el soporte del motor ocupan en parte el mismo sitio.
4. Escuadras de 90° contra derivas inclinadas (jet_twin_tail): rozan la deriva.

**Pendiente**: la guía en PDF usa `steps[].dir`; podría usar `copies[].dir` y `moves`.
## Aviso (22 dic, 21:10): equipo de alas nuevas
`specs/foam_wings_spec.md` añade técnicas de ala según el perfil (`mech3d/foam_wing.py`, `foamwings.js`). En su etapa «Integrar» pondrá ganchos pequeños en `foam_trace.py` y `foam_fold.py`: releer antes de editar.

## Corrección del 22 dic, 21:50: NO deshacer
Al usuario «le desaparecieron» los botones «📏 Trazar en la plancha» y «✂️ Armar paso a paso»: se ocultaban en el paso 5 (Planos), que además se recuerda al recargar. Ahora se ven también ahí, abajo a la derecha (`foldlab.css`, `tracelab.css`). En modo foamboard tienen que estar a la vista en TODOS los pasos.

## «🧱 Por partes» (pedido del usuario, 22 dic, 22:00; hecho): NO deshacer
«Quisiera sólo doblar un ala y que se pongan las cosas… si sólo doblo el ala no me entero de que va el larguero… ir armando una a una y luego, con las partes armadas, armar piezas más grandes… un paso a paso, no sólo una animación completa… cuando todas las piezas empiezan a usarse pasa todo en un momento.»
- `app/static/plane/foldblocks.js` (matemática pura): `blocks(data)` saca las partes de los pasos y uniones reales (cada mitad de ala con todo lo de dentro, fuselaje, ruedas, montantes, flotadores…), las mitades juntas y el avión completo; `blockData()` convierte una parte en un «avión pequeño» con el MISMO contrato que `/foam/fold`, con pasitos de una pieza. Prueba: `node docs/avion/tests/test_foldblocks.mjs <carpeta con respuestas de /foam/fold>` (36 modelos, 0 fallos).
- Depende de los TÍTULOS de los pasos («Ala …: larguero», «… une las dos mitades», «… en su sitio», «Cuadernas», «Piso», «Techo»…) y de `copies[].side`. Si una técnica de ala nueva cambia pasos, mantener ese formato y correr la prueba.
- `foldlab.js`: botón «🧱 Por partes», tarjetas con progreso, `openBlock(id)`, `data.pre` (copias que ya vienen armadas, paso −1), aviso «Esta pieza no va sola» en pieza por pieza, y ritmo de «Todo el avión» según cuántos pasos tiene. Ganchos: `plane.fold.parts()`, `block(id)`, `showParts()`.

## Página, ronda 2 (23 dic; hecho): NO deshacer
Hallazgos U2–U12, U15 y U16 de `foam_fold_ronda2.md` y «Por partes» ampliado (el usuario trabaja así). Archivos: `foldlab.js`, `foldlab.css`, `foldgeo.js`, `foldblocks.js`.
- **Nombres**: la página usa `copies[].name` (el impreso) y `copies[].place` («En el plano se llama «Semiala izquierda», pero va en el lado derecho del avión»). Las partes se llaman por el lado del avión: «Ala del lado derecho».
- **Papel quitado**: `facets[].bare` se pinta como espuma.
- **Por partes, un pasito = una pieza.** Cada pieza nueva toca algo ya puesto y entra sin atravesarlo (`clearDir`/`bump` en `foldblocks.js` corrigen la dirección si el orden cambió). Las piezas repetidas (ruedas, montantes, patas) se arman una vez y las iguales llegan hechas, al lado («Otra igual»). Las cunas van debajo del ala. «Servos y varillas» sale en el fuselaje. Las varillas viajan con la cara a la que van pegadas; las de una cara que aún no llegó se pegan con esa cara suelta (`bench`).
- **Ala por una ranura cerrada** (el servidor escribe «Enhebra el lateral por la punta del ala|canard…»): el fuselaje se arma alrededor del ala ya hecha, que se ve en tenue (`context`), y en la tarjeta pide antes el ala.
- **La vista no se mueve** de un pasito a otro (`blockPts`): sólo si toca otro montante o rueda, si una caja se dobla desde muy larga, o si lo nuevo va por debajo y desde arriba no se ve (`underAt`). Lo que tapa a la pieza nueva se pone tenue (`sight`). El panel de abajo no cambia de alto.
- **Menos cosas**: dentro de una parte no hay modos, ni «Despiezar», ni PDF, ni «Hecho». Se recuerda en qué pasito quedó cada parte.
- Campos nuevos de `blockData()`: `context`, `steps[].src|focus|frame|quiet|bench`. `state().view` = clave del encuadre; `fold.sight()` = cuánto se ve lo nuevo.
- «Separar» eran tres cosas: ahora la parada 2 es «Recortar», el deslizador «Despiezar» y el botón de una pieza «Apartar».
- **Depende del servidor**: títulos «Ala …: varillas», «Servos y varillas», «… en su sitio», y la frase «Enhebra el lateral por la punta de…».
- Pruebas: `test_foldblocks.mjs [-v] carpeta`; `test_foam_fold_ui.py URL --gpu --partes [avión…]`; `test_fold_ui.py URL --ronda2 biplane`. Las tres páginas de prueba piden `?lang=es`.
- **Para el equipo de idiomas**: hay textos nuevos en `foldlab.js` y `foldblocks.js` (frases cortas de los pasitos, ayuda «Palabras raras»): volver a pasar el recolector.

## Servidor, ronda 2 (23 dic): qué cambió y qué se comprueba
**Alas nuevas** (`foam.wing_method: 'auto'` y las técnicas de `interfaz_wings.md`): `mech3d/foam_fold_wings.py`. Las cuñas lijadas (borde de atrás de las dos caras y cara de abajo de los mandos) salen a escalones con pliegues de 0° (`recut`); su espuma es más fina: `facets[].w` ya no es siempre `[0, t]`, y en las tapas va colgada de la cara de arriba (`[w0, w1]` con `w0 > 0`).
**Orden real de armado**
- La varilla de una cara de arriba que es OTRA pieza (dos conchas, maciza) llega en el mismo paso que esa cara: «Antes de colocar la cara de arriba, pégale por dentro…». Lo mismo sus tacos de montante.
- «Primero pasa por dentro el cable del servo…» va al principio del paso que cierra el ala.
- La varilla que une las dos mitades del estabilizador (`x_tail_rod`) pasa por la ranura de delante del fuselaje, hundida en la lengüeta (la ranura no está en el plano, y se dice). En los reactores con la turbina en medio no puede cruzar: son dos trozos, uno por lado.
- Dibujadas también las otras varillas de la lista que faltaban: `x_tipfloat_rod` (flotadores de punta) y `x_tail_bridge_rod` (travesaño de la cola de doble larguero).
**Textos de unión**: dos letras distintas nunca dicen lo mismo (se añade ala, tramo, varilla, «piezas 12 y 15» o el lado). «Semiala: cara de abajo» se lee «la cara de abajo de la semiala».
**Invariante 8 (`order` en `test_foam_fold.py`)**: todo el avión unido en un solo grupo (menos ruedas y sus carenados; con tubo de carbono, la cola va unida por el tubo); cada varilla de la lista de compras tiene dibujo y su paso la nombra; ninguna varilla llega con su ala cerrada; el alambre del tren llega antes de cerrar el fuselaje si su placa va dentro; servos y varillas de mando antes del techo. El barrido del invariante 7 empieza ahora a 3 mm (antes 8: no veía el piso bajo una placa).
**Límites**: los tres que se habían aflojado se revisaron. Cuñas lijadas 3 → 2,5 mm y espuma dentro de sí misma 2,0 → 1,5 mm (los de siempre). Deltas 6,5 → 5,0 mm: es del PLANO, que desarrolla como cilindro una superficie que es un cono (`interfaz_wings.md` §7); el doblado reparte ese error en vez de dejarlo en una esquina, y si pasa de 2,5 mm sale un aviso en `notes`.
**Ala media en los clásicos (`aero3d` normal y máximo)**: la unión de los laterales caía dentro de la ranura del ala y el plano NO la cortaba: el ala no podía entrar. Con las técnicas nuevas la unión se corre fuera de la ranura (`foamboard.fuselage_parts`, sólo si `wc.tech`). Los planos de antes no cambian: el paso «Primer lateral» y `notes` dicen qué hueco cortar a mano y de dónde a dónde (`foam_fold._no_slot`).
**Cola sobre tubo de carbono**: `tail_mount` lleva una unión consigo mismo («el soporte de cola con el tubo de carbono»), porque el tubo no es una pieza.
