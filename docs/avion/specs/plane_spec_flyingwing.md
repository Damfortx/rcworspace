# Taller de aviones RC — ANEXO: alas volantes (sin cola)

Complementa `plane_spec.md` (mismo proyecto, mismos archivos, mismas coordenadas, mismas reglas de texto en español y de red).
Todo lo que no se diga aquí sigue igual que en la especificación base. Contrato para el servidor (Python + build123d) y la página
(JS + three.js): las fórmulas de las secciones 5–7 deben dar EXACTAMENTE los mismos números en los dos lados (tablas de prueba en §7).

Convención de etiquetas en este anexo: **[fuente]** = dato comprobado en una fuente citada en §11; **[cálculo]** = calculado por nosotros
con el algoritmo de este anexo sobre los datos de airfoiltools (reproducible); **[práctica]** = regla práctica de aeromodelismo sin una
fuente formal única (usar como orientación y avisos suaves, nunca como error).

---------------------------------------------------------------------------------------------------------------------------------------

## 1. Diseño (JSON): extensión compatible

- Nuevo campo raíz `"type": "classic" | "flying_wing"`. Si falta → `"classic"` (los diseños guardados siguen funcionando).
- Con `type = "flying_wing"`: `htail.on`, `vtail.on`, `fuselage.on` y `wing.ailerons.on` se IGNORAN (se tratan como `false` aunque digan `true`;
  se conservan en el JSON para poder volver a "classic"). Se usan en su lugar `wing.elevons`, `winglets`, `pod`, `motor`, `tailless`.
- Mismos nombres que la base donde se puede: `wing.*` idéntico (span, root_chord, tip_chord, sweep en mm de retraso del borde de ataque
  de la punta, dihedral, twist negativo = lavado/washout, x, z, structure, spars), `elevons` con los mismos campos que `ailerons`.

### 1.1 Campos nuevos (todos opcionales; el servidor rellena con los valores por defecto de la plantilla 0.9 m)

| Campo | Tipo / unidad | Significado |
|---|---|---|
| `type` | "classic" / "flying_wing" | Tipo de avión. |
| `wing.twist_auto` | bool | Si `true`, la página pone `wing.twist` = torsión sugerida (Panknin, §5.3) cada vez que cambia algo que la afecta (redondeada a 0.1°, limitada a [−8, +2]). Si el usuario mueve el control de torsión a mano → pasa a `false`. |
| `wing.kink` | `{on, y, chord, sweep}` mm | Ala de dos tramos (opcional): en la estación `y` (mm desde el centro, 0 < y < span/2) la cuerda es `chord` y el borde de ataque está retrasado `sweep` mm respecto de la raíz. Tramo central raíz→kink, tramo exterior kink→punta (que sigue definida por `tip_chord` y `wing.sweep`). |
| `wing.spars[].end` | fracción 0–1 | Hasta qué fracción de la semienvergadura llega el larguero (por defecto 1.0 = base). |
| `wing.joiner` | `{on, pos, d, len}` | Tubo recto de unión central, perpendicular al plano de simetría (paralelo a Y), que cruza el centro: `pos` = fracción de la cuerda de RAÍZ, `d` = Ø, `len` = largo total (mm, centrado en Y = 0). §2.4. |
| `wing.elevons` | `{on, hinge, chord_mm, start, end, gap}` | Elevones (alerón + profundidad). Igual que `ailerons` de la base; `chord_mm` (null por defecto): si es número, el elevón tiene cuerda constante en mm (la bisagra une los puntos a `c − chord_mm` de las secciones extremas) en lugar de la fracción `hinge`. |
| `winglets` | `{on, airfoil, height, root_chord, tip_chord, sweep, cant, x_off, structure}` | Derivas en las puntas (§2.2). `sweep` = retraso en mm del borde de ataque de su punta respecto de su raíz; `cant` (°) 0 = vertical, + = inclinada hacia fuera (0–20); `x_off` = retraso (mm) del borde de ataque de la raíz de la deriva respecto del borde de ataque de la punta del ala (null = `wing.tip_chord − winglets.root_chord`, bordes de fuga alineados). |
| `pod` | `{on, x, length, width, height, z, round, wall}` | Cápsula central de batería/electrónica (§2.3). `x` = X de su punta delantera; `z` = Z de su fondo plano (null = automático). |
| `motor` | `{mount, prop_d, len, x_frac, pattern, shaft}` | `mount` = "pusher" (hélice detrás, en el centro) o "none" (planeador). `prop_d` Ø hélice mm, `len` = distancia de la cara de la bancada al plano de la hélice (mm), `x_frac` = fracción de la cuerda de raíz donde está la bancada; `pattern`/`shaft` como `fuselage.firewall`. §2.5. |
| `tailless` | `{static_margin, cl_design}` | Margen estático (fracción de la MAC, §5.2) y C_L de diseño (crucero) para la torsión de Panknin. |
| `cuts.pod` | lista de X | Cortes de la cápsula (si no cabe en la cama). Las derivas no se cortan. |
| `print.cg_mark` | bool | Graba una ranura de CG en el intradós de las piezas raíz (§10). |
| `mass.battery_g`, `battery_len`, `motor_g`, `servo_g`, `rx_esc_g` | g, mm | Para la ayuda de equilibrado (§5.5). `servo_g` es por servo (hay 2). |

### 1.2 Plantilla «Ala volante 0.9 m (principiante)» — tipo Zagi, motor empujador (valores por defecto del servidor)

Dimensionada para una cama de 220 × 220 mm (la pieza raíz cabe en diagonal, ver §10).

```json
{
  "version": 1, "type": "flying_wing", "name": "Ala volante 0.9 m",
  "wing": {
    "airfoil": "mh45-il", "tip_airfoil": null,
    "span": 900, "root_chord": 220, "tip_chord": 130,
    "sweep": 180, "dihedral": 0, "twist": -2.0, "twist_auto": true,
    "x": 60, "z": 0,
    "kink": {"on": false, "y": 90, "chord": 205, "sweep": 30},
    "structure": {"mode": "shell", "wall": 1.0, "rib_spacing": 50, "rib_t": 1.0},
    "spars": [{"pos": 0.27, "d": 6, "end": 0.9}],
    "joiner": {"on": true, "pos": 0.45, "d": 6, "len": 200},
    "ailerons": {"on": false, "hinge": 0.75, "start": 0.45, "end": 0.95, "gap": 0.8},
    "elevons": {"on": true, "hinge": 0.78, "chord_mm": null, "start": 0.17, "end": 0.96, "gap": 0.8}
  },
  "winglets": {"on": true, "airfoil": "naca:0008", "height": 90, "root_chord": 110, "tip_chord": 55, "sweep": 40,
               "cant": 0, "x_off": null, "structure": {"mode": "solid"}},
  "pod": {"on": true, "x": 10, "length": 190, "width": 60, "height": 38, "z": null, "round": 0.7, "wall": 1.0},
  "motor": {"mount": "pusher", "prop_d": 127, "len": 32, "x_frac": 0.75, "pattern": "16x19", "shaft": 8},
  "tailless": {"static_margin": 0.10, "cl_design": 0.20},
  "htail": {"on": false}, "vtail": {"on": false}, "fuselage": {"on": false},
  "print": {"bed": [220, 220, 250], "joint": "tenon", "clear": 0.2, "tenon_len": 12, "pin_d": 3, "material": "lwpla", "cg_mark": true},
  "cuts": {"wing": [150, 300], "pod": []},
  "mass": {"target_g": 500, "battery_g": 150, "battery_len": 70, "motor_g": 35, "servo_g": 9, "rx_esc_g": 35}
}
```
(`htail`/`vtail`/`fuselage` con `on:false`: el servidor completa el resto de sus campos con los valores por defecto de la base.)
Resultados esperados (§7): S = 15.75 dm², AR = 5.14, flecha BA 21.8°, punto neutro X = 187.0, CG X = 169.1 (109.1 mm detrás del borde
de ataque central), torsión sugerida −1.96° → −2.0°, carga alar 31.7 g/dm².

