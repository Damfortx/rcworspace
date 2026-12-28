# Botón «Convertir»: especificación (vinculante)

Lo marcado **(medido)** se comprobó el 24 dic con los prototipos o con `decision/`. Lo demás es diseño. Si algo no cabe, se recorta por §11, no por §8.

## 0. Decisión
**La piel es la suya (A). Las cuentas y el foamboard los pone un avión paramétrico gemelo que no se ve (B).**

| Parte | De dónde sale | Por qué |
|---|---|---|
| Forma, cortes, uniones, huecos, mandos | Su malla (`protoA`) | Es lo pedido. La mitad de la piel queda a 0,001 mm y el 90 % a 0,13 mm en el A320 **(medido)**. B llega a 98/98/81 % de silueta y pierde lo que cuelga **(medido)** |
| Motor, batería, punto de equilibrio, plomo, velocidad mínima | El gemelo (`toDesign` + `refinar`, 0,16 s) y `equilibrio.js` con las piezas reales de A | A sola pone el centro de gravedad del A320 de 1 m en 486 mm. El taller pide 461–466: 20 mm más atrás es peligroso **(medido)**. A además supone siempre 150 g de batería |
| Foamboard y balsa | El gemelo, como avión del taller | Una piel curva no se hace con planchas |

- Unir las dos cosas ya funciona: `decision/mezcla.mjs` pasa las piezas de A a `equilibrio()`. La `x` es la misma; `z` del gemelo = `z` de A + `frame.dz` **(medido en A320 y caza)**.
- **Sin librerías nuevas ni WASM.** A son 95 KB de JavaScript propio.
- **El avión convertido vive en su propia ventana**, no en `plane.js`: no es un diseño del taller, así que no puede ir a Comunidad, a compartir ni al `.json`, y no choca con el rediseño.

## 1. Qué entra en la versión 1
| Modelo | Qué pasa |
|---|---|
| Ala + cola o canard, con cuerpo; hélice en el morro, detrás o en el ala; turbinas colgadas | Se convierte entero |
| Turbina dentro del cuerpo | Se convierte con hélice delante o detrás, donde quepa. Se dice: «No sé hacer tomas de aire» |
| Ala alta sin apoyo, biplano, triplano | Se convierte, nivel rojo: «Al ala de arriba le falta con qué sujetarse». Botón principal: «Hacer uno parecido» |
| Alas de lámina (`sheet:wing`), sin cuerpo, ala volante, o `M.ok` falso | «Convertir» no se ofrece. Se dice por qué y quedan «Hacer uno parecido» o la guía |
| Teléfono | Colocar, convertir, ver cortes, números y cambios: sí. Hacer las piezas: §7 |

## 2. Recorrido
**Entrada**: en «Colócalo» (`importui.js`), tercer botón y el único amarillo: **Convertir · Tu modelo, listo para imprimir**. Los otros dos siguen igual, sin amarillo. La envergadura es la que ya eligió ahí.

**Al tocar** se abre `<dialog id="conv">` a pantalla completa, con su avión delante desde el primer momento:
1. *Limpio la malla · Busco alas, cuerpo y cola · Pongo cortes, larguero y mandos · Lo equilibro*. **En ≤ 3 s** ve su avión con las partes en color, los cortes dibujados encima, y el resultado con «≈».
2. *Hago las piezas: 7 de 20*. Las piezas de verdad van sustituyendo a la piel. Ya puede girar, separar y cambiar cosas. Cancelar, siempre a la vista; cancelar conserva las piezas hechas.
3. Al acabar, los números pierden el «≈» y se enciende **Bajar las piezas** (el único amarillo de esta pantalla).

**La pantalla**: vista 3D (Junto · Separado · Por dentro), tarjeta de vuelo, lista «Puse esto», deshacer/rehacer, y pie con «Bajar las piezas». PC: controles a la derecha, 340 px. ≤ 820 px: vista arriba (≥ 45 %), lista debajo, cada cambio en una hoja.

