# «📏 Trazar en la plancha»: hacer el avión SIN imprimir planos

Pedido del usuario (22 dic, 18:40, PRIORIDAD): planos que sirvan con foamboard normal de tienda, blanco o negro, sin descargar ni imprimir nada: cuadrícula, líneas y guías para marcar directamente en la plancha y cortar. Principiante, visual, en español. Lee la pantalla (PC, tableta o móvil) al lado de la plancha, con regla, escuadra, lápiz y cúter.

Hoy los planos son para imprimir a tamaño real: contornos de 100–200 puntos y unas 30–90 piezas. A mano eso no se puede. La idea es **pocas líneas rectas, medidas en milímetros enteros desde los bordes de la plancha, y piezas repetidas que se calcan de la primera**.

## 0. Reglas
- Otros equipos trabajan en este árbol (sin git): v3 (8031–8044, 8101–8109), doblado (8051–8057, 8111–8119; `foam_fold.py`, `foam_guide.py`, `foldgeo.js`, `foldlab.*` no se editan), servos y PicaSim (8061–8067, 8121–8129; `radio_*`, `radiolab.js`, `picasim*`). Lo nuevo en **archivos nuevos**; ganchos mínimos con Edit tras releer; nunca restaurar ni reescribir archivos enteros ajenos.
- Puertos de este equipo: 8071–8075; sub-ayudantes 8151–8159. NUNCA 8000, 8077, 8093, 8094, 8131–8136, 8181.
- Trabajo pesado con `MECH3D_PRIO=foam docs/avion/tests/heavy.sh <orden>`. Un solo Chrome por ayudante. Cerrar sólo lo propio, por PID.
- `POST /api/plane/foam` y los planos imprimibles no cambian (`test_foam.py old`). `/static/plane/` va sin caché: no subir `?v=`.
- **Sub-ayudantes**: el usuario lo pide para ir más rápido. Hasta 4 a la vez por ayudante con la herramienta Agent, con archivos y puertos separados, encargo completo y revisión de lo que entregan; ellos no crean otros. Lo pequeño se hace directamente.

## 1. Archivos
| Dueño | Archivos |
|---|---|
| T servidor | `mech3d/foam_trace.py`, ruta `POST /api/plane/foam/trace` en `app/trace_api.py`, `docs/avion/tests/test_foam_trace.py`, `docs/avion/tests/trace/*.json` |
| V página | `app/static/plane/tracelab.js`, `tracedraw.js` (dibujo SVG de la plancha), `tracelab.css`, `docs/avion/tests/test_trace_ui.py`; ganchos en `foamui.js` e `index.html` |

## 2. De planos a trazado (servidor)
Entrada: el diseño, más `trace: {sheet:[ancho,alto], thickness, board:'white'|'black', round:'easy'|'exact', origin:'bl'}`. Salida (contrato; T lo concreta en `interfaz_trace.md` en los primeros minutos, con dos muestras reales):
```
{version, sheet:{w,h}, count, buy:[…], tools:[…], hash,
 pieces:[{id, num, name, qty, how:'trace'|'template'|'buy', template_of, mirror, mates:[…]}],
 sheets:[{n, items:[{piece, copy, label:{x,y}, points:[{id:'A', x, y}…], lines:[{id, type:'cut'|'score'|'strip'|'bevel'|'pencil', from:'A', to:'B', len}…],
          curves:[{id, kind:'arc'|'ordinates', …}], checks:[{a,b,len}]}],
   steps:[{n, phase:'marcar'|'medio'|'cortar'|'bisel'|'quitar', piece, text, points:[…], lines:[…], check}]}],
 errors:{max_mm, per_piece}}
```
1. **Rectas**: el contorno se reduce a los menos puntos posibles con error ≤ 1 mm (`easy`) o 0,5 mm (`exact`). Puntos en **milímetros enteros** (de 5 en 5 donde no cambia nada). Bordes casi paralelos al canto de la plancha quedan paralelos. Curvas suaves de adorno (puntas redondas) pasan a pocos tramos rectos o a un arco con radio (compás, vaso, moneda).
2. **Lo que encaja sigue encajando**: pestaña y ranura se redondean JUNTAS (la ranura mide el grosor real de la plancha; la pestaña, lo que mide su ranura). Las piezas gemelas, los dos lados y las uniones usan las mismas medidas. No redondear cada pieza por su cuenta.
3. **Perfiles y curvas de verdad** (costillas, ranura del ala en los costados): tabla «cada 1 o 2 cm, marca tantos milímetros» desde una línea base, y luego se unen los puntos. La costilla se corta una vez y sirve de **plantilla** para las demás y para marcar la ranura.
4. **Plantillas**: piezas iguales o en espejo se miden una vez; las otras se calcan de la primera (dándole la vuelta si es espejo). Decir cuántas medidas se ahorran.
5. **Colocación para la mano**: reparto propio en planchas (no el de imprimir). Empieza en una esquina, aprovecha los cantos rectos de la plancha como borde de pieza, filas alineadas, cortes largos compartidos o de lado a lado, sitio para la regla, líneas de pliegue a lo largo cuando la pieza lo pide. Pocas planchas, pero manda la facilidad. Una pieza que no cabe se parte o se avisa.
6. **Foamboard corriente**: 50×70, 70×100, 51×76, 76×102, 60×90, A3, A2 y a medida; 3, 5 y 10 mm; papel por las dos caras; blanco, negro o alma negra. No pedir despegar el papel si se puede evitar. Medir el grosor real y ponerlo.
7. **Orden**: marcar todo → cortes a medio grosor → tiras y biseles → cortar del todo (primero los agujeros, luego los contornos). Lo que se corta de la otra cara, avisado, y con las medidas ya dadas para esa cara.
8. Vale para clásicos, alas volantes y los 36 modelos v3. Lo que en foam se compra (acetato, alambre) va en la lista.