### 1.3 Plantilla «Velero ala volante 1.2 m» (planeador, sin motor)

Igual que 1.2 salvo:
```json
{
  "name": "Velero ala volante 1.2 m",
  "wing": {"airfoil": "mh60-il", "tip_airfoil": "mh45-il", "span": 1200, "root_chord": 210, "tip_chord": 120,
           "sweep": 240, "dihedral": 0, "twist": -3.3, "twist_auto": true, "x": 60, "z": 0,
           "spars": [{"pos": 0.27, "d": 8, "end": 0.9}], "joiner": {"on": true, "pos": 0.45, "d": 8, "len": 180},
           "elevons": {"on": true, "hinge": 0.80, "chord_mm": null, "start": 0.12, "end": 0.96, "gap": 0.8}},
  "winglets": {"on": true, "airfoil": "naca:0008", "height": 100, "root_chord": 100, "tip_chord": 50, "sweep": 50, "cant": 0, "x_off": null,
               "structure": {"mode": "solid"}},
  "pod": {"on": true, "x": 20, "length": 170, "width": 50, "height": 32, "z": null, "round": 0.7, "wall": 1.0},
  "motor": {"mount": "none", "prop_d": 127, "len": 32, "x_frac": 0.75, "pattern": "16x19", "shaft": 8},
  "tailless": {"static_margin": 0.10, "cl_design": 0.30},
  "cuts": {"wing": [200, 400], "pod": []},
  "mass": {"target_g": 600, "battery_g": 60, "battery_len": 55, "motor_g": 0, "servo_g": 9, "rx_esc_g": 15}
}
```
Resultados esperados: S = 19.80 dm², AR = 7.27, punto neutro X = 211.4, CG X = 194.5, torsión sugerida −3.30°, carga alar 30.3 g/dm².

---------------------------------------------------------------------------------------------------------------------------------------

## 2. Geometría nueva (mm; coordenadas de la base: X atrás, Y envergadura +derecha, Z arriba)

### 2.1 Ala con `kink` (dos tramos)
Semiala derecha, y = t·span/2, b2 = span/2. Sin kink: exactamente la base. Con kink (yk = kink.y, ck = kink.chord, sk = kink.sweep):
- y ≤ yk: u = y/yk; c = root_chord + (ck − root_chord)·u; xLE = x + sk·u.
- y > yk: u = (y − yk)/(b2 − yk); c = ck + (tip_chord − ck)·u; xLE = x + sk + (sweep − sk)·u.
- Diedro, torsión θ = twist·t y mezcla de perfiles raíz/punta: lineales en t sobre TODA la semiala (como la base).
- El corte en Y = yk se añade siempre (no se muestra ni se borra en la lista de cortes): cada pieza es un loft de un solo tramo y el
  quiebro queda vivo. Los elevones deben estar en el tramo exterior: se fuerza `start ≥ yk/b2`.
- Validación: 0 < yk < b2 − 20; ck > 0.

### 2.2 Derivas de punta (`winglets`) — tipo «placa de punta», cara interior PLANA
Pensadas para imprimirse tumbadas sobre su cara plana (sin soportes) y pegarse contra la cara plana de la punta del ala (Y = b2).
Lado derecho (el izquierdo es el espejo Y → −Y):
- Base: X0 = x + xLE_tip_offset + x_off (con x_off = tip_chord − root_chord_deriva si es null; xLE_tip_offset = `wing.sweep`),
  Y0 = b2, Z0 = z + b2·tan(dihedral).
- Sección «plano-convexa»: con el perfil simétrico de la deriva (normalizado, extradós za ≥ 0, remuestreo coseno de 40 puntos),
  puntos (xa, 2·za) del extradós de BF a BA y vuelta por la recta za = 0 (cara plana). Espesor total = espesor del perfil.
- Parte baja (cubre la punta del ala), vertical: extrusión de la sección de raíz (cuerda cr_f = winglets.root_chord, BA en X0)
  de Z0 − h_down a Z0, con h_down = (−zl_min_tip + 0.75·|sin(twist)|)·tip_chord + 1, zl_min_tip = mínimo del intradós del perfil de punta.
  Punto: (X0 + xa·cr_f, Y0 + 2·za·cr_f, Z).
- Parte alta, inclinada `cant` = κ: h ∈ [0, height], s = h/height; c = cr_f + (ct_f − cr_f)·s; X_LE = X0 + winglets.sweep·s;
  origen O = (X_LE, Y0 + h·sinκ, Z0 + h·cosκ); normal hacia fuera n = (0, cosκ, −sinκ); punto = O + (xa·c, 0, 0) + 2·za·c·n.
  (Dos sólidos unidos; con κ = 0 es un único loft.)
- Pieza propia `group: "winglet"`, nombre «Deriva derecha/izquierda», `structure.mode` "solid" por defecto.
- Unión al ala: pegado cara plana contra la cara de la punta + 2 pasadores Ø(pin_d + clear) paralelos a Y en X = X0 + 0.3·cr_f y
  X0 + 0.6·cr_f (sólo los que caen dentro del perfil de punta), Z = línea media del perfil de punta en esa X; profundidad en el ala
  `tenon_len`, en la deriva min(tenon_len, 0.7 · espesor local de la deriva).
- Los elevones no llegan a la deriva: con derivas activas se fuerza `end ≤ 1 − 3/b2` (≥ 3 mm de holgura).

### 2.3 Cápsula central (`pod`) — media cápsula con fondo plano
- u = (X − pod.x)/length ∈ [0, 1]; factor k(u) = 0.3 + 0.7·sin(π/2 · u/0.25) si u < 0.25; 1 si 0.25 ≤ u ≤ 0.75;
  1 − 0.5·(u − 0.75)/0.25 si u > 0.75. Semiancho a = k·width/2, alto de la cúpula h = k·height, n = 2 + 8·(1 − round).
- Sección en X: fondo plano en Z = zb y cúpula |Y/a|^n + |(Z − zb)/h|^n = 1 con Z ≥ zb. zb = `pod.z`, o si es null:
  zb = wing.z + zl_min_root·root_chord + structure.wall (zl_min_root = mínimo del intradós del perfil de raíz, normalizado) →
  el fondo queda justo dentro de la piel inferior del ala.
- Piezas: «Cápsula de batería» (`group: "pod"`) = (cápsula exterior − cápsula interior desplazada `wall`) − ala (con holgura `print.clear`):
  es la tapa que se sujeta con cinta/imanes; delante del borde de ataque conserva su fondo. En las piezas del ala que toca se abre la
  «bahía»: ala − cápsula interior (en modo "shell" se quitan también las costillas dentro de la bahía). La batería queda dentro del ala.
