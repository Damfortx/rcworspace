# Modo Simple del Taller de aviones: diseño para aplicar

> **Estado (23 dic, 05:00).** Otro equipo ya pasó el prototipo a `app/static/plane/` y lo mejoró; su prueba es `tests/test_simple_ui.py`. Lo que manda es lo aplicado. **Quedan cuatro arreglos por aplicar: sección 7.** `mock/` se conserva como referencia y `serve_mock.py` ya sólo avisa.

Desarrolla la sección 3 de `publicar_spec.md`. Hay un **prototipo que funciona sobre la página real**, sin tocar el proyecto, en `docs/avion/specs/mock/`:

| Archivo | Qué es | Destino al aplicar |
|---|---|---|
| `simple.js` | panel de tres pasos, primera vez, interruptor, compartir | `app/static/plane/simple.js` |
| `simple.css` | qué se esconde y cómo se ve; todo cuelga de `html.simple` | `app/static/plane/simple.css` |
| `share.js` | enlace `#p=` y limpieza de lo que llega de fuera | `app/static/plane/share.js` |
| `simple.en.json` | textos español → inglés | se junta con `data/i18n/en.json` |
| `serve_mock.py` | servía la página de siempre con lo anterior añadido | se queda aquí |
| `arreglo_resize.js`, `arreglo_plancha.js` | código de la sección 7 | `simple.js` |

Idea: **esconder y pulsar, no rehacer**. Simple no calcula ni dibuja aviones: usa `window.plane` y aprieta los botones que ya existen. «Todas las opciones» es quitar una clase, así que no se pierde nada.

---
## 1. Lo que pasa hoy (página real, Chrome sin ventana, 22–23 dic)

«Controles» = botones, campos y desplegables que se ven a la vez. «Pequeños» = menos de 32 px de lado.

| Momento | Pantalla | Controles | Palabras | Pequeños |
|---|---|---|---|---|
| Galería, primera visita | 1280×720 | 25 | 255 | 12 |
| Taller tras elegir avión | 1280×720 | 88 | 265 | 62 |
| Paso «Imprimir» | 1280×720 | 73 | 249 | 54 |
| Recién pasado a foamboard | 1366×768 | 83 | 332 | 57 |
| Paso «Planos» | 1366×768 | 72 | 377 | 50 |
| Taller, constructor experto | 1920×1080 | 108 | 389 | 74 |
| Armar paso a paso / Por partes | 1366×768 | 20 / 17 | 47 / 121 | 0 |
| Trazar, elegir plancha | 1366×768 | 18 | 210 | 0 |

**A. Nunca hizo un avión y tiene impresora.** La galería se entiende. Se pierde justo después: de 25 controles pasa a 88, y el paso 1 le habla de planta, diedro, quiebro, cuerda, flecha, perfil Clark Y, curvatura y flaperones.
- Llega al ZIP con 2 clics («Usar este avión», «Export ZIP»), pero nadie le pregunta por su impresora: se supone cama de 220 y LW-PLA. La cama está en el paso 5 y el plástico en el 6.
- A 1280 px, en inglés, el botón de exportar cae a una segunda línea.
- Ve cuatro pesos: 496 g en la galería, 536 g estimados, 551 g en las piezas reales y 740 g en vuelo.

**B. Padre o madre con foamboard este fin de semana.** 3 clics hasta foamboard, y entonces hay seis caminos a la vez: «Mark out on the sheet», «Build step by step», «PDF plans», «PDF», «Print templates» y «2D plans». Además el paso «Method» y los pasos 1–3 que no necesita.
- Las pantallas de **trazar** y **por partes** ya son sencillas. El problema es llegar a ellas y saber en qué orden van.
- El tamaño de plancha se pregunta en dos sitios (paso «Método» y «Trazar»).

**C. Constructor con experiencia.** Lo tiene todo y le sirve: clic derecho con más de 20 acciones, editores arrastrables, siete vistas. Sólo tropieza con nombres repetidos en inglés: «Cut» es a la vez cortar, la vista de sección y el paso. **No hay que cambiarle nada**: se le deja entera en «Todas las opciones», y se recuerda.

**Teléfono (390×844), página actual: no se puede usar.** La vista 3D mide **0 px de ancho** (paneles de 240 + 240 px) y la página se desborda a 481 px. En 1024×768 cabe, con 93 controles y 464 px para el avión.