**Prueba clave** (independiente del resto del código): reconstruir cada pieza SÓLO con los números que se le muestran a la persona y compararla con la pieza original (≤ 1 mm en `easy`, ≤ 0,5 en `exact`), comprobar que cada pestaña entra en su ranura con holgura de 0 a 0,8 mm, que las uniones coinciden (≤ 1 mm), que las piezas no se pisan en la plancha (≥ 3 mm o corte compartido) y que las comprobaciones de distancia son ciertas.

## 3. Página
Dentro de Foamboard, lo PRIMERO que se ve: «¿Cómo quieres hacerlo?» con dos tarjetas: **📏 Trazar en la plancha (sin imprimir)**, recomendada, y **🖨 Imprimir plantillas**.
1. **Antes de empezar**: elegir plancha de la tienda, color y grosor; «Compra 4 planchas de 50×70 de 5 mm»; herramientas; si es negra: lápiz blanco, bolígrafo de gel o cinta de pintor.
2. **La plancha en pantalla** con su color real (blanca o negra) y líneas de buen contraste en las dos: **reglas en los cuatro bordes** en cm, **cuadrícula** de 1 cm suave, 5 cm marcada y 10 cm con letra y número (A1, B2…), que se puede quitar o cambiar de paso. Botón «Cómo dibujar la cuadrícula en tu plancha» (marcas cada 10 cm en los bordes y unirlas), opcional: no hace falta cuadrícula para usar las medidas.
3. **Una pieza cada vez**: encendida, las demás tenues. Puntos con letra; al lado, en grande, «A: 12,0 cm desde la izquierda, 5,0 cm desde abajo». Líneas de cota hasta los bordes. Botones ◀ ▶ grandes, y casilla «Hecho» que se recuerda.
4. **Paso guiado**: «Marca A y B», «Únelos con la regla: 31,4 cm», «Comprueba: de A a C deben salir 35,2 cm». Una frase por paso. Colores y dibujo del corte: cortar del todo, cortar a la mitad, quitar tira, bisel, sólo lápiz.
5. Ampliar, mover, girar la vista para que coincida con cómo está puesta la plancha, ver medidas en cm o mm (y pulgadas como opción). «Medir desde la otra esquina». Pantalla siempre encendida mientras se traza (Wake Lock). Letra legible a un metro («Modo mesa», pantalla completa).
6. **Lista de piezas** con miniatura, cuántas, cuáles se calcan de otra, y progreso «8 de 29».
7. Al acabar cada pieza: «Ver cómo se dobla y dónde va», que abre `window.plane.fold` si existe.
8. Opcional, nunca necesario: «Guardar hoja de medidas» (una página por plancha, a cualquier tamaño, sin escala).
9. Sirve con el dedo a 777, 1024 y 1280 px, y en móvil a 390 px. Botones ≥ 44 px. Sin internet una vez cargado.
10. Ganchos: `window.plane.trace` = `{open, close, setup({...}), sheet(n), piece(id), step(n), done(id), state()}`.

## Criterio del usuario (22 dic, 19:40)
Al probar el taller de doblado dijo que «es difícil con tanta cosa». Aquí igual: pocas cosas a la vez en pantalla, letras y ayudas que se puedan ocultar, y que el usuario marque el ritmo. Además, reducir pasos: el biplano pedía 166.

## Aviso (22 dic, 21:10): equipo de alas nuevas
`specs/foam_wings_spec.md` añade técnicas de ala según el perfil (`mech3d/foam_wing.py`, `foamwings.js`). En su etapa «Integrar» pondrá ganchos pequeños en `foam_trace.py` y `foam_fold.py`: releer antes de editar.

## Corrección del 22 dic, 21:50: NO deshacer
Al usuario «le desaparecieron» los botones «📏 Trazar en la plancha» y «✂️ Armar paso a paso»: se ocultaban en el paso 5 (Planos), que además se recuerda al recargar. Ahora se ven también ahí, abajo a la derecha (`foldlab.css`, `tracelab.css`). En modo foamboard tienen que estar a la vista en TODOS los pasos.

## Estado (23 dic)
**Hecho y funcionando con datos reales.** Servidor `mech3d/foam_trace.py` (contrato `interfaz_trace.md`), página `tracelab.js` / `tracedraw.js` / `tracelab.css`, imagen `docs/avion/foam-trazar.png`.

Decisiones que conviene no deshacer:
- **Progreso por `plan`** (huella de lo que se marca y corta), no por diseño: otro color o nombre no lo borran; otro tamaño, grosor o avión sí son otro plan, se avisa («Esto es otro plan») y al volver sigue lo de antes.
- **Al empezar a trazar, el avión se queda con esa plancha y ese grosor** (`use` en `foamui.js`): si no, «Armar paso a paso» y los planos eran de OTRAS piezas (el tamaño decide cómo se parten) y los números no coincidían.
- Al marcar se dice «Luego se corta…» (no «Cortar»), las letras nombradas al lado se ven en el dibujo, y las demás marcas son sólo puntos.
- Raya con un retal de canto sólo si la distancia es el grosor de la plancha; si no, con regla. Tabla de alturas sólo con 4 marcas o más.
- En el móvil, los dos botones van fijos abajo en los 5 pasos, y al abrir se esconden los paneles del taller (ensanchaban la página a 481 px y la ventana salía cortada).
- Alas nuevas (`foam.wing_method:'auto'`): se trazan todas; si el doblado no sabe colocar una pieza, ésa se mide sola en vez de fallar.

PRUEBAS_AQUI
