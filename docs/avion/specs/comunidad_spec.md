# Comunidad de aviones: diseño

Obra: `build/comunidad/obra`. Todo lo de aquí se construye ahí; al proyecto llega con archivos nuevos + `ganchos.py`.
Lo marcado **(medido)** se comprobó el 23 dic con la obra arrancada y un prototipo de las pestañas en Chrome, o con los 108 diseños de `docs/avion/tests/designs`. Lo demás es diseño sin probar.

## 0. En una página

1. Tres pestañas: **🛠 Taller · 👥 Comunidad · 📁 Mis aviones**. Caben sin quitarle un píxel al avión **(medido)**.
2. Comunidad y Mis aviones son una capa por encima del taller (`#sh-page`), debajo de la barra. El taller sigue vivo detrás: nada se recarga ni se pierde.
3. Publicar: una ventana con la tarjeta tal cual saldrá, nombre, apodo opcional y estado. Un botón.
4. La lista ya trae el diseño entero de cada avión: el navegador dibuja la silueta y abrirlo no pide nada más. 24 aviones: 69 KB, **7,5 KB con gzip (medido)**; dibujar 24 siluetas: **23–28 ms en este PC (medido)**.
5. Abrir uno usa el camino de los enlaces compartidos que ya existe (`#p=` → `fromLink()`): tu avión queda guardado y se puede volver.
6. El servidor guarda un JSON por avión y contesta de memoria. Ni imágenes ni cálculos.

### Cambios sobre lo ya decidido (y por qué)
| Decisión | Qué cambia | Motivo |
|---|---|---|
| Las 3 pestañas también en el móvil | En **Avanzado + móvil**, desde el taller sólo se ve **👥 Comunidad**, como tercer botón junto a «Diseñar / Datos». Dentro ya están las tres. | La fila de herramientas de Avanzado está llena a 360 px, y balsa le añade un tercer botón. Las tres sólo cabrían quitando herramientas o con otra fila que le roba alto al panel. |
| — | En **Simple + móvil**, EN/ES pasa del borde al menú ☰ (ya existe ahí: `.m-lang`). En Comunidad y Mis aviones vuelve a verse en la barra. | Es el sitio que necesitan las pestañas. La primera visita sigue eligiendo idioma en la ventana de bienvenida. |
| «Mi versión recuerda de cuál salió» | El recuerdo viaja en `design.assist.origin`. Un diseño muy viejo sin `assist.type` no lo guarda. | `assist` es lo único que `slim()` ignora al buscar aviones ya calculados (`deploy/ready`). En otro sitio, cada avión de la comunidad se recalcularía entero. |

## 1. Pantallas

### 1.1 Dónde van las pestañas
`<nav id="sh-tabs">` lo crea `shared.js`; no se toca `index.html`.

| Ancho y modo | Sitio | Forma |
|---|---|---|
| Simple ≤ 820 | fila 2 de la barra, detrás de ☰ | icono encima, texto 11,5 px debajo, 44 px de alto |
| Avanzado ≤ 820 | tercer botón de `#m-tabs`, sólo «Comunidad»; con la capa abierta, las tres en la fila 2 | igual |
| Simple > 1240 | detrás del logotipo | icono y texto en línea |
| Simple 821–1240 | lo mismo, sin logotipo ni iconos | texto 13 px |
| Avanzado > 1600 | detrás del logotipo | en línea |
| Avanzado 821–1600 | en lugar del logotipo | icono encima, texto 11 px |

Medidas del prototipo, sin y con pestañas: `#view` a 360 en Simple = `0,108,360×205` en los dos casos; interruptor = `348×46` en los dos casos. Avanzado a 360: `#view` = `0,105,360×173`, igual.

**Tres arreglos que el prototipo dejó pendientes (obligatorios):**
- **Avanzado a 1280 en español:** la barra se parte en dos filas. Entre 821 y 1365 px, `#d-name{max-width:80px}` y pestañas con `padding:1px 4px`. Volver a medir a 1280 y 1100, y **otra vez con balsa** (un botón más).
- **320 px en Simple:** se parte en dos filas. Con ≤ 340 px se esconde `#b-undo` (Avanzado ya lo hace).
- **Avanzado a 360:** «Community» se sale unos píxeles de su botón. 11 px y `letter-spacing:-.2px` con ≤ 380 px.

