# Servos y movimiento + exportar a PicaSim

> **⏸ PICASIM EN PAUSA (usuario, 22 dic, 23:50): «lo de picasim pausalo como coming soon, no le gastes mucho».** No dedicar más trabajo a la sección 5: no seguir probando, revisando ni arreglando la exportación a PicaSim, salvo que rompa otra cosa. El código se queda como está. En la página, el botón pasa a «PicaSim · Coming soon / Próximamente», sin acción. Revisores: no buscar fallos ahí. Todo el esfuerzo, a servos, varillas, piezas y prueba de movimiento.

Pedido del usuario: «poder poner los servos y conectarlos y probar cómo se movería, que quede para todo [impreso y foamboard, todos los tipos], y al final poder exportar cualquiera de estos a PicaSim». Principiante, visual, en español. Tiene una RadioMaster TX16S (EdgeTX/OpenTX, USB 1209:4f54, orden AETR: CH1 alerón, CH2 elevador, CH3 gas, CH4 timón) y PicaSim 1.9.1 en Linux.

## 0. Reglas
- Hay otros DOS equipos en este árbol (sin git): v3 de aviones (puertos 8031–8044) y doblado de foamboard (8051–8057, `specs/foam_fold_spec.md`; sus archivos `foam_fold.py`, `foam_guide.py`, `foldgeo.js`, `foldlab.*` no se editan). Lo nuevo va en **archivos nuevos**; en los existentes, ganchos mínimos con Edit tras releer. Nunca restaurar ni reescribir un archivo entero ajeno.
- Puertos de este equipo: 8061–8067. Nunca 8000, 8077, 8093, 8094. `nice -n 15`, 4 procesos como mucho, un solo Chrome sin ventana; cerrar sólo lo propio, por PID.
- `/static/plane/` va sin caché: no subir `?v=`; importar con el mismo `?v=` que ya usa cada módulo.
- Un diseño sin `radio` da EXACTAMENTE lo mismo que hoy (piezas, planos, exportación). Copia de referencia: `docs/avion/snapshot-2026-12-22-antes-doblado.tar.gz`.
- **PicaSim del usuario**: está en `~/Applications/PicaSim/`, sus datos en `~/.local/share/Rowlhouse/PicaSim/`. Las pruebas usan SIEMPRE otra carpeta (`MECH3D_PICASIM_DIR` para el servidor, `XDG_DATA_HOME` para el programa). Nunca leer para cambiar ni escribir en la carpeta real durante las pruebas; nunca tocar su `settings.xml` ni sus perfiles de radio. No abrir ventanas en la pantalla del usuario ni sonido: si PicaSim no corre fuera de pantalla (`SDL_VIDEODRIVER=offscreen`, `SDL_AUDIODRIVER=dummy`, `ALSOFT_DRIVERS=null`), decirlo y dejar esa prueba pendiente.
- El código de PicaSim tiene licencia no comercial: se consulta el formato (`docs/AeroplaneXML.md`, etiqueta v1.9.1 de github.com/Rowlhouse/PicaSim), no se copian sus modelos, texturas ni código.

## 1. Archivos
| Dueño | Archivos |
|---|---|
| S servidor de servos | `mech3d/radio_links.py` (catálogo, enlaces, cinemática, avisos), `mech3d/radio_build.py` (cuernos, soportes, ranuras impresas y piezas de foam), `app/static/plane/data/servos.json`, rutas `/api/plane/radio*` en `app/radio_api.py`, `docs/avion/tests/test_radio.py` |
| U página de servos | `app/static/plane/linkgeo.js` (matemática pura = `radio_links.py`), `radiolab.js`, `sticks.js` (palancas, teclado, mando USB), `radio.css`, `docs/avion/tests/test_linkgeo.mjs`, `test_radio_ui.py` |
| P PicaSim | `mech3d/picasim.py`, rutas en `app/picasim_api.py`, `app/static/plane/picasim.js`, `docs/avion/tests/test_picasim.py` |

## 2. Diseño: bloque opcional `radio`
```
radio: {on, mode: 2, mix: 'auto'|…, 
 servos: [{id, type:'9g'…, mount:'wing'|'fuselage'|'tail', surface, pos:{x,y,z}|null, side, ch, reverse, arm:{len, hole, angle0, side}, links:[idEnlace…]}],
 links:  [{id, servo, control, rod:{kind:'wire'|'carbon'|'pull', d}, horn:{h, at, x_off, side}, len}],
 channels: {ail:1, ele:2, thr:3, rud:4, flap:5, …}, travel:{ail:25,…}, expo:{…}, diff, 
 electronics: {battery, esc, rx: {x,y,z}}}
```
- `auto_radio(d)` rellena TODO a partir del avión: qué mandos tiene (alerones, flaps, flaperones, elevones, spoilers, elevador, timón, cola en V, dos derivas, elevador en canard), cuántos servos, dónde caben de verdad y el enlace de cada uno. Respeta los huecos `servo` que el diseño ya tenga en el ala o la cola. Un clic: «Poner servos automáticamente». Todo se puede mover y cambiar después.
- Catálogo de servos GENÉRICOS (3.7g, 5g, 9g, 9g metal, 12g, 17g, estándar 40g): medidas, orejas, peso, par, velocidad, dientes, para qué tamaño de avión. Valores típicos, dicho así.
- **Cinemática**: mecanismo real de 4 barras en 3D (brazo del servo, varilla de largo fijo resuelto en neutro, cuerno en el mando), con la bisagra en su eje verdadero (flecha, diedro, cola en V, deriva). Entrega: mando → ángulo del servo → ángulo de la superficie, puntos de la varilla, y los límites donde se traba. Mezclas: elevones, cola en V, flaperones, diferencial, elevador partido.
- **Avisos con botón «Arreglar»**: se mueve al revés; se traba antes del recorrido; brazo o cuerno demasiado corto; par insuficiente (momento de bisagra estimado a la velocidad máxima del diseño, dicho como estimación); la varilla atraviesa una pieza; el servo no cabe o choca; varilla larga sin guía; falta un canal.
- Rutas: `POST /api/plane/radio/auto` → `radio` completo; `POST /api/plane/radio/check` → posiciones, enlaces, avisos y lista de compra.

