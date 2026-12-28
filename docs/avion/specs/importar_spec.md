# Importar un modelo propio: especificación (vinculante)

Obra: `build/pendientes/importar/tree`. Lo marcado **(medido)** se comprobó el 24 dic con el prototipo de `pruebas/`; lo demás es diseño sin probar.

## 0. Decisiones
1. **Dos usos**: «Usar de guía» (el modelo, transparente, encima del avión) y «Hacer uno parecido» (se mide y sale un avión editable). Cortar el STL queda fuera.
2. **Formatos**: STL (binario y texto), OBJ y 3MF, con lectores propios en un Worker. Varios archivos a la vez se juntan tal cual (sirve si cada pieza está en su sitio). **STEP no**: la única vía sin servidor sería el motor OpenCascade (unos 33 MB de descarga y de 1,2 a 2,2 GB de memoria, sólo en PC). Se dice cómo exportarlo a STL.
3. **El modelo no sale del navegador**: el Worker tiene su propia CSP sin red (`ganchos.py`) y nada del modelo entra en el diseño. Ni siquiera el nombre del archivo: el avión se llama «Mi modelo» / «My model».
4. **La medida no usa normales, ni mallas cerradas, ni piezas unidas**: sólo cortes planos. Por eso aguanta cáscaras sueltas, agujeros y triángulos al revés **(medido)**.
5. **Se pregunta lo que no se puede saber**: dónde va el motor si no se ve, y el tren. No se da por medido.
6. **Ningún gancho toca** `plane.js`, `simple.js`, `gallery.js`, `shared.js` ni los CSS. Son cuatro: `index.html`, `public.py` (CSP del Worker), `precompute.py` (que no caduquen los 36 aviones ya hechos) e `i18n/collect.py`. Encajan hoy en el árbol y en el proyecto **(medido con `--check`; `--undo` devuelve los archivos idénticos)**.

## 1. Recorrido (igual en Simple y Avanzado, móvil y PC)
**Entradas**, todas puestas por `importui.js` al vuelo; si el sitio no existe, no pasa nada:
- Menú «Guardar / Abrir» (☰ en el teléfono): botón detrás de `#f-upload`.
- Galería `#gal`: una fila arriba de la rejilla, «¿Ya tienes un modelo 3D?».
- Soltar un archivo en cualquier parte de la página. `.json` sigue su camino de siempre.
- `#file-in`: se le amplía `accept`, y un oyente en captura se queda con stl/obj/3mf.

**Ventana `<dialog id="imp">`** con vista 3D propia, que se crea al abrir y se libera al cerrar (`dispose` + `forceContextLoss`). ≤ 820 px: pantalla completa, vista arriba (≥ 45 % del alto) y controles debajo. PC: vista a la izquierda, controles de 340 px a la derecha.

| Pantalla | Qué hay |
|---|---|
| **A. Colócalo** | El modelo ya girado, con una flecha «Morro». Tres botones con icono SVG: *girar 90°*, *morro al otro lado*, *boca arriba*. Envergadura: deslizador 400–2500 mm y número. Abajo, «Usar de guía» y «Hacer uno parecido» (principal). Avanzado añade *inclinar* en tres ejes, ±15°. |
| **B. ¿Se parece?** | El avión nuevo con el modelo transparente encima. Selector *Los dos / Modelo / Avión*. Tres parecidos: desde arriba, de lado y de frente. Lista «Medido» y lista «Compruébalo» con botones: motor, tren, cola, nº de alas. «Usar este avión» y «Atrás». Avanzado añade la tabla de medidas. |

- Tocar una corrección rehace el avión en el acto (30–250 ms **medido** en node). **Nada cambia en el taller hasta «Usar este avión»**: `P.load(diseño)`, un solo paso de deshacer. Después, la guía queda puesta al 25 %.
- Si `M.ok` es falso, «Hacer uno parecido» sale apagado con su porqué, y la guía sigue disponible.
- Parecido desde arriba < 85 % o de lado < 70 %: aviso «no salió bien» y la guía como salida principal.

