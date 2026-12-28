# Taller de aviones RC — ANEXO 2: vista detallada tipo slicer, refuerzos editables, piezas con info

Lo que pidió el usuario (literal, resumido): "poder ver a través, ver las juntas, saber cada tamaño, separar, darle clic y que me muestre la info
de esa parte, poder seleccionar dónde están los refuerzos, ver el modelo en detalle; tener varias vistas como en un slicer: ver sólo los soportes,
sólo las juntas, detalle de cómo quedaría; formas 3D con más detalle, que se vean bien".
Base: plane_spec.md (contrato original) + plane_spec_flyingwing.md (alas volantes). Esto AÑADE; no rompe nada de lo anterior.

## A. Diseño (JSON) — campos nuevos
- `wing.structure.rib_stations`: lista de estaciones Y (> 0, se espejan) donde van las costillas, o `null` = automáticas cada `rib_spacing`.
  Igual en `htail.structure.rib_stations` (Y) y `vtail.structure.rib_stations` (alturas Z relativas). Una costilla siempre se añade sola a cada lado
  de cada corte (dentro del collar de la junta), no hace falta listarlas.
- `spars[]` ya existe (`pos`, `d`); la página permite añadir/quitar/mover. Diámetros típicos de tubo de carbono: 3, 4, 5, 6, 8, 10 mm.
- Valores por defecto MÁS LIGEROS (servidor y plantillas de la página iguales): `structure: {mode: "shell", wall: 0.8, rib_spacing: 70, rib_t: 0.8}`
  en el ala; material PLA. Objetivo: el entrenador de 1 m impreso < 900 g.
- `print.fit_diagonal` (bool, por defecto true): una pieza "cabe" si cabe recta o girada 45° sobre la cama (regla del anexo de alas volantes).

## B. Respuesta de `POST /api/plane/build` — campos nuevos por pieza
```json
{
  "features": [ {"kind": "rib|spar|joint|socket|hole|firewall|hinge", "mesh": {"v": [...], "i": [...]}} ],
  "info": {
    "dims": [dx, dy, dz],                 // caja en posición de ensamble (mm)
    "print_size": [a, b, c],              // ya existía; tamaño en su postura de impresión
    "volume": mm3, "mass_g": g, "material": "PLA",
    "wall": 0.8, "ribs": 4, "rib_stations": [..],
    "spars": [{"d": 6, "pos": 0.28, "length": 167.0}],      // tramo de larguero que atraviesa esta pieza
    "joints": [{"with": "Ala derecha 2", "kind": "espiga (macho)|hueco (hembra)|pasadores|a tope", "at": "Y = 167 mm", "len": 12, "clear": 0.2}],
    "orientation": "De pie sobre la cara de la raíz (sin soportes)",
    "print_min": 95,                      // minutos estimados (volumen / 7 mm³/s + 15 % de movimientos), redondeado
    "notes": ["..."]
  },
  "print_matrix": [16 números column-major]  // transforma la pieza de su posición de ensamble a su postura de impresión, apoyada en Z = 0 y centrada en (0,0)
}
```
y a nivel superior:
```json
"extras": [ {"kind": "rod|pin|joiner", "name": "Tubo de carbono Ø6 × 501 mm (ala)", "d": 6, "length": 501, "mesh": {...}} ]
```
(piezas NO impresas: tubos de carbono de los largueros y de la llave, pasadores; para verlas en la vista y en la lista de compra).
- Qué es cada `feature` (son ayudas visuales en posición de ensamble; NO hace falta que sean exactas al 0.01, sí que estén donde están de verdad):
  `rib` = costillas (losas ∩ interior), `spar` = tubo/refuerzo alrededor de cada larguero dentro de la pieza, `joint` = espiga/manguito/collar
  macho de la pieza, `socket` = el hueco hembra como sólido "fantasma", `hole` = agujeros de larguero / pasadores como sólidos fantasma,
  `firewall` = placa del cortafuegos, `hinge` = línea/hueco de bisagra de un mando.
  La malla completa de la pieza (`mesh`) sigue siendo la pieza real (la "piel" incluida).
