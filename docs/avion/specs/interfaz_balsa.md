# Balsa: contrato entre el cálculo, la página y la versión pública

Lo que hay que saber para tocarla sin romperla. El porqué de cada medida está en `balsa_spec.md` (manda ella; las «Precisiones» de cada parte van al final de sus §4, §5 y §7).
**Beta: nadie ha cortado, armado ni volado nada de esto. Ningún texto puede decir lo contrario.**

## 1. Rutas (`app/balsa_api.py`, prefijo `/api/plane`)
Cuerpo: el diseño entero, crudo. Todas POST.

| Ruta | Contesta | Si el avión no sale |
|---|---|---|
| `/balsa` | JSON: `support`, `sheets`, `parts`, `sticks`, `joints`, `summary`, `model3d`… (§4.3) | 200, con `support.ok = false` y `support.why[]` (`code`, `msg`, `fix?`) y sin planchas |
| `/balsa/fold` | JSON del armado paso a paso (mismo contrato que `/foam/fold`, más lo del §7) | 409 con el motivo |
| `/balsa/svg?kind=sheets\|test` · `/balsa/dxf?kind=…` | ZIP de las planchas o de la prueba | 409 |
| `/balsa/pdf?kind=plan\|templates&page=A4\|Letter\|Full` | PDF a escala real | 409 |

- `kind` raro: 400. Los archivos salen en el idioma de `X-Lang` o `?lang=`; los datos, siempre en español (los traduce la página).
- Nombres: `laser_`, `prueba_`, `plano_`, `plantillas_` + avión (en inglés `laser_`, `test_`, `plan_`, `templates_`). Los traduce `balsa_api._send`, **no** `app/lang.py`: tocar `lang.py` obliga a rehacer los ZIP de piezas 3D ya hechos (una hora). La página les pone otro nombre al bajarlos (`Entrenador_1_m_laser_svg.zip`), que traduce `i18n.js` (`MID`).

## 2. Qué mira del diseño
Todo lo de la forma, más `design.balsa` (§4.1), `name` y **`assist.type`** (el tipo de avión: límite de fuerza y electrónica). No mira `foam`, `radio`, `paint`, `build`, `balanceLab` ni el resto de `assist`.
Por eso la clave de los aviones ya hechos (`slim` en `deploy/precompute.py` = `slim` en `ready.js`; si se toca una, tocar la otra) quita todo eso en `/balsa*` y deja `assist: {type}`; y quita `balsa` en lo demás.

## 3. Dónde se conecta
| Archivo | Qué |
|---|---|
| `engine.js` | `HERE` incluye las cinco rutas; los planos se guardan en el disco del navegador. **Si a los 20 s contesta el servidor, el cálculo de aquí sigue hasta acabar** (`j.keep`, sólo balsa): si no, en un teléfono cada archivo empezaba de cero |
| `engine_worker.js` | ezdxf también para `/balsa/dxf`; tamaño del paquete (`SRC_KB`) |
| `app/browser.py` | `balsa_api` y `mech3d/balsa*.py` van en `engine.zip` (0,55 → 0,65 MB) |
| `app/public.py` | `/balsa` rápida (60 s); las otras cuatro, lentas (75 s); `DOCS`; descripción de la página |
| `app/public_worker.py`, `app/server.py`, `.dockerignore` | router y archivos |
| `deploy/precompute.py`, `ready.js` | grupos `balsa`, `wood.es`, `wood.en`; captura los que salen, con láser y con cúter: planchas, armado, SVG, prueba, plano y plantillas. El DXF no se guarda: se calcula |
| `deploy/client.js` | «Eres el número N en la cola» también en `/balsa*` |
| `app/stats.py`, `stats_page.py`, `community.js` | método `balsa`; descargas `laser`, `test` (prueba), `knife` (plantillas), `plans` (plano); compras de madera |

Si se añade un módulo `mech3d/balsa_algo.py` no hay que tocar nada. Si la balsa empieza a usar otro campo del diseño, hay que quitarlo de lo que borran los dos `slim` (lo detecta `test_balsa.py clave`).

## 4. Textos
Español en el código, inglés en `en.json` con `docs/avion/tests/i18n/dict.py add archivo.txt`. Los de cada parte: `docs/avion/tests/i18n/balsa_E*.txt`. Nueve entradas se dejaron como ya estaban en el diccionario (líneas con `#`): por ejemplo, «Marcar» es «Mark», no «Engrave», porque foamboard también la usa.

## 5. Mismo resultado en el navegador y en el servidor
El acomodo redondea los contornos a 0,000001 mm antes de pasarlos a la rejilla y desempata siempre igual. Así las planchas que se ven y las del ZIP son las mismas aunque una la haga el servidor y otra el teléfono. No quitar esos `np.round` de `balsa_sheets.py`.

## 6. Tiempos (23 dic)
| | planchas | armado | ZIP |
|---|---|---|---|
| Servidor, el más lento de los 14 | 2,1 s | 1,2 s | 0,4 s |
| Pyodide en este PC: entrenador / el más lento | 2,7 / 4,4 s | 1,2 / 2,3 s | 0,5 s |
| Pyodide, navegador frenado 4× | 12 / 23 s (+ 11–14 s de arranque la primera vez) | — | 2 s |
| Pyodide, frenado 6× | 17 / 27 s (+ 17–22 s) | — | 3 s |

- Un avión de la galería sin tocar no calcula nada: menos de 0,5 s por archivo y 0,3 MB en total.
- Uno cambiado, en un teléfono: contesta el servidor a los 20 s y se ve a los 23 s; lo siguiente ya sale del teléfono.
- El freno se hace parando a ratos los procesos del navegador (`Slow` en `test_engine.py`). No es un teléfono de verdad.

## 7. Pruebas
| Qué | Orden (todas con `nice -n 15 .venv/bin/python docs/avion/tests/…`) |
|---|---|
| De punta a punta, 21 casos | `test_balsa.py [matriz tiempo navegador clave ingles viejo rutas]` |
| Por partes | `test_balsa_support.py`, `_fit.py`, `_body.py`, `_sheets.py --todo`, `_files.py --todo`, `_fold.py`, `_nav.py`, `_muestra.py` |
| Página | `test_balsa_ui.py --real`; `test_simple_ui.py URL balsa ingles` |
| Pyodide de verdad | servidor público en un puerto y `test_engine.py PUERTO balsa balsa_visita balsa_movil` |
| Ya hechos | `precompute.py --only trainer,bush --out CARPETA` y `test_ready.py --dir CARPETA --types trainer,bush claves paquetes sobra pagina` |
| Taller local para las de página | `balsa/servidor.py 8173` |

## 8. Revisión del constructor (23 dic)
- `test_balsa_armar.py [tipo:tamaño …] ['{"machine":"k40"}']`: monta el avión desde los contornos del ZIP, **con los tapajuntas**, y mira choques y orden de armado (los 11 aviones, unos 7 min con el PC libre). Las demás pruebas arman sin planchas y no ven los tapajuntas.
- Con 100 planchas o más, los archivos llevan tres cifras (`001_…`).