**Guía en el taller**: `THREE.Group` propio en `view.scene`. No va en `view.G`, así no cuenta para encuadrar ni la borra nadie. Aspecto **(medido, `capturas/prototipo_guia_encima.png`)**: `MeshBasicMaterial` 0xff4fa3, opacidad 0,25, `depthWrite:false`, dos caras; aristas de 28° en 0xff8cc6 a 0,35. Sin `raycast` ni sombra.
- Ficha flotante `#imp-chip`: ojo, transparencia, «Ajustar», «Hacer uno parecido», «Quitar». En el teléfono, un icono de 44 px que la despliega.
- Se esconde sola con piezas separadas, cama, foamboard/balsa desplegados, trazar, doblar y servos.

| Pasa esto | La guía |
|---|---|
| Cambias la envergadura | No cambia de tamaño. «Ajustar» la lleva a la del avión |
| Deshacer / rehacer | No se mueve: no es parte del diseño |
| Cambias a otro avión (otro `assist.type` o disposición) | Se apaga y la ficha lo dice; se enciende con el ojo |
| Guardar, `.json`, compartir, Comunidad | **Nunca va** |
| Recargar | Vuelve: una sola guía en IndexedDB (`mech3d-import` / `guide` / `g`), reducida y en Int16, con `M`. Se dice «sólo en este navegador». Si IndexedDB falla, se dice que se perderá al recargar |
| Quitar | Se borra también de IndexedDB |

## 2. Módulos
| Archivo | Quién | Exporta |
|---|---|---|
| `importmesh_worker.js` | E1 | El Worker (tipo módulo). Importa sólo `./importmeasure.js` |
| `importmesh.js` | E1 | `readModel(files, {onProgress, signal})` → `{tris, view, unit, M, note}` · `remeasure(hint)` → `M` · `close()` · `limits()` · `kindOf(file)` |
| `importmeasure.js` | E2 | `measure(pos, hint?)` → `M` · `guessSpan(raw, unit?)`. Sin DOM ni importaciones. Sale de `pruebas/medidor.js` |
| `importfit.js` | E2 | `toDesign(M, {span, engine, gear, tail, wings, lang}, ctx)` → `{design, type, notes, frame}` · `place(pos, M, span, frame)` · `likeness(A, B)` · `soup(design, getAf)`. Sale de `pruebas/conversor.mjs` |
| `importui.js`, `import.css` | E3 | Interfaz, guía e IndexedDB. La hoja la carga el módulo al abrir por primera vez |

- `ctx.getAf`: un `createAfStore()` propio de `picker.js`, con el mismo `?v=` que `plane.js`; se espera a `pending() === 0`. Los demás módulos del taller se importan también con su `?v=` actual, o se cargan dos veces.
- `importfit.js`, `geom.js` y los `sizing*` se importan con `import()` al usarlos: la página no puede arrancar más lenta.

### Mensajes del Worker
```
→ {id, op:'read', files:[File…], caps}        → {id, op:'measure', hint}        (cancelar = terminate(); se crea otro)
← {id, step:'read'|'join'|'measure'|'thin', done:0..1}
← {id, ok:true, tris, unit:'mm'|'in'|'m'|'cm'|null, pos:Float32Array, M, note:[…]}   pos = la guía reducida, en ejes del archivo (transferida)
← {id, ok:false, code}     code: empty | type | step | big | many | broken | nothing | old | memory | time
```
`note`: `cut` (archivo cortado, se leyó lo que había), `bad` (triángulos descartados), `thin` (modelo reducido).
`hint = {R}`: giro 3×3 que manda la persona; entonces no se busca orientación, sólo se mide.

### `M`: la medida
Todo en **milésimas de la envergadura** (envergadura = 1000), con x hacia atrás desde el morro, y a la derecha, z arriba.
```
ok, sure 0–1, sym 0–1, turned, tilt°, warn ['sym'|'nose'|'up']
R 3×3, c [3], k        punto del avión = R·(p − c)·k, y a x se le resta x0
layout conventional|biplane|triplane|canard|tandem|tailless      tail conventional|t|cruciform|v|inv_v|twin|h|none
wings [{role main|upper|lower|canard|tandem|htail, span, cr, ct, x, sweep, z, dih°, inc°, twist°, shape trap|panels|elliptic, tip square|round|raked, nodes [{y,x,c,z}], er, sw, tc, cam, err}]
fins [{y (0 = centro), z, h, cr, ct, x, sweep, cant°}]
body {L, W, H, zc, flat, weak, rows [{x, a, zt, zb, zm, nt, nb}]} | null
pods [{y, d, x0, x1, z}]   booms [{y, d}]   engine nose|pusher|twin|quad|edf|edf_pods|pylon   engineSure 0–1   prop (diámetro) | —
```