---
## 2. Cómo queda

### 2.1 Primera visita: tres decisiones, dos clics
1. **Avión.** La galería de siempre, abierta en «Aprender» (5 aviones, no 36), con «1 / 3». Se esconden envergadura, electrónica, carga alar e impresora. Buscador y categorías siguen.
2. **Tamaño** y 3. **¿Cómo lo vas a hacer?** en una sola ventana. El tamaño recomendado ya está marcado (Pequeño = 0,8 × y Grande = 1,25 × el del tipo, dentro de sus límites). Pulsar «Impresora 3D» o «Foamboard» termina.

Cerrar la galería con ✕ sigue con el avión que haya; cerrar la ventana con Esc entra al taller. No vuelve a salir.

### 2.2 La pantalla
Arriba: nombre, Guardar/Abrir, Compartir, deshacer, rehacer, idioma y el interruptor **Simple | All options**. A la izquierda, un panel con tres pasos y **un botón grande siempre visible**. En el avión sólo tres botones: Ver por dentro, Separar piezas, Encuadrar.

| Paso | Impresora 3D | Foamboard |
|---|---|---|
| **1 Tu avión** | avión y «Elegir otro» · tamaño · cómo se hace · «Cambiar partes y colores» · aviso con su botón | igual |
| botón | Siguiente: hacerlo | igual |
| **2 Hacerlo** | tu impresora (4 medidas u otra) · plástico · cuántas piezas y gramos · si no caben, «Partirlas» · ver las piezas terminadas | tu plancha · grosor · cuántas planchas y «Verlas» · con regla o imprimiendo plantillas |
| botón | Descargar piezas (ZIP) | Empezar a dibujar, o Descargar plantillas (PDF) |
| **3 Armarlo** | qué comprar · poner los servos y probar · dónde se equilibra | lo mismo, más la guía en PDF |
| botón | Ver cómo van las piezas | Armar parte por parte (abre directo «¿Qué armamos?») |

Reglas:
- Sin arrastrar piezas, sin menú de botón derecho y sin teclas 1–6 ni C: arrastrar siempre gira el avión. Ctrl+Z, Ctrl+Y, Ctrl+S, F y Esc siguen.
- Medidas en cm, con pulgadas al lado en inglés: «100 cm (39 in)».
- El punto de equilibrio (marca verde) sólo sale en el paso 3.
- Los avisos dicen qué pasa y traen su botón. Si uno no se arregla solo, el botón abre «Todas las opciones».
- Hoja y plancha según el idioma del navegador: EE. UU., Canadá, Colombia y México, hoja Carta y plancha de 20×30 in; el resto, A4 y 50×70 cm. Se decide una vez y luego manda la persona.

### 2.3 El interruptor
- Siempre visible, en los dos modos y en todas las pantallas. Se recuerda (`mech3d.plane.ui`); `?ui=full` y `?ui=simple` lo fuerzan.
- Es el **mismo diseño**: no se convierte ni se recalcula. Si hay medidas a mano, Simple dice «Tiene medidas puestas a mano. Se conservan.»
- Al pasar a «Todas» se abre el paso que corresponde: 1 → Alas, 2 y 3 → Imprimir o Planos.
- **Cambiar el tamaño en Simple.** `plane.set('wing.span', v)` recalcula lo automático, pero no los largueros ni el nombre: un entrenador llevado de 1,0 a 1,2 m se quedaba con tubo de 6 mm cuando le toca de 8. Y con el ala puesta a mano, las cuerdas se quedan fijas. Lo resuelve `resize()` (versión buena en la sección 7). **Los largueros fallan igual hoy en el paso «Alas»**: conviene meterlos en el grupo automático `wing` de `sizing.js`.

