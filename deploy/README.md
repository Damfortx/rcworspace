# Versión pública del Taller de aviones (sólo aviones)

| Qué | Orden |
|---|---|
| Rehacer los 36 aviones ya hechos (tras cambiar código) | `nice -n 15 .venv/bin/python deploy/precompute.py` |
| Construir la imagen | `deploy/build.sh` |
| Construir y probar (2 CPU / 2 GB) | `deploy/test.sh` |
| Lo mismo con otra medida | `deploy/test.sh --cpus 1 --memory 1g` |
| Una pieza suelta | `python3 docs/avion/tests/test_public.py cancel` (piezas al principio de ese archivo) |
| Tiempos · memoria tras 60 aviones · página en Chrome | `… test_public.py times` · `… memory=60` · `… --shots CARPETA page` |
| Verla en este PC | `docker run --rm -p 8141:8080 mech3d-public` → http://localhost:8141 |
| Juntar los módulos (lo hace `freeze.sh`) | `.venv/bin/python deploy/empaqueta.py` · `--check` sólo mira |
| Carpeta limpia para subir | `deploy/bundle.sh CARPETA_NUEVA` |

Si otro equipo añade un módulo de aviones, la construcción falla y dice qué línea añadir a `.dockerignore` (es una lista blanca); si añade una ruta, `test_public.py image` avisa y hay que ponerla en `ROUTES` de `app/public.py`. Si cambian las librerías del `.venv`: `deploy/lock.sh`.

## Aviones ya hechos (`deploy/ready/`)
Los 36 de la galería a su tamaño recomendado salen al instante y sin calcular nada: piezas 3D, ZIP, planos, alas, doblado, trazado, guía, PDF y servos, en los dos métodos, los dos idiomas y los dos papeles.
- **Si se tocó código de geometría, de planos, de servos, de la página o las tablas, la construcción de la imagen (y `freeze.sh`) falla y dice qué cambió.** Se arregla con una orden: `nice -n 15 .venv/bin/python deploy/precompute.py`. Rehace sólo lo afectado; `--procs 8` si nadie usa el PC; `--check` sólo mira. No cuentan los comentarios, los estilos ni los textos nuevos de la página que no puedan salir en un PDF o en un LÉEME.
- La balsa va igual: los 7 aviones que salen, con láser y con cúter (planchas, armado, SVG, prueba, plano y plantillas; el DXF se calcula). Unos 8 MB más. Tocar sólo `mech3d/balsa*.py` no rehace las piezas 3D ni los planos de foamboard.
- Las peticiones no se suponen: `precompute.py` abre la página en Chrome, elige cada avión como un visitante nuevo y apunta lo que pide. La clave es una huella del diseño (`key_of` en Python = `keyOf` en `ready.js`; `test_ready.py claves` las compara). Colores (salvo en el ZIP), nombre de las piezas y pasar por foamboard y volver no la cambian; **otra impresora, otro plástico, otro tamaño o cualquier medida, sí**: eso se calcula.
- `ready_pack.py` guarda lo de dentro del ZIP y del PDF sin comprimir y ordenado, y `ready.js` vuelve a armar el archivo en el navegador del visitante. En los STL, los mismos triángulos y vértices byte a byte (las normales se recalculan). Los archivos se sirven de `/r/<huella>` y el navegador los guarda para siempre.
- Las respuestas sin empaquetar quedan en `build/ready-cache/` (no se publica; se puede borrar, sólo cuesta volver a calcular).
- Medido (23 dic): 925 respuestas en 745 archivos, 105 MB (guías 37, ZIP 22, piezas 20, PDF 13, planos 8, resto 5). La imagen pasa de 222 a 327 MB comprimida y **la carpeta que se sube, de 5 a 108 MB: ojo con `railway up`**. Por visita: 1,2 MB de página la primera vez, y por avión 1,2 MB impreso (2,1 el mayor) o 0,9 MB en foamboard (1,3 el mayor). Rehacer todo: 55 min con 2 procesos.
- Pruebas: `.venv/bin/python docs/avion/tests/test_ready.py claves paquetes limpio viejo sobra pagina`. Para quitarlos en una prueba: `MECH3D_READY=0`.

## Publicar en Railway
1. `deploy/bundle.sh /ruta/nueva` y desplegar **esa carpeta** (lleva el Dockerfile en su raíz, que Railway detecta solo). No subir la raíz del repositorio: `.dockerignore` protege la imagen, pero no lo que se envía a Railway.
2. **Tamaño:** desde el 23 dic la carpeta pesa 108 MB (antes 5) por los aviones ya hechos. No está probado que `railway up` la acepte; si falla, publicar la imagen ya construida o desde GitHub, o quitar los PDF (50 MB).
   En el servicio: *Healthcheck path* `/healthz`, tiempo 120 s, reinicio *Always*, dominio público al puerto 8080 (o el `$PORT` que ponga Railway). `railway.json` lo trae escrito, pero Railway deja de leer esos archivos el 2027-01-01: comprobarlo en el panel.
