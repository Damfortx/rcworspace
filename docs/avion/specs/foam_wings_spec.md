# Alas de foamboard: más ligeras, con perfil de verdad y la técnica según el perfil

Pedido del usuario (22 dic, 21:05): «Se pueden mejorar los perfiles con el foamboard, porque no sólo es doblarla mitad y mitad; así estamos agregando peso y no le estamos dando un perfil decente. Y hay varias técnicas, dependiendo del perfil que elija». El foamboard es su prioridad. Principiante, visual, en español.

## 0. Reglas
Las mismas de `foam_trace_spec.md` §0 y «Sub-ayudantes»: archivos nuevos, ganchos mínimos con Edit tras releer, no restaurar ni reescribir archivos ajenos, `MECH3D_PRIO=foam docs/avion/tests/heavy.sh`, cerrar sólo lo propio por PID, un Chrome por ayudante, pruebas en trozos de alrededor de un minuto.
- Puertos: 8081–8086; sub-ayudantes 8161–8169. NUNCA 8000, 8077, 8093, 8094, 8131–8136, 8181 ni los de los otros equipos.
- Otros equipos siguen activos (v3, doblado, trazado, servos). `foam_fold.py`, `foldlab.js`, `foam_trace.py` y `tracelab.js` sólo se tocan en la etapa «Integrar» y con ganchos pequeños, releyendo antes.
- Los métodos actuales (`ft_fold`, `kfm2`, `flat`) siguen dando planos idénticos byte a byte (`test_foam.py old`). Lo nuevo entra con `foam.wing_method: 'auto'` u otro id nuevo; la página pone `'auto'` en los diseños nuevos y ofrece «Mejorar el ala» en los guardados, sin cambiarlos sola.

## 1. Punto de partida medido (22 dic, plancha genérica de 5 mm, 4,0 g/dm²)
| avión | cuerda | ala | peso del ala | extradós lejos del perfil real |
|---|---|---|---|---|
| entrenador | 175 mm | 9,0 g/dm² | 150 g | 2,7 mm |
| planeador | 148 | 8,2 | 168 g | 3,1 |
| caza | 229 | 8,9 | 189 g | 5,0 |
| STOL | 154 | 8,9 | 137 g | 1,5 |
| acrobático 3D (simétrico) | 222 | 8,9 | 197 g | 7,2 |
Causas: ≈ 1,7 capas de plancha en toda la cuerda; el **papel es cerca del 70 % del peso** (2,8 de 4,0 g/dm²) y el de dentro casi no trabaja; el extradós baja en línea recta desde el larguero hasta la bisagra, así que detrás del 35 % ya no es el perfil elegido; los simétricos salen peor.

## 2. Catálogo de técnicas (servidor: `mech3d/foam_wing.py`)
Cada una con contorno desarrollado real, larguero, costillas o cuñas, mandos con bisagra, servos, unión central, puntas, diedro, pasos y peso. Los ids definitivos y las fórmulas, en `interfaz_wings.md`. Investiga cómo lo hacen de verdad los constructores (Flite Test, Experimental Airlines / Armin, Instructables, foros) y corrige este catálogo si algo no se sostiene; di de dónde sale.
| Técnica | Para qué perfil | Idea |
|---|---|---|
| **Piel ligera** | fondo plano o casi (Clark Y): entrenadores, STOL, clásicos | intradós plano + extradós que sigue el perfil hasta atrás; **sin el papel de dentro** para que curve solo y pese menos; larguero y 2–4 costillas-guía dan la forma; borde de salida afinado |
| **Cajón delantero (D-box)** | gruesos y cargados: cargueros, cazas, bimotores | nariz plegada y cerrada hasta el larguero (rigidez a torsión), detrás una sola piel con costillas o intradós aligerado |
| **Placa curvada** | delgados con curvatura / intradós cóncavo: planeadores lentos, parkflyer, biplanos antiguos | una sola plancha curvada sobre costillas, con borde de ataque redondeado y larguero; lo más ligero |
| **Dos conchas** | simétricos y semisimétricos: acrobáticos | dos caras curvas iguales con larguero central y costillas partidas; simetría real |
| **Placa con costilla-larguero** | 3D y perfil plano muy lento | placa plana + larguero de carbono; el perfil no importa a esa velocidad |
| **KFm (1 a 4)** | delgados y rápidos, deltas, alas volantes | escalones; KFm3/4 donde conviene; reflex con el mando o cuña |
| **Reflex plegado** | alas volantes con perfil autoestable | como la piel ligera, con la parte de atrás levantada lo que pide el perfil |
| **Maciza lijada** | cuerdas pequeñas y perfiles < 8 % (cola, canard, puntas) | 1–2 capas con el borde lijado o biselado según plantilla |
Y como **opciones** sobre cualquiera: quitar el papel de dentro, agujeros de aligerado tapados con cinta, plancha de 3 mm para la piel, cinta de refuerzo, tubo de carbono.