- Comprobaciones: con motor empujador, pod.x + length ≤ X_n − 5 (X_n en 2.5); si la cápsula sobresale por debajo del intradós → aviso.

### 2.4 Unión central (`joiner`) y largueros en ala en flecha
- Larguero por semiala (base): recta por los puntos a `pos` de la cuerda (sobre la línea media del perfil) de la sección raíz y de la sección
  en y_end = end·b2. Sin kink es exactamente la línea de fracción constante (BA y cuerda son lineales en y). Pendiente en planta:
  g = (sweep + pos·(tip_chord − root_chord))/b2; ángulo Λ_pos = atan(g); las dos semialas forman una V de 2·Λ_pos → no cabe un tubo recto
  que cruce el centro: cada semiala lleva su tubo, de Y = 1 a y_end. Largo de cada tubo: L = (y_end − 1)·√(1 + g² + tan²(dihedral)).
- `joiner`: tubo recto paralelo a Y en X_j = x + pos_j·root_chord, Z_j = z + m_root(pos_j)·root_chord (m = línea media), de Y = −len/2 a +len/2.
  Largo máximo permitido len_max = 2·min(y_fit, y_cross − (d_spar + d_j)/2 − 2), donde
  - y_cross = (X_j − X_spar(0))/g, X_spar(0) = x + pos·root_chord (sólo si X_j > X_spar(0); si no, colocar `pos_j` > `pos`),
  - y_fit = mayor y tal que, con f = (X_j − xLE(y))/c(y): 0.12 ≤ f ≤ 0.65, T(f)·c(y) ≥ d_j + 2·wall + 1 y
    |Z_j − Z_media(y, f)| + d_j/2 + wall ≤ T(f)·c(y)/2 (T = espesor relativo del perfil local en f; Z_media incluye diedro). Buscar y en
    pasos de 1 mm. Si len > len_max → aviso rojo y se recorta a len_max.
- Comprobación de cada larguero en y_end (y en el kink si existe): T(pos)·c ≥ d + 2·wall + 1.

### 2.5 Motor empujador y hueco de la hélice
- Cara de la bancada X_n = x + x_frac·root_chord; plano de la hélice X_p = X_n + len; R = prop_d/2.
- Hueco (se resta del ala, ambos lados): caja |Y| ≤ R + 8, X ≥ X_n (toda la altura). Garantiza que la hélice no toca el ala aunque el
  borde de fuga en flecha vaya hacia atrás.
- «Bancada del motor» (`group: "motor_mount"`): placa de 3 mm, cuadrada de lado 40 mm, centrada en Y = 0, Z = z + m_root(x_frac)·root_chord,
  agujeros como `fuselage.firewall` (patrón "16x19", Ø3.2, central Ø`shaft`); se pega en la cara delantera del hueco. Imprimir en PETG.
- Elevones fuera de la hélice: start ≥ (R + 8 + gap + 2)/b2 (plantilla 0.9 m: ≥ 0.163).
- La superficie S de §5 NO descuenta el hueco (simplificación; el hueco es ~5 % del área).

---------------------------------------------------------------------------------------------------------------------------------------

## 3. API y página (cambios)

- `GET /airfoils`: añade `"popular_fw": [{"id","name","label","thickness","cm0_pub"}]` (lista de §4) para la pestaña «Para alas volantes».
- `GET /airfoil/{id}`: añade `"alpha0"` (°, §6), `"cm0"` (§6), `"cm0_pub"` (tabla §4 o null), `"re_min"` (tabla §4 o null).
  Para `naca:XXXX` se calculan con la línea media analítica (§6.3). El servidor los calcula sobre los puntos del .dat TAL CUAL se parsean
  (antes de remuestrear o cerrar el borde de fuga; trasladar/escalar no cambia nada). La página usa estos valores para perfiles de archivo y
  sólo calcula ella misma los `naca:` (mismo código JS de §6.2, que debe dar lo mismo con los mismos puntos).
- `POST /build`: nuevos `group`: `elevon`, `winglet`, `pod`, `motor_mount`. Nombres: «Ala derecha 1 (centro)», «Ala derecha 3 (punta)»,
  «Elevón derecho», «Deriva derecha», «Cápsula de batería», «Bancada del motor». Cada pieza añade `"centroid": [x,y,z]` (mm, ensamblada)
  para el equilibrado (§5.5). `stats` para ala volante: ver §5.6.
- `fits_bed` (ambos tipos, recomendado): cabe si cabe alineada (dimensiones ordenadas) O si, apoyada sobre su cara de corte, su huella
  A × B (bbox en planta en la orientación de impresión) cumple (A + B)/√2 ≤ min(cama_x, cama_y) y altura ≤ cama_z (colocación a 45°).
  Las piezas de un ala en flecha se «inclinan» al subir: A = c(y1) + (xLE(y1) − xLE(y0)) para una pieza entre y0 y y1.
- `LEEME.txt` (ala volante): añadir CG «a N mm del borde de ataque en el CENTRO del ala» (N = X_CG − x), margen estático, torsión,
  activar la mezcla de elevones (ELEVON / DELTA) en la emisora, recorridos iniciales suaves con expo [práctica: ±6 mm profundidad,
  ±8 mm alabeo, expo 30 %], primeros vuelos con el CG un poco adelantado, nunca atrasado.
- Página: selector «Tipo: Avión clásico / Ala volante» en el paso 1 (al cambiar ofrece cargar la plantilla). Plantillas nuevas en la barra:
  «Ala volante 0.9 m (principiante)» y «Velero ala volante 1.2 m». Pasos en modo ala volante: 1 Ala (flecha en GRADOS en el control:
  φ_BA = 0–40°, se guarda en mm con sweep = b2·tan φ_BA y se recalcula al cambiar la envergadura manteniendo el ángulo), 2 Elevones y derivas,
  3 Cápsula y motor, 4 Cortes y juntas, 5 Imprimir. Vista 3D: elevones con otro tono, marcas del punto neutro (NP) y del CG recomendado
  (y la ranura de CG), línea de la MAC. «Datos de vuelo»: §5.6 con semáforo y el botón «Aplicar torsión sugerida».

---------------------------------------------------------------------------------------------------------------------------------------

## 4. Perfiles para alas volantes (todos COMPROBADOS en http://airfoiltools.com/search/airfoils el 2026-12-14)

Espesor y combadura: página de detalles de airfoiltools [fuente]. α0 y Cm0 «calc»: §6 sobre el .dat Selig de airfoiltools [cálculo].
Cm0 «publ.»: valor del autor del perfil (M. Hepperle) [fuente]. Re mín.: Reynolds mínimo recomendado por el autor [fuente].

