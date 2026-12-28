# Taller de aviones RC — ANEXO 3: clic derecho, superficies de mando a elegir, tipos de refuerzo

Pedido del usuario (literal): "quiero poder darle click derecho al ala y decir nuevo, alerón, flap, flaperón, etc.; poder darle click derecho y cambiar
propiedades, o ver un objeto en una vista; por ejemplo a un elemento puntual darle click derecho y ver X o Y, ver refuerzos, tipos de refuerzos (esqueleto), etc."
Se suma a plane_spec.md, plane_spec_flyingwing.md y plane_spec_viewer.md (no rompe nada de ellos).

## A. Diseño (JSON)
### A.1 Superficies de mando como lista (`controls`)
- `wing.controls`: lista de `{ "id": "c1", "type": "aileron|flap|flaperon|elevon|spoiler", "start": 0.45, "end": 0.95, "hinge": 0.75, "gap": 0.8,
  "servo": {"on": true, "size": "9g|5g|mg90", "at": 0.5} }` (start/end = fracción de la semienvergadura; hinge = fracción de cuerda; `servo.at` = fracción
  del tramo del mando donde va el hueco del servo). Se espeja a las dos semialas.
  - `spoiler`: no es un mando trasero; es una tapa en el extradós entre 0.35 y 0.6 de cuerda (usa `hinge` como borde delantero y `hinge + 0.15` como trasero).
- Compatibilidad: si no hay `wing.controls`, el servidor y la página la crean a partir de `wing.ailerons` (clásico) o `wing.elevons` (ala volante) si están "on".
  Si hay `controls`, `ailerons`/`elevons` se ignoran (pero se conservan).
- Reglas: dos mandos no pueden solaparse en envergadura (el servidor recorta el segundo y avisa); `flaperon` = alerón + flap (mismo hueco, otro color y nombre);
  en ala volante el tipo por defecto es `elevon`; un `flap` en ala volante → aviso (cambia el equilibrio).
- Cola: `htail.elevator` y `vtail.rudder` siguen igual (también pueden llevar `servo`).
### A.2 Hueco de servo (`servo`)
Bolsillo en el INTRADÓS delante de la bisagra, centrado en `servo.at` del tramo del mando, con el tamaño del servo + 0.3 mm de holgura (9g: 23×12.5×22.5 mm,
5g: 18.5×8.5×16, mg90: 23×12.5×22.5 con orejas 32 mm) y profundidad limitada al espesor disponible menos una pared; un canal Ø6 para el cable hasta la raíz
(a lo largo de la cuerda del larguero si hay sitio). Aparece como feature `hole` y en la info de la pieza ("Hueco de servo 9g").
### A.3 Tipos de refuerzo (`structure.mode`)
- `solid` = macizo · `shell` = piel + costillas (lo que ya hay) ·
- `skeleton` = **esqueleto**: SIN piel; costillas completas con el contorno del perfil (de `rib_t`), largueros, y un borde de ataque y un borde de fuga
  macizos (largueritos de ~4 mm) que las unen: para entelar con film termoadhesivo o para ver/aprender la estructura.
- `geodesic` = piel fina + costillas en diagonal (celosía a ±45° en planta, espaciado `rib_spacing`) en vez de costillas rectas.
- En todos los modos, a cada lado de cada corte hay costilla/collar para la junta (como ahora).
### A.4 Tipos de larguero (`spars[].kind`)
`tube` (tubo de carbono, lo de ahora) · `rod` (varilla maciza) · `strip` (pletina plana de carbono vertical: ranura de `d` × `h` con `h` = 60 % del espesor local,
campo opcional `h`) · `printed` (viga impresa en I dentro del ala, sin carbono: alma de `d` mm de ancho de piel a piel). En `extras` sólo salen los que se
compran (tube, rod, strip) con su largo.

## B. Clic derecho (página)
Clic derecho SIN arrastrar (si se arrastra, sigue siendo mover la cámara) sobre cualquier cosa del 3D — semiala/trozo de ala, mando, cola, deriva, fuselaje, pod,
winglet, costilla, larguero, junta, pieza real — o sobre una fila de la lista de piezas, abre un menú contextual junto al ratón (estilo del menú de Mech3D:
oscuro, secciones con título, iconos, atajos; se cierra con Esc / clic fuera / rueda; nunca sale de la pantalla). El menú depende de lo que se clicó:
- **Agregar** (en ala): Alerón, Flap, Flaperón, Elevón (ala volante), Spoiler, Winglet / deriva de punta, Larguero (en la posición de cuerda del clic), Costilla aquí
  (en la estación del clic), Corte aquí, Hueco para servo (en el mando clicado). En cola: Timón (si falta), Costilla aquí, Corte aquí. En fuselaje: Corte aquí, Tapa de batería.
  Al agregar un mando se coloca en el tramo libre más cercano al clic y se abre su tarjeta de propiedades.
- **Cambiar**: «Propiedades…» → tarjeta flotante junto al clic con los parámetros de ESE elemento (p. ej. alerón: tipo, inicio, fin, bisagra, hueco, servo; ala: perfil,
  cuerdas, envergadura…; costilla: posición; larguero: posición, Ø, tipo), con deslizador + número y deshacer; «Tipo de refuerzo ▸» Macizo / Piel + costillas /
  Esqueleto / Geodésico (con mini dibujo); «Tipo de larguero ▸»; «Cambiar a ▸» (alerón ↔ flap ↔ flaperón ↔ spoiler); «Perfil…»; «Quitar» (en rojo, con deshacer).
- **Ver**: «Mirar desde ▸» Frente (X) / Lado (Y) / Arriba (Z) / Perpendicular a esta pieza — encuadrando ESE elemento; «Ver sola»; «Rayos X de esta pieza»;
  «Sólo refuerzos de esta pieza»; «Sólo juntas de esta pieza»; «Sección aquí» (plano de corte en el punto del clic, perpendicular a la envergadura);
  «📏 Medidas»; «Ver en la cama»; «Info».
- `window.plane` añade: `contextMenu(x, y)` (abre el menú como si se hiciera clic derecho en esas coordenadas de pantalla), `menuItems()` (lista de textos del menú
  abierto), `menuPick(text)`, `addControl(type, start, end)`, `structureMode(surface, mode)`.
