# «Trazar en la plancha»: contrato servidor ↔ página (v1)

`POST /api/plane/foam/trace` · cuerpo = el diseño (como `/foam`) + `trace` opcional:
```
trace: {sheet:[ancho,alto] mm, thickness, board:'white'|'black'|'blackcore', round:'easy'|'exact', origin:'bl'}
```
Lo que falte sale de `foam` del diseño (`sheet`, `thickness`). Errores: 400 con `detail` en español (como las demás rutas).

**Medidas**: SIEMPRE mm, desde la esquina de abajo a la izquierda de la plancha tal como se dibuja (x → derecha, y → arriba). «Medir desde otra esquina» lo
hace la página (`w - x`, `h - y`): los textos nunca llevan coordenadas, sólo letras y largos. `easy`: enteros; `exact`: de medio en medio milímetro.
Muestras: `docs/avion/tests/trace/entrenador.json` y `biplano_negro.json` son respuestas reales completas; `mini_*.json`, hechas a mano (pequeñas; tabla de costilla y espejo).

## Respuesta
`hash` = huella de lo PEDIDO (diseño entero + opciones). `plan` = huella de lo que se MARCA Y CORTA (piezas, medidas y pasos): otro nombre, otra pintura u otro color de plancha
no la cambian; otra plancha, otro grosor u otro avión, sí. El progreso guardado en la página va con `plan`.
(Tarda de 1 a 6 s la primera vez; después sale de la memoria del servidor.)
```
{version:1, hash, plan, name, type, round, grid:1|0.5, board, thickness, slot,          // slot = ancho entero de las ranuras
 sheet:{w,h,name}, count,                                                       // count = nº de planchas que hay que comprar
 sheets_over,                                                                   // cuántas de ellas tienen que ser mayores (sheets[].over)
 buy:[texto…], tools:[{id,text,why}], notes:[texto…], warnings:[texto…],
 stats:{pieces, copies, masters, templates, points, measures, points_all, measures_all, saved, saved_pct, steps, points_print, points_opt},
     // points = marcas que hay que medir (letras + filas de tabla); measures = medidas distintas (x o y) sumadas por plancha;
     // *_all = lo mismo si NO se usaran plantillas; saved = points_all − points; points_print = puntos del plano de imprimir (para comparar); points_opt = marcas opcionales, no contadas
 pieces:[{id, num, name, name_mirror, qty, group, how, template_of, mirror, dims:[w,h], points, sheets:[n…], items:[id…],
          mates:[{piece, num, name, kind, what}], where, note}],
     // how: 'trace' (la primera se mide; las demás copias se calcan de ella) · 'template' (todas se calcan de template_of) · 'buy' (no es de foam)
     // mirror: alguna copia va al revés (dándole la vuelta a la plantilla)
 sheets:[{n, w, h, over, items:[ITEM…], steps:[STEP…]}],
 errors:{max_mm, per_piece:{id:mm}, fits:{tabs, tab_min, tab_max}}}
```
### ITEM: una pieza colocada en la plancha
```
{id:'side_1.2', piece:'side_1', num, name, copy, how:'trace'|'template', from:'side_1.1'|null, flip:bool, turn:0|90|180|270,
 anchors:['A','D'],                    // sólo 'template': con esos 2 puntos medidos la plantilla queda en su sitio
 bbox:[x0,y0,x1,y1], label:{x,y,r},    // r = radio libre alrededor de la etiqueta (mm)
 points:[{id:'A', x, y, opt?}…],       // opt: sólo hace falta para una línea opcional
 lines:[LINE…], curves:[CURVE…], loops:[{id:'out'|'h1'…, role:'outline'|'hole', seq:['l1','c1','l2'…]}],
 strips:[{id:'s1', lines:['l7','l8'], w, what:'foam'|'paper', poly:[[x,y]…]}],
 checks:[{a:'A', b:'C', len}]}
```
- Los puntos de una copia calcada llevan las MISMAS letras que los de la primera (para poder medirla si se prefiere).
- **LINE** `{id, type, from, to, len, loop?, side, edge?, shared?, gauge?, strip?, name?, opt?}`
  - `type`: `cut` cortar del todo · `score` corte hasta el papel de la otra cara (pliegue) · `strip` borde de una tira que se vacía · `bevel` bisel 45° (bisagra) · `pencil` sólo lápiz.
  - `side`: `front` (la cara que se ve al trazar) o `back` (por la otra cara; las medidas ya valen para el dibujo). Hoy todas las piezas se trazan y se marcan por una sola cara: `back` está reservado y no sale.
  - `edge:true`: cae en el canto de la plancha: ni se dibuja ni se corta. `shared:'otro_item'`: ese corte también separa a la pieza vecina: se corta una vez.
  - `gauge:{d:5}`: paralela al borde de la pieza a `d` mm; se marca apoyando un trozo de foam de canto, sin medir. `from`/`to` son `null` y trae `pts:[[x,y]…]`.