CSS de partida (probado):
```css
#sh-tabs{display:flex;flex:none;gap:2px;padding:2px;border-radius:12px;background:#0d1724;border:1px solid #2c4159}
#sh-tabs button{display:flex;align-items:center;justify-content:center;gap:6px;min-height:36px;padding:0 12px;border:0;border-radius:9px;background:none;color:#b7c7d8;font:600 14px/1.1 system-ui,sans-serif;white-space:nowrap;cursor:pointer}
#sh-tabs i{font-style:normal;font-size:15px}#sh-tabs [aria-current=page]{background:#2b6cb8;color:#fff}
@media(max-width:1240px){html.simple #sh-tabs button{padding:0 9px;font-size:13px}html.simple #sh-tabs i,html.simple #bar .logo{display:none}}
@media(max-width:1599px){html:not(.simple) #bar .logo{display:none}html:not(.simple) #sh-tabs button{flex-direction:column;gap:0;padding:1px 6px;font-size:11px}html:not(.simple) #sh-tabs i{font-size:14px;line-height:1.15}}
@media(max-width:820px){
 #sh-tabs#sh-tabs{flex:1 1 auto;min-width:0;padding:0;border:0;background:#16202c;gap:1px}
 #sh-tabs#sh-tabs button{flex:1 1 0;min-width:0;flex-direction:column;gap:1px;min-height:44px;padding:2px 1px;font-size:11.5px}
 #sh-tabs#sh-tabs i{display:block;font-size:16px;line-height:1.1}
 html.simple:not(.sh-on) #bar .langsw{display:none!important}html.simple #bar .m-lang{display:flex}
 html:not(.simple):not(.sh-on) #sh-tabs{display:none}
 html:not(.simple) #m-tabs{grid-template-columns:repeat(3,1fr)}
}
html.sh-on #bar>:not(#sh-tabs,#ui-sw,.langsw,.logo,.grow){display:none!important}
html.sh-on #bar .langsw{display:flex!important}
@media(max-width:820px){html.sh-on #bar .grow{display:none!important}}
```
- Sitio en el DOM: con ≤ 820 px, detrás de `#bar .menu`; si no, detrás de `#bar .logo`. Se recoloca con `matchMedia(...).onchange`.
- Los botones de `#m-tabs` son «✏️ Diseñar»: para partirlos en icono y texto sin tocar `simple.js`, `white-space:normal;word-spacing:100vw;line-height:1.2`.
- `#m-tabs` ya tiene su `onclick`, que sólo mira `[data-mt]`: el botón nuevo lleva `data-sh="com"` y su propio oyente.
- Las tarjetas necesitan `flex:none` en nombre y apodo: en el prototipo la altura se iba a cero y no se leían.

### 1.2 Taller, Simple, 360 px
```
┌──────────────────────────────────────┐
│ [      Simple      |    Advanced   ] │  igual que hoy
│ ☰ [🛠      |👥       |📁     ] 🔗 ↶ │  44 px, igual que hoy
│    Workshop Community My planes      │
├──────────────────────────────────────┤
│              (el avión)              │  205 px, igual que hoy
├──────────────────────────────────────┤
│  1 Your plane   2 Make it  3 Build it│
```
A 390 px es lo mismo; las pestañas miden 231 px en vez de 201.

### 1.3 Comunidad, 360 px
```
┌──────────────────────────────────────┐
│ [      Simple      |    Advanced   ] │  tocarlo vuelve al taller en ese modo
│ [🛠 Workshop|👥 Community|📁 My] EN ES│
├──────────────────────────────────────┤
│ [Newest ▾] [Filter ▾]    [＋ Share]  │  44 px
├──────────────────────────────────────┤
│ ┌───────────────┐ ┌───────────────┐  │
│ │   (silueta)   │ │   (silueta)   │  │  2 columnas (390: igual)
│ │ Red Baron Jr  │ │ Lake Hopper   │  │
│ │ by SkyFan     │ │ Anonymous     │  │
│ │ ✈ It flew     │ │ 💡 Idea       │  │
│ │ 🖨 110 cm ♥ 4 │ │ 📐 90 cm  ♥ 0 │  │
│ └───────────────┘ └───────────────┘  │
│           [ Show more ]              │
└──────────────────────────────────────┘
```
«Filter ▾» es un `<select>` con dos grupos: forma de hacerlo y estado. Con 360 px no caben dos filtros; en PC son dos `<select>` y se pueden combinar.

### 1.4 Ficha (al tocar una tarjeta)
`<dialog id="sh-det">`; en el móvil ocupa todo el ancho, pegada abajo.
```
┌──────────────────────────────────────┐
│ Red Baron Jr                       ✕ │
│ by SkyFan · ✈ It flew (their words)  │
│        (silueta de arriba)           │
│        (silueta de lado)             │
│ 🖨 3D printer · 110 cm (43 in)       │
│ 🌱 Based on «Trainer 1 m» →          │  sólo si tiene origen
│ [       Open in the workshop       ] │  botón principal
│ [♥ Like 4] [🔗 Copy link] [⚑ Report] │
└──────────────────────────────────────┘
```
«It flew» lleva siempre «(their words)» / «(según su autor)».

### 1.5 Publicar
```
┌──────────────────────────────────────┐
│ Share it with the community        ✕ │
│ This is exactly what people will see:│
│        ┌────────────────┐            │
│        │   (silueta)    │            │  la tarjeta de verdad; cambia al escribir
│        │ Red Baron Jr   │            │
│        │ Anonymous      │            │
│        │ 💡 Idea        │            │
│        │ 🖨 110 cm      │            │
│        └────────────────┘            │
│ Name     [Red Baron Jr            ]  │
│ Nickname [optional                ]  │
│ [💡 Idea][🔨 Making it][✅ Done][✈ It flew]│
│ ⚠ Anyone can see it, use it and      │
│ change it. Don't use your real name. │
│ [        Publish my airplane       ] │
└──────────────────────────────────────┘
```
Después: «✓ Published» con [Copy link] y [See it], y «You can remove it from My planes, in this browser only». Con aprobación previa: «Thanks! It will show up once it has been reviewed».

### 1.6 Mis aviones
```
In the workshop now
 ┌ (silueta) Trainer 1 m    [Save here] [Share] ┐
Saved in this browser
 ┌ (silueta) Red Baron      [Open] [Share] [🗑] ┐
Shared by you
 ┌ (silueta) Red Baron Jr   ✈ It flew ▾  12 opens · ♥ 4
 │                          [Copy link] [Remove from the community]
```
- Guardados: son los de siempre (`mech3d.plane.saved`), los mismos del menú ☰. Para refrescar ese menú, `P.stepId(P.stepId())`, como hace `keepMine()`.
- **Abrir uno guardado no pierde el actual:** si el actual no es igual a ninguno guardado, se guarda antes con nombre libre y se avisa.
- Publicados: estado cambiable, y si está oculto: «Hidden while we review it».