## 3. Piezas de verdad
- **Impreso**: cuernos imprimibles con agujeros y base que calza en el mando, ranura del brazo, soporte de servos en el fuselaje con tornillos, guías de varilla y salidas del fuselaje. Sin apoyos y dentro de la cama. Entran en `/build`, en el ZIP y en el LEEME (medidas de cada varilla, agujero usado, orden de montaje).
- **Foamboard**: huecos de servo en los planos, cuernos de contrachapado o tarjeta plástica con su plantilla, bandeja de servos de espuma, y las posiciones marcadas. Entran en planos, lista y pasos. (El equipo de doblado lee las piezas de los planos: mantener el mismo formato de `Part`.)
- Centro de gravedad y pesos cuentan los servos donde están.

## 4. Página: «🎮 Servos y mandos»
Un paso visible en impreso y en foamboard. Tres pestañas:
1. **Colocar**: servos, brazos, varillas y cuernos dibujados en 3D (cuerpo, orejas, eje, cable); tocar uno para elegirlo, arrastrarlo por la zona donde cabe (verde / rojo), cambiar tipo, lado, agujero del brazo y del cuerno con dibujitos. «Poner servos automáticamente» primero y grande.
2. **Conectar**: esquema claro receptor ↔ servos ↔ variador ↔ batería, con canal y color de cable; tocar un cable enciende su servo en 3D; alargadores necesarios y su largo; tabla de canales en orden AETR y, para la TX16S, qué poner en Entradas/Mezclas/Salidas, en palabras sencillas. Imprimible.
3. **Probar**: dos palancas en pantalla (modo 2 por defecto, 1 opcional) para ratón y dedo, teclado, y la **TX16S real por USB** con la API Gamepad del navegador, con calibración corta y aviso si no se detecta (el navegador puede reordenar los ejes al tomarla por un mando de juegos: comprobar cada eje, el gas puede llegar a medio recorrido). Se mueven superficies, brazos, varillas, hélice con el gas. Botones «Alabeo», «Cabeceo», «Guiñada», «Barrido completo», «Todos los mandos». Muestra grados de cada superficie y dice qué hace el avión («alerón derecho arriba: gira a la derecha») con una flecha de giro sobre el avión. Comprobación «¿Se mueve al lado correcto?» paso a paso.
- Vale en vista previa, en piezas reales, en foamboard montado, y para todos los tipos y alas volantes. Al salir, todo vuelve a neutro.
- Convención de signos, única para todos: palanca a la derecha → alerón derecho sube, izquierdo baja; palanca atrás → elevador sube; timón a la derecha → borde de fuga a la derecha; en alas en canard el elevador delantero baja para subir el morro.
- Fluido (60 cuadros por segundo en un avión normal), sin rehacer geometría. Respeta `prefers-reduced-motion`. Botones ≥ 40 px; se ve bien desde 1024 px y no se rompe a 777.
- Ganchos: `window.plane.radio` = `{open, close, auto(), set(id, {...}), stick({ail,ele,rud,thr,flap}), angles(), warnings(), state()}`.