| id | Etiqueta (página) | Espesor | Combadura | α0 calc | Cm0 calc | Cm0 publ. | Re mín. |
|---|---|---|---|---|---|---|---|
| mh45-il | «MH 45 — ala volante, el clásico» | 9.8 % a 26.9 % | 1.7 % a 36.6 % | −0.373° | +0.0063 | +0.0145 | 100 000 |
| mh60-il | «MH 60 — ala volante, algo más grueso» | 10.1 % a 26.9 % | 1.7 % a 36.6 % | −0.393° | +0.0056 | +0.0140 | 150 000 |
| mh62-il | «MH 62 — ala volante rápida» | 9.3 % a 26.9 % | 1.6 % a 36.6 % | −0.492° | −0.0003 | −0.004 | 150 000 |
| mh61-il | «MH 61 — más reflex: poca flecha» | 10.2 % a 27.6 % | 1.4 % a 37.3 % | +0.189° | +0.0184 | +0.0175 | 150 000 |
| s5010-il | «S5010 — ala volante deportiva (tipo Zagi)» | 9.8 % a 27.6 % | 1.8 % a 32 % | −0.614° | +0.0079 | — | — |
| s5020-il | «S5020 — ala volante lenta, más sustentación» | 8.4 % a 27.8 % | 2.2 % a 27.8 % | −0.749° | +0.0069 | — | — |
| eh1590-il | «EH 1.5/9 — momento cero, suave» | 9 % a 28.7 % | 1.5 % a 25.9 % | −0.508° | 0.0000 | — | — |
| eh2012-il | «EH 2.0/12 — grueso y robusto, fácil de imprimir» | 12 % a 28.7 % | 2 % a 25.9 % | −0.677° | 0.0000 | — | — |
| e184-il | «E184 — reflex fuerte: ala recta (tablón)» | 8.3 % a 33.3 % | 0.8 % a 38.3 % | +0.650° | +0.0304 | — | — |
| naca23012-il | «NACA 23012 — poco momento, robusto» | 12 % a 29.8 % | 1.8 % a 12.7 % | −1.148° | −0.0113 | — | — |

- Derivas: `naca:0008` local «NACA 0008 — derivas (simétrico)» (también existe `naca0008-il`).
- Constantes compartidas (página y servidor):
  `CM0_PUB = {"mh45-il": 0.0145, "mh60-il": 0.0140, "mh61-il": 0.0175, "mh62-il": -0.004, "mh64-il": -0.0050}`,
  `RE_MIN = {"mh45-il": 100000, "mh60-il": 150000, "mh61-il": 150000, "mh62-il": 150000, "mh64-il": 100000}`.
  Para Panknin se usa `cm0 = CM0_PUB.get(id, cm0_calc)`; α0 siempre el calculado. En la tarjeta: «Cm0 +0.0145 (dato del autor)» o
  «Cm0 +0.0079 (estimado)».
- Por qué hace falta la tabla: la teoría de perfil delgado da para MH 45 / MH 60 ≈ +0.006 y el autor publica ≈ +0.014 (para MH 61/62/64 coincide
  dentro de ±0.004). En un ala de alargamiento 5, 0.008 de Cm0 cambian la torsión sugerida ~3°. Mostrar «(estimado)» cuando no hay dato publicado.
- Pedidos que NO están en airfoiltools (no ofrecer): MH 49 (está en la web de Hepperle, no en la lista), «Phoenix», «Zagi»; E230 existe pero
  airfoiltools lo da con combadura 0 % (confunde) — no recomendarlo. MH 46 de airfoiltools (9.1 %) no coincide con el de Hepperle (11.4 %): no usarlo.
- Etiqueta automática para CUALQUIER perfil (buscador): Cm0 ≥ +0.02 → «reflex fuerte (ala recta)»; −0.01 ≤ Cm0 < +0.02 → «apto ala volante»;
  −0.02 ≤ Cm0 < −0.01 → «poco apto (necesita más torsión)»; Cm0 < −0.02 → «no recomendado para ala volante».

---------------------------------------------------------------------------------------------------------------------------------------

## 5. Estabilidad (página y servidor, mismas fórmulas; mm y grados)

### 5.1 Planta, MAC y punto neutro (ala sola)
Paneles por semiala: sin kink 1 panel (y0 = 0, y1 = b2, cuerdas a = root_chord, c = tip_chord, retrasos del BA s0 = 0, s1 = sweep);
con kink 2 paneles (0→yk: a = root_chord, c = ck, s0 = 0, s1 = sk; yk→b2: a = ck, c = tip_chord, s0 = sk, s1 = sweep). Para cada panel i:
- s_i = y1 − y0; S_i = s_i·(a + c)/2; MAC_i = (2/3)·(a² + a·c + c²)/(a + c); f_i = (a + 2c)/(3·(a + c));
  y_i = y0 + s_i·f_i; xLE_i = x + s0 + (s1 − s0)·f_i; xAC_i = xLE_i + MAC_i/4.
- S = 2·ΣS_i; MAC = ΣS_i·MAC_i / ΣS_i; y_MAC = ΣS_i·y_i / ΣS_i; **X_NP = ΣS_i·xAC_i / ΣS_i**; X_LE_MAC = X_NP − MAC/4 (para dibujar la MAC).
- Sin kink se reduce EXACTAMENTE a las fórmulas de la base (X_NP = X_LE_MAC + 0.25·MAC).
- Ángulos: φ_BA = atan(sweep/b2); φ25 = atan((sweep + 0.25·(tip_chord − root_chord))/b2) (línea del 25 %, la que usa Panknin);
  λ = tip_chord/root_chord; AR = span²/S.
- Punto neutro = centro aerodinámico del ala = 25 % de la MAC en su posición real, con la flecha incluida [fuente: Hepperle; eCalc; programa de
  Panknin, que usa AC = MAC/4 + retraso del BA en la MAC]. No se cuentan cápsula ni derivas (la cápsula adelantada lo adelanta un poco →
  el margen por defecto cubre eso).

### 5.2 CG recomendado y margen estático
- Margen estático SM = (X_NP − X_CG)/MAC. **X_CG = X_NP − SM·MAC**; mostrar también «a N mm del borde de ataque central», N = X_CG − x,
  y «= (25 − 100·SM) % de la MAC».
- Por defecto (principiante) **SM = 0.10**. Rango del control 0.02–0.20. Semáforo: verde 0.06–0.12; amarillo 0.03–0.06 (sensible) y
  0.12–0.18 (pesado de morro, pide elevones arriba); rojo < 0.03 o > 0.18; SM ≤ 0 = «inestable».
  [fuente: Model Aviation: sin cola «cómodos con 10 %», «sensibles pero volables al 5 %», «pesados» con 15–20 %; eCalc recomienda 5–12.5 %;
  Hepperle: típico 2–5 % en competición, los principiantes prefieren más margen.]

### 5.3 Torsión de Panknin (fórmula exacta, de la publicación de W. Panknin, MARCS 1989, reproducida por B²Streamlines)
```
α_total = [ (K1·Cm_raíz + K2·Cm_punta) − C_L·SM ] / ( 1.4·10⁻⁵ · AR^1.43 · φ25 )
α_geo   = α_total − ( α0_raíz − α0_punta )
K1 = (1/4)·(3 + 2λ + λ²)/(1 + λ + λ²)        K2 = 1 − K1
```
- Unidades: α_total, α_geo, α0 y φ25 en GRADOS (φ25 = flecha de la línea del 25 %); Cm sin unidades (convención normal: negativo = pica);
  SM como FRACCIÓN (0.05 = 5 %); C_L = coeficiente de sustentación de diseño (crucero) `tailless.cl_design`; AR = span²/S
  (Panknin usa b/cuerda media = lo mismo en un trapecio); λ = tip_chord/root_chord.
