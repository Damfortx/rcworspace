# Avión de dos fuselajes (`twin_body`): especificación, sin construir

Pedido el 24 dic 2026 (Reddit): dos cuerpos completos unidos por el ala central y el estabilizador, un motor en el morro de cada uno. Genérico, sin nombres reales. Es distinto de «Góndola y doble larguero» (`twin_boom`), que ya existe.

## Por qué no se hizo junto con el anfibio
El motor de piezas impresas lo aguanta; lo demás del taller, no sin rehacer partes:
- **Impresora 3D: probado que sale.** `build/pendientes/anfibio/prueba/proto_doble.py` construye el ala y la cola sin fuselaje, construye un solo cuerpo como si fuera un avión normal y lo pone en ±190 mm: 32 piezas, 42 parejas cercanas, ninguna se pisa. No hizo falta cambiar `aircraft_body.py`.
- **Foamboard: hay que rehacer.** `foam_v3.Box` es UN cuerpo en y = 0 (ranuras del ala, quilla, cola, cuadernas), y de él cuelgan los planos, el armado paso a paso (`foam_fold.py`), la guía y el orden de montaje. La placa de cola lleva una quilla en el centro, no dos.
- **Servos y mandos:** bandeja, varillas y mezclas suponen un fuselaje (`radio_build.py`, `radio_links.py`); aquí hay dos timones de dirección, uno en cada cuerpo, y un solo elevador en medio.
- **PicaSim, equilibrio y página:** masas, ruedas, siluetas, tapa, cabina y avisos se piden al fuselaje en y = 0 (unas cien consultas entre `bodygeo.js`, `geom.js` y `sizing3.js`).
Un tipo de la galería tiene que salir entero por los dos métodos: con sólo la mitad, el principiante se queda con planos que no casan.

## Cómo hacerlo: el «avión virtual de un cuerpo»
Campo nuevo, opcional: `fuselage.twin = {"on": true, "y": 190}` (y = distancia del centro a cada cuerpo). Sin él, nada cambia.
1. `half(d)`: el mismo diseño con un solo cuerpo en y = 0, motor en el morro y cola convencional. De él salen fuselaje, cabina, carenado, tapa y tren.
2. Ala y colas salen del diseño de verdad, como si no hubiera fuselaje (`F = None`).
3. Todo lo de `half(d)` se traslada a +y, y su espejo a −y. Ids `fusR_1`, `fusL_1`…; nombres «Fuselaje derecho 1 (morro)».
4. **Condición para que el asiento del ala sirva en ±y:** entre los dos cuerpos y hasta `y + ancho/2 + 10` el ala es recta: misma cuerda, sin flecha, sin diedro y **sin torsión**. Es `wing.shape = "panels"` con el primer quiebro ahí; la torsión tiene que empezar en ese quiebro (hoy empieza en el centro: campo nuevo `twist_from`).
5. Cola: `tail.type = "twin"`, `fin_y = y`, estabilizador rectangular de `2·y + 60 a 90 mm`. El elevador va sólo entre los dos cuerpos: hace falta `start`/`end` en `htail.elevator` (hoy ocupa todo el largo).
6. Motores: `engines.layout = "nose"` cuenta 2; las hélices giran al revés una de otra. Separación: `2·y ≥ hélice + 40`.
7. Tren: patín de panza o una rueda por cuerpo delante y patín de cola. El tren de siempre (dos ruedas por cuerpo) no sirve.
8. Foamboard: `build(half(d))` da la caja, con cantidades × 2; la placa de cola se dibuja con dos ranuras de quilla en ±y, y el ala con dos asientos. En el armado, «Haz dos cuerpos iguales», y luego «ala por los dos», «cola por los dos».

## Tipo propuesto
| campo | valor |
|---|---|
| id / categoría / nivel | `twin_body` · raros · Exigente |
| nombre | «Avión de dos fuselajes» / "Twin-fuselage plane" |
| envergadura mínima / ideal / máxima | 1200 / 1500 / 1900 mm |
| cuerpos | `racer` o `sport`, largo 0,62 b, separados 0,25 b entre centros |
| ala | media-baja, alargamiento 8, tramo central recto de 0,36 b, diedro 4° fuera |
| cola | dos derivas y un estabilizador entre ellas; Vh 0,5, Vv 0,04 |
| hélice | 0,15 b cada una · carga 48 g/dm² |
| batería | una por cuerpo, iguales; con una sola en el centro no hay dónde ponerla |
Son números de partida, sin calcular con el asistente.

## Orden y tamaño
1) `half(d)`, piezas impresas y paridad con la página. 2) Tamaños, equilibrio con dos baterías, siluetas y galería. 3) Foamboard: caja × 2, cola, armado y guía. 4) Servos y PicaSim. 5) Textos, portada y `precompute`.
El 1 es corto; el 3 es el grande. No enseñarlo en la galería hasta tener 1–4.

## Riesgos
- Con dos motores, si se para uno el avión gira hacia ese lado: avisarlo.
- El ala central carga con los dos cuerpos al aterrizar de lado: el larguero tiene que pasar entero de un cuerpo al otro (corte de la cama fuera de ese tramo o llave larga). Con cama de 220 mm hay que cortar en el centro: calcular la llave.