### 1.7 PC
La misma capa, con rejilla `repeat(auto-fill,minmax(150px,1fr))` (8 columnas a 1366). Ficha y publicar son ventanas centradas de 560 px.

### 1.8 Vacío, cargando, error
| Caso | Qué se ve |
|---|---|
| Comunidad sin aviones | «Be the first to share a plane», la silueta **del avión que la persona tiene ahora en el taller** como ejemplo de cómo quedaría («This is how yours would look») y [Share my plane]. Nada inventado. |
| Filtro sin resultados | «No planes like that yet» y [Show all] |
| Menos de 6 | la lista y, al final, una tarjeta punteada «＋ Yours here» |
| Cargando | seis tarjetas grises, sin texto |
| Sin conexión o error | «Couldn't load the community. Your planes are safe.» y [Try again] |
| Una silueta falla | ✈ en su sitio; el resto sigue |
| El avión ya no está | «That airplane is no longer in the community» y sigue el taller normal |

## 2. Recorridos

### 2.1 Entrar y salir
- Abrir una pestaña: `html.sh-on`, `history.pushState({sh:'com'|'mine'},'')`, `inert` en `#view,#simple,#left,#right,#foot,#m-tabs`, y las hélices de detrás en pausa (`P._view.setPropSpin(false)`, como la galería).
- «Atrás» cierra la capa. `popstate` propio: si está abierta y `history.state?.sh` no existe, cerrar. No choca con el de `simple.js`, que sólo actúa con una pantalla completa abierta (`deep`).
- `#sh-page{position:fixed;z-index:846}` con `top` = borde de abajo de `#bar` (`ResizeObserver`). Con `sh-on`, `#toasts{z-index:900}`.
- Direcciones: `/#community`, `/#mine` y `/p/<id>` (el servidor redirige a `/#a=<id>`).

### 2.2 Abrir un avión
1. `cleanDesign(item.design)`, siempre, aunque venga de nuestro servidor.
2. Si `design.assist.type` existe, `design.assist.origin = id`.
3. Cerrar la capa con `history.back()` y **esperar su `popstate`**.
4. `history.replaceState(null,'','#p='+await encode(design))` y `dispatchEvent(new HashChangeEvent('hashchange'))`. `fromLink()` hace el resto: guarda el tuyo, protege contra diseños que cuelgan la página y pinta.
5. `POST …/open` sin esperar respuesta.

### 2.3 Llegar con `/#a=<id>`, `/#community` o `/#mine`
`simple.js` llama a `arrive()` antes de `fromLink()` (gancho 9), para que no salga la bienvenida encima.
- `#a=`: pide el avión (6 s como mucho), pone `#p=…` en la dirección y termina. `fromLink()` lo abre. **No** se lanza `hashchange` aquí: se abriría dos veces.
- `#community` / `#mine`: abre la capa y termina **cuando se cierra**; entonces sale la bienvenida, si toca. Si la persona abrió un avión desde ahí, deja puesto `#p=` y tampoco lanza `hashchange`.
- Con la página ya abierta, `hashchange` propio atiende `#a=`, `#community` y `#mine`.

### 2.4 Hacer mi versión
La franja «Estás viendo un avión compartido» pasa a decir, si el avión vino de la comunidad: «**Red Baron Jr** by SkyFan» · [Back to mine] · [Make my version]. Son las mismas acciones `mine` y `keep` de hoy: «keep» guarda el tuyo en Mis aviones. Si la persona no tenía avión propio no hay franja: ya es suyo.
En Avanzado, `fromLink()` ya guarda el tuyo solo y avisa.
Al publicar, el servidor lee `assist.origin`, comprueba que existe, lo **saca del diseño** y lo guarda en `from`.

### 2.5 Reportar
Tres motivos y un botón, sin texto libre: «Rude or offensive», «Spam or ad», «Not an airplane». Después: «Thanks. We'll take a look.» El navegador lo recuerda y el botón queda en «Reported».

### 2.6 Borrar
Mis aviones → «Remove from the community» → confirmar. Se borra del disco en ese momento. Quien perdió su navegador lo pide por «Suggestions».

## 3. API

Base `/api/plane/shared`. Errores: `{"detail": "texto en el idioma del visitante", "code": "…", "field": "name"|"nick"|null}`. El idioma llega en `X-Lang`, que `deploy/client.js` ya añade. Peticiones de otra web (`sec-fetch-site: cross-site`): 403. Todas pasan por `take("api",120,4)`.

