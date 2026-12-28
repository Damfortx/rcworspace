# Piezas 3D en el navegador: estudio (23 dic 2026)

**Conclusión: sí se puede y conviene, como opción para PC con 8 GB o más, con el servidor de respaldo.** El código real de `mech3d/` corre en Chrome sin tocarlo y da las mismas piezas. El tiempo cumple la meta (menos de 3 min). La memoria está en el límite: ~2,0–2,2 GB con un worker, 2,5–2,9 GB con dos (la meta eran 2 GB). Por eso no debe activarse en móviles, tabletas ni equipos justos.

**Ya está en la aplicación, como beta (23 dic, sin desplegar):** `engine_cad.js` (reparto, pregunta y avisos), `engine_worker.js` con `?libs=`, `app/browser_cad.py`. Cambios sobre este estudio:
- Planear y montar (`plan`, `build_json`, `export_zip`) no necesita OpenCascade: lo hace el worker de foamboard, y los pesados sólo hacen trabajos y se cierran.
- El ZIP sale de la misma pasada (idea 2), desde fuera de `aircraft_build.py`. La idea 1 (`_recut`) **no** se aplicó: comprueba por puntos y puede no ver un resto fino; se prefirió el mismo resultado que el servidor. Queda como mejora: ahorraría sobre todo en los diseños no v3.
- Los trabajos hechos se guardan durante la visita (cambiar sólo el ala rehace sólo el ala) y el resultado queda en el disco del navegador.

El resto de este documento es el estudio original.

## Qué se probó
- Pyodide 314.0.8 (Python 3.14) + `cadquery-ocp-novtk-OCP.wasm` 8.0.1.1.post202612122255 (la **misma versión de OpenCascade** que el servidor) + build123d 0.14.0 del `.venv`.
- Copia de `mech3d/` del 23 dic, 08:46. Diseños `docs/avion/tests/designs/<tipo>.json`, tamaño `def`.
- Chrome sin ventana en este PC (Ryzen 7 5800X), prioridad baja y con otros trabajos a la vez: los tiempos bailan ±20 % o más.

## Tiempos (segundos, piezas completas)
| | Servidor, 1 proceso | Navegador, 1 worker | Navegador, 2 workers* |
|---|---|---|---|
| Entrenador (23 piezas) | 97–108 | 141 | 68 |
| Biplano (46) | 109–112 | 145 | 115 |
| Reactor EDF (32) | 85 | 159 | 91 |
| Ala volante Zagi (14) | 34 | 40* | – |
| Hidroavión de flotadores (42) | 97 | 101* | – |
| Doble larguero `twin_boom` (34) | 56 | 58* | – |

\* Con las dos mejoras de abajo (sólo `_recut` cambia el entrenador; el ZIP STL ya va incluido). WebAssembly sale entre 1,0 y 1,9 veces lo que tarda el servidor con un núcleo.
- Arranque de los workers: 9–15 s cada vez, con los archivos ya en este PC.
- Reparto ideal calculado con los trabajos medidos: 3 workers ≈ 50 s, 4 ≈ 40 s. **No medido con 4 núcleos libres**; 4 workers se probaron atados a 2 hilos del procesador (66 / 97 / 90 s, con STL y STEP).
- En un portátil el doble de lento: cuenta aproximada, no medida, ~5 min con un worker y ~2,5–4 con dos.

## Memoria (proceso de la pestaña)
| Workers | Recién arrancados | Pico construyendo |
|---|---|---|
| 1 | 1,2–1,3 GB | 2,0–2,2 GB |
| 2 | 1,9–2,1 GB | 2,5–2,9 GB |
| 4 | 2,9–3,5 GB | 4,6–5,0 GB |

- Sólo importar OCP lleva la memoria de Python de 36 a 256 MB; el resto es el programa compilado (152 MB abierto). Una pieza difícil sube el montón a 1 GB y no baja.
- Al cerrar los workers se devuelve todo (2,07 GB → 0,26 GB): cerrarlos al terminar.

## Descarga
| | MB |
|---|---|
| Pyodide + numpy (ya los baja el motor de foamboard) | 9,2 |
| OCP (`files.pythonhosted.org`, permite pedirlo desde otra web) | 22,7 |
| build123d + anytree (de nuestro servidor) | 0,6 |
| `mech3d` y datos (el foamboard ya baja casi todo) | 0,9 |
| **Total la primera vez** | **33,4** |

scipy (14 MB), ezdxf, lib3mf, etc. **no hacen falta**. Recomprimir OCP con zstd lo dejaría en 14 MB, pero habría que alojarlo nosotros.

## ¿Salen iguales?
Los seis (entrenador, biplano, reactor, Zagi, flotadores y `twin_boom`): mismos números de pieza, nombres, avisos, extras y volúmenes (diferencia 0,0 a la décima de mm³ que da el JSON).
- Entrenador y Zagi: mallas con los mismos vértices; en algunas piezas cambia cómo se unen en triángulos.
- Los otros cuatro: entre 4 y 14 piezas curvas salen con unos pocos vértices más o menos o movidos. Las dos mallas se separan como mucho 0,09 mm (hasta 400 puntos por pieza) y su volumen un 0,07 %.
- Biplano y `twin_boom`: además cambia en 0,1 mm el `print_size` de tres piezas en total, y en 0,00004 una `print_matrix`.
- El servidor contra sí mismo (biplano) es idéntico: esas diferencias son del navegador. No comparar byte a byte.
- ZIP STL del entrenador: mismos 23 archivos, volumen ±0,007 %. Sus 23 STEP hechos en el navegador se abren en el PC, válidos y con el volumen de su STL.

