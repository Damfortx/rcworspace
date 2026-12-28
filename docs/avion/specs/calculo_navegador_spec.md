# Calcular en el navegador de cada persona, no en Railway

Pedido del usuario (23 dic, 08:40): «la idea sería usar lo menos posible los recursos de Railway, y que si hay cálculos o procesos, usar los del usuario». La app ya está publicada (https://rc-plane-workshop-production.up.railway.app, servicio `rc-plane-workshop`, duerme sin visitas, tope 4 CPU / 4 GB). No puede dejar de funcionar mientras se cambia.

## Meta
1. **Nada que calcular en el servidor en el uso normal**: servir archivos, sugerencias y poco más. El servidor queda como respaldo cuando el navegador no puede (móvil viejo, sin memoria, error), con el mismo resultado.
2. **Primero lo ya hecho**: los 36 modelos a su tamaño recomendado, con sus piezas 3D, ZIP, planos, doblado y trazado, guardados como archivos al construir la imagen: salen al instante y sin CPU.
3. **Foamboard, doblado, trazado, guía, alas y servos** (Python con numpy; ver qué más usan) corren en el navegador con Pyodide en un Web Worker: el MISMO código de `mech3d/`, sin copias. Las importaciones de build123d/OCP/scipy/PIL/ezdxf tienen que ser perezosas o no hacer falta en ese camino.
4. **Piezas 3D** (build123d + OpenCascade): estudiar OCP.wasm (yeicor/OCP.wasm, build123d en Pyodide) con números de verdad: descarga, memoria, tiempo de un entrenador, un biplano y un reactor, y si el resultado es idéntico. Si es razonable (menos de ~3 min y 2 GB en un PC normal), activarlo con opción y respaldo del servidor; si no, dejar el informe y seguir con lo precalculado + servidor.

## Reglas
- La página se tiene que poder usar antes de descargar el motor: vista previa y todo lo que ya es JavaScript, igual de rápido. El motor se baja sólo cuando hace falta, una vez, con progreso claro («Preparing the workshop in your browser · 12 of 30 MB, only the first time») y queda en la caché del navegador.
- Descargas grandes desde un CDN público con versión fija y comprobación de integridad (así no gastan tráfico de Railway), y la política de seguridad (`CSP`) abierta sólo a esas direcciones exactas. Nada de `eval` fuera de lo que WebAssembly necesita.
- Mismos resultados que el servidor: comparar en los 36 modelos. Mismos idiomas. Cancelar de verdad (cerrar el worker).
- Un solo sitio decide dónde se calcula (`app/static/plane/engine.js`): memoria → precalculado → navegador → servidor. Que se pueda forzar para pruebas (`?engine=local|server`).
- La versión local del PC (puerto 8000) sigue como está, con su servidor.
- Heredado: ayudantes con archivos separados, `docs/avion/tests/heavy.sh`, puertos 8171–8179, no tocar 8000; sólo el orquestador despliega. **El usuario está usando el PC: prioridad baja, 6 procesos como mucho.**
- Congelar siempre con `deploy/freeze.sh`; medir el tamaño de la imagen y el tráfico por visita.
