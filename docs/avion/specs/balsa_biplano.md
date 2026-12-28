# Balsa: biplanos (dos alas, una encima de otra)

24 dic 2026. Amplía `balsa_spec.md` (§1.2, §3.5 y §13). Código: `mech3d/balsa_bi.py` (piezas y cuentas), `balsa_bi_fold.py` (armado), `balsa_bi_pdf.py` (plano), `app/static/plane/balsabi.js` (qué sale, en la página).
**Todo son cuentas: nadie ha cortado, armado ni volado ninguno.** Sale como beta.

## Qué sale
- `biplane` de 80 a 155 cm y `bipe_aero` de 80 a 130 cm (envergadura del ala de abajo). Más pequeño, la madera queda demasiado fina; más grande, en el acrobático no aguanta (a 135 cm la cabaña; desde 140 la unión y las varillas) y en el otro el ala de arriba pasa de 165 cm, el tope puesto. La página ofrece el tamaño más cercano que sí.
- La segunda ala tiene que ir encima (`role: upper`). Separación de 0,6 a 1,8 cuerdas, centros corridos ≤ 0,55 cuerdas, 28 mm libres sobre el techo, incidencia ≤ 3° en cada ala, y lo mismo que se pide a un ala sola (forma, diedro 0–7°, flecha). Reglas en `balsa_bi.B`; **las repite `balsabi.js`: si cambian en un sitio, en el otro también** (`test_balsa_bi_ui.py reglas` las compara).
- Todavía no: triplano (el ala de en medio atraviesa el cuerpo: es un ala media, que tampoco sale) y parasol (el ala grande va arriba y abajo hay una alita de 40 cm, donde no caben ni el larguero de siempre ni su unión).

## Cómo se sujeta el ala de arriba
- **Ala de abajo**: la de un avión de ala baja, sin cambios (lengüeta en la cuaderna, dos tornillos, varillas y refuerzos de §3.5).
- **Cabaña**: dos placas de 3 mm pegadas con epoxi por FUERA de los laterales; dos o tres pasadores de 3 mm por lado dicen dónde van. Su borde de arriba es la cara de abajo del ala, a 0,3 mm: la incidencia y el decalaje salen del corte. Delante, un travesaño de abedul con la ranura de la lengüeta; detrás, una placa de abedul con dos tuercas M4. Encajan en ranuras de las placas.
- **Montantes**: una placa calada por lado (en N o en I, como en el diseño), con cuatro tornillos M3 a dos orejas de contrachapado pegadas a una costilla de cada ala. Se quitan para guardar el avión. La costilla lleva grabados el número de la oreja y la raya de su borde de delante; el paso dice en qué cara va. El servo del alerón se busca otro hueco si caía en el de la oreja; si no hay manera, el montante se corre y, en último caso, el avión va sin ellos (con aviso). Si no cabe en la máquina, la pieza se dibuja girada o más estrecha. **No hacen falta para que aguante**: cada ala lleva sola su parte. Por eso no hay cables.
- Los cables de los alerones de arriba bajan por un agujero del techo.
- La tapa de la batería queda en parte bajo el ala de arriba. Visto de lado, la tapa y la batería salen y entran con el ala puesta (14 aviones probados por programa; sin contar los dedos).

## Cuentas (`balsa_bi.loads`), en N y mm, a rotura: carga máxima (6 g; 10 g el acrobático) × 1,5
Reparto: cada ala, su parte de la superficie × 1,10 (las dos suman 1,10: no hay que acertar cuál trabaja más).

| | fórmula | límite |
|---|---|---|
| Carga del ala de arriba | `Lu = k·W·g·n·1,5`, al 25 % de la cuerda | |
| Lengüeta / tornillos | `Rt = Lu·(xb − 0,25c)/xb` ; `Rb = Lu − Rt` | |
| Travesaño a flexión | `Rt·(2·yi)/4 ÷ (t·h²/6)` | 35 (abedul) |
| Puente sobre la lengüeta | la mayor de: cortante `1,5·(Rt/2)/(b·t)` ÷ 6 y flexión ÷ 35 | 1 |
| Placa de las tuercas | `Rb/2·(yi/2) ÷ ((20 − 5,6)·t²/6)` | 35 |
| Tornillos M4 de nailon | `Rb/2 ÷ 7` | 40 |
| Placas, empuje de lado | `H = 0,25·Lu`; `H/2·h/2 ÷ (patas·12·t²/6)` | 18 (chopo), 35 (abedul) |
| Placas, pandeo | `π²·E·I/h² ÷ (T/3)`, con `T = Lu/2` + vuelco de 0,20·Lu | ≥ 1,5 |
| Madera encima de la ranura del travesaño (4 a 6 mm) y de la placa de las tuercas (3 mm) | `Rt/2 ÷ (2·lip·t)` ; `Rb/2 ÷ (2·3·t)` | 2,5 (chopo), 6 (abedul) |
| Placa pegada al lateral | `T ÷ (30 × 0,55c)` | 0,5 |
| Oreja, desgarro | `P ÷ (2·(e − r)·t)`, `P = Lu/16` | 2,5 |
| Montante, pandeo | `π²·E·I/L² ÷ P` | ≥ 1,5 |

Las maderas se escogen de menos a más: chopo, abedul, dos capas de abedul; travesaño de 20, 24 o 28 mm; puente de 4 a 8; placa de una o dos capas. Los límites son valores típicos prudentes, sin ensayar.

| | Lu | travesaño | puente | placa | placas de lado | pandeo | unión abajo / arriba (≤ 5; ≤ 6 con abedul) |
|---|---|---|---|---|---|---|---|
| `biplane` 100 cm | 81 N | 7 | 0,60 | 14 | 4 de 18 | ×11 | 2,8 / 3,4 |
| `biplane` 140 cm | 152 N | 18 | 0,64 | 9 (dos capas) | 11 de 18 | ×3,1 | 3,3 / 3,9 |
| `bipe_aero` 90 cm | 122 N | 10 | 0,60 | 19 | 7 de 18 | ×5,9 | 3,7 / 3,7 |
| `bipe_aero` 130 cm | 247 N | 20 | **0,91** | 14 (dos capas) | 16 de 35 | ×2,8 | **5,6 / 5,6** (abedul) |

El acrobático de 130 cm es el más justo. Es margen sobre una carga que ya lleva el 1,5.

## Peso y equilibrio
Peso calculado, por debajo del que usan las cuentas de resistencia (el del diseño): 1.162 g de 1.630 y 1.094 g de 1.510 (tamaño normal). Los de fábrica se equilibran sin plomo, con el morro hasta 50 mm más corto que en el dibujo. El centro de gravedad se marca bajo el ala de arriba, donde llegan los dedos.

## Pruebas
`test_balsa_bi.py` (los cuatro casos; `raros` = 29 cambios que puede hacer una persona) monta el avión desde los contornos del ZIP y mira que nada choque, que el ala de arriba entre en su ranura, que las placas y los montantes lleguen a su sitio, los ángulos medidos en las costillas ya puestas, la forma de los alerones de las dos alas y la resistencia con otra cuenta. `test_balsa_bi_ui.py`: la página.

## Lo que no sé
- Resistencia, peso y encaje de verdad. Lo primero que mirar en el primero que se corte: la lengüeta de arriba y su puente, el pegado de las placas al lateral y si las dos orejas quedan en el mismo plano.
- El reparto entre las dos alas es una regla prudente, no un cálculo de aire.
- Si el cuerpo hace curva donde va la cabaña queda un hueco entre placa y lateral; hay aviso con su medida.
- No se han calculado golpes: aterrizar de espaldas romperá la cabaña.