- Signo: negativo = lavado (punta con menos incidencia) = MISMA convención que `wing.twist`. Por tanto **torsión sugerida = α_geo** (directo).
- K1/K2 = pesos de Cm de raíz y punta (media ponderada por c² con Cm lineal en la envergadura; se comprueba integrando).
- Con kink: se usan λ, AR y φ25 de la recta raíz–punta (aproximación).
- Sólo para ala en flecha: si φ25 < 5° NO se calcula (división por ~0) → mostrar la regla del ala recta («tablón»): necesita
  Cm_medio ≥ C_L·SM (perfil reflex) y torsión ≈ 0 (aviso W6).
- La página limita la sugerencia a [−8°, +2°]; si se recorta → aviso W21. Redondeo para mostrar/aplicar: 0.1°.
- Efecto: más C_L, más SM o más estrechamiento → más torsión; más flecha o alargamiento → menos [fuente]. Exactitud orientativa
  (±1–2°, y más si Cm0 es «estimado»): los elevones un poco arriba/abajo corrigen el resto.
- Diferencia con la torsión real: Δ = twist − α_geo. Δ > +2° → «poca torsión: tendrás que llevar los elevones un poco hacia ARRIBA»;
  Δ < −2° → «demasiada torsión: elevones hacia ABAJO y más resistencia».

### 5.4 Reynolds (informativo)
V = √(2·m·g / (ρ·S·C_L)) con m = target_g/1000 kg, g = 9.81, ρ = 1.225, S en m², C_L = cl_design; Re = V·c/ν con ν = 1.5·10⁻⁵ m²/s y c en m.
Avisar si Re_punta < RE_MIN[perfil de punta] o Re_raíz < RE_MIN[perfil de raíz].

### 5.5 Ayuda de equilibrado (tras «Generar piezas»; opcional pero muy útil para principiantes)
- Masas conocidas m_j con su X_j: piezas impresas (mass_g, centroid[0]); motor `motor_g` en X_n + len/2 (si "pusher");
  2 servos (2·servo_g) en X_s = xLE(y_s) + (hinge − 0.12)·c(y_s), y_s = min(start + 0.08, end)·b2; `rx_esc_g` en pod.x + 0.5·length
  (o x + 0.4·root_chord sin cápsula). Batería m_b = battery_g, largo L_b.
- M = Σm_j + m_b; X_b = (M·X_CG − Σm_j·X_j)/m_b.
- Hueco disponible: [X_min, X_max] = [pod.x + 0.15·length, pod.x + 0.85·length] (sin cápsula: [x + 0.10·cr, x + 0.55·cr]).
  - Si X_min + L_b/2 ≤ X_b ≤ X_max − L_b/2 → «Pon la batería con su centro a (X_b − x) mm del borde de ataque central».
  - Si X_b < X_min + L_b/2 (cola pesada): batería en X_bf = X_min + L_b/2 y lastre en X_l = pod.x + 10 (o x + 5):
    m_l = (M·X_CG − Σm_j·X_j − m_b·X_bf)/(X_l − X_CG) → «Añade {m_l} g en el morro».
  - Si X_b > X_max − L_b/2: batería lo más atrás posible y mostrar el SM resultante (más estable; aceptable si ≤ 0.18).

### 5.6 `stats` para ala volante (los campos de cola Vh/Vv valen null)
`type, S_dm2, AR, taper, mac, y_mac, x_le_mac, np_x, cg_x, cg_from_le, static_margin, sweep_le_deg, sweep_c4_deg, wing_loading,
v_cruise, re_root, re_tip, panknin{k1, k2, cm_root, cm_tip, cm_src_root, cm_src_tip ("publ"|"calc"), a0_root, a0_tip, alpha_total,
twist_suggested, clamped}, fins{area_ratio, vv}, elevons{chord_frac, span_frac}, spars[{len_each, fits}], joiner{len_max}, warnings[]`.
- Derivas (informativo): S_f = height·(cr_f + ct_f)/2 (cada una); area_ratio = 2·S_f/S; con λ_f = ct_f/cr_f:
  MAC_f = (2/3)·cr_f·(1 + λ_f + λ_f²)/(1 + λ_f), z_f = height·(1 + 2λ_f)/(3·(1 + λ_f)), X_AC_f = X0 + winglets.sweep·z_f/height + MAC_f/4;
  vv = 2·S_f·(X_AC_f − X_NP)/(S·span).

---------------------------------------------------------------------------------------------------------------------------------------

## 6. α0 y Cm0 de un perfil a partir de sus coordenadas (teoría de perfil delgado)

### 6.1 Fórmulas (teoría clásica de Glauert; signos estándar)
Línea media m(x), x ∈ [0, 1], x = (1 − cos θ)/2:
- α0 = −(1/π)·∫₀^π (dm/dx)·(cos θ − 1) dθ   [rad]
- Cm_c/4 = (π/4)·(A2 − A1) = (1/2)·∫₀^π (dm/dx)·(cos 2θ − cos θ) dθ,  con An = (2/π)·∫₀^π (dm/dx)·cos nθ dθ.
Discretización robusta (sin derivadas ni divisiones por sen θ): m lineal a trozos entre nodos θ_k = π·k/N, x_k = (1 − cos θ_k)/2;
en cada tramo la pendiente s_k es constante y las integrales son EXACTAS:
- F(θ) = sin θ − θ;  G(θ) = sin(2θ)/2 − sin θ
- **α0 = −(1/π)·Σ_{k=0}^{N−1} s_k·[F(θ_{k+1}) − F(θ_k)]** (rad → ° ×180/π)
- **Cm0 = (1/2)·Σ_{k=0}^{N−1} s_k·[G(θ_{k+1}) − G(θ_k)]**,  s_k = (m_{k+1} − m_k)/(x_{k+1} − x_k).  **N = 200** fijo.

### 6.2 Algoritmo (orden Selig: extradós de BF a BA y vuelta por el intradós) — idéntico en Python y JS
1. iLE = índice del mínimo x (empate → el primero). LE = pts[iLE]. TE = punto medio de pts[0] y pts[n−1]. L = xTE − xLE.
2. Normalizar con cizalla a la cuerda BA–BF: xn = (x − xLE)/L; zn = (z − zLE)/L − ((zTE − zLE)/L)·xn. (Así α0 queda referido a la cuerda;
   una placa inclinada da 0.)
3. Extradós = pts[iLE], pts[iLE−1], …, pts[0]; intradós = pts[iLE], …, pts[n−1] (ambos de BA a BF). En cada uno quedarse sólo con los puntos
   cuyo xn es ESTRICTAMENTE mayor que el último conservado.
