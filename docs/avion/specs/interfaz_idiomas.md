# Dos idiomas en el taller de aviones (inglés por defecto, español)

El programa se escribe y piensa en **español**: textos, títulos y datos internos no se tocan. Una capa aparte traduce lo que se ve y lo que se descarga.

| Archivo | Qué hace |
|---|---|
| `app/static/plane/i18n.js` | Primer `<script>` de `<head>` en `index.html`. Traduce textos y atributos nuevos antes de pintarlos (MutationObserver), pone el selector 🌐 EN / ES, recuerda el idioma (`localStorage mech3d.plane.lang`; `?lang=es`), pide los archivos en ese idioma. |
| `app/static/plane/data/i18n/en.json` | Diccionario único: `"español con {} huecos": "English with {}"`. Lo usan la página y el servidor. |
| `mech3d/i18n.py` | El mismo motor en Python. `with i18n.use(lang):` + `T(texto)`; enganchado en `foamboard.py` (`_tw`, `_wrap`, `_trunc`, `_pdf_str`, `_esc`, DXF), así que PDF, guía, SVG y DXF salen traducidos sin cambiar quien escribe el texto. `zip_out()` traduce el LEEME y los nombres de archivo de un ZIP ya hecho. |
| `app/lang.py` | Idioma de una descarga: `?lang=en\|es` o cabecera `X-Lang`. Sin nada: español, como siempre. |
| `docs/avion/tests/test_i18n.py` | Cobertura. `docs/avion/tests/i18n/dict.py`: añadir y ver lo que falta. `i18n/glosario.md`: términos. |

## Si escribes o cambias un texto
1. Escríbelo en español, como siempre. No hace falta llamar a nada.
2. `.venv/bin/python docs/avion/tests/i18n/dict.py missing` (segundos) lista lo que no se sabe traducir y **lo más parecido** que ya hay.
3. Pon las líneas `español|inglés` en un archivo y `dict.py add archivo.txt`. Huecos `{}` (cualquier cosa; lo de dentro se traduce también), `{#}` (sólo un número), y en el inglés `{0}`, `{1}` para cambiar el orden o `{0|part|parts}` para singular/plural.
4. Los adornos de los extremos (emojis, viñetas, puntos, «¿?») se quitan solos y se respetan. Una frase cambiada dentro de un texto largo no estropea las demás: cada frase vale por separado.

5. Las preguntas pierden sus «¿?» al buscar («¿Cómo funciona?» y «Cómo funciona» son la misma entrada). Si en inglés cambian, pon también la pregunta exacta con `!` delante: `!¿Cómo funciona?|How does it work?`. Lo mismo si un «°» o un «″» del final cambia de sitio: `!bisel a 45°|45° bevel`.

Lo que nadie ve (identificadores, sombreadores…) y aparece en `missing` va a `docs/avion/tests/i18n/ignorar.txt`.

## Cosas que conviene saber
- `textContent` devuelve el **español original** aunque en pantalla se vea inglés: el código que lee textos de la página sigue funcionando. `innerText` da lo que se ve.
- `ui_cdp.Page(...)` abre la página en español (`lang="es"`), porque las pruebas leen textos en español. Para verla en inglés: `lang=None`.
- Un texto que ya viene en su idioma se marca con `translate="no"` en él o en un padre.
- Un buscador que mire textos: `window.i18n.both(texto)` da los dos idiomas (así lo hacen la galería y «Buscar pieza», con `textOf`).
- Un HTML hecho a mano para descargar: `window.i18n.html(h)`.
- Al cambiar de idioma no se recarga la página; se avisa con el evento `mech3d-lang`.
- El motor está dos veces (JS y Python): si cambias uno, cambia el otro. `test_i18n.py parity` los compara con unos 7900 textos.

- Una palabra con dos sentidos sólo tiene una traducción (por ejemplo «Corte», la vista en sección, y la leyenda de los cortes): si molesta, cambia el texto español de uno de los dos.
- `picasim/install` (instalar en este PC, en pausa) sigue en español; el ZIP de PicaSim sí sale traducido.

## Pruebas
`test_i18n.py texts parity` (sin servidor) · `data --types all` · `docs --types all` · `zip` · `page [--only pasos,doblado…] --shots CARPETA` (con `--url` de un servidor propio). Salen con error si queda algo en español.