- Rendimiento: usar TODOS los núcleos (16): construir piezas/superficies en paralelo con procesos (p. ej. `concurrent.futures.ProcessPoolExecutor`
  con fork, devolviendo sólo arrays teselados y números — no objetos OCC), objetivo < 12 s para el entrenador por defecto. Sin `nice`.
- Mallas más bonitas: tolerancia 0.05 mm / 0.2 rad para la piel; las features pueden ir a 0.1 / 0.3.

## C. Vista (página)
Barra «Vista» encima del 3D (como un slicer), con estado guardado en localStorage:
- **Sólido** (normal) · **Rayos X** (piel transparente ~0.15, sin escribir profundidad, aristas finas; features opacas de colores; tubos de carbono negros)
  · **Refuerzos** (sólo costillas + largueros + tubos, con la silueta fantasma de la piel) · **Juntas** (sólo espigas/huecos/pasadores + silueta;
  etiqueta en cada corte: "Espiga 12 mm, holgura 0.2") · **Corte** (plano de sección X / Y / Z con deslizador, la cara cortada se ve de otro color —
  material DoubleSide con color de cara trasera o tapa con stencil) · **Capas** (de la pieza seleccionada en su postura de impresión: deslizador de
  altura como un slicer, colores por altura, "capa 120 de 1250 (0.2 mm)") · **Cama** (todas las piezas en su postura de impresión, cada una sobre su
  cuadro de cama con las medidas de la impresora, rojo si no cabe).
- **Leyenda** con casillas y colores (como los tipos de línea de un slicer): Piel, Costillas, Largueros, Juntas, Huecos, Mandos, Fuselaje, Varillas de carbono.
- **Clic en una pieza** → resaltada (contorno/emisivo) + tarjeta de info: nombre, medidas (mm, a × b × c), peso, material, tiempo estimado, juntas
  (con quién y de qué tipo), largueros que la cruzan, costillas, postura de impresión; botones «Ver sola», «Ver en la cama», «Ocultar», «📏 Medidas»
  (cotas sobre su caja con etiquetas). Al pasar el ratón: nombre en un globo. Esc = quitar selección. Clic en la lista de piezas = lo mismo.
- **Separar**: deslizador 0–100 % (las piezas se separan a lo largo de las normales de sus cortes), no sólo un botón.
- Funciona tanto con la vista previa instantánea (sin juntas reales: sólo piel/mandos/largueros/costillas aproximados calculados en el navegador) como
  con «Piezas reales» (/build). Si un modo necesita piezas reales (Juntas, Capas, Cama) y no hay, muestra un botón «Generar piezas reales».
- **Calidad visual**: entorno PMREM (`RoomEnvironment`), `MeshPhysicalMaterial` tipo plástico (algo de clearcoat), normales con pliegue
  (`BufferGeometryUtils.toCreasedNormals` ~30°) en las mallas del servidor, aristas suaves (`EdgesGeometry` umbral ~25°), tone mapping ACES,
  sombras suaves sobre el suelo, antialias; la vista previa con más secciones a lo largo de la envergadura. Liberar geometrías al regenerar.
- `window.plane` añade: `viewMode(name)`, `select(pieceId|null)`, `selected()`, `info(pieceId)`, `explodeAmount(0..1)`, `legend(kind, bool)`, `section(axis, pos)`.

## D. Editor de refuerzos (página, paso Ala y Cola)
- Dibujo 2D (SVG) del perfil de raíz con los largueros como círculos: arrastrar para mover (pos 0.08–0.75), «+ Larguero», ✕, Ø en un desplegable
  (3/4/5/6/8/10 mm), y la pared interior dibujada (para ver si el tubo cabe: aviso si el Ø + 2·1.2 no cabe en el espesor en esa posición).
- Tira en planta (SVG) de la semiala con las costillas como líneas y los cortes como líneas discontinuas: clic = añadir/quitar costilla, botón
  «Automáticas cada N mm» (vuelve a `rib_stations: null`). Al pasar el ratón por una costilla, se resalta también en el 3D.