**Se decide solo**: limpieza, qué sobra (ruedas, hélices, antenas), cortes, espigas, grosor (0,84 mm), LW-PLA, motor, batería y su sitio, varillas, servos, mandos, tapa.
**Se enseña como «Puse esto; cámbialo si quieres»**, una línea cada uno, y tocar abre su cambio: *Quité: ruedas y 2 antenas · Motor: 2 turbinas de 40 mm · Batería: 3S 1500, a 39 cm del morro · Larguero: tubo de 4 mm · Alerones, elevador y timón · Pared: 0,84 mm · 20 piezas para cama de 220*.

## 3. Qué se puede cambiar
`C` es todo lo que decide la persona; ocupa menos de 2 KB. Cada campo admite `null` = automático.
```
C = {v:1, span, bed:[x,y,z], mat:'lwpla'|'pla'|'petg', wall:0.6|0.84|1.2,
     motor:{kind:'edf'|'prop'|'none', where:'pods'|'nose'|'tail'|null, d}, batt:{cells,mAh,l,w,h,g,x}, servo:'5g'|'9g',
     tube:{max}, ail:{on,from,to,hinge}, elev:{on,hinge}, rud:{on,hinge}, cuts:{body:[x…],wing:[y…]}, keep:{gear,thin}}
```
`norm(C, M)` (E2) la limpia siempre antes de usarla: tipos, topes, listas. Hoy un valor mal formado pierde 12 de 14 piezas y aun así dice «todas bien» **(medido)**.

| Cambio | Control | Si choca con la forma |
|---|---|---|
| Tamaño | Deslizador 400–2500 mm | Rehace todo. Se dice antes |
| Cama | Las de `BEDS` y a mano | Rehace todo |
| Dónde van los cortes | Arrastrar la línea o deslizador; «Automático» | Se para antes de tapa, góndola y mando, y dice por qué. Si un trozo no cabe, añade un corte |
| Alerones, elevador, timón | Sí/no, desde, hasta, bisagra | El mando entero dentro de una pieza |
| Motor | Turbina de {30…70}, hélice, ninguno; sitio | Sólo se ofrecen los que caben. Los demás, apagados con su medida |
| Batería | Las de `pila()`, a mano; adelante y atrás | «No cabe: hay 31 mm y pide 35» + la mayor que sí cabe |
| Varilla | 3 a 10 mm | Pone la mayor que cabe y dice hasta dónde llega |
| Pared, filamento | 0,6 · 0,84 · 1,2; LW-PLA, PLA, PETG | 0,6 sólo en PC |
| Quitado | Sí/no: ruedas, adornos | — |

Reglas:
- **La piel manda.** Ningún cambio la deforma. Lo que no cabe se ajusta al valor posible más cercano y se dice en esa misma línea; nunca en silencio.
- Cambiar perfil, flecha o diedro no está: «Eso cambia la forma» + «Hacer uno parecido».
- **Rehacer**: con cada cambio el plano nuevo sale en ≤ 1,5 s (hoy 0,2–1 s con 5 000 triángulos, 3,4 s con 57 000 **(medido)**) y las piezas afectadas se ven rayadas. 700 ms después del último cambio se rehacen **sólo ésas** (`key`, §5). Las demás salen de la memoria.
- **Deshacer/rehacer**: pila de 50 `C`, `Ctrl+Z` dentro de la ventana. Con las piezas en memoria es inmediato. Salir de la ventana deja el avión del taller como estaba.
- **Guardar**: uno solo, en IndexedDB `mech3d-convert` / `c` / `g` = `{v:1, q, s, c0, M, C, t}`. Va la malla reducida en Int16 (lo que ya usa la guía) y `C`; no las piezas ni el nombre del archivo. Se guarda 1 s después de cada cambio. Al recargar, «Tu modelo convertido» en la galería y el menú lo abre y rehace las piezas. Si no se pudo guardar, se dice. «Borrar» lo quita.
- **Foamboard o balsa**: un botón carga el gemelo con `P.load` y deja su modelo de guía encima. Se avisa: parecido, no idéntico.