| Ruta | Entrada | Salida |
|---|---|---|
| `GET ?sort=new\|top&method=&state=&page=0` | valores no conocidos se ignoran | `{"items":[…24], "page":0, "more":false, "total":3}` |
| `GET /{id}` | — | un avión, o 404 `gone` |
| `POST` | `{name, nick?, state, design, site?}`, hasta 40 KB | 201 `{"id","key","status":"live"\|"waiting","item"}` |
| `POST /{id}/open` · `/like` | `{}` | 204 siempre que exista |
| `POST /{id}/report` | `{why:"rude"\|"spam"\|"other"}` | 204 |
| `POST /{id}/state` | `{key, state}` | 200 `{item}` |
| `POST /{id}/delete` | `{key}` | 204 |
| `POST /mine` | `{items:[{id,key}…≤20]}` | `{"items":[{id, status:"live"\|"waiting"\|"hidden"\|"gone", state, opens, likes}]}` |
| `GET /admin` · `POST /admin` | `Authorization: Bearer <MECH3D_STATS_KEY>`; `{id, do:"hide"\|"delete"\|"restore"}` | `{"items":[…con status, why, reports], "live":n, "max":2000}` |
| `GET /p/{id}` (fuera de la API) | — | 302 a `/#a=<id>`, sin comprobar si existe |
| `GET /stats/comunidad` | — | página de moderación, sin datos |

`mine` y `admin` se registran antes que `{id}`. Un `id` cumple `[a-z2-7]{10}`.

### 3.1 Un avión (contrato)
```json
{
  "id": "k3m9x2q7ab",
  "name": "Red Baron Jr",
  "nick": "SkyFan",
  "state": "flew",
  "method": "print3d",
  "type": "triplane",
  "span": 1100,
  "at": "2026-12-23",
  "opens": 12,
  "likes": 4,
  "from": {"id": "p7c2n5d4wz", "name": "Trainer 1 m"},
  "design": {"version": 1, "type": "classic", "name": "Red Baron Jr", "wing": {"airfoil": "clarky-il", "span": 1100}, "build": {"method": "print3d"}}
}
```
(`design` va entero, unos 2,8 KB; aquí está recortado.) `nick` es `""` si no puso: la página escribe «Anonymous». `from` es `null` si no tiene o si el original ya no está. `state`: `idea | making | done | flew`. `method`, `type` y `span` los saca el servidor **del diseño**, no de lo que diga el navegador.

### 3.2 Topes y errores
| Campo | Regla | Error |
|---|---|---|
| `name` | 3–40 caracteres; obligatorio | 422 `name` |
| `nick` | 0 o 2–20 caracteres | 422 `nick` |
| los dos | letras latinas con tildes, números, espacio y `. , + - / ( ) # ! ? °`. Nada de enlaces, correos, teléfonos ni palabras vetadas | 422 `words` |
| `state`, `why` | de la lista | 422 `state` |
| `design` | sección 4 | 422 `design` |
| `site` | trampa para robots, siempre vacío | 201 falso, no guarda |
| repetido | mismo diseño, nombre y apodo ya visible; o el mismo diseño exacto 5 veces | 409 `twin` |
| ritmo | 3 por hora y 8 al día por persona; 80 al día en total | 429 `rate`, con `Retry-After` |
| `key` mala | | 403 `key` |
| sitio lleno | sección 5 | 503 `full` |

### 3.3 Caché y peso
- Lista: `Cache-Control: private, max-age=30` y `ETag`; con `If-None-Match`, 304. Después de publicar o borrar, la página pide con `cache:'no-store'`.
- El servidor guarda cada página ya comprimida, hasta 64. Se tiran al publicar, ocultar, borrar o cambiar de estado; por aperturas y me gusta, como mucho una vez por minuto.
- **Medido** con 24 aviones variados: 69 KB, 7,5 KB gzip, 5,6 KB brotli. Basta gzip nivel 6. Diseño medio 2,8 KB, el mayor 3,7 KB (sin servos; los servos suman unos 0,3 KB en las muestras).
- `/p/`, `/mine`, `/admin` y todo `POST`: `no-store`.

## 4. Validación del diseño en el servidor
El navegador manda `cleanDesign(design)` sin `balanceLab`. El servidor no se fía y repite, en Python puro y sin geometría:
1. `json.loads` con los mismos cuidados de `public.parse` (sin NaN, números de 12 cifras como mucho).
2. Límites de `share.js`: 6000 valores, profundidad 9, listas de 200, `|número| ≤ 1e5`, claves `\w{1,40}`.
3. **Sólo claves conocidas en el primer nivel:** `version type name wing wing2 wing3 htail vtail fuselage winglets pod motor tailless print cuts mass assist engines tail gear struts paint canopy cowl boom booms radio foam build balsa`. Las demás se tiran.
4. **Textos:** sólo `[A-Za-z0-9_:.#+-]{0,48}`; si no, se quita la clave. Los 108 diseños y los 2 con servos lo cumplen todos, con 15 caracteres como mucho **(medido)**. Así nadie cuela mensajes dentro del diseño.
5. Números a 4 decimales. En los 108 sólo cambian dos valores con ruido de coma flotante (`0.20500000000000002`) **(medido)**.
6. Mismos topes de medida que `LIM` y `tidy()` de `share.js`, copiados a Python con una prueba que compara los dos.
7. `wing` obligatorio con `span` y `root_chord`; `name` se sustituye por el nombre ya revisado; `assist.origin` se saca.
8. `method` = `build.method`, si está en `stats.WITH["method"]` (así balsa entra sola cuando llegue); si no, `print3d`. `type` = `assist.type` si está en `stats.TYPES`; si no, `""`.
9. Resultado de más de 12 KB: 422 `design`.

El servidor **no** comprueba que el avión sea sensato ni vuele. Una forma grosera hecha con alas no la detecta nadie: para eso están Reportar y el panel.

