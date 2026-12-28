# Servos y mandos: contrato servidor ↔ página ↔ PicaSim (S → U, P)
Publicado el 22 dic 2026. Código: `mech3d/radio_links.py` (ya calcula todo lo de los apartados 1–5). Tabla común: `app/static/plane/data/servos.json`.
Ejemplos resueltos: `docs/avion/tests/radio/aleron_ala.json` y `timon_flecha.json` (`radio_in` → `check` + `cases` con θ, δ y los puntos A y H de la varilla + `curve` θ→δ). La página debe dar lo mismo a ≤ 0,01° y ≤ 0,01 mm.

## 1. Marcos y signos (únicos para todos)
- Mundo: **X hacia la cola, +Y a la derecha, Z arriba**, mm. Ángulos en grados. Giros con la regla de la mano derecha sobre su eje.
- **Mando δ > 0 = borde de fuga ARRIBA** (alas, estabilizador, cola en V a los dos lados, spoiler abierto) **o a la DERECHA** (derivas). El eje `hinge.e` ya viene orientado para que girar +δ alrededor de él haga eso (tiene Y < 0 en las horizontales, Z > 0 en las derivas). Sirve igual para mover la malla: gira los vértices del mando δ alrededor de la recta (`hinge.a`, `hinge.e`).
- **Servo θ > 0 = antihorario mirando el brazo desde arriba** (mano derecha sobre `shaft.axis`, que sale de la caja hacia el brazo). θ = 0 es el neutro montado.
- **Palancas** −1…1: `ail` + = derecha; `ele` + = palanca ATRÁS (morro arriba); `rud` + = derecha. `thr`, `flap`, `spoiler` 0…1.
  Ojo: en EdgeTX el elevador hacia DELANTE da valor positivo; la tabla de canales ya lo dice.
- Sentido correcto: derecha → alerón derecho δ > 0 e izquierdo δ < 0; atrás → elevador δ > 0 (canard: δ < 0); timón derecha → δ > 0. Cola en V normal, timón derecha → lado derecho δ < 0 y lado izquierdo δ > 0; en V invertida, al revés.

## 2. Bloque `radio` del diseño (lo que se guarda)
```
radio: {on:true, mode:1|2, mix:'auto'|'normal'|'flaperon',
 servos:[{id, type:'3.7g'|'5g'|'9g'|'9g_metal'|'12g'|'17g'|'std', mount:'wing'|'tail'|'fuselage', surface:'wing'…|null, side:'R'|'L'|'C',
          at:0..1|null, pos:{x,y,z}|null, turn:'up'|'down'|'right'|'left', flip:bool, ch:1.., reverse:bool,
          arm:{len, hole, side:1|-1, angle0}, links:[idEnlace…]}],
 links:[{id, servo, control, rod:{kind:'wire'|'carbon'|'pull', d}, horn:{h, hole, side:1|-1, at:0..1|null, x_off}}],
 channels:{ail:1, ele:2, thr:3, rud:4, …}, travel:{ail,ele,rud,flap,spoiler}, expo:{ail,ele,rud}, diff:0..0.9,
 electronics:{battery:{x,y,z,g}, esc:{…}, rx:{…}}}
```
- `mount:'wing'|'tail'` = hueco en el intradós del ala / estabilizador / deriva, delante del mando del primer enlace. Lo hace la geometría de siempre: el servo va **de pie, con el brazo hacia fuera de la piel** (en la deriva, hacia la izquierda; en el espejo, hacia la derecha). Manda `at` (fracción del largo del mando); si `at` es null se usa `pos` (se proyecta). El izquierdo es siempre el espejo del derecho: al mover uno hay que mover los dos.
- `mount:'fuselage'`: `pos` = centro de la caja; largo a lo largo de X, eje hacia la cola (`flip`: hacia el morro); `turn` = hacia dónde mira el brazo.
- `arm.len` = radio del agujero usado; `arm.side` = hacia qué lado sale el brazo en neutro (ala: +1 hacia el extremo del eje; fuselaje: +1 derecha, −1 izquierda; con `turn` lateral: +1 arriba); `angle0` = grados extra del brazo en neutro.
- `horn.h` = distancia del **eje de la bisagra** al agujero usado; `horn.side` +1 extradós (derecha en la deriva), −1 intradós (izquierda). También se aceptan 'up','down','right','left'. `x_off` = agujero más atrás (+) o adelante (−) de la bisagra. `horn.at` null = justo detrás del brazo.
- `control` = `superficie.mando.lado`: `wing.ailerons.R`, `wing.c1.L` (id de `wing.controls`), `wing.elevons.R`, `htail.elevator.R`, `vtail.rudder.C` (una deriva), `vtail.rudder.L` (dos).
- El bloque se conserva en `normalize_design`. Sin `radio` (o `on:false`) no cambia nada.