3. Una sola réplica: la cola, los límites y las cachés viven en la memoria del proceso.
4. No necesita variables, volúmenes ni claves. Se ajusta a la CPU y memoria que vea en el contenedor; si no ve límites supone 2 CPU y 2 GB. Para usar más: `MECH3D_CAD_PROCS` (procesos por avión), `MECH3D_CAD_SLOTS` (aviones a la vez), `MECH3D_GROUP_MB` (memoria por avión), `MECH3D_QUICK`.

En Railway la dirección del visitante sale de `X-Real-IP` (se activa solo). En otro sitio detrás de un proxy: `MECH3D_TRUST_PROXY=1`.

## Medidas (Ryzen 7 5800X con el equipo muy cargado, 23 dic 2026)
| | 2 CPU / 2 GB | 1 CPU / 1 GB |
|---|---|---|
| Imagen | 847 MB (222 MB comprimida) | |
| Arranque hasta contestar | 5–6 s | 6 s |
| Memoria en reposo | 241–249 MB | 249 MB |
| Tras 60 aviones distintos | 320 MB (pico 1562 MB; 60 de 60 bien) | |
| Piezas 3D: entrenador · biplano · reactor | 56 · 93 · 83 s (102 · 171 · 150 s de CPU) | no caben (hace falta 0,7–1,5 GB por avión) |
| ZIP después de generar las piezas | 1–13 s | |
| Planos · doblado · trazado · PDF | 1–3 · 1–1,5 · 2–5 · 1–2 s | igual |

**Lo que conviene:** 2 GB es el mínimo para que se hagan todos los aviones; 1 GB sirve sólo para foamboard y aviones muy pequeños (el resto recibe un aviso claro). Railway cobra
la CPU por segundo usado, así que dar más CPU y 4 GB cuesta casi lo mismo por avión y espera menos: con 6 CPU / 4 GB y `MECH3D_CAD_SLOTS=1`, entrenador 33 s y reactor 35 s en este
mismo equipo cargado (con 6 CPU o más, sin esa variable, hace dos aviones a la vez con la mitad de procesos cada uno).

## Cómo está hecha
- `app/public.py`: proceso ligero (página, validación, cola, límites, caché de respuestas). `app/public_worker.py`: un proceso «madre» importa la geometría una vez y se copia para cada trabajo; llama a los mismos routers que la aplicación local. Cancelar o pasarse de tiempo o memoria = matar esa copia; el servidor no se entera.
- **El proceso «madre» no arranca hasta el primer cálculo** (5 s más ese primero) y se cierra tras 5 minutos sin uso: casi todo sale ya hecho o del navegador. Con él dormido el contenedor ocupa 54–65 MB en vez de 260–290. `MECH3D_EAGER=1` lo deja siempre arrancado; `MECH3D_REST_S`, los segundos de espera; `/healthz?deep=1` lo arranca y dice si está bien (lo usan `freeze.sh` y las pruebas).
- Construcciones 3D: 1 a la vez (2 con 6 CPU y 4 GB o más), 12 en cola, 170 s como mucho, 3 por visitante. Planos, doblado, trazado y servos van por otra cola.
- Los archivos de la página salen con la huella del conjunto en la dirección (`/s/<huella>/…`) y se guardan para siempre; `index.html` se revalida siempre. three.js va dentro de la imagen.
- `deploy/client.js` (sólo en la versión pública): sitio en la cola, cancelar de verdad, aviso de versión nueva. Pone `window.MECH3D_PUBLIC = true` por si otra parte de la página quiere saberlo.

## El paquete (`deploy/paquete/`)
Los 97 módulos y 18 hojas de estilo del taller, juntos y reducidos, con nombre por contenido (`/a/<huella>.<nombre>`). Publicar otra versión sólo hace bajar los trozos que cambiaron. Las fuentes no se tocan y la aplicación local no lo usa.
- `empaqueta.py` lo hace en este PC con `build/herramientas/esbuild` (0.28.2) y `build/herramientas/three` (el de la imagen); no baja nada y ninguno se publica. `freeze.sh` lo rehace siempre; `build.sh` y `bundle.sh` no: si está viejo, `check.py` para la construcción.
- `app/paquete.py` comprueba al arrancar que se hizo con estas mismas fuentes. Si no, avisa en el registro y sirve los archivos sueltos. **Salida de emergencia: `MECH3D_PACK=0`** en el servicio (o `MECH3D_PACK=0 deploy/freeze.sh`): la página de antes, tal cual.
- `carga.js` va dentro del HTML: baja con reintentos, enseña el avance, y si no llega, «Reintentar».
- Un `import()` con variable tiene que decir su archivo en una constante `'./x.js'` del mismo módulo; si no, `empaqueta.py` para.
- Pruebas: `docs/avion/tests/test_paquete.py`. Tiempos con red de teléfono: `docs/avion/tests/mide_carga.py`.