## 5. Disco
`MECH3D_DATA/shared/` (en Railway, `/data/shared`):
```
p/<id>.json     un avión
counts.json     {"<id>": [aperturas, megusta, {"rude":1,"spam":0,"other":0}]}
day.json        huellas de hoy; se borra al cambiar de día
```
```json
{"v":1,"id":"k3m9x2q7ab","t":1798070400,"name":"Red Baron Jr","nick":"SkyFan","lang":"en","state":"flew","method":"print3d","type":"triplane","span":1100,
 "from":"p7c2n5d4wz","status":"live","why":null,"safe":false,"gone":null,"key":"<sha256 de la llave>","sum":"<sha256 del diseño sin nombre>","design":{}}
```
- **Escritura:** `<id>.json.tmp` + `os.replace`, dentro de un `RLock` y en `asyncio.to_thread`.
- **Índice en memoria**, cargado con la primera petición, no al arrancar: Railway duerme el servidor y despertar debe seguir siendo rápido. Un archivo roto se salta y se anota; nunca impide arrancar. Los `.tmp` viejos se borran.
- `counts.json` y `day.json`: como mucho cada 10 s si hubo cambios, y al apagarse.
- **Tope: 2000 aviones** (visibles, en espera y ocultos). Peor caso 24 MB; normal unos 6 MB.
- **Al llenarse:** se vacía primero la papelera; si no alcanza, no se admiten más (503 `full`). **Nunca se borran solos los aviones de la gente.** El panel avisa desde 1600.
- Papelera: lo que borra la moderación queda 30 días (`status:"deleted"`, `gone`), restaurable. Lo que borra su autor se borra de verdad.
- Sin volumen escribible, `feedback_dir()` ya cae a una carpeta temporal: funciona, pero se pierde al reiniciar, y se avisa en el registro.

## 6. Privacidad
- Nunca se guarda ni se escribe en el registro la IP, el navegador ni la hora exacta visible: la página sólo enseña el día.
- **Huella del día**, como en `stats.py`: `sha256(clave \0 sal del día \0 IP)[:12]`. Sin el navegador en la mezcla: cambiarlo sería la trampa más fácil. La clave es `MECH3D_STATS_KEY`, que no está en el disco. Al cambiar de día se borran sal y huellas. Sin clave, las huellas viven sólo en memoria con una sal al azar.
- Sirve para: límite de publicar, una apertura, un me gusta y un reporte por persona, avión y día. En el avión quedan sólo números.
- Consecuencia: la misma persona puede volver a sumar otro día. El navegador recuerda lo que ya marcó y no lo ofrece otra vez.
- En `localStorage`: `mech3d.plane.shared.mine` = `{id:{key,t}}`, `mech3d.plane.shared.did` = `{like:[ids], report:[ids]}`, `mech3d.plane.shared.nick`.
- La llave de borrar (`secrets.token_urlsafe(18)`) sale una vez; el servidor guarda sólo su `sha256` y compara con `hmac.compare_digest`.
- Railway sí guarda direcciones unos días en sus registros, igual que hoy.

## 7. Abuso y moderación

### 7.1 Filtro de palabras
`shared.clean_text(s)` limpia; `shared.bad_words(s)` decide. Nunca se dice qué palabra fue.
1. NFKC, espacios repetidos fuera, caracteres permitidos (3.2).
2. Enlaces: `http`, `www`, `@`, `algo.com|net|org|io|gg|me|xyz|co|es|mx…`, «dot com», «punto com», 7 cifras o más aunque tengan separadores.
3. Se compara una copia sin tildes, en minúsculas, con `0→o 1→i 3→e 4→a 5→s 7→t 8→b !→i +→t` y letras repetidas reducidas a una.
4. Dos listas por idioma: **palabra entera** (las cortas) y **en cualquier parte, también sin espacios ni signos** (las largas e inequívocas). Así cae «p.u t-a» sin tumbar «Disputa».
5. Categorías: insultos, sexo, odio y racismo, nazismo, terrorismo. En el código van en ROT13, para no tenerlas a la vista.
6. `MECH3D_SHARED_WORDS=una,dos` añade palabras sin publicar otra versión.

**Tienen que pasar:** los 36 nombres de `types.json` en los dos idiomas, y Spitfire, Cockpit, Classic, Titanic, Analog, Bass, Scunthorpe, Assault, Disputa, Reputación, Computadora, Culebra, Pollo, Barón Negro, Black Widow, Bomber, Zero.

### 7.2 Reportes
Con **3 huellas distintas**, el avión pasa a `hidden`, `why:"reports"`. Tope de 10 reportes por persona al día. Restaurarlo desde el panel pone los avisos a cero y `safe:true`: ya no se oculta solo, aunque los avisos siguen contando.

### 7.3 Panel: `/stats/comunidad`
Página aparte con la misma clave guardada (`mech3d.stats.key`); si no hay, manda a `/stats`. En `/stats` aparece un enlace y una tarjeta de números. Aparte porque el guion de `/stats` va dentro de un HTML enorme que balsa también toca.
- Arriba: **Por revisar** (en espera, ocultos por avisos, o con algún aviso), Visibles, Ocultos, Papelera, y «312 de 2000».
- Cada fila: silueta, nombre, apodo, día, avisos por motivo, y [Abrir] [Ocultar] [Borrar] [Restaurar]. «Restaurar» también aprueba los que esperan.
- Clave equivocada: 401 y freno `take("key",8,0.1)`, como en `stats_data`.
- CSP propia: `default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`. El guion es `plane/shared_admin.js`, sin nada en línea.

