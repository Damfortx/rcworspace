# Taller de aviones RC — especificación compartida (servidor + página)

Proyecto: . (Mech3D: FastAPI + build123d 0.14 en `.venv`, cliente three.js 0.160 desde jsDelivr).
El usuario habla español y es principiante: TODO el texto visible en español, claro, con explicaciones cortas ("¿qué es esto?").
Pidió: "diseñar aviones RC: una sección; selecciono un perfil alar de la lista de airfoiltools.com, genera el ala a partir de eso,
ponerle los soportes (largueros), luego partirlo para una impresora 3D: yo hago un corte en una zona X y el sistema genera las juntas
para pegarlo después; y el fuselaje y la cola, etc. Pero bonito y muy usable."

## Archivos (todos NUEVOS salvo 2 líneas en app/server.py)
- `mech3d/aircraft.py` — geometría y datos (sin FastAPI). NO se registra en el catálogo de piezas de Mech3D.
- `app/aircraft_api.py` — `router = APIRouter(prefix="/api/plane")`.
- `app/server.py` — añadir SOLO: `from app.aircraft_api import router as plane_router` + `app.include_router(plane_router)` y una ruta
  `@app.get("/avion")` que devuelve `app/static/plane/index.html` con `Cache-Control: no-cache` (igual que `index()`), antes de `app.mount("/static", ...)`.
  Editar con cambios puntuales (otra sesión también toca server.py para otra cosa): no reescribir el archivo.
- `app/static/plane/index.html`, `app/static/plane/plane.js` (+ módulos que quieras en esa carpeta), `app/static/plane/plane.css`.
  Se sirven como `/static/plane/...`. La página se abre en `http://localhost:8000/avion`.
- Caché de perfiles: `data/airfoils/` en la raíz del proyecto (crear si no existe).
- En la página principal (`app/static/index.html`) se añadirá un enlace «✈ Aviones RC» — eso lo hace el integrador, no tú.

## Coordenadas (mm)
X desde la punta del morro hacia la cola (estaciones), Y envergadura (+Y = ala derecha), Z arriba. Origen = punta del morro, eje del fuselaje en Z = 0.
Perfil: cuerda a lo largo de +X (borde de ataque adelante = X menor), espesor en Z.

## Perfiles
- Lista: `http://airfoiltools.com/search/airfoils` (HTML; 1638 enlaces `<a href="/airfoil/details?airfoil=ID">ID - NOMBRE</a>`).
- Coordenadas: `http://airfoiltools.com/airfoil/seligdatfile?airfoil=ID` (formato Selig: 1ª línea nombre, luego x y desde el borde de fuga por
  el extradós hasta el borde de ataque y vuelta por el intradós). Alternativa: `lednicerdatfile?airfoil=ID` (Lednicer: 2ª línea "n_up n_lo",
  luego extradós de LE a TE, línea en blanco, intradós de LE a TE). Aceptar los dos formatos.
- IDs locales `naca:XXXX` (NACA 4 dígitos, generados sin red; p. ej. `naca:0009`, `naca:2412`), borde de fuga cerrado.
- Validar ID con `^[a-z0-9][a-z0-9_.\-]{0,60}$` (o `naca:\d{4}`) antes de pedir nada (evita SSRF / rutas). User-Agent genérico
  (p. ej. "Mozilla/5.0 (Mech3D airfoil fetch)"), SIN datos personales. timeout 15 s. Cachear lista y .dat en `data/airfoils/`.
- Sin red: la lista devuelve los recomendados + NACA; los .dat ya cacheados siguen funcionando.
- Recomendados (con etiqueta para principiantes): clarky-il «Clark Y — entrenador, fácil», naca2412-il «NACA 2412 — uso general»,
  naca4412-il «NACA 4412 — vuelo lento, mucha sustentación», s1223-il «S1223 — carga pesada / muy lento», e387-il «E387 — planeador»,
  sd7037-il «SD7037 — velero / planeador», ag35-il «AG35 — planeador ligero», mh32-il «MH32 — velero rápido», rg15-il «RG15 — velero rápido»,
  naca0012-il «NACA 0012 — acrobático (simétrico)», naca:0009 «NACA 0009 — cola (simétrico)». (Comprueba que los IDs existen en la lista.)