**Elección automática**: clasifica el perfil elegido por su geometría (fondo plano, cóncavo, simétrico, reflex, delgado, grueso, radio del borde de ataque), no por el nombre, y junta cuerda, grosor de plancha, carga y tipo de avión. Devuelve la recomendada, las posibles y por qué no las otras, en una frase sencilla. Cada tramo del ala y cada superficie (ala 2, cola gruesa, canard) puede llevar la suya.

## 3. Qué tiene que mejorar (medir y enseñar)
- **Peso del ala** al menos un 25 % menor que hoy de media en los 36 modelos, sin perder resistencia. Decirlo si en alguno no se puede.
- **Fidelidad**: el contorno construido, a ≤ 1,5 % de la cuerda del perfil elegido (hoy hasta 3 %), en toda la cuerda; curvatura y grosor máximos a ± 0,5 %; borde de salida ≤ 1 grosor de plancha; borde de ataque redondo, no plano.
- **Resistencia**: comprobación sencilla de flexión y torsión a 6 g (10 g acrobáticos) con valores conservadores y su fuente; larguero o carbono dimensionado; aviso claro si no llega. Es una estimación y se dice.
- **Vuelo**: el perfil REAL construido (no el teórico) alimenta los datos: ángulo sin sustentación, curvatura, pérdida estimada, incidencia, CG y exportación a PicaSim en modo foamboard.
- **Fácil**: número de cortes, pliegues y pegados comparado con hoy. Las costillas se trazan con pocas medidas y sirven de plantilla.
- Rigor: el desarrollo cierra (el extradós llega exacto al borde de salida), la piel puede tomar ese radio (radio mínimo por grosor, con y sin papel), nada se solapa, y se puede cortar y pegar en ese orden.

## 4. Página (`app/static/plane/foamwings.js`, `foamwings.css`)
Al elegir perfil en modo foamboard y en el paso «Método»:
- Tarjetas «¿Cómo hacer el ala?» con el **corte del ala dibujado a escala real** (papel, espuma, larguero, costilla), peso, dificultad y parecido con el perfil («94 %»), y la **recomendada para tu perfil** primero, con el porqué: «Tu perfil tiene el fondo plano: piel ligera».
- Dibujo grande con el perfil elegido en línea fina y el construido encima; se actualiza al cambiar perfil, cuerda, grosor o técnica.
- «Antes y ahora»: 150 g → 98 g.
- Si cambia el perfil, cambia la recomendación, sin pisar lo que el usuario eligió a mano: le avisa.
- Criterio del usuario: pocas cosas a la vez en pantalla.
- Ganchos: `window.plane.foamWing` = `{methods(), recommend(), set(id), state()}`.

## 5. Todo lo demás tiene que entenderlas
Planos, PDF, 3D foamboard, «Armar paso a paso» (doblado, pegado, orden: el ala se cierra después de pegar lo de dentro), guía PDF, «Trazar en la plancha» (pocas medidas; costilla como plantilla), servos, pesos y PicaSim.

## Corrección del 22 dic, 21:50: NO deshacer
Al usuario «le desaparecieron» los botones «📏 Trazar en la plancha» y «✂️ Armar paso a paso»: se ocultaban en el paso 5 (Planos), que además se recuerda al recargar. Ahora se ven también ahí, abajo a la derecha (`foldlab.css`, `tracelab.css`). En modo foamboard tienen que estar a la vista en TODOS los pasos.

