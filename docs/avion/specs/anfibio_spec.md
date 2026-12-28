# Hidroavión anfibio (`amphibian`): contrato

Tipo nuevo de la galería y fuselaje elegible en Avanzado. Impresora 3D y foamboard; balsa no (lo dice la página). **Beta: nadie lo ha hecho, volado ni puesto en el agua.**

**Datos** (`data/fuselages.json`, fila `amphibian`): `hull` (es un casco; sustituye a preguntar por `flying_boat`), `dome` (su propia burbuja: fila `cockpit`), `pylon_fair` (pilón carenado por defecto) y `sponsons` (aletas flotantes). Tabla `sponson`: sección `[u, arriba, abajo]`.
**Diseño JSON**, los dos opcionales: `fuselage.sponsons.on` (sí por defecto, sólo en fuselajes con esa fila) y `engines.fair` (con `layout: "pylon"`, en cualquier fuselaje). Normalizado, `fair` sólo se escribe si es verdadero: los 36 de antes dan lo mismo.
**Tipo** (`data/types.json`): campos nuevos `beta` (frase que enseña la galería) y `fin_sweep` (flecha de la deriva en cola en T, fracción de la altura).

**Fórmulas**, iguales en `mech3d/aircraft_amphi.py` y `amphi.js`:
- Aleta: `y0 = ancho/2`, `y1 = y0 + out·ancho`, `v = (y − y0)/(y1 − y0)`, `k = v^e`; cuerda `c0·(1 − (1 − tip)·k)`, borde de ataque `x0 + sweep·(c0 − c)`, altura `z0 + dz·v`, grueso `th·(1 − (1 − tt)·k)`.
- Dos espigas de 18 × 3,2 mm que entran 8 mm en el costado; si un corte del fuselaje pasa cerca, se corren `tenon_len + 13` mm.
- Pilón: base de 1,75 cuerdas y 1,3 gruesos de la unión con la góndola, adelantada `0,375·cuerda + 0,24·N`; recto entre las dos. El motor va en `0,62` de la cuerda raíz del ala (0,35 en el pilón de siempre).
- Foamboard (`foam_amphi.py`): caja por aleta y dos varillas Ø3 que cruzan el casco.

**Reglas:** sólo ala alta y una sola ala (`partWhy`, aviso `B20`, `amphi.hit`). El tren «Casco» no pone flotadores de punta. Con Triciclo o Patín de cola lleva ruedas fijas además de las aletas; tren retráctil no hay.

- El anfibio siempre lleva cola (sin ella el ala llega al pilón) y nunca cabina abierta (el apoyacabezas pisa el pilón): `partWhy` lo dice.
- Largo mínimo del fuselaje: 3,25 cuerdas raíz del ala, con tope de 0,86 envergaduras; así, con ala en flecha o quebrada, la hélice y el borde de salida no tocan la deriva.
- El aviso Beta (`types.json`, `beta`) sale en la galería, en Simple, en Avanzado y en la portada (lista y paso del tamaño). El LEEME y la guía de foam piden agua en calma, y con ruedas fijas, pista.

**Flotación** (hidrostática por puntos, `prueba/agua.py`; el alto del CG es estimado): flota con el morro unos 6° arriba y se endereza solo de 2° a 20° en los tres tamaños. No se ha calculado el despegue del agua ni las olas. El brazo que lo endereza es de 5 a 10 veces menor que el del hidroavión de flotadores en las puntas (a 8°: unos 11 mm a 1 m y 23 mm a 1,45 m, frente a 94 mm a 1,25 m): sólo agua en calma.
