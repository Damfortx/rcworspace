# Qué comprar (23 dic): datos comprobados y reglas

Lo usa `app/static/plane/shop.js`. Datos completos: `compras_specs.json`. Etiqueta de Amazon: `MECH3D_SHOP_TAG` (por defecto rcworkshop-20; vacía = sin compras).

## Combinaciones peligrosas de la lista original
- G1 opción 1 (aviso): el nombre mezcla 1404 y 1806. Corrección: vender solo un 1806 2300KV con Gemfan 5030 a 2S.
- G1 opción 2 (bloquear): ECO 1404 con APC 6x4E, unos 11 A estimados frente a 12 A de pico, y la hélice no monta en su eje. Corrección: 1806 2300KV con 5030 y servos de 4-5 g.
- G1 opción 3 (bloquear): el F1404 no admite 2S y la 5x4 le queda grande. Corrección: 1806 2300KV, 5030 y batería Ovonic o CNHL 2S 850.
- G2 opción 1 (bloquear): D2826 1400KV con 9x4.5 a 3S, unos 250 W en un motor de 205 W. Corrección: hélice 7x4, o motor X2212 1400KV.
- G2 opción 1 (aviso): cuatro MG90S bloqueados piden 2,8 A y el BEC del Flycolor 30A da 2 A. Corrección: Skywalker 30A V2 o UBEC.
- G2 opción 3 (bloquear): la APC 9x4.7 Slow Fly gira a unas 9000 rpm y su límite es 7222. Corrección: APC 9x4.5E.
- G2 opción 3 (aviso): la batería Spektrum 3S 1500 no se encontró. Corrección: la 1300 IC3, o una XT60 con adaptador.
- G2 opción 3 (aviso): el BEC del Avian 45A puede dar hasta 8,4 V y el HS-65MG admite 6 V. Corrección: fijarlo en 6 V y medirlo antes de conectar.
- G3 opción 2 (bloquear): X2216 1250KV con 10x5 a 4S, unos 41 A y 600 W frente a 28 A y 392 W. Corrección: batería 3S 2200.
- G3 opción 3 (bloquear): XOAR PJA 10x5, de gasolina, a unas 11300 rpm con límite de 12000. Corrección: APC 10x5E.
- G3 opción 3 (aviso): el Avian 60A trae IC3 y la batería XT60. Corrección: adaptador o cambiar el conector.
- G4 opción 1 (bloquear): D3542 1000KV con 12x6 a 4S, unos 840 W en un motor de 543 W. Corrección: 3S con 12x6, o 4S con 10x5.
- G4 opción 1 (aviso): cuatro MG996R bloqueados piden 10 A y el BEC del Flycolor 60A da 5 A. Corrección: UBEC a 6 V.
- G4 opción 1 (aviso): la Ovonic 4S 3300 trae EC3 y el ESC trae XT60. Corrección: adaptador o batería con XT60.
- G4 opción 3 (aviso): AT2820 con 12x6 a 4S, 42 A de 45 A de pico, sin ensayo con la XOAR. Corrección: APC 12x6E y máximo 4S.
- Grupo 4 completo (bloquear): ningún motor admite 6S; D3542 y AT2820 llegan a 4S y X2820 a 5S. Corrección: limitar el grupo a 4S.
- Cualquier grupo (bloquear): ES9051 (máximo 5,5 V) con Avian o Talon 60, que dan 6 V o más. Con Talon 25 queda sin margen.
- Cualquier grupo (bloquear): BEC a 7,2 V o más con cualquier servo de la lista salvo el HS-5087MH.
- Cualquier grupo (bloquear): cuatro HS-65MG (4,8 A) con BEC de 2 a 4 A, o cuatro HS-5087MH (7 A) con el Skywalker 40A V2 (5 A).
- Cualquier grupo (bloquear): Skywalker 30A/40A/60A V2, Flycolor 60A o Avian con batería 2S.
- Cualquier grupo (bloquear): receptor FlySky con emisora ELRS, o receptor ELRS con emisora FlySky.