- **CURVE** `{id, kind, type, loop?, side, …}`
  - `kind:'arc'`: `{center:'M', r, from, to, ccw}` (compás, vaso, moneda: `d` = diámetro). Círculo entero: `{full:true, center:'M', r, d, drill?}` (`drill`: agujero pequeño, se hace con un pincho).
  - `kind:'ordinates'`: tabla: `{from, to, base:{x,y,along:'x'|'y',dir:1|-1,up:1|-1}, rows:[{d,h,x,y}…]}`. Desde `base` se avanza `d` a lo largo de `along` (sentido `dir`)
    y se marca a `h` (sentido `up`) en perpendicular; `x,y` es ese mismo punto ya calculado. La curva va `from` → filas en orden → `to`, con tramos rectos.
- `loops[].seq` recorre el contorno en orden; cada línea o curva va de `from` a `to` en ese sentido. Con esto y los puntos se reconstruye la pieza entera.

- `opt:true` en puntos, líneas y curvas = **no hace falta medirlo**: ayudas a lápiz (dónde va una cuaderna, el CG) y los tornillos del motor (`curve.name:'tornillo del motor'`, `type:'cut'`,
  `drill`): se marcan con el propio soporte del motor; si no se tiene a mano, sus puntos están ahí. Los cortes `opt` siguen estando en el paso de cortar.
- `own:{points,lines}` (sólo en alguna pieza calcada de OTRA distinta): lo que la plantilla no trae y sí hay que medir (sus agujeros o marcas propias).
- Los puntos de dentro de una pieza calcada se pasan pinchando con un alfiler a través de la plantilla.

### STEP
```
{n, phase:'marcar'|'medio'|'cortar'|'bisel'|'quitar', pass, item, piece, title, text, points:[…], lines:[…], curves:[…], check:{a,b,len}|null, tip?, what?}
```
- `what:'paper'` (fase `quitar`): se despega sólo el papel de arriba en las zonas `strips[].what=='paper'` de la pieza; `lines` = las rayas de lápiz hasta donde llega.
- Alas nuevas (`foam_wing.py`): las líneas a lápiz «raya de la cuña» (hasta ahí se despega el papel y desde ahí se lija) y «sitio del alma» sí se miden.
Orden de la plancha: primero las piezas que se miden (marcar todo → medio grosor → tiras → biseles → cortar: agujeros y luego contornos). Si en la misma plancha hay piezas que se
calcan de otra recién cortada, van en `pass:2` con el mismo orden (`pass:3`: se calcan de una de las de `pass:2`). Un paso = una frase. `n` empieza en 1 en cada plancha.

## Cómo se consigue que encaje (resumen para quien toque `foam_trace.py`)
- `foam_fold.pieces/joints_of` dicen dónde va cada cara en el avión y qué toca con qué. Cada eje de cada pieza se redondea con la **regla** del eje del avión al que va paralelo: la misma cota
  da el mismo entero en todas las piezas. Las que van inclinadas toman la regla de la pieza con la que se tocan, o una propia.
- Pestaña/ranura: la ranura se dibuja con lo que mide la pestaña YA dibujada y con el grosor en enteros (`slot`; con 5,2 mm sigue siendo 5: el foam cede 0,2).
- Donde el canto de una pieza llega de lado a lado de otra (cuaderna en piso, techo o costado) hay un «clavo»: el borde simplificado pasa por el número de esa cuaderna (± un tercio de la tolerancia).
- Prueba: `docs/avion/tests/test_foam_trace.py` (vuelve a dibujar todo sólo con la respuesta).