## 3. Cinemática (fórmula cerrada; `radio_links.Link` = `linkgeo.js`)
Circunferencia del brazo y del cuerno: `P(a) = c + r·(cos a·u + sen a·v)`, con `v = axis × u`. Vienen en `link.geo.arm` y `link.geo.horn` = `{c, u, v, r, axis}`; `geo.len` = largo de la varilla, FIJO.
```
A(θ) = arm.P(θ)          H(δ) = horn.P(δ)          len = |H0 − A0|   (medido en neutro)
δ(θ): Q = A(θ), círculo = horn, rama = geo.sd        θ(δ): Q = H(δ), círculo = arm, rama = geo.st
  D = c − Q;  p = 2r(u·D);  q = 2r(v·D);  k = len² − r² − |D|²;  m = √(p²+q²)
  |k| > m → trabado (no hay solución);   a = atan2(q, p) + rama·acos(k/m), llevado a (−π, π]
```
- `geo.gain0` = dδ/dθ en neutro (con signo). `geo.th_lim` = [mín, máx] de θ antes de un punto muerto (varilla a menos de 15° del brazo o del cuerno). `geo.de_lim` = lo que se mueve el mando con el servo hasta ±60° sin trabarse.

## 4. De la palanca al movimiento (`radio_links.simulate` = lo que debe hacer la página y PicaSim)
```
δ* = Σ mix[palanca]·palanca ;  el término `ail` negativo se multiplica por (1 − diff) ;  se acota a range = [mín, máx]
θ  = δ* ≥ 0 ? th_up·δ*/range[1] : th_dn·δ*/range[0]      // la emisora es lineal en el giro del servo, no en el mando
si (dir > 0) == reverse → θ = −θ                          // servo al revés: así se ve moverse mal
θ acotado a th_lim y a ±60 ;  δ = δ(θ)
```
- `controls[].mix` trae grados por palanca a tope, ya con su signo por lado (alerón izquierdo `ail` negativo, V, canard, flaps negativos). `controls[].range` ya acotado (mezclas: 1,4 × el mayor recorrido).
- `controls[].follows = {id, ratio, how}`: mando sin servo propio unido a otro (las dos mitades del elevador con una varilla en U): δ = ratio·δ(id).
- Un servo con dos enlaces: el primero fija θ; el segundo se resuelve con el mismo θ.
- `expo` sólo cambia la palanca antes de entrar aquí: `s·(1−e) + e·s³`. El gas no mueve enlaces: gira la hélice.

## 5. `POST /api/plane/radio/check` (cuerpo = el diseño con `radio`; `?kind=print3d|foamboard`)
```
{ok, kind, radio (completo), 
 controls:[{id, surface, cid, side, type:'aileron'|'flap'|'flaperon'|'elevon'|'spoiler'|'elevator'|'rudder'|'ruddervator', name, pieces:[ids de /build],
            hinge:{a,b,e}, n (normal «arriba»), te (punto del borde de fuga), chord, area_mm2, span:[mm], mix, range, follows}],
 servos:[{…lo del diseño, ok, why, name, g, holes, pos (resuelto), at, pocket:{depth, protrude, full}, 
          frame:{o (centro del fondo), u (largo → eje), v (ancho), w (hacia el brazo), center, shaft:{o (centro del brazo), axis}, box:{L,W,H,ears,ear_t,ear_z,shaft_off,shaft_h,arm_w,arm_t}}}],
 links:[{…, ok, why, len, th_up, th_dn, dir:±1, reach, geo, exit:{p, dir, piece}|null, torque:{need, have, pct},
         horn:{h, hole, holes:[4 alturas], at, s, side, frame:{o (en la bisagra), x (cuerda), n (hacia el agujero), y (envergadura)}}}],
 channels:[{ch, name, servos:[ids], inputs:[{src, weight, text}], reverse, note}],
 warnings:[{id, level:'red'|'yellow'|'info', code, text, servo, link, control, fix:{label, set:[{kind:'servo'|'link'|'radio', id, set:{…}}]}|null}],
 buy:[{what, qty, detail, group}], masses:[{id, what, g, x, y, z}], mass_g, zones:{idServo:{kind:'line', a, b, ok:[[t0,t1]…]} | {kind:'box', x:[a,b], y:[a,b], z:[a,b]}}}
```
- `fix.set`: cada parche se MEZCLA (en profundidad) en el servo, el enlace o el bloque `radio`; después se vuelve a llamar a `/check`. Si `fix.auto` es true (con `set` vacío), el arreglo es llamar a `/auto` y guardar el `radio` que devuelve.
- Un servo que no cabe no rompe la respuesta: `servos[].ok=false` con `why`; su enlace también `ok=false` y sin `geo`. Comprueba `ok` antes de dibujar.
- Guarda en el diseño el `radio` que DEVUELVE `/check` (trae `pos`, `at` y `horn.at` ya resueltos y los dos lados iguales). Al arrastrar: pon `pos` y **`at:null`**, llama a `/check` y guarda lo que vuelve.
- `links[].guides` = guías interiores previstas; `servos[].cable_mm` / `extension_mm` = cable necesario y alargador que hay que comprar (0 = no hace falta). `vmax_kmh` = velocidad máxima estimada usada para la fuerza.
- `kind`: manda `?kind=`; sin él se usa `build.method` del diseño. En foamboard cambian de verdad las posiciones (la bisagra está en el papel de abajo o, en los mandos en cuña de las alas nuevas, en el de arriba, con el cuerno por debajo y detrás de la ranura; los huecos son los de los planos, el fuselaje es la caja), así que hay que pedir `auto` y `check` con el tipo que se esté viendo. Un `radio` hecho para impreso puede dar avisos en espuma y al revés.
- Sin servos en el diseño, `/check` responde 400 con un texto en español.
- Códigos: `reversed`, `bind`, `short_arm`, `short_horn`, `torque`, `rod_hits`, `no_fit`, `servo_hits`, `protrude`, `long_rod`, `near_joint`, `no_channel`, `same_channel`, `no_servo`, `rods_cross`, `spare`, `follows` (info: dos mitades unidas).
- `zones`: para arrastrar. `line`: puntos a→b del mundo, t = `at`; `ok` = tramos donde cabe.