## Diseño (JSON que comparten página y servidor; el servidor rellena lo que falte con los valores por defecto)
```json
{
  "version": 1, "name": "Mi avión",
  "wing": {
    "airfoil": "clarky-il", "tip_airfoil": null,
    "span": 1000, "root_chord": 200, "tip_chord": 140,
    "sweep": 0, "dihedral": 3, "twist": -2,
    "x": 140, "z": 25,
    "structure": {"mode": "shell", "wall": 1.2, "rib_spacing": 50, "rib_t": 1.2},
    "spars": [{"pos": 0.28, "d": 6}],
    "ailerons": {"on": true, "hinge": 0.75, "start": 0.45, "end": 0.95, "gap": 0.8}
  },
  "htail": {"on": true, "airfoil": "naca:0009", "span": 360, "root_chord": 110, "tip_chord": 80, "sweep": 15, "dihedral": 0, "x": 640, "z": 10,
            "structure": {"mode": "solid"}, "spars": [], "elevator": {"on": true, "hinge": 0.7, "gap": 0.8}},
  "vtail": {"on": true, "airfoil": "naca:0009", "height": 150, "root_chord": 120, "tip_chord": 70, "sweep": 40, "x": 630, "z": 20,
            "structure": {"mode": "solid"}, "rudder": {"on": true, "hinge": 0.7, "gap": 0.8}},
  "fuselage": {"on": true, "length": 760, "width": 70, "height": 80, "nose": 140, "tail_w": 18, "tail_h": 24, "round": 0.6, "wall": 1.2,
               "firewall": {"on": true, "pattern": "16x19", "shaft": 8}, "hatch": {"on": true, "x0": 40, "len": 120}},
  "print": {"bed": [220, 220, 250], "joint": "tenon", "clear": 0.2, "tenon_len": 12, "pin_d": 3, "material": "pla"},
  "cuts": {"wing": [250], "htail": [], "vtail": [], "fuselage": [300, 520]},
  "mass": {"target_g": 900}
}
```
Significados (en mm salvo que diga otra cosa):
- `span` = envergadura total punta a punta (el ala son dos semialas espejo). `sweep` = cuánto se retrasa el borde de ataque de la punta respecto
  de la raíz. `dihedral` = grados por semiala. `twist` = grados de la punta (negativo = washout, punta con menos incidencia), girando sobre el 25 % de la cuerda.
- `x`, `z` = borde de ataque de la raíz. Ala alta/media/baja = sólo cambia `z`.
- `structure.mode`: "solid" (macizo) o "shell" (hueco con pared `wall`, costillas internas cada `rib_spacing` de espesor `rib_t`, y un tubo alrededor
  de cada larguero). `spars[].pos` = fracción de cuerda (desde el borde de ataque) del eje del larguero (tubo de carbono o varilla), `d` = Ø del larguero
  (el agujero es `d + print.clear`). El larguero atraviesa todas las piezas de esa superficie (sirve también de alineación en las juntas).
- Superficies de mando (alerones, timón de profundidad, timón de dirección): se separan del resto en la línea `hinge` (fracción de cuerda) con un hueco `gap`;
  alerones sólo entre `start` y `end` (fracción de la semienvergadura). Son piezas propias.
- `vtail`: deriva vertical en el plano XZ, raíz en Z = `z` (encima del fuselaje), crece hacia +Z hasta `height`.
- `fuselage`: loft de secciones superelípticas (`round` 0 = caja con esquinas, 1 = elipse) desde el morro (X = 0, sección del cortafuegos de
  ~70 % del tamaño máx.) hasta el máximo en X = `nose`, constante hasta la zona del ala, y se afina hasta (`tail_w`, `tail_h`) en X = `length`.
  Hueco con pared `wall`. El ala y la cola se encastran: el fuselaje lleva la forma del ala/cola restada con holgura (asiento del ala / ranuras de la cola).
  `firewall`: placa frontal de 3 mm con agujeros de bancada de motor "16x19" (cruz de 16 y 19 mm, Ø3.2) y agujero central Ø`shaft`. `hatch`: abertura
  en el techo de X0 a X0+len, y la tapa recortada es su propia pieza.
- `cuts.wing` = estaciones Y (> 0) donde se corta CADA semiala (se espejan). La raíz (Y = 0) siempre es un corte (ala izquierda / derecha).
  `cuts.htail` igual (Y > 0), `cuts.vtail` = alturas Z relativas a la raíz, `cuts.fuselage` = estaciones X.
- `print.joint` en cada corte: "tenon" (espiga: un tapón con la forma del perfil reducida hacia dentro sale `tenon_len` de la pieza interior y entra en
  un hueco con holgura `clear` de la pieza vecina; en el fuselaje hueco es un manguito/anillo interior), "pins" (2 agujeros Ø`pin_d`+clear de
  `tenon_len` de hondo a cada lado para pasadores de filamento o madera) o "none" (sólo pegar a tope). La espiga va SIEMPRE en la pieza más cercana a la raíz / al morro.
