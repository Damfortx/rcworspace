# Publicar el Taller de aviones: inglés/español, simple y sólo Aviones (Railway)

Pedido del usuario (22 dic, 22:35): «pon la app en dos idiomas, español e inglés, por defecto inglés; despliégalo en Railway en el espacio donde tengo locomotive, dentro de hadassa, pero ahí sólo la opción de aviones, sólo eso; dale una buena pasada para que sea lo más usable posible, simple, fácil de usar; no quiero perder todas las opciones que tenemos, pero quiero que sea fácil; lo quiero compartir; al final pásame la url».

## 0. Reglas
- Otros equipos siguen editando la sección de aviones (alas, doblado, trazado, servos, v3). Hasta que terminen: **archivos nuevos**, ganchos mínimos con Edit tras releer, nada de reescribir ni restaurar archivos ajenos, no tocar sus puertos. Se hereda «Sub-ayudantes» de `foam_fold_spec.md`: hasta 4 a la vez, archivos separados.
- Puertos: 8141–8149 (servidores), 8151–8155 (sub-ayudantes). Nunca 8000, 8077, 8093, 8094, 8131–8136, 8181.
- **Sólo el orquestador despliega.** Los ayudantes no usan la CLI de Railway, no hacen `git push`, no publican nada. Pueden probar con Docker en este PC (contenedores propios, borrarlos al final; no tocar los de otros).
- Nada personal ni secreto en lo que se publica: ni nombre, correo, rutas locales, `.env`, claves, `projects/`, `docs/`.

## 1. Versión pública (`app/public.py`)
- Aplicación FastAPI aparte: `/` abre el taller de aviones; sólo las rutas de aviones; sin pestañas de otras secciones; sin guardas de red local ni claves. Lo que sólo tiene sentido en el PC (instalar o abrir PicaSim) no existe en el servidor: PicaSim queda **en pausa**: botón apagado «PicaSim · Coming soon» («Próximamente»), sin rutas de PicaSim en el servidor público.
- Sólo sirve los archivos estáticos que la página usa. `GET /healthz`. Puerto `$PORT`. Cabeceras de seguridad razonables, compresión, caché correcta con versión por contenido (al publicar, nadie se queda con archivos viejos ni mezclados).
- **Aguanta público**: tamaño máximo del cuerpo, validación (NaN, listas enormes, textos larguísimos), límites de tamaño del diseño, un número fijo de construcciones a la vez con cola y aviso «You are number 2 in line», tiempo máximo y cancelación de verdad, límite por visitante, caché de resultados en memoria con tope, memoria estable tras muchas construcciones. Un diseño malicioso no tumba el servicio. La lista de perfiles y los más usados van incluidos; la descarga de airfoiltools con identificador de perfil validado, tiempo límite y caché.
- Imagen Docker pequeña y reproducible (Python 3.11, versiones fijadas, usuario sin privilegios, `.dockerignore` estricto), pensada para 1–2 CPU y 2 GB o menos: medir memoria y tiempos con esos límites (`docker run --cpus 2 --memory 2g`) y ajustar trabajadores.
- Archivos: `app/public.py`, `deploy/Dockerfile`, `deploy/requirements.txt`, `railway.json` si hace falta, `.dockerignore`, `docs/avion/tests/test_public.py`.

## 2. Dos idiomas (inglés por defecto)
- Hay miles de textos en español repartidos en plantillas de JS, JSON, y en respuestas y documentos del servidor (avisos, pasos, LEEME, PDF, SVG, DXF, nombres de pieza). Otros equipos los están cambiando ahora: la traducción va como **capa aparte**, sin tocar cientos de líneas ajenas:
  - `app/static/plane/i18n.js`: idioma (`en` por defecto; `?lang=`, selector visible 🌐 EN / ES, recordado), carga el diccionario y traduce lo que aparece en pantalla (texto, `title`, `placeholder`, `aria-label`, SVG, avisos, opciones, etiquetas 3D) antes de que se vea en español, sin parpadeos ni bajar los cuadros por segundo. Frases exactas y patrones con huecos para números y nombres. El español original no se toca.
  - `mech3d/i18n.py`: mismo diccionario para lo que sale del servidor como archivo (PDF, LEEME, SVG, DXF, ZIP, nombres), por parámetro `lang`. Los datos internos (ids, títulos que otros módulos leen, como los de `foldblocks.js`) siguen en español: se traduce al mostrar o al exportar.
  - `app/static/plane/data/i18n/en.json` (por zonas si conviene).
- Inglés natural de aeromodelismo (RC plane builder), corto y para principiantes: dihedral, spar, former, control horn, pushrod, leading edge, KFm, foam board, «hot glue», no traducción literal. Unidades: mm y cm, con pulgadas a elección donde ya existan; números con punto en inglés y coma en español.
- **Prueba de cobertura** repetible (`docs/avion/tests/test_i18n.py`): recorre la página (todos los pasos, menús, diálogos, tipos de avión, foamboard, doblado, por partes, trazado, alas, servos, PicaSim, avisos y errores) y los documentos, y lista todo lo que siga en español. Se corre otra vez al final, cuando los demás terminen. Meta: 0 textos sin traducir.