## 4. ¿Vuela? (tarjeta)
Peso, carga alar, velocidad mínima, equilibrio y sitio de la batería, siempre de **este** avión, con `equilibrio()`, `conPeso()` y `aeroStats()`.

| Nivel | Cuándo (basta una) |
|---|---|
| Rojo «Así no va a volar bien» | mínima > 45 km/h · empuje/peso < 0,35 · plomo > 10 % del peso · el equilibrio no se alcanza · sin motor elegido por falta de sitio · sin mando de altura · ala sin sujeción |
| Ámbar «Rápido y exigente» | mínima 32–45 · plomo > 0 · empuje/peso < 0,55 con turbina · la varilla llega a menos del 60 % del ala |
| Verde «Números razonables» | nada de lo anterior |

- Ámbar y rojo llevan hasta **3 propuestas calculadas de verdad**, con su efecto y un botón: «Pared de 0,6: 42 → 39 km/h». Sólo se enseñan las que bajan ≥ 2 km/h o quitan una causa. No vale «hazlo más grande» por costumbre: el A320 da 41,8 km/h a 1 m, 40,6 a 1,5 m y 42,0 a 1,8 m; con pared de 0,6 a 1 m, 38,7 **(calculado con piezas medidas; el −22 % de peso por la pared, sobre 3 piezas)**.
- Peso antes de hacer las piezas: `área × (pared + 0,3) × densidad × 1,10`. Sin el 1,10 se queda corto entre un 6 y un 14 % en 9 casos **(medido)**.
- Siempre a la vista: «Beta: faltan pruebas de vuelo. Pesa el avión, comprueba el equilibrio y cuéntanos cómo te fue.»

## 5. Contrato de módulos
En `app/static/plane/`. Los nombres empiezan por `import` a propósito: `precompute.py` ya los trata como página y no caducan los 37 aviones.

| Archivo | Quién | Qué |
|---|---|---|
| `importconvskin.js` | E1 | `piel.js`: `prepare field carve simplify check noCrumbs stlOf spansAlong touch` |
| `importconv_worker.js` | E1 | Worker tipo módulo. Sin red (misma CSP que `importmesh_worker.js`) |
| `importconv.js` | E1 | `start({pos, M, small}) → job` |
| `importconvzip.js` | E1 | `zip([{name, data}]) → Blob`, con `CompressionStream` si lo hay |
| `importconvplan.js` | E2 | `norm(C, M)`, `pick(S, M, C)`, `plan(S, M, C, eq) → L`. Corre en el Worker, sin DOM |
| `importconvfly.js` | E2 | `twin(M, pos, C)`, `equip(tw, C) → eq`, `fly(tw, L, masas) → F`, `propose(…)`. En la página |
| `importconvkit.js` | E2 | `kit(L, F, C, lang) → [{name, text}]`: guía y lista de compra, en dos idiomas |
| `importrefine.js` | E2 | `refinar.mjs` con lo que cabe en el diseño de hoy (etapas 1–5, `puerta: false`) |
| `importconvui.js`, `importconv.css` | E3 | Ventana, cambios, guardar, textos |