4. zu_k, zl_k = interpolación lineal en x_k (fuera del rango: valor del extremo). Si Σzu_k < Σzl_k → intercambiar (archivo al revés).
5. m_k = (zu_k + zl_k)/2; aplicar 6.1.
```python
import math
def thin_airfoil(pts, N=200):
    n = len(pts); i0 = min(range(n), key=lambda i: pts[i][0])          # primer mínimo
    xl, zl0 = pts[i0]; xt = (pts[0][0] + pts[-1][0]) / 2; zt = (pts[0][1] + pts[-1][1]) / 2
    L = xt - xl; k = (zt - zl0) / L
    P = [((x - xl) / L, (z - zl0) / L - k * (x - xl) / L) for x, z in pts]
    def mono(seq):
        xs, zs = [], []
        for x, z in seq:
            if not xs or x > xs[-1]: xs.append(x); zs.append(z)
        return xs, zs
    def lerp(xs, zs, x):
        if x <= xs[0]: return zs[0]
        if x >= xs[-1]: return zs[-1]
        lo, hi = 0, len(xs) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if xs[mid] <= x: lo = mid
            else: hi = mid
        return zs[lo] + (x - xs[lo]) / (xs[hi] - xs[lo]) * (zs[hi] - zs[lo])
    ux, uz = mono(P[i0::-1]); lx, lz = mono(P[i0:])
    th = [math.pi * j / N for j in range(N + 1)]; xk = [(1 - math.cos(t)) / 2 for t in th]
    zu = [lerp(ux, uz, x) for x in xk]; zw = [lerp(lx, lz, x) for x in xk]
    if sum(zu) < sum(zw): zu, zw = zw, zu
    m = [(a + b) / 2 for a, b in zip(zu, zw)]
    F = lambda t: math.sin(t) - t; G = lambda t: math.sin(2 * t) / 2 - math.sin(t)
    a0 = cm = 0.0
    for j in range(N):
        s = (m[j + 1] - m[j]) / (xk[j + 1] - xk[j])
        a0 += s * (F(th[j + 1]) - F(th[j])); cm += s * (G(th[j + 1]) - G(th[j]))
    return math.degrees(-a0 / math.pi), 0.5 * cm          # (alpha0_deg, cm0)
```
```js
function thinAirfoil(pts, N = 200) {
  const n = pts.length; let i0 = 0;
  for (let i = 1; i < n; i++) if (pts[i][0] < pts[i0][0]) i0 = i;
  const [xl, zl0] = pts[i0], xt = (pts[0][0] + pts[n-1][0]) / 2, zt = (pts[0][1] + pts[n-1][1]) / 2;
  const L = xt - xl, k = (zt - zl0) / L;
  const P = pts.map(([x, z]) => [(x - xl) / L, (z - zl0) / L - k * (x - xl) / L]);
  const mono = s => { const X = [], Z = []; for (const [x, z] of s) if (!X.length || x > X[X.length-1]) { X.push(x); Z.push(z); } return [X, Z]; };
  const lerp = (X, Z, x) => { if (x <= X[0]) return Z[0]; if (x >= X[X.length-1]) return Z[Z.length-1];
    let lo = 0, hi = X.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (X[m] <= x) lo = m; else hi = m; }
    return Z[lo] + (x - X[lo]) / (X[hi] - X[lo]) * (Z[hi] - Z[lo]); };
  const [ux, uz] = mono(P.slice(0, i0 + 1).reverse()), [lx, lz] = mono(P.slice(i0));
  const th = [], xk = []; for (let j = 0; j <= N; j++) { th.push(Math.PI * j / N); xk.push((1 - Math.cos(th[j])) / 2); }
  let zu = xk.map(x => lerp(ux, uz, x)), zw = xk.map(x => lerp(lx, lz, x));
  if (zu.reduce((a, b) => a + b, 0) < zw.reduce((a, b) => a + b, 0)) [zu, zw] = [zw, zu];
  const m = zu.map((v, j) => (v + zw[j]) / 2), F = t => Math.sin(t) - t, G = t => Math.sin(2 * t) / 2 - Math.sin(t);
  let a0 = 0, cm = 0;
  for (let j = 0; j < N; j++) { const s = (m[j+1] - m[j]) / (xk[j+1] - xk[j]);
    a0 += s * (F(th[j+1]) - F(th[j])); cm += s * (G(th[j+1]) - G(th[j])); }
  return { alpha0: -a0 / Math.PI * 180 / Math.PI, cm0: 0.5 * cm };
}
```
(Comprobado: este Python y este JS, ejecutados sobre los .dat de airfoiltools, dan exactamente la tabla de §7.1. Deben coincidir a ~1e-9
con los mismos puntos. Usar los puntos crudos del .dat, no los remuestreados.)

### 6.3 Perfiles `naca:MPXX` locales
No usar sus coordenadas: usar la línea media analítica en los mismos x_k (sin interpolar), con M = M/100, P = P/10:
m(x) = M/P²·(2Px − x²) si x < P; m(x) = M/(1 − P)²·((1 − 2P) + 2Px − x²) si x ≥ P; m = 0 si M = 0 o P = 0. Luego las sumas de 6.1.
(Motivo: con espaciado fino, puntos del extradós de un NACA combado quedan en x < 0 y el «mínimo x» deja de ser el BA, lo que mueve α0 ~0.1°.)

### 6.4 Validez
Teoría no viscosa de perfil delgado: α0 y Cm0 suelen quedar a ±0.5° y ±0.01 de los valores medidos/viscosos. Suficiente para elegir perfil
y para la torsión orientativa; por eso se prefieren los Cm0 publicados (§4) cuando existen.

---------------------------------------------------------------------------------------------------------------------------------------

## 7. Tablas de prueba (valores esperados; tolerancia ±0.001 en grados y ±0.00002 en Cm, ±0.01 mm, salvo que se indique)

### 7.1 α0 y Cm0 (§6, N = 200; archivos = .dat Selig de airfoiltools)
| Entrada | α0 (°) | Cm0 | Nota |
|---|---|---|---|
| Parábola m = 0.16·x(1 − x) (h = 4 %), como coordenadas Selig de espesor 0: x_i = (1 − cos(π·i/2000))/2, i = 0…2000, extradós = intradós = m | −4.5835 | −0.12566 | exacto: −2h rad = −4.5837°, −π·h = −0.12566 |
| Recta m = 0.05·x (placa inclinada), mismas x_i | 0.0000 | 0.00000 | la cizalla la quita |
| `naca:2412` (línea media analítica, §6.3) | −2.0772 | −0.05312 | libros: −2.077°, −0.0532 |
| `naca:4412` | −4.1543 | −0.10624 | |
| `naca:0009` | 0.0000 | 0.00000 | |
| naca2412-il | −2.1010 | −0.05286 | cumple «≈ −2.1°, −0.05…−0.053» |
| clarky-il | −3.3762 | −0.08415 | perfil normal (no apto) |
| mh45-il | −0.3728 | +0.00628 | reflex: Cm0 ≈ 0 / ligeramente + |
| mh60-il | −0.3926 | +0.00563 | |
| eh1090-il | −0.3385 | −0.00002 | EH: línea media de momento nulo |
| e184-il | +0.6497 | +0.03044 | reflex fuerte |
| naca23012-il | −1.1484 | −0.01135 | |
| s5010-il | −0.6140 | +0.00789 | |
| naca0008-il | 0.0000 | 0.00000 | |

### 7.2 Planta, punto neutro y CG (§5.1–5.2; SM = 0.10)
| Caso | S dm² | AR | λ | MAC | y_MAC | X_LE_MAC | X_NP | X_CG | φ_BA ° | φ25 ° |
|---|---|---|---|---|---|---|---|---|---|---|
| Base clásica por defecto (span 1000, 200/140, sweep 0, x 140) | 17.000 | 5.8824 | 0.7000 | 171.765 | 235.294 | 140.000 | 182.941 | — | 0.000 | −1.718 |
| Ala volante 0.9 m (1.2) | 15.750 | 5.1429 | 0.5909 | 178.857 | 205.714 | 142.286 | 187.000 | 169.114 | 21.801 | 19.290 |
| Velero 1.2 m (1.3) | 19.800 | 7.2727 | 0.5714 | 169.091 | 272.727 | 169.091 | 211.364 | 194.455 | 21.801 | 19.926 |
| Velero 1.2 m + kink {on, y 100, chord 200, sweep 40} | 20.100 | 7.1642 | 0.5714 | 171.841 | 272.139 | 168.856 | 211.816 | 194.632 | 21.801 | 19.926 |