## «🧱 Por partes» (pedido del usuario, 22 dic, 22:00; hecho): NO deshacer
«Quisiera sólo doblar un ala y que se pongan las cosas… si sólo doblo el ala no me entero de que va el larguero… ir armando una a una y luego, con las partes armadas, armar piezas más grandes… un paso a paso, no sólo una animación completa… cuando todas las piezas empiezan a usarse pasa todo en un momento.»
- `app/static/plane/foldblocks.js` (matemática pura): `blocks(data)` saca las partes de los pasos y uniones reales (cada mitad de ala con todo lo de dentro, fuselaje, ruedas, montantes, flotadores…), las mitades juntas y el avión completo; `blockData()` convierte una parte en un «avión pequeño» con el MISMO contrato que `/foam/fold`, con pasitos de una pieza. Prueba: `node docs/avion/tests/test_foldblocks.mjs <carpeta con respuestas de /foam/fold>` (36 modelos, 0 fallos).
- Depende de los TÍTULOS de los pasos («Ala …: larguero», «… une las dos mitades», «… en su sitio», «Cuadernas», «Piso», «Techo»…) y de `copies[].side`. Si una técnica de ala nueva cambia pasos, mantener ese formato y correr la prueba.
- `foldlab.js`: botón «🧱 Por partes», tarjetas con progreso, `openBlock(id)`, `data.pre` (copias que ya vienen armadas, paso −1), aviso «Esta pieza no va sola» en pieza por pieza, y ritmo de «Todo el avión» según cuántos pasos tiene. Ganchos: `plane.fold.parts()`, `block(id)`, `showParts()`.

## Nota H (página, 22 dic, 22:30)
- **Archivos**: `foamwings.js` (tarjetas, corte grande `#wg-dock`, ventana de perfiles), `foamwinggeo.js` (el mismo corte calculado en el navegador, para que cambiar de perfil sea instantáneo), `foamwings.css`. Ganchos en `foamui.js`, `foamgeo.js` (`wingFam`, `WING_TECHS`, `'auto'` en diseños nuevos), `picker.js` (`extra`), `plane.js` (una línea en `openAf`) e `index.html`.
- **`foamwinggeo.js` repite cuentas y constantes de `foam_wing.py`** (`classify`, `recommend`, `_raw`, `_nose_layers`, `cap_at`, `plate_face`, `cut`). Si cambian allí, cambiarlas aquí; lo comprueba `python3 docs/avion/tests/test_foamwings_ui.py geo URL [diseños…]` (sin Chrome).
- El aviso de «no reiniciar el servidor» ya no vale: doblado, trazado y 3D entienden las técnicas nuevas (ver «Estado de la integración»).

## Antes y ahora, los 36 modelos (tamaño normal, 23 dic; se rehace con `test_foam_wing_chain.py table`)
«Antes» = el método que llevaba cada diseño; las dos alas se pesan y se calculan con la misma cuenta (plancha, cola y varillas). «Se aparta» = la mayor distancia entre lo construido y el perfil elegido. «Aguanta» es una estimación, no un ensayo (✗ = no llega a lo que se pide). **Cortes y pliegues son los de una semiala en el plano, piezas distintas**: el ala nueva pesa menos y copia el perfil, pero pide más o menos el doble de cortes (costillas en dos trozos, alma, tira del borde de ataque, larguerillo y tapa); los pliegues quedan igual.