## 3. Simple sin perder opciones (diseño ahora; se aplica cuando los equipos terminen)
- Primera vez: tres decisiones y listo. **1 Elige avión → 2 Tamaño → 3 ¿Impresora 3D o foamboard?** → «Tu avión está listo»: verlo, armarlo, descargarlo. Con lo recomendado ya puesto.
- **Modo Simple** (por defecto) y **Todas las opciones**, un interruptor siempre a la vista. Nada se borra: lo avanzado queda a un clic, y al volver a Simple no se pierde lo cambiado.
- En cada pantalla, una acción principal clara, palabras corrientes, pocas cosas a la vez (el usuario: «es difícil con tanta cosa»), ayuda corta al lado de lo raro, deshacer siempre. Los avisos dicen qué hacer y traen su botón.
- Compartir: «Share» copia un enlace que abre el mismo avión (el diseño va en el enlace; no se guarda nada en el servidor).
- Funciona en PC y tableta; en móvil, al menos ver, elegir, compartir y seguir el armado.
- Carga rápida: medir y bajar el tiempo hasta poder usarla.

## Cambio del usuario (22 dic, 23:50)
PicaSim: sólo «Coming soon / Próximamente». No traducir, revisar ni probar su diálogo o su exportación; no publicar sus rutas. No gastar esfuerzo ahí.

## Plazo y alcance de la PRIMERA versión (usuario, 23 dic, 00:05)
- **Publicada antes de las 08:00 del 23 dic.** «Entre más personas lo prueben, mejor»: primera versión y luego actualizaciones en la misma URL. Trabajar con ayudantes en paralelo.
- Entra en la primera: elegir avión, simple y todas las opciones, impresión 3D, foamboard con «Trazar», «Armar», «Por partes», servos, EN/ES, compartir, sugerencias y donaciones. Lo que no esté firme lleva «beta». PicaSim, «Coming soon».
- No puede salir con: mandos trabados en foamboard, piezas que no encajan sin avisar, errores en consola en el camino normal, textos en español en modo inglés del camino normal.

## Sugerencias y donaciones (hecho por el orquestador)
`app/community.py` (guardar y leer, sin IP; `python -m app.community` las muestra), `app/static/plane/community.js` (botones y diálogo, con sus dos idiomas: la capa de traducción no debe tocar lo que lleve `data-no-i18n`), prueba `docs/avion/tests/test_community.py`. Para conectarlo en `app/public.py`: rutas `GET /api/plane/community` y `POST /api/plane/feedback` (cuerpo ≤ 60 KB, sin pasar por la cola de construcciones, visitante de verdad detrás del proxy), `window.M3D_COMMUNITY = {feedback, donate}` en la página antes de `community.js`, y `MECH3D_DATA` apuntando al volumen. Donaciones: `MECH3D_DONATE_URL` (https); sin enlace, no se enseña el botón. En la versión local no aparecen.

## Comprobado en Railway (23 dic, 04:20)
El servicio `rc-plane-workshop` ya construye, arranca y pasa `/healthz` allí: 2 CPU y 7,6 GB (→ 1 construcción a la vez, 2 procesos). Sin dominio todavía. Para la candidata:
- **Sugerencias en un volumen montado en `/data`** (`MECH3D_DATA=/data`): Railway monta los volúmenes como root y la imagen corre con el usuario 10001. Arrancar como root sólo lo justo para dejar `/data` escribible y bajar enseguida a 10001 (por ejemplo `setpriv`, sin paquetes nuevos), o decir cómo si hay algo mejor. Sin volumen, tiene que funcionar igual y avisar en el registro de que las sugerencias se pierden al reiniciar.
- Generar las piezas de los modelos de la galería tarda 1–2 min en 2 CPU. Si da tiempo (si no, primera actualización): guardar en la imagen los resultados ya hechos de los 36 modelos a su tamaño recomendado, para que salgan al instante.

## Pendientes para la candidata (orquestador, 23 dic, 04:46), en orden
1. **`mech3d/i18n.py`, `Engine.tr` es lentísimo con textos largos sin entrada**: la guía en inglés del entrenador tardó 56 s de CPU contra 4,5 s en español (un aviso de 854 caracteres, 18 s él solo). El inglés es el idioma por defecto: arreglar el algoritmo (tope por texto, partir en frases, memoria) y medir. Lo mismo en `i18n.js`.
2. Modo Simple: **no esconder «🔤 Letras»** del taller de doblado (lo pidió el usuario).
3. Sugerencias: rutas y volumen (ver arriba). Donaciones: sin enlace todavía, el botón no aparece.
4. Tiempo hasta que se ve el avión en 3D, en un PC normal con gráfica: medir y bajar lo que se pueda; mientras carga, algo que mirar.
5. Los mandos del foamboard ya se mueven (`test_foam_mandos.py`), y el roce del entrenador impreso se arregla con `print.fit = 2` en diseños nuevos: comprobar que el enlace de compartir y guardar conservan ese campo y `foam.wing_tech`.
6. Servos en foamboard para reactores y hélice trasera: si la corrección no está al cerrar, «beta» en esos modelos.

## Más pendientes para la candidata (04:58): los cuatro arreglos del diseñador, ya probados
Los cambios exactos están en `simple_ui.md` §7 y el código en `specs/mock/arreglo_resize.js` y `arreglo_plancha.js`. Mirar antes si el equipo del modo simple ya los aplicó.
1. En Simple, el clic derecho no debe abrir el menú de más de 20 acciones (`ctxmenu.js`).
2. Tras cambiar el tamaño, el primer Deshacer no hace nada, y un ala editada a mano no escala sus cuerdas (`plane.js` + `resize()`).
3. Elegir otra plancha dentro de «Trazar» deja en el panel el tamaño y el número de planchas de antes.
4. Cerrar la primera galería con ✕ deja un avión sin tipo: sin lista de compra ni tamaños recomendados.
Además: en «Todas las opciones», cambiar la envergadura no redimensiona el larguero (entrenador de 1,0 a 1,2 m sigue con tubo de 6 mm cuando toca 8): `sizing.js`, si da tiempo; y la barra de arriba en inglés a 1280 px no debe pasar a dos filas.
