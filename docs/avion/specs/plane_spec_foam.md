# Taller de aviones RC — ANEXO 5: no sólo impresora 3D → planos para FOAMBOARD

Pedido del usuario (literal): "y no sólo nos limitemos a impresora 3d, también agrega la opción para que genere los planos para foamboard si es posible".
Se suma a los anexos anteriores. El diseño aerodinámico es el mismo (ala, cola, fuselaje o ala volante, mandos); cambia CÓMO se fabrica.

## A. Diseño (JSON)
```json
"build": {"method": "print3d" | "foamboard"},
"foam": {"thickness": 5, "sheet": [508, 762], "paper": true,
         "wing_method": "ft_fold" | "kfm2" | "flat", "fuselage_method": "box" | "pod",
         "spar": "foam_box" | "carbon" | "skewer", "page": "A4" | "Letter", "overlap": 10}
```
- `thickness`: 3, 5 (foamboard con papel tipo Dollar Tree / Flite Test), 6 (Depron/EPP sin papel). `sheet`: tamaño de la plancha (por defecto 508×762 = 20"×30").
- `wing_method`:
  - `ft_fold` = ala plegada estilo Flite Test: una sola lámina por tramo que forma intradós + borde de ataque redondeado (cortes A/B: "corte hasta el papel" y
    "quitar una tira de espuma dejando el papel") + extradós, con un larguero de espuma en caja (o tubo) y el pliegue en el ~25–30 % de la cuerda. La lámina desarrollada
    mide cuerda del intradós + longitud de arco del extradós del perfil (calculada sobre el perfil real escalado, con compensación de espesor).
  - `kfm2` = Kline-Fogleman: placa inferior completa + escalón superior de una capa desde el borde de ataque hasta ~50 % de la cuerda (ideal para principiantes y alas volantes).
  - `flat` = placa plana (sólo para modelos pequeños < 700 mm; avisar).
- `fuselage_method`: `box` = caja de 4 paneles (laterales con el perfil lateral del fuselaje, piso y techo con la planta) + cuadernas (cortafuegos, una delante y una detrás del ala)
  con lengüetas; `pod` = "power pod" (caja corta para motor/batería/electrónica) + un palo/viga de cola (tubo de carbono o espuma doble) donde va la cola.
- `spar`: `foam_box` (larguero en U/caja de espuma, plano incluido), `carbon` (ranura para tubo/pletina), `skewer` (palito de brocheta, ranura).

## B. Planos (servidor: módulo NUEVO `mech3d/foamboard.py` + rutas en `app/aircraft_api.py`)
- `POST /api/plane/foam` (cuerpo = diseño) → `{"sheets": [{"w","h","parts":[{"id","name","qty","mirror": bool,
  "paths": [{"type": "cut|score|bevel|ref|text", "pts": [[x,y],...], "closed": bool, "text"?: "..."}], "bbox": [[x0,y0],[x1,y1]], "area_mm2"}]}],
  "parts": [...], "summary": {"sheets": n, "foam_area_dm2", "glue_m", "notes": [...]}, "warnings": [...]}` (mm; coordenadas de cada plancha con el origen abajo-izquierda).
- Tipos de línea (iguales en PDF/SVG/DXF/página): **cut** = cortar del todo (negro continuo 0.3 mm) · **score** = "corte hasta el papel" / pliegue (azul discontinuo) ·
  **bevel** = bisel 45° de una bisagra o de un pliegue en V (rojo punto-raya, con una flecha que indica de qué cara) · **ref** = línea de referencia/posición donde va otra pieza
  (gris fino, con su nombre) · **text** = etiqueta (nombre de la pieza, "×2 (una en espejo)", dirección del papel).
- Piezas mínimas: cada tramo de ala (lámina desarrollada o placas KFm) — si la semiala no cabe en la plancha, se parte en tramos con línea de unión y una "llave" de espuma;
  larguero de espuma (si `foam_box`); alerones/flaps/elevones = parte de la lámina con su línea de bisagra en bisel (no piezas sueltas, salvo que el método lo pida);
  estabilizador y deriva (placas con bisel de bisagra); fuselaje (laterales, piso, techo, cuadernas con agujeros de la bancada del motor, o power pod + viga); winglets;
  plantillas de diedro (escuadra en papel con el ángulo); marcas del CG en el intradós.
- Acomodo en planchas: empaquetado por estantes con giro de 90° permitido y 5 mm entre piezas; respeta la dirección del papel si importa (pliegues paralelos al lado largo).
- `POST /api/plane/foam/pdf?page=A4|Letter` → PDF VECTORIAL escrito a mano (sin librerías nuevas: operadores PDF `m l S` en puntos = mm·72/25.4), escala 1:1, en mosaico de hojas
  con `overlap` mm de solape, marcas de corte/unión en las esquinas, rejilla de páginas "A1, A2, B1…", en CADA hoja un cuadrado de control de 100 × 100 mm ("mide esto: debe dar
  100 mm; imprime al 100 %, sin ajustar a la página") y la leyenda de líneas; una primera página de portada con el mapa de hojas, la lista de piezas, materiales y pasos.
- `POST /api/plane/foam/svg` → ZIP con un SVG a tamaño real por plancha (unidades mm, `width="508mm"`) y `POST /api/plane/foam/dxf` → ZIP con un DXF por plancha (`ezdxf` ya está
  instalado; capas CUT, SCORE, BEVEL, REF, TEXT con colores), más `LEEME.txt` con el orden de armado (en español, para principiantes).
- `stats`/avisos: peso estimado en espuma (5 mm foamboard con papel ≈ 0.18–0.2 g/cm² — investiga el valor; Depron 6 mm ≈ 40 kg/m³) en vez del peso impreso; avisos si una pieza
  no cabe ni partida, si el perfil es demasiado fino para un ala plegada (espesor < 2·thickness + 2), si `flat` en envergadura grande.
- Investiga en la web los métodos reales (Flite Test "A-fold / B-fold", "FT power pod", KFm) para que los planos sean construibles de verdad; cita las fuentes en el LEEME.

## C. Página
- Selector de fabricación arriba (o en el paso 1): «🖨 Impresora 3D» / «📐 Foamboard (planos para cortar)». En foamboard los pasos 4–5 pasan a «Método» (ala plegada / KFm /
  placa; caja / power pod; larguero; grosor y tamaño de plancha) y «Planos».
- Visor de PLANOS 2D (módulo nuevo, p. ej. plans.js): las planchas lado a lado con sus piezas (SVG con zoom y arrastre), leyenda de líneas con casillas, al pasar el ratón
  se resalta la pieza y su nombre, clic → tarjeta con medidas, cantidad, dónde va; botones «Descargar PDF para imprimir (A4 / Carta)», «SVG tamaño real», «DXF (láser/CNC)»,
  y el resumen ("Necesitas 3 planchas de 51×76 cm"). La vista 3D en foamboard muestra el avión hecho de placas (paneles con grosor, el ala plegada) para ver cómo quedaría.
- `window.plane` añade: `method(name)`, `foamPlans()` (promesa con la respuesta de /foam), `plansView()`.