| avión | perfil | técnica | peso del ala, g | se aparta, % cuerda | parecido, % | cortes | pliegues | aguanta, g |
|---|---|---|---|---|---|---|---|---|
| aero3d | NACA 0012 AIRFOILS (simétrico) | plegada → **Dos conchas** | 210 → **155** (−26 %) | 4,8 → **0,7** | 67 → 98 | 7 → 22 | 5 → 3 | 4,8 ✗ → 10,9 de 10 |
| airliner | NACA 2412 (semi) | plegada → **Dos conchas** | 288 → **196** (−32 %) | 4,0 → **1,0** | 69 → 95 | 11 → 28 | 10 → 5 | 4,9 ✗ → 6,4 de 6 |
| bipe_aero · 1.ª | NACA 0012 AIRFOILS (simétrico) | plegada → **Dos conchas** | 136 → **101** (−26 %) | 3,9 → **0,9** | 72 → 96 | 9 → 15 | 3 → 3 | 4,4 ✗ → 13,0 de 10 |
| bipe_aero · 2.ª | NACA 0012 AIRFOILS (simétrico) | plegada → **Dos conchas** | 136 → **101** (−26 %) | 3,9 → **0,9** | 72 → 96 | 9 → 15 | 3 → 3 | 4,4 ✗ → 13,0 de 10 |
| biplane · 1.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 151 → **109** (−28 %) | 3,4 → **0,9** | 73 → 96 | 9 → 14 | 5 → 4 | 3,3 ✗ → 7,4 de 6 |
| biplane · 2.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 159 → **114** (−28 %) | 3,4 → **0,9** | 73 → 96 | 9 → 14 | 4 → 3 | 3,0 ✗ → 6,7 de 6 |
| bush | NACA 4412 (semi) | plegada → **Piel ligera** | 200 → **162** (−19 %) | 4,1 → **0,8** | 70 → 97 | 11 → 20 | 5 → 4 | 2,0 ✗ → 12,3 de 6 |
| canard · 1.ª | NACA 2412 (semi) | plegada → **Piel ligera** | 162 → **106** (−34 %) | 3,6 → **1,0** | 74 → 95 | 8 → 17 | 4 → 2 | 6,7 → 7,9 de 6 |
| canard · 2.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Maciza** | 18 → **13** (−27 %) | 13,2 → **0,8** | 0 → 93 | 6 → 5 | 0 → 2 | 27,2 → 34,3 de 6 |
| cargo | NACA 4412 (semi) | plegada → **Piel ligera** | 308 → **226** (−27 %) | 3,9 → **0,9** | 71 → 96 | 12 → 27 | 9 → 7 | 2,6 ✗ → 9,5 de 6 |
| delta_edf | NACA 0012 AIRFOILS (simétrico) | KFm-2 → **Dos conchas** | 210 → **179** (−15 %) | 5,2 → **1,0** | 9 → 96 | 6 → 16 | 0 → 2 | 5,1 ✗ → 9,7 de 6 |
| delta_prop | NACA 0012 AIRFOILS (simétrico) | KFm-2 → **Dos conchas** | 222 → **188** (−15 %) | 5,2 → **0,9** | 8 → 97 | 6 → 16 | 0 → 0 | 9,1 → 17,1 de 6 |
| easy_pusher | E387 (semi) | plegada → **Piel ligera** | 187 → **147** (−21 %) | 3,5 → **1,1** | 69 → 93 | 10 → 17 | 6 → 8 | 1,9 ✗ → 10,2 de 6 |
| floatplane | NACA 4412 (semi) | plegada → **Piel ligera** | 235 → **193** (−18 %) | 4,2 → **0,7** | 69 → 97 | 11 → 21 | 5 → 4 | 1,8 ✗ → 10,0 de 6 |
| fw_glider | MH 60  10.08% (reflex) | KFm-2 → **Reflex** | 165 → **124** (−25 %) | 5,4 → **1,1** | 48 → 94 | 6 → 12 | 0 → 2 | 3,8 ✗ → 7,4 de 6 |
| fw_zagi | MH 45  9.85% (reflex) | KFm-2 → **Reflex** | 127 → **92** (−27 %) | 5,1 → **1,1** | 52 → 91 | 6 → 10 | 0 → 3 | 5,5 ✗ → 6,4 de 6 |
| glider | SD7037-092-88 (semi) | plegada → **Piel ligera** | 180 → **143** (−21 %) | 4,7 → **1,2** | 53 → 88 | 7 → 13 | 4 → 9 | 2,3 ✗ → 6,4 de 6 |
| golden_racer | NACA 2412 (semi) | plegada → **Piel ligera** | 173 → **125** (−28 %) | 3,6 → **1,0** | 74 → 96 | 10 → 22 | 9 → 4 | 6,1 → 7,1 de 6 |
| gull | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 198 → **145** (−27 %) | 3,7 → **1,0** | 72 → 95 | 15 → 20 | 10 → 9 | 3,4 ✗ → 6,1 de 6 |
| jet_edf | NACA 2412 (semi) | plegada → **Piel ligera** | 191 → **132** (−31 %) | 4,2 → **0,8** | 69 → 97 | 9 → 17 | 5 → 2 | 7,7 → 6,8 de 6 |
| jet_twin_tail | NACA 2412 (semi) | KFm-2 → **Dos conchas** | 215 → **172** (−20 %) | 5,3 → **0,9** | 11 → 96 | 6 → 17 | 0 → 2 | 2,8 ✗ → 8,4 de 6 |
| motoglider | E387 (semi) | plegada → **Piel ligera** | 158 → **123** (−22 %) | 4,2 → **1,2** | 57 → 88 | 5 → 10 | 3 → 5 | 2,6 ✗ → 7,5 de 6 |
| parasol · 1.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 175 → **131** (−25 %) | 3,5 → **0,8** | 73 → 97 | 9 → 16 | 5 → 5 | 2,7 ✗ → 8,0 de 6 |
| parasol · 2.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 40 → **30** (−26 %) | 8,8 → **1,2** | 35 → 95 | 3 → 4 | 2 → 1 | 14,1 → 10,2 de 6 |
| profile3d | NACA 0012 AIRFOILS (simétrico) | plegada → **Dos conchas** | 199 → **154** (−23 %) | 5,5 → **0,7** | 62 → 98 | 9 → 19 | 5 → 3 | 7,1 ✗ → 12,6 de 10 |
| pylon | NACA 2412 (semi) | plegada → **Piel ligera** | 114 → **83** (−28 %) | 4,4 → **1,2** | 67 → 91 | 6 → 11 | 4 → 5 | 4,2 ✗ → 6,7 de 6 |
| sailplane_t | SD7037-092-88 (semi) | plegada → **Piel ligera** | 247 → **198** (−20 %) | 4,5 → **1,2** | 55 → 89 | 13 → 21 | 10 → 10 | 1,3 ✗ → 7,2 de 6 |
| sailplane_v | SD7037-092-88 (semi) | plegada → **Piel ligera** | 224 → **180** (−20 %) | 4,7 → **1,2** | 52 → 88 | 11 → 16 | 5 → 8 | 1,3 ✗ → 7,2 de 6 |
| seaplane | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 216 → **149** (−31 %) | 3,8 → **0,8** | 72 → 97 | 9 → 20 | 5 → 5 | 2,9 ✗ → 6,9 de 6 |
| sport | NACA 2412 (semi) | plegada → **Piel ligera** | 177 → **118** (−33 %) | 4,1 → **1,0** | 71 → 95 | 7 → 19 | 5 → 3 | 6,0 ✗ → 7,1 de 6 |
| stol | NACA 4412 (semi) | plegada → **Piel ligera** | 150 → **106** (−29 %) | 3,2 → **0,9** | 74 → 96 | 7 → 15 | 5 → 4 | 3,1 ✗ → 7,3 de 6 |
| survey | SD7037-092-88 (semi) | plegada → **Piel ligera** | 274 → **216** (−21 %) | 3,3 → **1,1** | 74 → 92 | 10 → 20 | 9 → 11 | 1,6 ✗ → 10,6 de 6 |
| tandem · 1.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 98 → **74** (−25 %) | 3,8 → **1,1** | 71 → 93 | 8 → 14 | 5 → 5 | 4,5 ✗ → 7,0 de 6 |
| tandem · 2.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 97 → **71** (−27 %) | 4,0 → **1,2** | 68 → 92 | 8 → 14 | 3 → 5 | 3,8 ✗ → 6,6 de 6 |
| trainer | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 163 → **113** (−31 %) | 3,7 → **1,0** | 73 → 95 | 7 → 15 | 5 → 3 | 5,4 ✗ → 8,0 de 6 |
| trainer_low | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 191 → **132** (−31 %) | 3,8 → **0,8** | 72 → 97 | 9 → 21 | 5 → 4 | 4,0 ✗ → 7,0 de 6 |
| triplane · 1.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 120 → **73** (−39 %) | 7,5 → **1,1** | 48 → 94 | 5 → 10 | 2 → 5 | 3,9 ✗ → 6,9 de 6 |
| triplane · 2.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 114 → **81** (−29 %) | 3,8 → **1,1** | 71 → 94 | 7 → 13 | 2 → 5 | 3,2 ✗ → 7,2 de 6 |
| triplane · 3.ª | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 123 → **75** (−39 %) | 7,5 → **1,1** | 48 → 94 | 5 → 10 | 2 → 5 | 3,6 ✗ → 6,5 de 6 |
| twin | NACA 2412 (semi) | plegada → **Piel ligera** | 226 → **155** (−31 %) | 3,7 → **0,9** | 73 → 96 | 9 → 21 | 5 → 5 | 3,5 ✗ → 7,5 de 6 |
| twin_boom | CLARK Y AIRFOIL (fondo plano) | plegada → **Piel ligera** | 196 → **138** (−30 %) | 3,7 → **0,9** | 72 → 96 | 9 → 21 | 5 → 5 | 2,9 ✗ → 7,4 de 6 |
| warbird | NACA 2412 (semi) | plegada → **Dos conchas** | 204 → **143** (−30 %) | 3,8 → **0,9** | 73 → 96 | 10 → 22 | 9 → 2 | 5,9 ✗ → 6,4 de 6 |
| warbird_gull | NACA 2412 (semi) | plegada → **Dos conchas** | 230 → **159** (−31 %) | 3,8 → **0,9** | 73 → 97 | 16 → 25 | 10 → 6 | 5,0 ✗ → 6,1 de 6 |
| **media** | | | 177 → **131** (−26 % por avión) | 4,6 → **1,0** | 61 → 95 | 8,5 → 16,6 | 4,6 → 4,4 | 37 → 0 alas cortas de 43 |