```
pos   Float32Array, triángulos en ejes del archivo (lo que ya guarda la guía: ≤ 150 000 en PC, 60 000 en teléfono). El plano aplica M y C.span
job   plan(C, eq) → L (el siguiente cancela el anterior) · make({onPart, signal}) → [Pz] · zip(files, {lang}) → Blob · close()
eq    {motor:{kind, d, g, thrust}, batt:{l,w,h,g}, battX, servo:{l,w,h,g}}
L     (lo que sale del Worker, sin funciones) {parts:[{id, key, group, side, up, lo, hi}], owner: Uint8Array por triángulo, lines: Float32Array (cortes y bisagras
      sobre la piel), cuts, limits:{body:[[a,b]…], wing:[[a,b]…]}, tubes, servos, motors, hatch, area:{id: mm²}, gone, notes:[{k, …números}]}
Pz    {id, key, side, up, base, V: Float32Array, T: Uint32Array, vol, cg, lo, hi, tris, thin1, ok, why}      side 1 = hay otra reflejada
F     {level, why:[k…], g, load, vmin, tw, cg:[min, ideal, max], battX, lead, leadX, est: bool}
```
- **`key`** = resumen de todo lo que da forma a la pieza (caja, operaciones con sus números a 0,01 mm, pared, rejilla, envergadura). Cada `prim()` lleva sus números en texto. Misma `key` = misma pieza.
- **Rejilla** `h = min(0,7; 0,84 · pared)`; en teléfono, 0,8 con pared ≥ 0,84. Con 0,6/0,7 y 0,5/0,7 salen tapas en 4–5 trozos y paredes de 0,3; con 0,6/0,5, 0,5/0,42 y 0,84/0,8 salen bien **(medido)**.
- **Batería**: plano → pesos estimados → `fly` → `battX` → segundo plano. Con las piezas hechas se repite la cuenta; si cambia más de 5 mm se replanea **una** vez.
- Los módulos del taller se importan con el `?v=` de `plane.js` (lo comprueba `ganchos.py`). Iconos: `import('./icons.js?v=1')`; si aún no existe, los pocos propios. Nada de `plane.js`, `simple.js` ni los CSS de otros.

**`ganchos.py`** (E3; texto exacto que aparece una vez, `--check`, `--undo`, y que encaje también en `rediseno/tree`): `importui.js`, el botón y su línea en `onClick`, que llama a `open({g: S.g, M: S.M, span: S.span})`; `importstart.js`, entrada «Tu modelo convertido» si `localStorage['mech3d.conv']`; `public.py`, la CSP del Worker nuevo; `i18n/collect.py`, los nombres en `OWN`. Aparte y separable (E2): `importui.js` usa `importrefine.js` en «Hacer uno parecido», sólo si ninguna silueta baja más de 0,5 puntos.

## 6. Lo que hay que arreglar del prototipo A
1. **Unión del ala con el cuerpo (E2).** Hoy la varilla entra sólo 14 mm en el cuerpo y nada cruza de un ala a la otra. Debe llegar a ≤ 3 mm del centro, dentro de una **cuna** impresa aparte y maciza, con los dos tubos encarados en ángulo. Cabe en los 9 casos probados, con 1,9 a 11 mm libres **(medido)**. La cuenta de esfuerzo a 4 g sale en la guía; si el tubo solo no aguanta 3 g: «pega las alas: no son desmontables».
2. **Mandos completos (E2).** Hueco del servo de alerón (o por fuera si el ala mide < 6 mm ahí), bandeja para los de cola en el cuerpo, paso de la varilla, y cuernos impresos con su ranura. Al girar ±20° no toca nada.
3. **Motor (E2).** `none` deja la turbina puesta y `prop` en un avión de morro lo deja sin motor **(medido)**. El motor lo elige `eq`; el plano comprueba que cabe.
4. **Batería (E2).** El hueco sigue las medidas reales de la batería. Tapa con lengüeta delante y cinta detrás.
5. **Sin alerones, la cola se parte en dos (medido) (E2).** Quitar un mando no cambia otros cortes.
6. **Piezas macizas (E2).** `body_2` del caza: 171 cm³. Ninguna pieza del cuerpo con más de 3 veces área × pared.
7. **Cobertura (E1).** `ok` de todo el avión exige además que las piezas cubran la piel. Sin eso no hay «Bajar».
8. **Memoria (E1).** `wing_2` usa 43 millones de nodos: rejilla por bloques o caja girada.