## 6. `POST /api/plane/radio/auto` (cuerpo = el diseño, con o sin `radio`)
`{radio, check, notes:[texto]}`. `radio` se guarda tal cual en el diseño. Conserva `mode`, `expo` y `electronics` si ya estaban. Respeta los huecos `servo` que ya tenga el diseño (tamaño y sitio).
`GET /api/plane/radio/catalog` → `servos.json`.

## 7. Piezas (`/build`, `/export`)
Con `radio`, `/build` añade piezas del grupo **`radio`**: `horn_<control con _ en vez de .>` (cuernos), `servo_tray_1…` (bandeja), `rod_guide_1…` (guías), y corta las ranuras en las piezas de siempre. Los cuernos giran con su mando: `piece.control = id del mando`. Los servos, brazos y varillas NO salen como piezas ni extras: los dibuja la página con `check`.
`stats.radio = {servos, mass_g, horns, trays, guides, ok, masses:[{id, what, g, x, y, z}]}`; en alas volantes `stats.balance` ya cuenta estos pesos en su sitio. El LEEME lleva el apartado «SERVOS Y MANDOS».

## 8. Foamboard (`/foam*`)
- Piezas nuevas al FINAL de la lista (los números de siempre no cambian), grupo `radio`: `horn_…` (plantilla, `foam:false`) y `servo_tray_…`. En las piezas de siempre: huecos «servo …», ranuras «varilla» y «cuerno», y marcas grises «varilla: recorta aquí el borde» donde la varilla sale por una arista. En v3 también van en `model3d`.
- `summary.steps` y `summary.materials` hablan de los servos de verdad; `radio = {servos, mass_g, masses, ok}`.
- `/foam/fold` (otro equipo) rehace las piezas por su cuenta: la ruta le pasa el diseño SIN `radio`, así que el taller de doblado enseña el avión sin cuernos ni bandeja, con los mismos números.
- Spoilers: en espuma no llevan servo (aviso amarillo).

## 9. Los servos puestos solos siguen al avión (integración, 22 dic)
- `/auto` devuelve `radio.auto` = firma del avión y del modo de construirlo. Mientras esté, `radio_links.resolve(diseño, kind)` recoloca los servos para ESA respuesta si el avión cambió o si se pide el otro modo (impreso ↔ foamboard). Lo usan `/radio/check`, `/build`, `/export`, `/stats`, `/foam*` (también trazar) y PicaSim. El diseño guardado no se toca: deshacer y rehacer siguen valiendo.
- La página enseña y edita el `radio` que devuelve `/check`, no el guardado. Con cualquier cambio a mano en `servos` o `links` quita `auto`, y desde ahí nada se mueve solo (salen avisos con su arreglo). `mode`, `expo`, `mix` y los recorridos cambiados a mano se conservan al recolocar; `electronics` se recalcula siempre.
- `window.plane.radio.masses()` → `[[g, x]…]` de servos, varillas y cuernos: los usan «Equilibrio», el CG dibujado y «Datos de vuelo». Con el panel cerrado, la página repasa los servos en segundo plano tras cada cambio y el botón avisa si algo quedó mal.
- «Servos y mandos», «Armar paso a paso» y «Trazar en la plancha» se cierran entre sí.