### 7.4 Interruptores
| Variable | Efecto |
|---|---|
| `MECH3D_SHARED=0` | No hay pestañas, ni `shared.js`, ni rutas (404); `/p/…` va a `/`. La página queda como hoy. Los archivos no se tocan. |
| `MECH3D_SHARED_APPROVE=1` | Lo nuevo entra en `waiting`: lo ven su autor y el panel. |
| `MECH3D_SHARED_WORDS` | Palabras vetadas de más. |

Sin `MECH3D_STATS_KEY` se puede publicar, pero **no hay panel**. El registro lo avisa al arrancar.

## 8. Contador
Un suceso con detalle, `hub`: `see` (abrió Comunidad), `mine`, `open` (abrió un avión), `form` (abrió la ventana de publicar), `pub`, `like`, `report`. Lo manda `window.community.seen('hub','…')`, que ya respeta «no contar mis visitas». En `/stats`, tarjeta «Comunidad» con las personas de cada uno. El enlace compartido desde la ficha cuenta también como `share`.

## 9. Textos
Dentro de `shared.js`, con `data-no-i18n translate="no"` en cada contenedor. Se repintan con `mech3d-lang` y con el cambio de `lang` en `<html>`, como `community.js`.

| Clave | English | Español |
|---|---|---|
| tabs | Workshop · Community · My planes | Taller · Comunidad · Mis aviones |
| sortNew / sortTop | Newest / Most opened | Nuevos / Más abiertos |
| all | All planes | Todos |
| gMethod / gState | How it's made / How it's going | Cómo se hace / Cómo va |
| print3d / foamboard / balsa | 🖨 3D printer / 📐 Foam board / 🪵 Balsa | 🖨 Impresora 3D / 📐 Foamboard / 🪵 Balsa |
| idea / making | 💡 Idea / 🔨 Making it | 💡 Idea / 🔨 Lo estoy haciendo |
| done / flew | ✅ Done / ✈ It flew | ✅ Hecho / ✈ Ya voló |
| said | (their words) | (según su autor) |
| by / anon | by {nick} / Anonymous | de {nick} / Anónimo |
| share | ＋ Share | ＋ Publicar |
| shareMine | Share my plane | Publicar mi avión |
| more | Show more | Ver más |
| empty | Be the first to share a plane | Sé la primera persona en publicar un avión |
| emptyP | This is how yours would look. | Así se vería el tuyo. |
| yours | ＋ Yours here | ＋ Aquí el tuyo |
| none / showAll | No planes like that yet. / Show all | Todavía no hay aviones así. / Ver todos |
| off / retry | Couldn't load the community. Your planes are safe. / Try again | No se pudo cargar la comunidad. Tus aviones están a salvo. / Reintentar |
| open | Open in the workshop | Abrir en el taller |
| opened | Your own plane is saved. | Tu avión queda guardado. |
| based | 🌱 Based on «{name}» | 🌱 Sale de «{name}» |
| like / liked | ♥ Like / ♥ Liked | ♥ Me gusta / ♥ Te gusta |
| link / copied | 🔗 Copy link / ✓ Copied | 🔗 Copiar enlace / ✓ Copiado |
| report / reported | ⚑ Report / Reported | ⚑ Reportar / Reportado |
| why | What's wrong with it? | ¿Qué tiene de malo? |
| rude / spam / other | Rude or offensive / Spam or ad / Not an airplane | Grosero u ofensivo / Publicidad o engaño / No es un avión |
| thanks | Thanks. We'll take a look. | Gracias. Lo vamos a revisar. |
| gone | That airplane is no longer in the community. | Ese avión ya no está en la comunidad. |
| back / mine | Back to mine / Make my version | Volver al mío / Hacer mi versión |
| pubH | Share it with the community | Publicar en la comunidad |
| pubP | This is exactly what people will see: | Esto es justo lo que se verá: |
| name / nick | Airplane name / Nickname (optional) | Nombre del avión / Apodo (opcional) |
| stateQ | How is it going? | ¿Cómo va? |
| warn | Anyone can see it, use it and change it. Don't use your real name. | Cualquiera podrá verlo, usarlo y modificarlo. No pongas tu nombre real. |
| pubGo / pubBusy | Publish my airplane / Publishing… | Publicar mi avión / Publicando… |
| pubOk | ✓ Published | ✓ Publicado |
| pubWait | Thanks! It will show up once it has been reviewed. | ¡Gracias! Saldrá cuando se revise. |
| pubKey | You can remove it from My planes, in this browser only. | Puedes quitarlo desde Mis aviones, sólo en este navegador. |
| see | See it | Verlo |
| now / saved / pub | In the workshop now / Saved in this browser / Shared by you | Ahora en el taller / Guardados en este navegador / Publicados por ti |
| save / openIt / del | Save here / Open / Delete | Guardar aquí / Abrir / Borrar |
| delQ | Delete «{name}» from this browser? | ¿Borrar «{name}» de este navegador? |
| unpub / unpubQ | Remove from the community / Remove «{name}» for everyone? This can't be undone. | Quitar de la comunidad / ¿Quitar «{name}» para todos? No se puede deshacer. |
| hidden / waiting | Hidden while we review it / Waiting to be reviewed | Oculto mientras lo revisamos / Esperando revisión |
| kept | «{name}» was saved in My planes. | «{name}» quedó guardado en Mis aviones. |
| noSaved | Nothing saved yet. | Todavía no guardaste ninguno. |

Errores del servidor (`detail`):