## 7. Topes y mensajes
| | PC | Teléfono o ≤ 4 GB |
|---|---|---|
| Workers · rejilla | 2 · según pared | 1 · 0,8 |
| Tope total · por pieza | 4 min · 60 s | 6 min · 60 s |
| Hacer piezas | Solo, al convertir | Al tocar «Bajar», con «Puede tardar varios minutos. No cierres la pantalla.» Las piezas van al ZIP una a una, sin guardarlas. Si falla: «Este teléfono no puede con las piezas. Abre tu modelo en un computador.» |

| Clave | Español | English |
|---|---|---|
| go / goP | Convertir · Tu modelo, listo para imprimir | Convert · Your model, ready to print |
| put | Puse esto; cámbialo si quieres | Here's what I added; change anything |
| own | Usa modelos tuyos o con permiso. El archivo no sale de este navegador. | Use models that are yours or that you have permission to use. The file never leaves this browser. |
| dl / wait | Bajar las piezas · Hago las piezas: {n} de {m} | Download the parts · Making the parts: {n} of {m} |
| red / amb / ok | Así no va a volar bien · Rápido y exigente · Números razonables | It won't fly well like this · Fast and demanding · Reasonable numbers |
| beta | Beta: faltan pruebas de vuelo. Pesa el avión, comprueba el equilibrio y cuéntanos cómo te fue. | Beta: flight tests are still needed. Weigh the plane, check the balance and tell us how it went. |
| sheet | Las alas de este modelo no tienen grosor. No puedo meterles larguero ni mandos. | This model's wings have no thickness, so a spar and controls won't fit inside. |
| part | No me salió bien {pieza}. Prueba con otro tamaño, otra pared u otro corte. | I couldn't make {part} properly. Try another size, wall or cut. |
| time / memory | Tardó demasiado · Este equipo se quedó sin memoria. Prueba con pared de 0,84. | It took too long · This device ran out of memory. Try a 0.84 wall. |
| thin | Tu modelo tiene muchísimos triángulos; usé una versión algo más simple. | Your model has a huge number of triangles, so I used a slightly simpler version. |
| foam | Hacerlo en foamboard o balsa (parecido, no idéntico) | Make it in foamboard or balsa (similar, not identical) |

**El ZIP**: `piezas/*.stl` de pie en la cama, izquierda y derecha aparte; cuna y cuernos; `LEEME`/`README` (qué pieza es cada cual y cuántas, filamento y paredes, compra, orden de armado, centro de gravedad y batería en mm desde el morro, nivel de vuelo y avisos). Sin el nombre del archivo original.

## 8. Aceptación
**Corpus**: A320 (sólo en `privado/`), 8 ajenos y sus 4 averías (`gen.mjs`), 32 formas (`rev/formas.mjs`) y los 37 aviones del taller, a 1000 mm. Convertible = lo que §1 convierte.