## Estado de la integración (23 dic, 05:25)
Las cinco técnicas pasan por toda la cadena: planos, PDF, 3D, doblado paso a paso y «Por partes», letras de pegado, guía, trazado, servos, pesos, equilibrio, datos de vuelo y PicaSim. Muestra: `docs/avion/foam-alas.png`.
- **Pruebas** (`docs/avion/tests/test_foam_wing_chain.py`, que llama a las de cada equipo; copia congelada del código de las 03:50):
  - Doblado, 'auto', 36 tipos × mín/normal/máx: 276 006 comprobaciones, 0 fallos. Trazado, los mismos 108: 0 fallos. Trazado de clásicos y alas volantes: 19 de 19.
  - Cada técnica a mano (108 casos, normal): 10 fallaban a las 03:15; el equipo de doblado corrigió la causa y los 10 salen bien a las 05:25. Trazado a mano: sólo 18 de esos 108, 0 fallos. Clásicos y alas volantes: 19 de 19.
  - Guía: 36 tipos, 0 fallos. PDF/SVG/DXF: 36 tipos y 19 clásicos. Servos: 36 tipos, 0 avisos rojos. PicaSim: 36 tipos y 19 clásicos (física, modelo y 20 s de vuelo en nuestro propio simulador de prueba, no en PicaSim).
  - Diseños con los métodos de antes: `test_foam.py old`, 109 sin cambios; los 108 diseños por partes, también idénticos.
  - Página (`test_foamwings_chain_ui.py URL --gpu`): 19 aviones distintos con capturas revisadas; `test_foamwings_ui.py` entero.
- **Límites del doblado que son más anchos que al principio, con su motivo** (en `test_foam_fold.py`, puestos por el equipo de doblado): en los deltas la esquina de atrás de la raíz se pasa hasta 4,6 mm (el plano la desarrolla como un cilindro y es un cono): se lija.
- **Falta**: Las cunas salen delante del morro en vez de bajo el ala. La maciza se dibuja sin lijar. La resistencia, el vuelo y la pérdida son estimaciones: **no se ha construido ni volado ninguna**.