### 7.3 Panknin (§5.3)
| Caso | Entradas | K1 | α_total ° | α_geo ° |
|---|---|---|---|---|
| Ejemplo B²Streamlines (pasado a mm) | span 3048, cr 330.2, ct 279.4, sweep 478.63 (→ φ25 = 17.000°), AR 10, Cm −0.097/+0.053, α0 −3.65/+1.73, C_L 0.6, SM 0.05 | 0.5277 | −8.767 | −3.386 |
| Ala volante 0.9 m | MH45 raíz y punta, Cm publ. 0.0145, α0 −0.3728, C_L 0.20, SM 0.10 | 0.5839 | −1.958 | −1.958 |
| Velero 1.2 m | MH60 (0.0140, −0.3926) / MH45 (0.0145, −0.3728), C_L 0.30, SM 0.10 | 0.5887 | −3.317 | −3.297 |
| Velero 1.2 m + kink | ídem | 0.5887 | −3.389 | −3.369 |
| Ala 0.9 m con Cm «calc» (+0.00628) | | 0.5839 | −4.884 | −4.884 |
- La página de B²Streamlines dice «K1 = 0.52», «−8.6°» y «≈ 3.2° de lavado»: ellos redondean K1; con K1 = 0.52 exacto sale −8.60° / −3.22°.
  Nuestro código usa K1 sin redondear → −8.767 / −3.386 (el test debe usar estos).

### 7.4 Otros números de las plantillas (para comprobar)
- 0.9 m: carga 31.7 g/dm²; V ≈ 15.9 m/s, Re punta ≈ 138 000 (MH45 ≥ 100 000 ✓); derivas 2 × 7425 mm² = 9.4 % de S, vv = 0.0118;
  larguero 6 mm: Λ_pos = 19.09°, V de 38.2°, 2 tubos de 427.5 mm; joiner len_max = 212.9 → 200 ✓; elevones start ≥ 0.163 ✓;
  X_n = 225, X_p = 257 (delante del BF de raíz 280 → el hueco es necesario); zb automático de la cápsula = −6.25.
- 1.2 m: carga 30.3 g/dm²; V ≈ 12.7 m/s, Re punta ≈ 101 800 ✓, Re raíz ≈ 178 000 (MH60 ≥ 150 000 ✓); derivas 7.6 % de S, vv = 0.0095;
  larguero 8 mm: 2 tubos de 572.8 mm; joiner len_max = 190.3 → 180 ✓.

---------------------------------------------------------------------------------------------------------------------------------------

## 8. Guías de tamaño

### 8.1 Elevones [práctica]
- Cuerda del elevón 20–25 % de la cuerda local (`hinge` 0.75–0.80); verde 0.18–0.28, amarillo 0.15–0.18 / 0.28–0.32, fuera → rojo.
  En alas pequeñas tipo Zagi es habitual cuerda constante (`chord_mm` ≈ 0.2·cuerda media).
- Largo: de fuera de la cápsula/hélice hasta ~95 % de la semiala; (end − start) ≥ 0.5 verde, 0.4–0.5 amarillo, < 0.4 rojo («poco control»).
- Holgura `gap` 0.8 mm como la base. Servo cerca del extremo interior del elevón (lo usa §5.5).
- Mezcla de elevones en la emisora; recorridos iniciales suaves con expo (ver LEEME).

### 8.2 Derivas [práctica, salvo lo marcado]
- En un ala en flecha las derivas son sobre todo para estabilidad de dirección; no más grandes de lo necesario (resistencia).
- Área de las DOS juntas: 6–12 % de S verde; 4–6 % o 12–16 % amarillo; < 4 % rojo si φ25 < 25°. (Referencia: en aviones con cola la deriva
  ronda 4–7 % de S y más en RC [fuente: Model Aviation]; en un ala volante el brazo es corto, por eso algo más.)
- Altura cada una 8–12 % de la envergadura; cuerda de raíz ≈ 0.8–1.0 × cuerda de punta del ala; flecha del BA 30–45°
  (sweep ≈ height·tan 35°); borde de fuga alineado con el del ala (x_off por defecto); `cant` 0–15°.
- Perfil simétrico fino (naca:0008) en forma plano-convexa (§2.2) para imprimir sin soportes.
- vv se muestra sólo como dato (no hay un rango fiable publicado para alas volantes).

---------------------------------------------------------------------------------------------------------------------------------------

## 9. Avisos para principiantes (la página los evalúa al instante; el servidor los devuelve en `warnings`)

Nivel: rojo = no volará bien / peligroso; amarillo = revisar; info = consejo. Cm_medio = K1·Cm_raíz + K2·Cm_punta (con CM0_PUB si existe).

| id | Condición | Nivel | Texto |
|---|---|---|---|
| W1 | SM ≤ 0 | rojo | «¡Inestable! El CG está detrás del punto neutro: el ala no se podrá controlar. Adelanta el CG.» |
| W2 | 0 < SM < 0.03 | rojo | «CG muy atrás: muy sensible. Para empezar usa un margen del 10 %.» |
| W3 | 0.18 < SM | amarillo | «CG muy adelante: volará "pesada" y necesitará elevones arriba. Prueba 8–12 %.» |
| W4 | Cm_medio < −0.02 | amarillo | «Este perfil hace picar el morro (Cm0 = {cm}). En un ala volante usa un perfil "reflex" de la lista.» |
| W5 | φ25 < 15° y Cm_medio < −0.01 y twist > −1° | rojo | «Poca flecha + perfil normal + sin torsión: no se puede equilibrar. Usa perfil reflex, o más flecha (≥ 20°) y torsión.» |
| W6 | φ25 < 5° y Cm_medio < C_L·SM − 0.005 | rojo | «Ala recta ("tablón"): necesita un perfil con reflex fuerte (Cm0 ≈ +{C_L·SM}). El elegido tiene {cm}.» |
| W7 | twist − α_geo > +2° | amarillo | «Poca torsión (recomendado {α_geo}°): tendrás que subir un poco los elevones.» |
| W7b | twist − α_geo < −2° | amarillo | «Demasiada torsión (recomendado {α_geo}°): más resistencia y elevones abajo.» |
| W8 | twist > 0 y φ25 ≥ 5° | rojo | «Torsión positiva en un ala en flecha: la punta entrará en pérdida primero. Usa torsión negativa (lavado).» |
| W9 | λ < 0.35 | amarillo | «Puntas muy estrechas: entran en pérdida antes. Usa λ ≥ 0.4 o más torsión.» |
| W10 | φ25 > 35° (amarillo); 20° < φ25 ≤ 35° (info) | amarillo / info | «Mucha flecha: más difícil de controlar a baja velocidad. Para empezar, 15–25°.» (la página de Panknin advierte de problemas de control por encima de 20°) |
| W11 | cuerda o largo de elevones fuera de §8.1 | amarillo/rojo | «Elevones pequeños: poco control» / «Elevones muy grandes: muy sensible» |
| W12 | motor "pusher" y start·b2 < R + 8 + gap + 2 | rojo | «La hélice tocaría los elevones: empieza los elevones más afuera.» |
| W13 | winglets off y φ25 < 25° | amarillo | «Sin derivas y con poca flecha le falta estabilidad de dirección: activa las derivas.» |
| W14 | área de derivas fuera de §8.2 | amarillo | «Derivas pequeñas/grandes …» |
| W15 | carga alar > 45 g/dm² | amarillo | «Muy cargada: el lanzamiento a mano será difícil. Aligera o agranda el ala.» [práctica] |
| W16 | Re < RE_MIN | amarillo | «El perfil {id} trabaja mejor por encima de Re {re_min}; aquí ~{re}. Usa más cuerda o un perfil para Re bajo.» |
| W17 | larguero no cabe (§2.4) | rojo | «El larguero de {d} mm no cabe en {y} mm: acórtalo (end) o usa uno más fino.» |
| W18 | joiner.len > len_max | rojo | «La unión central es demasiado larga: máximo {len_max} mm.» |
| W19 | dihedral > 3° y φ25 > 15° | info | «La flecha ya da estabilidad lateral; con diedro extra puede balancearse. Prueba 0–2°.» |
| W20 | cápsula choca con el hueco del motor | rojo | «La cápsula llega al motor: acórtala o muévela.» |
| W21 | sugerencia de Panknin recortada | amarillo | «La fórmula pide {α}°: demasiado. Usa un perfil con más reflex, más flecha o menos margen.» |
| W22 | algún Cm0 sin dato publicado | info | «Cm0 estimado: la torsión sugerida es aproximada (±2–3°).» |