### 2.4 Compartir
`https://…/#p=1.<base64url(deflate-raw(JSON del diseño))>`; `#p=0.` si el navegador no comprime.
- Va detrás de `#`: el navegador no lo manda al servidor, no queda en registros y no se guarda nada.
- Tamaño medido en los 36 diseños de muestra: entre 1.092 y 1.658 caracteres.
- Un diseño ajeno **no pisa el tuyo**: se guarda aparte (`mech3d.plane.before_link`) y sale «Estás viendo un avión compartido» con «Volver al mío» y «Quedarme con este». La dirección se limpia al abrir, para que recargar no borre cambios.
- En teléfono se usa el menú de compartir del sistema. Si no se puede copiar, sale el enlace para copiarlo a mano.
- **Seguridad:** la página mete muchos datos del diseño en el HTML. En la prueba no se logró ejecutar código ni con un diseño sin limpiar, pero son miles de plantillas y no se revisaron todas: por precaución, `cleanDesign()` deja sólo números finitos, sí/no, null y textos cortos sin `< > " ' & \` ni acento grave, con topes de tamaño y profundidad. Debe usarse también en «Abrir un archivo .json».

### 2.5 Vacío, cargando, error

| Caso | Qué se ve |
|---|---|
| Cargando la página | «Cargando el taller…» en el centro (`#s-boot`, en el HTML: no espera a ningún módulo). A los 45 s pide recargar |
| Sin 3D en el navegador | qué navegador usar |
| Falla `simple.js` u otro módulo | se quita `html.simple` y queda la página completa, nunca una vacía |
| Contando planchas | «Calculando las planchas…» y luego el número; si falla, el motivo y «Reintentar» |
| Generando piezas o ZIP | la tarjeta de siempre con segundos y «Cancelar»; en público, además, el turno de `deploy/client.js` |
| No caben piezas | cuántas y «Partirlas» |
| Avión sin tipo (archivo viejo) | tamaño de 60 a 200 cm y «Elige un avión de la lista para ver qué motor y batería lleva» |
| Cierra la galería con ✕ la primera vez | se queda con el entrenador completo, con su tipo (arreglo 4) |
| Ala volante | «Cambiar partes y colores» abre la galería: no tiene cola ni fuselaje que cambiar |
| Enlace cortado | «Ese enlace está incompleto. Pide que te lo manden otra vez.» y sigue tu avión |
| Nada que deshacer | botón apagado |

### 2.6 Tableta y teléfono
- **Más de 820 px:** panel a la izquierda (320–390 px) y avión al lado.
- **820 px o menos:** avión arriba (40 % del alto), panel abajo y el botón grande fijo al pie.
- **620 px o menos:** el menú pasa a ☰, se esconden nombre y rehacer; la galería ocupa toda la pantalla, sin buscador ni 3D.
- Botones de al menos 44 px en el panel y 40 en la barra; en teléfono, los de idioma miden 34 de ancho.
- «Todas las opciones» en teléfono sigue sin caber, como hoy. Se puede entrar y volver; no se rediseña en esta entrega.

---
## 3. Inventario: dónde queda cada función
**S** = a la vista en Simple. **T** = en «Todas las opciones», en su sitio de hoy. Nada se borra.