## 3. Cómo se mide (`pruebas/medidor.js` es la referencia)
1. **Alas**: el eje con mejor simetría de espejo. Si ninguno pasa de 0,985, se busca el plano en cualquier dirección. **Largo**: el mayor de los otros dos.
2. **Morro y techo**: votos de perfil (lo grueso delante, la curva arriba), deriva, flecha, cola y diedro. Si ala y cola salen inclinadas lo mismo (posado en el suelo), se nivela.
3. **Superficies**: 88 cortes en y y 72 en z → manchas → cadenas de la punta a la raíz. Lo que crece de golpe (góndola, montante, cuerpo) se salta. Rectas robustas por tramos, hasta 3, o elipse.
4. **Cuerpo**: 96 cortes en x sin las franjas de alas y derivas; ancho, techo, panza y redondez por corte.
5. **Motores**: bultos del ala = góndolas; disco por delante del morro = hélice. Lo demás es una suposición con `engineSure` bajo.

## 4. De la medida al diseño (`pruebas/conversor.mjs` es la referencia)
- **Base**: el tipo v3 más parecido (disposición, cola, motor, flecha, alargamiento, cuerpo). De él salen peso, equipo, mandos y material. Sin cola, sin cuerpo propio y con derivas en las puntas: `flying_wing`.
- **Medido y a mano** (`assist.auto = false`): `wing, wing2, htail, vtail, fuselage, cg`; también `power` si hay góndolas. **Automático**: `power, gear, mass, cuts`, largueros y mandos.
- Cuerpo: `fuselage.sections`, hasta 18 filas, sin cabina ni carenado aparte (van en el perfil). Con morro cerrado se compensa el cierre del tipo.
- Perfil alar: el más cercano en grosor entre los del taller, simétrico si no tiene curva. **No es el del modelo, y se dice.**
- Cola más atrás que el cuerpo (> 4 %): tubos (`twin_boom` o `pod_boom`). La deriva se hunde en el cuerpo lo justo para agarrar.
- No se inventa: montantes de ala, flaps, spoilers. Tren: `none` hasta que la persona lo elija.
- El diseño sale por `cleanDesign()` antes de `P.load`.

## 5. Topes
| | PC | Teléfono, o ≤ 4 GB |
|---|---|---|
| Archivos juntos / MB en total | 40 / 120 | 10 / 50 |
| Triángulos que se aceptan | 4 millones | 1,2 millones |
| Para medir / para la guía | 800 000 / 150 000 | 300 000 / 60 000 |
| 3MF ya abierto | 600 MB | 200 MB |
| Tiempo máximo | 60 s | 60 s |
- «Cancelar» a la vista desde el primer segundo.
- STL binario si `84 + 50·n` cuadra con el tamaño, **diga lo que diga la cabecera**. `n` nunca reserva memoria: manda el tamaño del archivo.
- Se descarta todo triángulo con un número no finito o mayor que 1e7. OBJ: línea ≤ 64 KB, cara ≤ 64 puntos.
- 3MF: sin `DOMParser`; entidades y DOCTYPE no se interpretan; profundidad ≤ 8; los triángulos se cuentan **antes** de multiplicar componentes; se corta al pasar el tope de MB aunque el ZIP diga otro tamaño.
- Reducir = juntar vértices por celdas con su media. Con celdas de 1/700 la cuerda cambió 0,9 mm como mucho en 4 aviones de 0,9 a 1,45 m **(medido)**.