## Qué hubo que adaptar
1. **Procesos**: `aircraft_build._run` se sustituye desde fuera. `_plan(d)` da los trabajos; cada worker hace `_work(d, clave, K, k)` y devuelve `pickle`; un worker junta todo con `build_json` / `export_zip`. No hay que editar el módulo.
2. **Hilos**: nada. Los módulos importan bien; el reparto con `forkserver` no se usa.
3. **Fuentes**: nada; el camino de los aviones no escribe texto en 3D.
4. **Librerías que no se usan**: un importador que las da vacías. Falta una sola función de scipy, `cKDTree(P).query_pairs(r)`, que build123d usa al cerrar un alambre: 10 líneas de numpy (comparar todos con todos, `d² ≤ r²`, pares `i < j`).
5. **CSP**: funciona con `'wasm-unsafe-eval'`, **sin** `unsafe-eval`. Añadir a `connect-src` la dirección exacta del wheel.
6. **Integridad**: `fetch(url, {integrity})` acepta el wheel bueno y rechaza una huella falsa (probado).
7. Sacar el `.so` del wheel con `DecompressionStream('deflate-raw')`, escribirlo con `FS.writeFile(…, {canOwn: true})` y borrarlo tras `import OCP`.

Varios workers **no** necesitan `SharedArrayBuffer` ni las cabeceras COOP/COEP: cada uno es independiente.

Archivo: `https://files.pythonhosted.org/packages/07/06/51b08d2894d03c1033d420455e88fcfe469ca2822e7471cc00feb9eb4855/cadquery_ocp_novtk_ocp_wasm-8.0.1.1.post202612122255-cp314-cp314-pyemscripten_2026_0_wasm32.whl`
Huella: `sha256-apNPRA50w6n+E1gDAtIz4lReQI4T6pbmpJRT6JRblcs=`

## Ideas baratas (sirven también al servidor)
1. **`aircraft._recut`: comprobar antes de volver a cortar.** Hoy repite entero el corte de cada asiento aunque ya esté hecho. Con `aircraft_body._probe(t, shape)` (lo que ya hace v3) sólo repite si queda material. Fuselaje del entrenador: 73 → 42 s de CPU, mismos volúmenes, áreas y tamaño de malla. Afecta a los diseños de siempre (no v3). La comprobación es por puntos: puede no ver un resto minúsculo, así que hay que pasar los tipos no v3 antes de aceptarla.
2. **ZIP en la misma pasada.** `export_zip` vuelve a construir el avión entero (114 s más en el entrenador, 2 workers). Llamar a `_export_files` al acabar cada trabajo, con la `print_matrix` recién calculada, cuesta 0,1–0,6 s por trabajo con STL (hasta 3,4 s con STEP) y el ZIP queda listo al instante.
3. **Orden de trabajos**: primero el fuselaje. Con el orden actual, un worker se quedó casi todo el fuselaje y dos workers tardaron 122 s. (Los 68 s de la tabla suman este cambio y el 1.)
4. *Descartada*: asientos con menos puntos (158 → ~84, tolerancia 0,01 mm). No ahorra de forma clara y cambia un poco las piezas.

## Pasos para activarlo
1. Aplicar las ideas 1 y 2 en `mech3d/` y pasar las pruebas de siempre. Ayudan aunque no se haga lo demás.
2. `cad_worker.js`: arranque como `engine_worker.js` + OCP + `libs.zip` (build123d, anytree, typing_extensions) + los módulos vacíos.
3. Coordinador enganchado con `planeEngine.add('cad', …)` para `/build` y `/export`: orden memoria → ya hecho → navegador → servidor. Fuselaje primero; cancelar = `terminate()`; cerrar los workers al acabar.
4. Cuántos workers: ninguno en móvil/tableta o con `deviceMemory` < 8; 1 si hay menos de 4 núcleos; 2 en el resto. No pasar de 2 sin medir más. Si el navegador no dice su memoria (Firefox, Safari), sólo si la persona lo elige.
5. Que se elija la primera vez: «Calcular en mi computadora (baja 23 MB, usa unos 3 GB de memoria)». Si un worker muere, pasar al servidor y recordarlo.
6. Ampliar la CSP y guardar el wheel en la caché del navegador (Cache API).
7. Comparar los 36 modelos por volumen y distancia entre mallas, no por bytes.

## Sin comprobar
- Firefox y Safari (el WebKit de pruebas no arranca aquí: le falta una librería del sistema), móviles, iPad y Windows.
- 30 de los 36 modelos. Puede haber otra función vacía que sí haga falta; saldría como error y pasaría al servidor.
- Diseños en tamaño máximo, donde la memoria puede subir más.
- Tiempo real con 3–4 núcleos libres y la descarga con una conexión lenta.
- El wheel lo mantiene una persona (yeicor), no OpenCascade ni build123d. build123d 0.15 pasa a `nanocct`, que ya publica su propio wheel de navegador (29,8 MB): al subir de versión habrá que repetir la comparación.