| Función | Simple | Todas |
|---|---|---|
| **Barra** | | |
| Nombre, deshacer, rehacer, idioma | S | T |
| Guardar en el navegador, descargar y abrir `.json`, mis diseños, avión nuevo, plantillas sencillas | S (menú) | T |
| Compartir · interruptor (nuevos) | S | T |
| Impresora 3D / Foamboard | S, paso 1 | T |
| Elegir avión: 36 tipos, 7 categorías, buscador | S, «Elegir otro» | T |
| Galería: envergadura exacta, electrónica, datos, mi impresora | — (tamaño y compra están en los pasos 1 y 3) | T |
| Partes (alas, forma, fuselaje, cola, motor, tren, cabina, pintura) | S, «Cambiar partes y colores» | T |
| Exportar ZIP / Planos PDF | S, botón del paso 2 | T |
| PicaSim («Próximamente», en pausa) | — | T |
| **Alas** | | |
| Envergadura | S, «Tamaño» | T |
| Qué hacer al cambiar la envergadura; cuerdas, flecha, diedro, torsión, incidencia, posición, planta arrastrable, quiebros, puntas | — | T |
| Perfil y perfil de punta (buscador, recomendados, comparar) | — | T |
| Alerón, flap, flaperón, spoiler y hueco de servo | — | T |
| Tipo de refuerzo, piel, costillas, largueros | — | T |
| Segunda y tercera ala, canard, tándem, montantes | S en «Partes» (elegir) | T (medidas) |
| Convertir en ala volante y volver | S eligiendo otro avión | T |
| **Cola, fuselaje, motor, tren** | | |
| Tipo de cola, fuselaje, cabina, motor, carenado, tren | S en «Partes» | T |
| Todas sus medidas, timones, tapa, tubos, soporte, secciones del fuselaje | — | T |
| Pintura: esquemas, paletas, tres colores | S en «Partes» | T |
| Qué comprar | S, paso 3 | T |
| **Ala volante**: cápsula, derivas, elevones, torsión automática, margen | — | T |
| **Cortes e imprimir** | | |
| Tamaño de la impresora | S, paso 2 | T |
| Corte automático | S, «Partirlas» si no caben | T |
| Cortar con clic, lista de cortes, borrar cortes, juntas y holguras | — | T |
| PLA, LW-PLA, PETG | S | T |
| Generar piezas reales y verlas | S, paso 2 | T |
| Lista de piezas con medidas; formato STL, STEP o ambos | — (Simple baja el formato elegido la última vez; STL al principio) | T |
| **Foamboard** | | |
| Tamaño y grosor de plancha, papel del PDF | S, paso 2 | T |
| Técnica del ala, larguero, fuselaje, material, solape | — (la recomendada) | T |
| Trazar en la plancha, entero | S, botón del paso 2 | T |
| Armar: por partes, todo el avión, pieza por pieza, paso a paso, pegamento | S, botón del paso 3 | T |
| Armar: separar, letras, guía dentro del visor | — (la guía está en el paso 3) | T |
| Ver las planchas | S, «Verlas» | T (leyenda, zoom de pieza, mosaico) |
| Plantillas en PDF; guía de armado en PDF | S | T |
| SVG y DXF, resumen de materiales, lista de piezas | — | T |
| **Servos**: colocar, conectar, probar, radio, compras | S, paso 3: los pone solos y abre «Probar»; las tres pestañas quedan ahí | T |
| **Vista** | | |
| Girar, acercar, encuadrar, ver por dentro, separar | S | T |
| Iso, arriba, lado, frente, marcas, hélices, deslizador de separación, ampliar, acabado | — | T |
| Rayos X, refuerzos, juntas, corte, capas, cama, leyenda | — (rayos X = «Ver por dentro») | T |
| Mover piezas, tarjeta de pieza, medidas, ver sola, ocultar | — | T |
| Clic derecho: agregar, cambiar, ver | — | T |
| **Datos** | | |
| Centro de gravedad y lastre | S, paso 3, en palabras | T |
| Avisos con «Arreglar» | S, el más importante, paso 1 | T (todos) |
| Montaje, equilibrio, datos de vuelo, glosario, cálculos, automático o manual | — | T |
| Paneles flotantes, plegar, ancho, atajos de teclado | — | T |

---
## 4. Cambios por archivo
Ya aplicado, salvo la sección 7. Queda como referencia de qué se tocó y por qué.

1. **Copiar** `simple.js`, `simple.css` y `share.js` a `app/static/plane/`.
2. **`index.html`**, cuatro inserciones:
   - tras `<meta charset>`, el `<script>` en línea de `HEAD` en `serve_mock.py` (decide el modo antes de pintar y vuelve a la página completa si falla un módulo). `public.py` ya calcula la huella de los scripts en línea para la política de seguridad;
   - `<link rel="stylesheet" href="/static/plane/simple.css?v=1">`, el último de los estilos;
   - antes de `<header id="bar">`: `<div id="s-boot" role="status">Cargando el taller…</div>`;
   - el último script: `<script type="module" src="/static/plane/simple.js?v=1"></script>`.
3. **`partTools.js`**, una condición en `pointerdown`: `e.shiftKey ||` → `e.shiftKey || document.documentElement.classList.contains('simple') ||`.
4. **`plane.js`**, en `openJsonFile`: importar `cleanDesign` de `./share.js` y usar `replaceDesign(cleanDesign(d), …)`.
5. **`data/i18n/en.json`**: añadir las entradas de `simple.en.json` (o cargar un segundo archivo en la lista `['en']` de `i18n.js`). Mandan las de Simple si se repite una clave.
6. **`public.py`**: nada; toma los archivos de la carpeta y reescribe `/static/plane/`.
7. Recomendado aparte: largueros automáticos en `sizing.js` (2.3).