## Lo que gasta una visita (23 dic, contenedor de 4 CPU / 4 GB, PC muy cargado; `hoy` = versión 0e49d55f2a1c)
Primera visita, de abrir la página a llevarse todo. En foamboard: planos, PDF, guía, doblado y trazado. En impresora: ZIP y piezas.
| | CPU del servidor hoy → nueva | Tráfico del servidor | Descarga del visitante | Espera mayor |
|---|---|---|---|---|
| Entrenador sin tocar, impresora | 166 → 0,07 s | 2,4 → 1,4 MB | 2,4 → 1,4 MB | 75 → 1,4 s |
| Entrenador sin tocar, foamboard | 10 → 0,08 s | 2,3 → 1,9 MB | 2,3 → 1,8 MB | 3 → 1,5 s |
| Biplano cambiado, impresora (en su PC) | 142 → 0,09 s | 5,7 → 2,1 MB | 5,7 → 34 MB | **42 → 150–170 s** |
| Biplano cambiado, foamboard | 21 → 0,08 s | 3,4 → 1,7 MB | 3,3 → 10,8 MB | **8 → 18 s** |

En la segunda visita la versión nueva no pide nada al servidor (menos la página, sin bajarla) y no vuelve a calcular: lo lento queda en el disco del navegador. Despertar cuesta 2,9 s de CPU (antes 4,6).

## Cálculo en el navegador (`engine.js`)
Los planos de foamboard, el doblado, el trazado, la guía, las alas y los servos se calculan en el ordenador del visitante, y las piezas 3D también si puede y quiere (beta); Railway sólo queda de respaldo.
- `app/static/plane/engine.js` es el único sitio que decide: memoria (de la visita, y del disco del navegador para las piezas 3D) → ya hecho (`ready.js`) → navegador → navegador 3D (`engine_cad.js`) → servidor. Y `engine_worker.js` ejecuta el **mismo** Python con Pyodide 314.0.8 en un Web Worker. `app/browser.py` empaqueta las fuentes al arrancar (`/s/<huella>/plane/engine.zip`, 0,55 MB): no hay copias ni paso de construcción. Un módulo nuevo entra solo si su nombre empieza por `aircraft`, `foam`, `radio`, `picasim` o `i18n`; una ruta nueva hay que ponerla en `HERE` (`engine.js`) y su router en `APIS` (`browser.py`).
- Se descarga la primera vez que hace falta: 9,2 MB de jsDelivr y 0,55 MB nuestros; después sale de la caché del navegador. Cada archivo se comprueba con su huella SHA-256. La política de seguridad que abre jsDelivr y `wasm-unsafe-eval` es la del worker (`ENGINE_CSP` en `public.py`); la de la página no cambia.
- **Piezas 3D y ZIP** (`engine_cad.js`, `app/browser_cad.py`; estudio en `docs/avion/specs/motor_3d_navegador.md`): sólo si el avión no está entre los ya hechos, en Chrome o Edge de computadora con 8 GB o más, y la persona lo acepta (se pregunta una vez; «Que lo haga el servidor» vale para esa visita). El mismo `aircraft_build.py`, repartido en uno o dos workers con OpenCascade para WebAssembly (22,7 MB de PyPI, dirección y huella fijas en `engine_worker.js` y en `ENGINE_CSP`; build123d sale de nuestro `engine3d.zip`, 0,5 MB). Usan 2,5–3,2 GB y se cierran al acabar. El ZIP sale de la misma pasada. Si algo falla lo hace el servidor.
- Si se cambia la versión de build123d u OCP del `.venv`, cambiar también la de `OCP` en `engine_worker.js`: tienen que ser la misma.
- Pasa al servidor sin preguntar si el navegador es viejo, tiene menos de 2 GB, falla o tarda más de 20 s. (Con el motor aún bajándose, esos 20 s son para toda la visita: lo siguiente espera 6. Una descarga cortada, parada un minuto o con otra huella cierra el motor en el acto.) Si la pestaña muere sin memoria en mitad de un cálculo 3D queda una señal (`engine_cad_run`) y durante 3 días ese equipo usa el servidor. Tras dos fallos seguidos, el resto de la visita va al servidor (y si es por memoria o lentitud, 3 días).
- Cambiar de versión de Pyodide: `VERSION`, `FILES`, `PACKAGES` y `LOCK` en `engine_worker.js` y la dirección en `ENGINE_CSP`; repetir las pruebas.
- Pruebas: `?engine=local` (sin respaldo), `?engine=server`, `planeEngine.log`; `docs/avion/tests/test_engine.py` (Chrome; las piezas 3D, con `cad cad_cancelar cad_respaldo cad_muerta`) y `webkit_engine.py` (el motor de Safari).