- `material`: "pla" (1.24 g/cm³), "lwpla" (0.8 aprox. espumado), "petg" (1.27).

## API (`/api/plane/...`)
- `GET /airfoils` → `{"items": [{"id","name"}], "popular": [{"id","name","label"}], "source": "airfoiltools.com", "offline": bool}`.
- `GET /airfoil/{id}` → `{"id","name","pts": [[x,y],...] (normalizados a cuerda 1, orden Selig), "thickness": %, "thickness_x": %, "camber": %, "camber_x": %}`.
  Error 404 claro en español si no existe.
- `POST /build` (cuerpo = diseño) → `{"pieces": [{"id","name","group","mesh":{"v":[...],"i":[...]},"bbox":[[...],[...]],"volume":mm3,"mass_g",
  "print_size":[a,b,c],"fits_bed":bool,"warn":[...]}], "warnings":[...], "stats":{...}, "time_s"}` — piezas en posición de ensamble (para la vista previa).
  `group` ∈ wing, aileron, htail, elevator, vtail, rudder, fuselage, hatch. Nombres de pieza en español claros: "Ala derecha 1 (raíz)", "Ala derecha 2 (punta)",
  "Alerón derecho", "Fuselaje 1 (morro)", "Tapa de batería", ... Cachear por hash del diseño. Mallas con tolerancia moderada (≈0.1 mm, 0.3 rad).
- `POST /export` `{"design":..., "format": "stl"|"step"|"both"}` → ZIP: cada pieza orientada para imprimir (apoyada en la cama sobre su cara de corte
  cuando la tiene, o la más plana), centrada; + `LEEME.txt` en español: lista de piezas, largueros a cortar (largo y Ø), dónde va el CG, orden de pegado.
- `stats` (también lo calcula la página al instante con las mismas fórmulas): superficie alar (dm²), alargamiento, cuerda media aerodinámica (MAC) y su
  posición (X del borde de ataque de la MAC e Y), CG recomendado (25–33 % de la MAC → X en mm), carga alar g/dm² con `mass.target_g`, volumen de cola
  horizontal Vh = Sh·lh/(S·MAC) (bien 0.35–0.6) y vertical Vv = Sv·lv/(S·b) (bien 0.02–0.05), peso de impresión estimado (suma de piezas).