## 5. PicaSim
- `picasim.export(design, kind)` con `kind` = `print3d` o `foamboard` → carpeta con `Aeroplane.xml` (física), modelo `.ac` propio en metros con cada mando y hélice como objeto aparte, textura o colores del esquema de pintura (o aspecto de espuma), perfiles propios si hacen falta, `UserSettings/Aeroplane/<nombre>.xml` y miniatura.
- **Física desde el diseño**: alas repartidas en paños con su cuerda, flecha, diedro, incidencia, torsión y perfil (curvatura y sustentación nula calculadas con teoría de perfil delgado, no inventadas); masas e inercias de las piezas reales o de los planos de espuma más electrónica, con el CG en el sitio que da el taller; mandos con los recorridos, mezclas y velocidad de servo de `radio` (o valores por defecto si no hay); motor y hélice o turbina con el empuje estimado del diseño; ruedas, patines, flotadores y cajas de choque. Biplanos, canard, delta, alas volantes, cola en V, bimotores.
- Comprobar: CG y masa de PicaSim = los del taller; punto neutro con sus superficies cerca del nuestro; sentidos de los mandos; el archivo pasa `docs/check_aeroplane_doc.py` si sirve para eso y carga en PicaSim fuera de pantalla sin errores en su registro.
- Rutas: `POST /api/plane/picasim/zip` (para cualquier PC, con instrucciones para Windows, Linux y Mac) y `POST /api/plane/picasim/install` (sólo desde este mismo PC: la copia directo a la carpeta del usuario). Nombres saneados; todo dentro de su carpeta propia `UserData/Aeroplanes/Mech3D_<nombre>/` con un archivo marca. **Nunca pisa ni borra nada que no lleve esa marca**; si existe uno propio, pregunta «Reemplazar / Guardar como otro».
- Página: botón «🛩 Volar en PicaSim» en impreso y en foamboard: explica en tres líneas qué va a pasar, avisa de que es una simulación aproximada, y al terminar dice dónde encontrarlo en el menú de PicaSim. Opción de abrir PicaSim sólo si está instalado y el usuario pulsa el botón.

## Sub-ayudantes (el usuario lo pidió el 22 dic, 17:50: «que cada sub agente use los sub agentes necesarios»)
Cualquier ayudante de este trabajo puede y debe repartir su tarea con la herramienta Agent cuando haya partes independientes de verdad. Así:
- **Como mucho 4 sub-ayudantes a la vez** por ayudante, y ellos no crean otros. Lánzalos juntos en un mismo mensaje.
- **Archivos separados**: cada uno es dueño de archivos concretos, nombrados en su encargo; dos nunca escriben el mismo. Si una pieza grande no se deja partir, pártela en módulos o repártela por tipos de avión para probar, con un solo dueño de los arreglos.
- **Encargo completo**: que lean este documento, su objetivo, sus archivos, su puerto, cómo se prueba y qué entregar. Heredan todas las reglas (puertos, no restaurar archivos, no tocar lo ajeno, prioridad baja).
- **Puertos para sub-ayudantes**: servos y PicaSim: 8121–8129.
- **Trabajos pesados** (piezas reales, Chrome, matrices largas) siempre con `docs/avion/tests/heavy.sh <orden>`: turno compartido de 8 entre todos los equipos. Las pruebas largas, en trozos independientes de alrededor de un minuto.
- El ayudante principal junta, revisa el resultado de cada uno (no lo da por bueno sin mirarlo) y responde del total. Lo pequeño lo hace él mismo: repartir también cuesta.
- **El foamboard tiene prioridad (usuario, 22 dic, 18:40)**: nuevo equipo «Trazar en la plancha» (`specs/foam_trace_spec.md`; suyos: `foam_trace.py`, `trace_api.py`, `tracelab.js`, `tracedraw.js`, `tracelab.css`, puertos 8071–8075 y 8151–8159). Pone ganchos en `foamui.js` e `index.html`: releer antes de editar.

## Estado (integración, 22 dic, noche)
**Funciona como una sola cosa** en los 36 tipos, las plantillas clásicas y las alas volantes, en impreso y en foamboard: servos solos, moverlos a mano, conectar, probar con palancas, piezas y planos con sus huecos, guardar y abrir, deshacer, y PicaSim con esos recorridos (hecho y probado antes de la pausa; el botón está apagado, `SOON` en `picasim.js`). Muestra: `docs/avion/servos-mandos.png`.
- **Los servos puestos solos siguen al avión**: si cambia el avión o se pasa de impreso a foamboard, el servidor los recoloca sin tocar el diseño guardado (`radio.auto`, `radio_links.resolve`; `interfaz_radio.md` §9). Tocados a mano, se quedan donde están y salen avisos.
- «Equilibrio», el CG y «Datos de vuelo» cuentan los servos donde están.
- «Servos y mandos», «Armar» y «Trazar» se cierran entre sí. «Trazar» dibuja los huecos de servo; «Armar» y su guía PDF enseñan el avión sin cuernos ni bandeja (mismos números de pieza).
- Funciona también con las técnicas nuevas de ala de espuma (`wing_method: 'auto'`, `foam_wing.py`).
- **Pruebas**: `test_radio.py`, `test_linkgeo.mjs`, `test_radio_ui.py`, `test_picasim.py` y la de todo junto, `test_radio_flow.py` (con `picasim` prueba también la exportación). Con técnica nueva de ala: `test_radio.py foam alas:auto`.
- **Sin repetir con el código final** (la máquina estaba llena): `test_radio_ui.py` con `clasicos` y con `tipos` de survey, tandem, trainer, trainer_low, triplane, twin, twin_boom, warbird y warbird_gull; el grupo `tactil` de `test_v3_ui.py`.
- **Pendiente**: nada se imprimió, cortó ni probó con un servo o con la TX16S moviendo sus palancas; `foam_fold.py` no admite cuernos ni bandeja (de otro equipo); spoilers sin servo en espuma; la fuerza de los servos y el vuelo en PicaSim son estimaciones.