## 6. Textos (en `importui.js`, dos idiomas, `data-no-i18n translate="no"`)
| Clave | Español | English |
|---|---|---|
| menu | Abrir un modelo 3D… | Open a 3D model… |
| gal | ¿Ya tienes un modelo 3D? Ábrelo | Already have a 3D model? Open it |
| own | Usa modelos tuyos o con permiso. | Use models that are yours or that you have permission to use. |
| stay | Tu archivo no sale de este navegador. | Your file never leaves this browser. |
| a | Colócalo | Place it |
| nose / turn / flip / up | Morro · Girar 90° · Morro al otro lado · Boca arriba | Nose · Turn 90° · Swap nose and tail · Turn upside down |
| span | De punta a punta de las alas | Wingtip to wingtip |
| guide / like | Usar de guía · Hacer uno parecido | Use as a guide · Make a similar one |
| b | ¿Se parece? | Does it look right? |
| both | Los dos · Modelo · Avión | Both · Model · Plane |
| sim | Parecido: arriba {a} %, lado {b} %, frente {c} % | Match: top {a}%, side {b}%, front {c}% |
| not | Parecido, no idéntico. El perfil del ala, el peso y el motor los pone el taller. Nadie lo ha volado. | Similar, not identical. The workshop picks the airfoil, weight and motor. Nobody has flown it. |
| ok / chk | Medido · Compruébalo | Measured · Please check |
| motor | ¿Dónde va el motor? | Where does the motor go? |
| use | Usar este avión | Use this plane |
| bad | No salió bien. Úsalo de guía y copia la forma a mano. | That didn't come out well. Use it as a guide and copy the shape by hand. |
| noplane | No reconozco un avión entero. Puedes usarlo de guía. | I can't find a whole airplane here. You can still use it as a guide. |
| step | Los STEP no se abren aquí. En tu programa, elige Exportar → STL. | STEP files don't open here. In your CAD app, choose Export → STL. |
| big / many | Es demasiado grande. Exporta el STL con menos detalle. | It's too big. Export the STL with less detail. |
| broken / empty | No pude leer ese archivo. Prueba a exportarlo otra vez como STL. | I couldn't read that file. Try exporting it again as STL. |
| saved / lost | Guardada sólo en este navegador · Se perderá al recargar | Saved only in this browser · It will be lost when you reload |
| off | Guía apagada: es de otro avión | Guide off: it belongs to another plane |
| remove | Quitar la guía | Remove the guide |

## 7. Aceptación
Se corre con `pruebas/` (`medir.mjs`, `medir.mjs --reales`, `medir.mjs --azar 240`, `extremos.mjs`, `muestras.mjs`), cambiando la importación al módulo nuevo.

**E1** · los 8 archivos buenos de `muestras.mjs` dan los triángulos y la caja de su malla (± 1e-4 de su tamaño), incluidos el STL binario que empieza por «solid» y el 3MF con componentes · los malos acaban en un `code` o una `note`, sin colgarse, en < 5 s y < 700 MB · la página responde (< 100 ms por tarea) mientras se lee · cancelar libera el Worker en < 200 ms · ni una petición de red con un archivo abierto.

**E2** · error máximo en % de la envergadura:
| | 90 % de los casos | peor (taller, ajenos y reales) |
|---|---|---|
| envergadura del ala / de la cola | 0,3 / 1 | 2,5 / 2 |
| cuerdas · borde de ataque · altura | 0,2 | 0,5 |
| deriva: punta, cuerda, separación | 0,3 | 1 |
| cuerpo: ancho, techo, panza | 0,3 | 1,5 |
| cuerpo: final | 2 | 7 |
- Ejes, morro, techo, disposición y cola: 100 % en taller, ajenos y reales. Al azar: ejes 100 %, techo ≥ 98 %, disposición y cola ≥ 95 %. Torcidos en cualquier dirección: 72/72. Lo que no es un avión: 0 aceptados.
- Parecido, mediana: ≥ 97 arriba, ≥ 93 de lado, ≥ 82 de frente. Medir 150 000 triángulos: ≤ 1,5 s en este PC sin carga.
- Los 15 diseños convertidos dan planos de foamboard, y 8 se construyen en 3D sin error (ya pasa con el prototipo).

**E3** · 360, 390, 768 y 1280 px, los dos idiomas: nada tapado, botones ≥ 44 px, teclado y foco · deshacer devuelve el avión de antes · el enlace de compartir y el `.json` no llevan nada del modelo (buscar el nombre del archivo y contar bytes) · recargar trae la guía; quitarla la borra · abrir y cerrar 10 veces no deja contextos WebGL ni Workers · consola limpia · `ganchos.py` pone, repite (se niega) y quita.

## 8. Encargos, sin pisarse
- **E1**: `importmesh.js`, `importmesh_worker.js`. Hasta que llegue E2, el Worker importa una copia de `pruebas/medidor.js`.
- **E2**: `importmeasure.js`, `importfit.js`. Pasa a producción el prototipo: `hint`, `wings` y `tail` a elección, tren y nombre neutro. Pendientes conocidos en §9.
- **E3**: `importui.js`, `import.css`, `ganchos.py`. Puede empezar con `M` y diseños de `pruebas/` ya calculados.
- Puertos: E1 8241–8244, E2 8245–8248, E3 8249–8254. El árbol ya tiene `data/` para arrancar `app.server`.