| Qué | Cifra |
|---|---|
| Convertibles con **todas** las piezas bien | ≥ 90 %, y el A320 a 1000, 1200 y 1500 mm |
| No convertibles | 100 % con su mensaje; ninguna excepción ni espera sin fin |
| Pieza bien | 0 aristas abiertas, 0 múltiples, 1 cuerpo, orientada, cabe en la cama elegida (girándola) |
| Grosor (rayos, 1 500 por pieza) | El 99 % ≥ 0,9 × pared; en tapa, elevador y alerón, ≥ 0,8 × |
| Piel | Mitad ≤ 0,02 mm · 90 % ≤ 0,2 mm · ≥ 93 % a ≤ 0,5 mm (hoy 94 en el A320) · nada a más de 5 mm salvo lo que se dijo que se quitó |
| Laminador | A320 y 5 modelos públicos enteros por `decision/laminar/laminar.sh`: salida 0, sin avisos. Con piezas del caza ya sale **(medido: 5 piezas)** |
| Peso | «≈» a ±6 % del hecho; el hecho = suma de volúmenes × densidad |
| Equilibrio | El de `equilibrio()` ± 1 mm, con las piezas hechas |
| A320 a 1000 mm | ≈ 1 010 g, ≈ 42 km/h, ámbar, y una propuesta que baje ≥ 2 km/h |
| Tiempo (2 Workers) | Avión con cortes ≤ 3 s · A320 entero ≤ 40 s con carga ≤ 20 (hoy 17 s **(medido)**) · cambiar alerones ≤ 10 s |
| Memoria | ≤ 1,5 GB en PC (hoy 1,36) · ≤ 700 MB con 1 Worker y rejilla 0,8 (hoy 630) |
| Página | Ninguna tarea > 100 ms · cancelar libera los Workers en < 200 ms · 0 peticiones de red con un modelo abierto |
| Rehacer | Cambio de alerón: sólo cambian las `key` del ala donde está. Rehacer una pieza con la misma `key` da el mismo volumen (± 0,01 %) |
| Lo de antes | «Usar de guía» y «Hacer uno parecido» pasan `test_import.py`; los 37 aviones, iguales |

## 9. Reparto
Base común, la prepara quien llegue primero (**`tree` no existe todavía y quedan 16 GB, no 30**):
```
cd <proyecto> && flock build/pendientes/convertir/.lock sh -c '[ -d build/pendientes/convertir/tree/app ] || rsync -aR --exclude __pycache__ --exclude ".env*" --exclude "*.png" app mech3d data/airfoils docs/avion/tests docs/avion/specs docs/avion/PROGRESO.md docs/avion/home deploy/precompute.py build/pendientes/convertir/tree/'
```
- **E1, geometría** (`importconvskin.js importconv_worker.js importconv.js importconvzip.js`): §5, §6.7–8, tiempos, memoria y corpus. **Lo primero**: subir `protoA` con los nombres nuevos y dejar en `pruebas/` un `L` y las piezas del caza, para que E3 no espere. Puertos 8420–8426.
- **E2, estructura y vuelo** (`importconvplan.js importconvfly.js importconvkit.js importrefine.js`): §3 (`norm`, choques), §4, §6.1–6. Parte de `protoA/plan.js`, `protoB/refinar.mjs` y `decision/mezcla.mjs`. Puertos 8427–8433.
- **E3, interfaz** (`importconvui.js importconv.css ganchos.py`): §2, §3 (controles, deshacer, guardar), §7. Contrato del rediseño: un amarillo, sin emojis, botones ≥ 44 px en táctil. 360, 390, 768 y 1280 px, dos idiomas, teclado y foco, consola limpia, 10 veces abrir y cerrar sin dejar Workers ni WebGL. Puertos 8434–8441.
- Quien necesite un cambio en archivo ajeno, lo pide; no lo edita. Integración: 8442–8449. Un Chrome cada uno; 2 procesos pesados entre todos.

## 10. Sin probar
Imprimir, encajar, resistencia y vuelo. Teléfonos, Safari y Firefox. Más de 57 000 triángulos. Otro modelo real: sólo el A320; los demás los dibujamos nosotros, así que el 90 % es de ese corpus, no de internet. La cuna, los cuernos y la bandeja no existen aún. Antes de quitar «beta»: imprimir una unión de cuerpo, una de ala con cuna y un alerón.

## 11. Después (en este orden de recorte)
Imanes en la tapa · mover cortes arrastrando (queda el deslizador) · varias conversiones guardadas · 3MF · modelos de más de 150 000 triángulos sin reducir · montantes de biplano · alas volantes · turbina dentro del cuerpo con tomas de aire · engrosar alas de lámina · tren propio · góndolas y puntas dobladas en el gemelo.