---------------------------------------------------------------------------------------------------------------------------------------

## 10. Notas de impresión 3D específicas de alas volantes

- **Unión central (Y = 0)**: es siempre un corte (base) y aguanta el máximo esfuerzo de flexión. Espiga (`tenon`) + `joiner` cruzando el
  centro + epoxi; recomendar en el LEEME una tira de cinta de fibra/cinta americana por arriba y por abajo. Las dos piezas centrales mejor en PLA/PETG
  normal (no LW-PLA) y con más pared (sugerir wall ≥ 1.2 en ellas).
- **Largueros en flecha**: en el punto de máximo espesor (≈ 27–29 % de la cuerda en los perfiles de §4 → `pos` 0.27 por defecto) y cerca del
  25 % (eje de torsión: así la torsión apenas lo desvía; con pos = 0.27 y 2° de torsión el desvío es < 0.1 mm). Un tubo por semiala (V de 2·Λ_pos)
  + unión central recta (§2.4). Tubos de carbono típicos [práctica]: ala 0.9 m → 6×4 mm; ala 1.2 m → 8×6 mm; unión central del mismo Ø;
  varilla de 2–3 mm opcional detrás (≈ 55–60 % de cuerda) para rigidez a torsión.
  Comprobación orientativa [cálculo propio, no de fuente]: momento en la raíz M = n·(m·g/2)·(4/(3π))·b2 (sustentación elíptica, n = 5),
  σ = M·(D/2)/I, I = π·(D⁴ − d⁴)/64; pedir σ ≤ 250 MPa. Plantillas: 0.9 m/500 g → M = 2342 N·mm, 6×4 → 138 MPa ✓;
  1.2 m/600 g → M = 3747 N·mm, 8×6 → 109 MPa ✓ (6×4 → 220 MPa, justo).
- **Orientación**: piezas del ala de pie sobre su cara de corte interior; se inclinan hacia atrás con la flecha (voladizo delantero = φ_BA,
  trasero = atan((sweep + tip_chord − root_chord)/b2)); avisar si alguno > 45° (soportes). Elevones y derivas tumbados sobre su cara plana;
  cápsula sobre su fondo plano; bancada en PETG.
- **Cama**: las piezas en flecha ocupan c(y1) + avance del BA en X; usar la regla de colocación a 45° de §3 y cortes más cortos cerca de la raíz
  (las plantillas cortan cada 150 / 200 mm).
- **Marca de CG** (`print.cg_mark`): ranura de 1 mm de ancho y min(0.6, wall/2) de profundidad en el intradós de las piezas centrales, en X = X_CG,
  de Y = −0.3·root_chord a +0.3·root_chord (fuera de la bahía si la corta). El principiante equilibra apoyando ahí los dedos.
- **Peso**: el ala volante es muy sensible al CG; las piezas de punta deben ser ligeras (LW-PLA, pared fina). Mostrar la ayuda de equilibrado §5.5.

---------------------------------------------------------------------------------------------------------------------------------------

## 11. Fuentes (consultadas el 2026-12-14)

- Lista de perfiles (IDs comprobados uno a uno): http://airfoiltools.com/search/airfoils
- Detalles (espesor/combadura) y .dat: http://airfoiltools.com/airfoil/details?airfoil=mh45-il (ídem mh60-il, mh61-il, mh62-il, s5010-il, s5020-il,
  eh1590-il, eh2012-il, eh1090-il, e184-il, naca23012-il, naca2412-il, clarky-il, naca0008-il) y http://airfoiltools.com/airfoil/seligdatfile?airfoil=ID
- Fórmula de Panknin (imagen con K1/K2, 1.4·10⁻⁵, AR^1.43, flecha al 25 %, α_geo) y ejemplo: https://b2streamlines.com/Panknin/Panknin.html
  (imagen https://b2streamlines.com/Panknin/Panknin.gif)
- Programa QuickBASIC de Panknin (K1, giro, centro aerodinámico y CG = AC − cuerda media·ST): https://b2streamlines.com/Software/Panknin.IBM
- M. Hepperle, diseño básico de alas volantes (NP al 25 % de la MAC, margen 2–5 %, principiantes más, perfiles reflex para tablones):
  https://www.mh-aerotools.de/airfoils/flywing1.htm ; perfiles para alas volantes: https://mh-aerotools.de/airfoils/foil_flyingwings.htm
- Cm publicados y Re mínimo: https://www.mh-aerotools.de/airfoils/mh45koo.htm , https://www.mh-aerotools.de/airfoils/mh60koo.htm ,
  https://www.mh-aerotools.de/airfoils/mh61koo.htm , https://www.mh-aerotools.de/airfoils/mh62koo.htm , https://www.mh-aerotools.de/airfoils/mh64koo.htm ,
  https://www.mh-aerotools.de/airfoils/mh46koo.htm (espesor distinto al de airfoiltools)
- eCalc cgCalc (AC al 25 % de la MAC con flecha; en alas volantes AC = NP; margen 5–12.5 %): https://ecalc.ch/cgcalc.php
- Model Aviation, «If it flies…» (2009): margen 10 % cómodo, 5 % sensible, 15–20 % pesado: https://library.modelaviation.com/article/if-it-flies-200908
- Model Aviation, «Tails for models» (deriva ≈ 4–6 % de S en vuelo libre, ~50 % más en RC): https://library.modelaviation.com/article/tails-models
- Teoría de perfil delgado (α0, Cm_c/4 = (π/4)(A2 − A1)): J. D. Anderson, *Fundamentals of Aerodynamics*, cap. 4 (NACA 2412: −2.077°, −0.0532);
  https://en.wikipedia.org/wiki/Thin_airfoil_theory . Validado además numéricamente (parábola exacta y NACA 2412, §7.1).