De qué depende `simple.js`, para no romperlo: `window.plane` (`design set load undo stats warnings balance calcs chooseType live method foamPlans foamDownload plansView build real explode viewMode cutMode stepId view autoCuts gallery parts radio fold trace _view`) y los ids `#bar #b-undo #left #view #gal #stats #b-export-top #v-marks #foam-inside #toasts`.

---
## 5. Palabras
Tabla completa en `simple.en.json`. Las que hay que usar igual en toda la página:

| Español | Inglés | No usar |
|---|---|---|
| foamboard | foam board | foamboard |
| plancha | sheet | board |
| avión | plane en Simple; airplane vale en el resto | aircraft |
| punta a punta | wing tip to wing tip | wingspan, en Simple |
| por detrás del borde delantero | behind the front edge | aft of the leading edge, en Simple |
| hacerlo / armarlo | make it / build it | manufacture, assemble |
| Partirlas | Cut to fit | split |

El botón se llama **«Sencillo»** en español, no «Simple»: esa palabra ya existe en los pasadores (Simple, Doble, Triple) y ahí es «Single».

Para el equipo de idiomas, visto en las capturas de esta noche (algunas ya estaban corregidas en las últimas, como el nombre del avión):
- «Cut» se repite: la vista «Corte» debería ser **Section**, y «Ampliar» (pantalla completa) no es «Zoom in» sino **Expand**.
- El nombre del avión sale en español («Entrenador 1 m») en la barra, en el panel y en la ventana de tamaño.
- Orden de palabras: «right Wing 1», «left Wing of the side», «Wing half right».
- Mezclas: «Sigue with éstas», «Otras formas of hacerla (5)», «Peso estimado of the structure of foam». Sin traducir: «Usan las partes que ya hiciste», «Despiezar», «Descargar PDF para imprimir (A4)», «parecido», «Oficio».

---
## 6. Resultado medido
Chrome sin ventana, visitante nuevo. Escritorio (1280×720 y 1366×768) sobre el prototipo; teléfono, tableta y español sobre lo ya aplicado.

| Pantalla | Antes: controles / palabras / pequeños | Simple |
|---|---|---|
| Galería, primera visita | 25 / 255 / 12 | 16 / 134 / 1 |
| Tamaño y forma de hacerlo | — | 6 / 68 / 0 |
| Tras elegir avión | 88 / 265 / 62 | 21 / 77 / 0 |
| Imprimir | 73 / 249 / 54 | 22 / 74 / 0 |
| Foamboard, planos | 72 / 377 / 50 | 24 / 85 / 0 |
| Armarlo | — | 17–19 / 126–132 / 0–1 |
| Teléfono 390×844 tras elegir | 73 / 263 / 49, avión de 0 px | 18 / 61 / 0, avión visible |

- **Clics desde la primera pantalla:** avión listo, 2. ZIP, 4, viendo antes impresora y plástico. Empezar a dibujar en foamboard, 4. Armar parte por parte, 5. (La descarga del ZIP desde Simple no se pulsó en estas pruebas: usa el mismo botón de siempre.)
- **Teléfono y tabletas (390, 768 y 1024 px):** sin desborde horizontal; botón principal siempre a la vista. Menos de 40 px de ancho: idioma (34), compartir (37) y menú (39).
- **Ir y volver 10 veces entre modos**, con diedro, redondez, pared y un corte puestos a mano: diseño idéntico las 10.
- **Compartir:** caza con servos (2.261 caracteres), triplano (1.824) y ala volante (1.251) vuelven idénticos. Enlace malicioso, cortado, basura y vacío: no se ejecuta nada y la página sigue. Bomba de 500 kB en 697 caracteres: rechazada.
- **Teclas 1–6 y C:** no hacen nada en Simple. **Servos:** 4 colocados solos y abre «Probar».
- Sin errores de consola en los recorridos normales.

**Sin comprobar:** personas de verdad (los tres perfiles los hice yo), pantalla táctil real, Safari y Firefox, lector de pantalla y tiempos de carga (la máquina estuvo a carga 60–105 y los números no valen).

---
## 7. Pendiente de aplicar sobre lo que ya hay
Encontrado al probar **la versión aplicada** y arreglado al vuelo en un servidor propio (el proyecto no se tocó). Con los cuatro puestos, las pruebas de la derecha pasan.