| code | English | Español |
|---|---|---|
| name | Give it a name of 3 to 40 letters. | Ponle un nombre de 3 a 40 letras. |
| nick | The nickname can have 2 to 20 letters, or leave it empty. | El apodo puede tener de 2 a 20 letras, o déjalo vacío. |
| words | That text can't be published. Use plain letters, with no links or rude words. | Ese texto no se puede publicar. Usa letras normales, sin enlaces ni groserías. |
| design | This airplane couldn't be published. Open it in the workshop and try again. | No se pudo publicar este avión. Ábrelo en el taller y prueba otra vez. |
| twin | This same airplane is already in the community. | Este mismo avión ya está en la comunidad. |
| rate | You've shared several planes. Try again later. | Ya publicaste varios aviones. Prueba más tarde. |
| key | This browser can't change that airplane. | Este navegador no puede cambiar ese avión. |
| full | The community is full right now. Your plane is still safe here. | La comunidad está llena ahora mismo. Tu avión sigue a salvo aquí. |
| gone | That airplane is no longer in the community. | Ese avión ya no está en la comunidad. |

Nombre propuesto en inglés: el diseño lo guarda en español. `window.i18n.both(n).slice(n.length+1)` da la traducción.

## 10. Quién hace qué

| Persona | Archivos (en `build/comunidad/`) |
|---|---|
| **Servidor** | `obra/app/shared.py`, `obra/app/static/plane/shared_admin.js`, `ganchos.py` (el de abajo), `pruebas/test_shared.py` |
| **Página** | `obra/app/static/plane/shared.js` (CSS y textos dentro), `pruebas/test_shared_ui.py` |

Nadie más toca archivos existentes. Si la página necesita otro gancho, se lo pide a quien lleva `ganchos.py`. La obra se rehace siempre igual: copiar `base` → archivos nuevos → `ganchos.py obra`.

### 10.1 Lo que ofrece `shared.py`
- `on() -> bool` · `tags(base) -> str` (`""` si está apagado; si no, `<script>window.M3D_SHARED={"approve":false}</script>` con el valor real de `MECH3D_SHARED_APPROVE`, seguido de `<script type="module" src="{base}plane/shared.js"></script>`)
- `routes(app, P, Stop, read_body, lang_of, visitor, base)`: `visitor(rq)` → `(Visitor, ip)`, `base()` → `/s/<huella>/`. Se pasan como argumentos porque `public.py` corre como `__main__`: importarlo desde aquí lo cargaría dos veces.
- `tidy()` (cambio de día y papelera) y `flush()` (al apagarse). Nunca lanzan.
- La carpeta se calcula en cada uso, `os.path.join(community.DATA, "shared")`: `feedback_dir()` puede cambiarla al arrancar.

### 10.2 Lo que ofrece `shared.js`
- `export async function arrive()` → `false` (2.3). `window.shared = { arrive, strip, open(tab), publish() }`.
- `strip()` → el HTML de la franja (2.4) con `data-s="mine"` y `data-s="keep"`, o `''` si el avión abierto no vino de la comunidad.
- Importa con **estas direcciones exactas**; con otro `?v=` el navegador carga el módulo dos veces: `./share.js?v=1`, `./geom.js?v=3`, `./airfoil.js?v=2`, `./bodygeo.js?v=1`.
- Siluetas sin pedir perfiles: `naca4(nacaCode(id,true)||'2412')` pasado por `resample()`, guardado por código. A este tamaño no se nota y no hace ninguna petición. Antes, `fillDefaults(design)`. Por tandas de 40 ms, cada una en su `try`.
- Todo texto ajeno va con `textContent` o `esc()`. Colores y trazos salen del diseño ya limpio.
- ☰ gana «👥 Share with the community» / «👥 Publicar en la comunidad» arriba del todo.