## 9. Medido y sin medir
**Medido** (resultados en `pruebas/resultados/`; cada malla con giro, unidades y sitio al azar, mitad de triángulos al revés, 2 % de agujeros y orden mezclado):
- 36 aviones × 3 tamaños, con y sin hélice y ruedas, más 8 ajenos × 3 (240 mallas): ejes, morro, techo, disposición y cola, 240/240.
- Piezas reales de los 36 (OpenCascade, con costillas y encajes): 36/36 en todo. Parecido 99 / 95 / 88 %.
- 240 aviones al azar **que no se usaron para ajustar**: ejes y morro 240/240, techo 238; de esos 238, disposición 228 y cola 230. Los fallos vistos son combinaciones raras: cola metida en el ala o cuerdas de menos del 2 % de la envergadura.
- Motor: cuando dice estar seguro acierta 75/75 (taller y ajenos), 4/4 (reales) y 112/120 (azar). Si duda, sólo 130/165, 26/32 y 80/118: por eso se pregunta.
- Unidades por el tamaño: mm, pulgadas y metros 108/108; **cm 70/108** (se confunden con pulgadas): la envergadura siempre queda a la vista.
- 2,4 millones de triángulos: 1,4–5,5 s según la carga del PC, 0,95 GB de pico en node.

**Fallos conocidos**: superficies con cuerda menor del 2,2 % de la envergadura no se ven; turbinas bajo el ala se escapan si no hay hélice o turbina dibujada; el tren no se detecta con fiabilidad; medio avión y piezas repartidas en la cama no se reconocen; un avión con las piezas separadas sí se acepta y mide mal (lo delata el parecido); alas sin espesor dan ~37 % de frente aunque estén bien.

**Sin medir**: ningún modelo de internet ni de una persona real (los ajenos los dibujé yo); los lectores de archivos; el Worker, IndexedDB y la ventana en un navegador; teléfonos, Safari y Firefox; memoria en el navegador. Los diseños convertidos no se han impreso, armado ni volado.

## 10. Cambios tras revisarlo como persona (mandan sobre lo de arriba)
- **¿Se parece?**: el avión sale blanco, no con su pintura (debajo del rosa no se distinguía cuál era cuál). Ningún parecido pasa de 99 %.
- **«Usar este avión»** deja el modelo guardado pero **oculto**; se enseña con «Tu modelo» (en el teléfono, ese botón es la ficha cerrada). «Usar de guía» lo deja a la vista.
- **Piezas**: la ventana dice que se elijan todas juntas; hasta 100 archivos también en teléfono. Si falta algo, «Añadir piezas»; si están sueltas o en su cama, lo dice y pide el avión armado. El porqué va arriba, con su botón.
- **Primera visita, de guía**: la fila de la galería dice que ahora toca elegir el avión más parecido.
- **Ruedas**: si algo cuelga más de 25 milésimas por debajo del avión, se avisa junto a la pregunta. No se decide solo.
- **Tomas de aire** (nota `scoops`): un ensanche brusco del cuerpo que luego vuelve no se copia, y se dice.
- La nota `thin` del lector (modelo reducido) no se enseña: se confundía con «alas de lámina».

## 10. Revisión del lector y del medidor (24 dic)
Se repite con `pruebas/rev/`: `probar.mjs` (32 formas nuevas), `lector.mjs`, `azar.mjs`, `navegador.py` (apunta todo lo que la pestaña manda). Resultados en `pruebas/resultados/rev_*.txt`.
- El triángulo suelto lejísimos, los ceros y la basura al final de un STL ya no encogen la guía. Las caras de OBJ de muchos lados (hasta 4096) o cóncavas se parten bien.
- Aviones de planchas planas: el ala ya no se confunde con el cuerpo. Se ven colas de velero desde el 1,2 % de la envergadura y las turbinas bajo el ala. Un ala volante o un canard ya no dan «motor en el morro, seguro».
- Siguen igual: motor sobre pilón no reconocido (se pregunta), ala volante en flecha o integrada con parecido de lado bajo (48–60 %, la ventana lo avisa), y con hélice dibujada el morro sale hasta un 2,7 % de la envergadura corto.