## Página `/avion` ("✈ Taller de aviones RC")
Bonita, oscura como Mech3D (variables de `app/static/style.css`: --bg #1b1e23, --p #23272e, --p2 #2b3039, --p3 #343a45, --t #dde2ea, --m #8b95a5,
--a #4f9cf0), letra system-ui. Pensada para un principiante: pasos claros, todo con explicación, nada amontonado.
- Barra superior: título, nombre del diseño, Plantillas (Entrenador ala alta 1 m, Planeador 1.5 m, Ala baja deportivo 0.9 m, Ala volante no hace falta),
  Deshacer/Rehacer, Guardar/Abrir (localStorage + descargar/cargar .json), Exportar ZIP, enlace «← Volver a Mech3D» (`/`).
- Panel izquierdo con PASOS (pestañas o acordeón): 1 Ala, 2 Cola, 3 Fuselaje, 4 Cortes y juntas, 5 Imprimir. Cada parámetro: etiqueta en español,
  control deslizante + número, unidad, y una línea de ayuda corta (p. ej. "Diedro: inclina las alas hacia arriba; más diedro = más estable").
- Selector de perfil: botón con miniatura SVG del perfil actual → ventana con «Recomendados para RC» (tarjetas con miniatura, espesor %, combadura %,
  etiqueta) y buscador sobre los 1638 perfiles (filtra al escribir; al pasar/elegir uno se pide su forma y se ve la miniatura).
- Vista 3D central (three.js 0.160 por importmap igual que `app/static/index.html`, OrbitControls): el avión se dibuja AL INSTANTE en el navegador con
  las mismas fórmulas (loft de secciones del perfil, superficies de mando con otro tono, fuselaje superelíptico), marcador del CG recomendado y de la MAC,
  rejilla del suelo. Botones de vista (iso, arriba, lado, frente).
- Paso 4 Cortes: modo «✂ Cortar aquí»: al pasar el ratón sobre una superficie (ala, cola) o el fuselaje se ve un plano de corte que sigue al ratón;
  clic = añade el corte (en el ala se espeja). Lista de cortes con su posición editable y ✕. Botón «Cortar automático para mi impresora» (usa la cama
  `print.bed`: reparte cortes iguales para que cada trozo quepa). Cada trozo se colorea distinto; uno que no cabe en la cama, en rojo con aviso.
  Tipo de junta (Espiga / Pasadores / Sin junta), holgura y largo, con un dibujito explicativo.
- Paso 5 Imprimir: «Generar piezas» llama a `/build` y muestra las piezas reales (con juntas, largueros, huecos); lista con tamaño, peso, ✓ cabe / ✗ no cabe;
  «Vista separada» (piezas separadas a lo largo de los cortes) y «Exportar ZIP».
- Panel derecho «Datos de vuelo»: los `stats` con semáforo y frases simples (p. ej. "Carga alar 38 g/dm² — buena para un entrenador").
- Autoguardado en localStorage, Deshacer/Rehacer (Ctrl+Z / Ctrl+Y), atajos sólo si no se escribe en un campo.
- Funciona a 1280×720 sin desbordes; nada de paneles enormes: secciones plegables.

## Fórmulas comunes (página y servidor DEBEN coincidir, para que la vista previa y las piezas reales calcen)
Superficie horizontal (ala, cola horizontal), semiala derecha, t ∈ [0, 1] de raíz a punta (la izquierda es el espejo Y → −Y):
- y = t·span/2; cuerda c = root_chord + (tip_chord − root_chord)·t; X del borde de ataque = x + sweep·t; Z de la sección = z + y·tan(dihedral°).
- Perfil normalizado (xa, za) (xa 0 = borde de ataque, 1 = borde de fuga). Respecto del 25 % de cuerda: xc = (xa − 0.25)·c, zc = za·c.
- Torsión θ = twist·t (°), positivo = borde de ataque ARRIBA: X = xLE + 0.25·c + xc·cosθ + zc·sinθ ; Z = zsec − xc·sinθ + zc·cosθ.
  Las secciones son paralelas al plano XZ (el diedro sólo sube las secciones, no las inclina).
- Perfil de raíz y de punta: `airfoil` y `tip_airfoil` (null = el mismo); en medio se interpola linealmente con el perfil remuestreado con el
  mismo número de puntos (espaciado coseno, ~80 por cara), borde de fuga cerrado.
Cola vertical: igual pero la "envergadura" es la altura: h = t·height; sección en el plano XY a Z = z + h; X del borde de ataque = x + sweep·t;
  el espesor del perfil va en ±Y (simétrico).
Superficies de mando: la línea de bisagra es la recta que une los puntos a `hinge` de cuerda de las secciones de sus extremos; la pieza móvil es lo
  que queda detrás de esa línea menos `gap`/2 a cada lado (alerones sólo entre start y end de la semienvergadura).
Fuselaje (secciones superelípticas |y/a|^n + |z/b|^n = 1, n = 2 + 8·(1 − round)):
- Semiancho a(X), semialto b(X). Arriba recto: Z del techo = height/2 en todo el largo; centro zc(X) = height/2 − b(X).
- X = 0 (cortafuegos): a = 0.35·width, b = 0.35·height. De 0 a `nose`: s = sin(π/2 · X/nose) → a = (0.35 + 0.15·s)·width, b = (0.35 + 0.15·s)·height.
- De `nose` a X_te = wing.x + wing.root_chord: a = width/2, b = height/2.
- De X_te a `length`: u = (X − X_te)/(length − X_te), a = width/2 + (tail_w/2 − width/2)·u, b = height/2 + (tail_h/2 − height/2)·u.
Datos de vuelo (S y b en mm; mostrar S en dm² = mm²/10 000):
- Ala trapecial: S = span·(cr + ct)/2, λ = ct/cr, MAC = (2/3)·cr·(1 + λ + λ²)/(1 + λ), y_MAC = (span/6)·(1 + 2λ)/(1 + λ),
  X_LE_MAC = x + sweep·y_MAC/(span/2). CG recomendado = X_LE_MAC + 0.25…0.33·MAC (marca en 0.28). AR = span²/S. Carga alar = target_g / S[dm²].
- Cola horizontal: igual con sus datos → Sh, MACh, X_LE_MACh; lh = (X_LE_MACh + 0.25·MACh) − (X_LE_MAC + 0.25·MAC); Vh = Sh·lh/(S·MAC).
- Cola vertical: Sv = height·(cr + ct)/2, MACv con su λ, z_MAC análogo, X_LE_MACv = x + sweep·z_MAC/height; lv igual que lh; Vv = Sv·lv/(S·span).
- Semáforo: Vh 0.35–0.6 bien; Vv 0.02–0.05 bien; carga alar < 30 g/dm² planeador/lento, 30–60 entrenador/deportivo, > 60 rápido (avisar a un principiante);
  AR 5–8 entrenador, > 9 planeador.