| # | Fallo | Arreglo | Comprobado |
|---|---|---|---|
| 1 | **El clic derecho abre el menú de más de 20 acciones también en Simple.** `ctxmenu.js` lo abre al soltar el botón, no con el evento `contextmenu`, que es lo que Simple corta. Con el menú abierto, la tecla C pasa a la vista de sección y medio avión desaparece | `ctxmenu.js`, en el `pointerup`: `if (root.classList.contains('cutting')) return;` → `if (root.classList.contains('cutting') \|\| document.documentElement.classList.contains('simple')) return;` | impreso y foamboard: sin menú |
| 2 | **Tras cambiar el tamaño, el primer «deshacer» no hace nada**, y con el ala a mano las cuerdas no encogen (al llegar a 60 cm sale rechoncha, y «Usar un tamaño que quepa» no lo consigue) | `plane.js`, objeto `window.plane`: tras `design: () => clone(design),` añadir `live: () => design,`. En `simple.js`, cambiar `resize()` por `mock/arreglo_resize.js` | entrenador 1→1,2 m y biplano 1→0,8 m quedan igual que el tipo recién calculado; ala a mano 1→0,7 m, cuerda 196→137; siempre un solo deshacer |
| 3 | **«Trazar» guarda su propia plancha.** Si allí eliges 70×100, el panel sigue diciendo 51×76 y otro número de planchas | `simple.js`: antes de «compartir», `mock/arreglo_plancha.js`; y `else if (a === 'trace') P.trace.open();` → `else if (a === 'trace') { const f = D().foam; await P.trace.setup({ sheet: f.sheet.map(Math.round), thickness: +f.thickness }); P.trace.open(); }` | panel en 70×100 y de 3 a 2 planchas |
| 4 | **Cerrar la galería con ✕ la primera vez** deja un entrenador sin tipo: sin «Qué comprar» ni tamaños recomendados | `simple.js`, en el `close` de la galería: `step2();` → `{ if (!type()) P.chooseType('trainer'); step2(); }` | tipo `trainer`, 1 m |

Los más urgentes son el 1 y el 2: los encuentra cualquiera que toque el botón derecho o mueva el tamaño y quiera volver.

---
## 8. Cómo saber que está bien
Para `tests/test_simple_ui.py`, a 1280×720 salvo que se diga:
1. Primera visita: 2 clics hasta el avión listo, 4 hasta que baja el ZIP, 4 hasta «Trazar», 5 hasta «¿Qué armamos?».
2. Controles visibles: galería ≤ 16, ventana de tamaño ≤ 6, cada paso ≤ 26. Un solo botón principal por pantalla.
3. En los pasos 1 y 2 no aparece: chord, dihedral, sweep, airfoil, camber, spar, CG, MAC, AR, planform.
4. A 390×844, 768×1024 y 1024×768: `scrollWidth` = ancho de ventana, avión de al menos 300×250 px, botón principal a la vista sin desplazar.
5. Botones del panel de 44 px de alto; barra, 40 (en teléfono, ancho ≥ 34).
6. 10 idas y vueltas entre modos con cambios a mano: JSON idéntico.
7. Cambiar el tamaño: largueros y peso iguales a los de `gallery.model(tipo, v)`, y **un** deshacer devuelve todo.
8. Clic derecho, teclas 1–6 y C, y arrastrar una pieza: ni menú, ni corte, ni pieza movida, en impreso y en foamboard.
9. Los 36 tipos ida y vuelta por el enlace: JSON idéntico y menos de 4.000 caracteres. Enlace malicioso, cortado, vacío y bomba: nada se ejecuta y tu avión sigue.
10. Impresora de 18 cm: o caben todas, o el aviso trae un botón que lo resuelve.
11. Con `simple.js` dando 404: se ve la página completa.
12. Cada fila **T** del inventario se alcanza en «Todas las opciones», y las **S** en Simple.
13. En inglés, `i18n.misses()` vacío tras recorrer los tres pasos en impreso y foamboard; en español, igual de completo.
14. Con personas: tres que no conozcan la página, sin ayuda. Que cada una llegue a su descarga o a empezar a dibujar en menos de 3 minutos, y anotar dónde se paran.