## Correcciones
- 1806 2300KV con Gemfan 6030 a 2S: 4,6 A, 34 W y 184 g medidos en un LDPOWER 1806 2280KV (extracto de buscador), no los 6 A y 260 g estimados. No da más empuje que la 5030 (4,4 A, 200 g), y el autor de la prueba del EMAX MT1806 desaconseja 6 pulgadas. Se fija la 5030.
- 1806 2300KV: el límite estaba en null. Los BE1806 2300KV publican 5,4, 7,6 y 13,6 A según vendedor. Puse 5,4 A, el menor, marcado como estimado.
- D3542 1000KV: el informe aplicaba al clásico los 50,28 A del EVO. La hoja del clásico solo da 543 W; puse 37 A (543 W a 14,8 V), marcado como estimado.
- D3542 a 4S con 10x5: 37 A y 511 W medidos en un PROPDRIVE 3542 1000KV, no 40 A y 610 W estimados. Cabe con 6 % de margen.
- D3542 a 4S con 11x5, recomendada por el fabricante: marcada como NO segura. En ese motor parecido, 11x5.5 da 51 A y 684 W, frente a 543 W.
- D2826 1400KV: añadidas hélices para 3S medidas en un PROPDRIVE 2826 1350KV: 7x4 (11 A, 114 W, 573 g) y 8x4.5 (16 A, 168 W, 772 g). La 9x4.5 (250 W) sigue descartada, porque el motor admite 205 W.
- D2826 y D2836: la corriente máxima (18,5 y 30 A) está calculada desde los vatios de la hoja y marcada como estimada.
- SunnySky X2216 1250KV a 3S con 10x4.7: marcada como NO segura, porque da 29 A y el límite es 28 A durante 30 s. La 10x5E queda en unos 25 A estimados.
- Skywalker 30A V2: confirmado en el manual 30/50 A, 3-4S y BEC de 5 V/5 A. La web del fabricante pone 40/60 A por error. No sirve a 2S.
- MG996R: tensión máxima bajada de 7,2 a 6 V, porque las fuentes dan 6, 6,6 y 7,2 V.
- HS-645MG: Hitec publica ahora 3,5-6,8 V. Se dejó 6 V por prudencia.
- HS-5087MH: tensión corregida a 3,5-8,4 V según Hitec; las cifras de par se asignan a 4,8 y 6 V, aunque otras fichas dicen 6 y 7,4 V.
- Avian 45A Smart Lite: BEC de 8 A continuos y 25 A de pico, marcado como estimado porque la página no da unidades. Opciones de 6, 7,2 o 7,4, y 8,4 V.
- Flycolor 60A: un vendedor indica que el BEC viene de fábrica en 5 V. Flycolor 30A Lite: peso de 25 g añadido.
- XOAR 12x6: sí existe una versión eléctrica de haya (Hoellein); el informe no la había confirmado. Los datos del archivo son de la PJA de gasolina.
- Gens Ace 4S 2200 con XT60: además de la 60C existe la Soaring 30C (GEA224S30X6GT, 214 g, 107x35x27 mm).
- Tattu 2S 850 XT30: solo se encontró en HV de 7,6 V. Marcada como no apta para principiantes, con la Ovonic como sustituta.
- Productos no encontrados, marcados en el archivo: EMAX ECO II 1404 (el real es ECO Micro 1404) y Spektrum Smart 3S 1500 (hay 1300 y 2200). La APC 5x4E de dos palas queda en null.

## Amazon: obligatorio
- Punto 1: mostrar literal y bien visible "As an Amazon Associate I earn from qualifying purchases." En la página en español, añadir la traducción al lado, no en su lugar.
- Punto 1: poner "(paid link)" o "(enlace pagado)" junto a cada enlace.
- Punto 1: fuera de ese aviso, el acuerdo (sección 5) prohíbe comunicaciones públicas sobre la participación en el programa sin permiso escrito, y sugerir respaldo de Amazon. No añadir textos explicativos propios sobre la afiliación.
- Punto 2: los enlaces a búsquedas están permitidos si la página tiene contenido original relevante y la etiqueta va en cada URL.
- Punto 2: rotularlos "Buscar en Amazon" y no afirmar que llevan a un producto concreto; se prohíben las afirmaciones engañosas sobre productos.
- Punto 3: nada de Amazon en iframes ni WebView, y ningún enlace en ventanas pop-under, anuncios de transición o capas.
- Punto 4: sin API no mostrar precios, disponibilidad, estrellas ni reseñas.
- Punto 6: dejar "añadir todo al carrito" fuera del lanzamiento. El enlace responde y pide iniciar sesión, pero su documentación redirige al aviso de retiro. No hay permiso vigente ni prueba de comisión.
- Punto 8: no pedir apoyo mediante los enlaces ni ofrecer incentivos, premios o donaciones por usarlos. Confirmado en la ayuda oficial.
- No ocultar el sitio de origen ni el destino: sin redirecciones propias, acortadores ni noreferrer (esto último es interpretación de la regla 6(v)).
- No poner enlaces con etiqueta en PDF, impresos o ebooks. En correo, solo si el usuario lo pidió.
- No dirigir el sitio a niños.

## Sin confirmar
- No se investigaron varillas y tubos de carbono, horns, clevis ni pushrods; no están en specs.json.
- PROPDRIVE, LDPOWER y BE1806: solo leí extractos del buscador, porque las tiendas bloquearon la lectura. Son motores parecidos, no los de la lista.
- Siguen siendo estimaciones: D2836 con 10x5 a 3S (23 A), X2216 con 10x5E a 3S (25 A) y a 4S (41 A), D3542 con 12x6 a 4S (55 A) y AT2312 con 9x4.5E (15 A). Conviene medir con vatímetro antes del primer vuelo.
- Casi todos los límites de motor son picos de 15 a 180 s, no corriente continua.
- SunnySky X2216 1250KV V3: una tienda le da 40 A y 600 W. No pude abrir su tabla; el archivo usa la versión clásica.
- APC 5x4E de dos palas: ni confirmada ni descartada; la web de APC no abrió.
- Rpm máximas de Gemfan y Master Airscrew: no publicadas. El límite de 12000 rpm de XOAR sale de un listado de Amazon.
- Tensión de fábrica del BEC en los Avian 45A y 60A: no encontrada.
- Consumo bloqueado de ES9051, ES08MA II y ES08MD II: no encontrado, por lo que no se puede verificar la suma de corriente con esos servos.
- Flycolor 20A: conector de batería y tipo de BEC sin confirmar. TOYTENSI 40A: peso no encontrado y datos solo de extractos.
- Ovonic 4S 3300 con conector EC3: no pude releer la página. Tampoco releí las fichas de las demás baterías, salvo la Tattu, cuyo voltaje de carga no aparece.
- La capacidad de descarga real (C) de las baterías no está medida; el archivo usa 25C para cálculo como criterio propio.
- ER8, FS-iA6B y filamentos: datos heredados del informe anterior, sin volver a comprobar.
- Amazon, puntos 5 y 10 (API y OneLink): heredados sin volver a comprobar. Que valga la traducción española sola y que noreferrer incumpla las reglas son dudas que Amazon no aclara.
