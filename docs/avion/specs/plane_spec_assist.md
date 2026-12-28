# Taller de aviones RC — ANEXO 4: asistente de diseño con cálculos automáticos + paneles que se agrandan libremente

Pedido del usuario (literal): "el menú lateral sería bueno que se pueda ampliar libremente, tamaño y forma; la idea sería poder hacer cálculos automáticos y un
input para ayudarnos, por ejemplo doy la envergadura y aparecen opciones para tipos de aviones y poder elegir, y que se hagan los cálculos, y poder de igual cambiarlo".
Se suma a los anexos anteriores (plane_spec.md, _flyingwing, _viewer, _ctx). Todo en la PÁGINA (el servidor recibe el diseño ya calculado; `assist` lo ignora).

## A. Paneles libres
- Panel izquierdo (pasos) y derecho (datos de vuelo): borde arrastrable para cambiar el ANCHO (mín. 240 px, máx. 60 % de la ventana), doble clic en el borde = tamaño
  normal, botón para plegar/desplegar (queda una pestaña fina para volver a abrirlo).
- Botón «⧉ Flotante»: el panel se despega y se vuelve una ventana flotante sobre el 3D que se MUEVE arrastrando su título y se REDIMENSIONA en ancho y alto desde su
  esquina/bordes; «⇤ Acoplar» la vuelve a su sitio. La vista 3D ocupa el espacio libre y se reajusta (renderer + cámara) en cada cambio.
- Tamaño, posición y estado (acoplado/flotante/plegado) se guardan en localStorage (con try/catch); nunca quedan fuera de la pantalla al cambiar el tamaño de la ventana.
- Funciona a 1280×720 y en pantallas grandes; texto y controles se reacomodan al ancho (en panel ancho, 2 columnas de parámetros).

## B. Asistente «¿Qué avión quieres hacer?»
Se abre al pulsar «✨ Asistente» (barra superior) y al empezar un diseño nuevo. Paso 1: un campo grande «Envergadura (punta a punta)» en mm (con ejemplos
600 / 1000 / 1500) y opcionalmente «Peso que esperas» (vacío = lo calcula) y «Cama de tu impresora». Al escribir aparecen al instante TARJETAS de tipos de avión,
cada una con dibujo en planta (SVG generado con sus proporciones), 3–4 números clave calculados para ESA envergadura (cuerda, largo, superficie, peso estimado, carga
alar), para quién es («ideal para aprender», «para planear») y un botón «Elegir». Al elegir se crea el diseño completo (`type` clásico o ala volante) y se cierra.
Tipos mínimos (ajusta las cifras a la práctica habitual de aeromodelismo; cada regla en una tabla de datos, no esparcida por el código):
| tipo | AR | λ | flecha | diedro | perfil ala | posición ala | L fuselaje / b | Vh | Vv | carga alar g/dm² |
|---|---|---|---|---|---|---|---|---|---|---|
| Entrenador ala alta | 6 | 0.7–1 | 0 | 3° | clarky-il | alta | 0.75 | 0.50 | 0.040 | 35 |
| Planeador / velero | 10–12 | 0.5–0.6 | 0 | 5° (o poliedro) | sd7037-il | alta | 0.65 | 0.45 | 0.030 | 25 |
| Motovelero | 9 | 0.6 | 0 | 4° | ag35-il o e387-il | alta | 0.70 | 0.45 | 0.030 | 28 |
| Deportivo ala baja | 5.5 | 0.6 | 5 mm | 1° | naca2412-il | baja | 0.80 | 0.55 | 0.040 | 55 |
| Acrobático 3D | 4.5 | 1 | 0 | 0° | naca0012-il | media | 0.85 | 0.65 | 0.060 | 30 |
| Lento / STOL (tipo Cub) | 6.5 | 1 | 0 | 2° | s1223-il o naca4412-il | alta | 0.70 | 0.50 | 0.040 | 30 |
| Ala volante (tipo Zagi) | (anexo ala volante, plantilla 0.9 m escalada) |
| Velero ala volante | (anexo ala volante, plantilla 1.2 m escalada) |
Cálculo para una envergadura b: S = b²/AR; cr = 2S/(b(1+λ)); ct = λ·cr; MAC, CG y punto neutro con las fórmulas de los anexos; brazo de cola lh ≈ (L/b − 0.25)·b…
y superficies de cola Sh = Vh·S·MAC/lh, Sv = Vv·S·b/lv con alargamientos de cola 4 (h) y 1.6 (v), λ cola 0.7; fuselaje ancho/alto ≈ 7–9 % de b (mín. lo que pida la
batería), morro para que el CG caiga en su sitio; peso estimado = carga alar × S; electrónica sugerida orientativa (potencia W ≈ peso kg × 120–250 W/kg según tipo,
hélice Ø ≈ 0.25–0.3·b para entrenador, batería 2S/3S y mAh, servos 5g/9g según tamaño, número de servos). Cortes automáticos para la cama. Si la envergadura es muy
pequeña (< 400 mm) o enorme (> 2500 mm) avisa.

## C. Cálculos automáticos que se pueden cambiar
- `design.assist = { "type": "trainer", "span": 1000, "auto": { "wing": true, "htail": true, "vtail": true, "fuselage": true, "cg": true, "cuts": true } }`.
- Mientras un grupo está en AUTO, se recalcula solo cuando cambia aquello de lo que depende (p. ej. si cambias la cuerda o la envergadura del ala, la cola se
  re-dimensiona para mantener Vh/Vv; el fuselaje mantiene su proporción; los cortes se rehacen para la cama).
- Si el usuario cambia a mano un valor de un grupo, ESE grupo pasa a MANUAL: el control muestra una marca «✎ manual» y un botón «↺ Auto» que lo devuelve al cálculo.
- Panel «🧮 Cálculos» (plegable) que explica en frases simples de dónde sale cada número («Cola horizontal 3,4 dm²: para que el avión sea estable, la cola debe ser
  ~0,5 × (ala × cuerda media) / brazo de cola»), con el valor actual y el recomendado.
- Deshacer/rehacer funciona con todo esto; cambiar de tipo en el asistente pregunta si reemplazar el diseño actual.
- `window.plane` añade: `assistant(span, opts)` → lista de tipos con números; `chooseType(typeId, span)`; `auto(group, bool)`; `panel(side, {width, floating, x, y, w, h, folded})`.