### 10.3 `ganchos.py`
Diez cambios en cinco archivos, ensayados sobre copias de la obra y del proyecto de hoy: se aplican y el código resultante es válido (sin `shared.py` todavía no arranca). Cada texto original aparece una sola vez en la obra y en el proyecto de hoy, con balsa a medias **(comprobado)**.
```python
"""Lleva la comunidad a una carpeta del proyecto:  python ganchos.py <raíz>   Si algo no encaja, no escribe nada."""
import os
import sys

HOOKS = [
    (".dockerignore", "!app/stats_page.py\n", "!app/stats_page.py\n!app/shared.py\n"),
    ("app/public.py", "from app import browser, community, stats, stats_page\n", "from app import browser, community, shared, stats, stats_page\n"),
    ("app/public.py", """{shop}<script type="module" src="{self.base}plane/community.js"></script></body>', 1)""",
     """{shop}{shared.tags(self.base)}<script type="module" src="{self.base}plane/community.js"></script></body>', 1)"""),
    ("app/public.py", '@app.api_route(P + "/{rest:path}", methods=["GET", "POST"])\n',
     'shared.routes(app, P, Stop, read_body, lang_of, lambda rq: (S.who.of(rq), S.who.ip(rq)), lambda: S.site.base)      # comunidad: antes de la ruta que recoge lo demás\n\n\n'
     '@app.api_route(P + "/{rest:path}", methods=["GET", "POST"])\n'),
    ("app/public.py", "    stats.flush()\n", "    stats.flush()\n    shared.flush()\n"),
    ("app/public.py", "        if n % 5 == 0:\n            await asyncio.to_thread(stats.tidy)\n",
     "        if n % 5 == 0:\n            await asyncio.to_thread(stats.tidy)\n            await asyncio.to_thread(shared.tidy)\n"),
    ("app/stats.py", '"copy": ("evm", "sol", "btc")', '"copy": ("evm", "sol", "btc"), "hub": ("see", "mine", "open", "form", "pub", "like", "report")'),
    ("app/stats_page.py", "card('Desde qué aparato'",
     "card('Comunidad','Personas. Ver y moderar: /stats/comunidad',group('hub').map(([k,v])=>[{see:'Abrieron Comunidad',mine:'Abrieron Mis aviones',open:'Abrieron un avión',"
     "form:'Empezaron a publicar',pub:'Publicaron',like:'Dieron me gusta',report:'Reportaron'}[k],v])),card('Desde qué aparato'"),
    ("app/static/plane/simple.js", "const linked = await fromLink();",
     "if (window.M3D_SHARED && /^#(a=|community$|mine$)/.test(location.hash)) await import('./shared.js').then((m) => m.arrive()).catch(() => {});      // (comunidad)\n  const linked = await fromLink();"),
    ("app/static/plane/simple.js", """${get(LS.mine) ? '<div class="s-guest">""", """${get(LS.mine) ? (window.shared && window.shared.strip()) || '<div class="s-guest">"""),
]


def main(root):
    text = {}
    for f, a, b in HOOKS:
        p = os.path.join(root, f)
        if p not in text:
            with open(p, encoding="utf-8", newline="") as h:
                text[p] = h.read()
        assert text[p].count(a) == 1, f"{f}: aparece {text[p].count(a)} veces: {a[:70]!r}"
        text[p] = text[p].replace(a, b)
    for p, t in text.items():
        with open(p, "w", encoding="utf-8", newline="") as h:
            h.write(t)
    print(f"{len(HOOKS)} cambios en {len(text)} archivos")


if __name__ == "__main__":
    main(sys.argv[1])
```
Por segunda vez sobre la misma carpeta falla sin escribir nada: es lo que se busca. El enlace a `/stats/comunidad` en esa tarjeta sale como texto, no como enlace: `card()` sólo pone texto, y cambiarlo exigiría tocar más.

## 11. Pruebas

**`test_shared.py`** (sin navegador; `MECH3D_DATA` temporal):
- Publicar, leer, listar, filtrar, ordenar y paginar con 60 aviones de `docs/avion/tests/designs`; siguen ahí tras vaciar la memoria y volver a cargar.
- Los 108 diseños pasan la validación y salen iguales, salvo los decimales. `LIM` de Python = `LIM` de `share.js`.
- Los diseños raros de `share_check.mjs`: rechazados o limpios. Clave desconocida y texto largo escondido: fuera.
- Filtro: la lista que tiene que pasar y otra que no, con puntos, espacios, números y tildes. Enlaces, correos y teléfonos.
- Límites: 4.º en una hora, 9.º en el día, 81.º en total. Mismo me gusta dos veces: suma uno.
- 3 reportes de una IP no ocultan; de 3, sí. Restaurado, ya no se oculta solo.
- Borrar con llave mala: 403; con la buena, no queda archivo.
- Panel sin clave 401; aprobar, ocultar, borrar, restaurar, papelera a los 31 días.
- En ningún archivo de `shared/` aparece la IP. Al cambiar de día, `day.json` empieza vacío.
- Archivo roto y `.tmp` a medias: arranca igual. Disco sin permiso: 503 y nada a medias.
- Lleno: 503 y no desaparece ninguno. `MECH3D_SHARED=0`: 404 y página sin `shared.js`.
- `ganchos.py` sobre una copia de `base`; una segunda vez falla sin cambiar nada.

**`test_shared_ui.py`** (un Chrome, `nice -n 15`, un minuto más o menos por tanda):
- `#view` y `#ui-sw` miden igual que en `base` a 360×640 y 390×844, en Simple y Avanzado, en los dos idiomas. La barra no se parte a 320, 360, 1024, 1100, 1280 y 1366.
- Visitante nuevo en `/#community`: ve la lista y, al volver al taller, la bienvenida. En `/p/<id>`: ve el avión sin bienvenida.
- Publicar desde cero, encontrarlo en la lista, abrirlo desde otro navegador limpio, volver al propio y comprobar que es idéntico.
- «Hacer mi versión», publicarla y ver «Based on».
- «Atrás» cierra la capa y no sale de la página.
- Vacío, sin conexión, 429 y nombre vetado: se lee qué pasa y lo escrito sigue ahí.
- Nombre `"><img src=x onerror=alert(1)>` metido a mano en el disco: no se ejecuta nada.
- Botones de 44 px en el móvil, nada cortado a lo ancho, consola sin errores.
- Un avión de la galería publicado sin cambios y abierto por otro **sigue usando el resultado ya hecho** (petición a `/r/`): protege la decisión de `assist.origin`.

## 12. Lo que no cubre
- Dibujos groseros hechos con alas y fuselaje: sólo Reportar y el panel.
- Una persona con varias redes puede juntar los 3 reportes, y una casa entera cuenta como una persona.
- El enlace `/p/…` en Reddit o WhatsApp muestra el título general de la web, no el nombre del avión. Como la dirección ya es propia, se puede añadir después sin romper enlaces.
- Letras no latinas en nombres y apodos: no se admiten, porque el filtro sólo entiende dos idiomas.
- «Me gusta» no se puede quitar.
