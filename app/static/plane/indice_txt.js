// Taller de aviones RC — el buscador: lo que hay en él (indice.js dice qué hace cada línea). Aquí sólo textos. La ayuda («/help», docs/avion/home/ayuda.mjs) lee LINEAS: aquí y allí, las mismas claves.
//   [clave, título, detalle, dónde está en Modo simple, sinónimos (español e inglés, da igual el idioma de la página; sin acentos ni mayúsculas)]
// El título, el detalle y «dónde» se traducen como todo (data/i18n/en.json); los sinónimos («s: …»), no: por eso van los dos idiomas juntos.
/* sin escribir nada: la lista entera por grupos, que dice dónde está cada cosa */
export const GRUPOS = [
  ['Diseño', ['partes', 'tamano', 'alas', 'forma', 'cuerpo', 'cola', 'motor', 'tren', 'cabina', 'colores', 'dentro', 'separar']],
  ['Vuelo', ['vuela', 'bateria', 'cg', 'peso', 'datos', 'fuerza']],
  ['Fabricación', ['imprimir', 'foamboard', 'balsa', 'cama', 'regla', 'plantillas', 'laser', 'cortes', 'juntas', 'piezas', 'bajar', 'comprar', 'pc']],
  ['Armado', ['armar', 'servos', 'cables', 'probar', 'antes']],
  ['Medidas', ['perfil', 'alerones', 'angulos', 'estructura', 'largueros', 'medcola', 'medcuerpo', 'seccion', 'tapa', 'soporteservo', 'bisagras', 'derivas', 'bancada', 'pesos', 'vistas']],
  ['Modelos', ['aviones', 'tengo', 'modelo', 'mios', 'nuevo']],
  ['Archivos', ['guardar', 'archivo', 'json', 'abrir', 'compartir', 'publicar', 'comunidad']],
  ['Otros', ['ayuda', 'rehacer', 'volante', 'plantillas5', 'modo', 'idioma', 'sugerir', 'donar', 'simulador', 'inicio']],
];
export const LINEAS = [
  // ---- el avión
  ['partes', 'Partes del avión', 'Alas, cuerpo, cola, motor…', 'Tu avión', 's: cambiar editar modificar personalizar mi avion change edit customize my plane parts size colors'],
  ['tamano', 'Tamaño', 'De punta a punta', 'Tu avión', 's: tamano envergadura medida largo grande pequeno escala cm pulgadas size span wingspan scale bigger smaller inches'],
  ['alas', 'Alas', 'Número y altura', 'Tu avión', 's: alas dos alas dos tres biplano triplano canard tandem ala alta baja media montantes wings two wings biplane triplane high low mid wing struts cuantas how many'],
  ['forma', 'Forma del ala', 'Recta, elíptica, en flecha, delta…', 'Tu avión', 's: forma ala recta eliptica flecha delta gaviota trapecial puntas shape swept elliptical gull tapered planform'],
  ['cuerpo', 'Cuerpo', 'Clásico, doble viga, avioneta, reactor…', 'Tu avión', 's: cuerpo fuselaje dos fuselajes dos cuerpos dos vigas doble viga doble larguero tubo gondola hidroavion body fuselage twin boom pod boom cabin twin fuselage two bodies'],
  ['cola', 'Cola', 'Normal, en T, en V o doble', 'Tu avión', 's: cola doble cola dos derivas deriva timon estabilizador cola en v cola en t sin cola tail twin tail fin rudder stabilizer v-tail t-tail tailless'],
  ['motor', 'Motor', 'Delante, detrás, en alto o turbina', 'Tu avión', 's: motor motores helice turbina reactor edf jet detras delante carenado capot bimotor engine motor propeller prop turbine ducted fan pusher tractor cowl twin engine'],
  ['tren', 'Tren de aterrizaje', 'Ruedas, flotadores o nada', 'Tu avión', 's: tren ruedas patas aterrizaje flotadores agua pontones patin landing gear wheels floats water skid legs undercarriage'],
  ['cabina', 'Cabina', '', 'Tu avión', 's: cabina cristal ventanas piloto canopy cockpit window glass pilot iman imanes magnet magnets'],
  ['colores', 'Colores', '', 'Tu avión', 's: color colores pintura pintar dibujo franjas decoracion paint colors colours scheme stripes livery'],
  ['dentro', 'Interior', 'Piel transparente', 'Sobre el avión', 's: dentro interior transparente rayos x refuerzos inside interior xray x-ray see through ver por see'],
  ['separar', 'Despiece', '', 'Sobre el avión', 's: separar explotar despiece vista explotada piezas explode exploded view parts apart separar las piezas'],
  // ---- ¿va a volar bien?
  ['vuela', 'Equilibrio', 'Y cómo corregirlo', 'Sobre el avión', 's: vuela volar volara bien estable estabilidad seguro equilibrio plomo lastre fly will it fly stable stability balance lead ballast nose weight va a volar'],
  ['bateria', 'Posición de la batería', '', 'Sobre el avión', 's: bateria pila lipo donde va mover sitio posicion battery pack where place move position'],
  ['plomo', 'Plomo', 'Cuánto lleva y cómo quitarlo', 'Sobre el avión', 's: plomo lastre peso muerto contrapeso morro pesado cola pesada lead ballast weight nose heavy tail heavy cae caer pica quitar menos falls dives remove less'],
  ['cg', 'CG (punto de equilibrio)', '', 'Armarlo', 's: cg centro de gravedad equilibrio equilibrar balancear centro punto center of gravity centre balance point'],
  ['peso', 'Peso', '', 'Sobre el avión', 's: peso pesa gramos ligero pesado kilo weight weigh grams heavy light auw kilos how much does it weigh'],
  ['datos', 'Datos de vuelo', 'Margen estático, velocidad mínima, carga alar', 'Modo avanzado', 's: datos numeros velocidad minima perdida carga alar margen estatico punto neutro cuenta calculos stall speed wing loading static margin neutral point numbers data stats'],
  ['fuerza', 'Fuerza del ala', '', 'Tu avión', 's: fuerza sustentacion aguanta aerodinamica viento tunel lift strength load aerodynamics force'],
  // ---- 2 hacerlo
  ['bajar', 'Descargar piezas y planos', '', 'Hacerlo', 's: bajar descargar archivos stl 3mf step zip pdf planos piezas exportar orca bambu prusaslicer cura capas borde brim soportes ajustes download files export plans parts get settings layers supports'],
  ['imprimir', 'Impresión 3D', '', 'Tu avión', 's: imprimir impresora 3d filamento pla petg lw-pla laminador stl bambu ender prusa print printer printing filament slicer relleno orientacion infill'],
  ['foamboard', 'Foamboard', '', 'Tu avión', 's: foamboard foam board carton pluma espuma plancha poliestireno depron dollar tree cartulina sheet cuaderna cuadernas former formers bulkhead cortafuegos'],
  ['balsa', 'Balsa', '', 'Tu avión', 's: balsa madera chapa contrachapado wood plywood build stick cuaderna cuadernas former formers bulkhead frame'],
  ['regla', 'Regla y lápiz', '', 'Hacerlo', 's: regla lapiz dibujar trazar medir a mano sin impresora ruler pencil draw trace measure by hand no printer'],
  ['plantillas', 'Plantillas de papel', 'PDF a tamaño real', 'Hacerlo', 's: plantilla plantillas papel pdf calcar hoja a4 carta template templates paper letter print pdf tile'],
  ['laser', 'Cortadora láser', 'SVG y DXF', 'Hacerlo', 's: laser cortadora cnc svg dxf corte cutter cut lightburn'],
  ['cuter', 'Cúter', '', 'Hacerlo', 's: cuter cutter cuchilla exacto cortar a mano knife craft knife x-acto hobby knife hand cut'],
  ['cama', 'Impresora y tamaño de cama', '', 'Hacerlo', 's: cama tamano impresora caben cabe medida ender bambu bed size fit build plate volume printer impresora pequena chica small printer big'],
  ['comprar', 'Lista de compra', '', 'Hacerlo', 's: comprar lista compra tienda amazon precio cuesta materiales necesito buy shopping list shop price cost need materials parts que'],
  ['comprabat', 'Comprar batería', '', 'Hacerlo', 's: bateria pila lipo mah celdas cargador 3s 2s battery cells charger pack'],
  ['compramotor', 'Comprar motor y hélice', '', 'Hacerlo', 's: motor helice kv variador esc brushless propeller prop speed controller watts'],
  ['pc', 'Enviar al computador', '', 'Hacerlo', 's: computador ordenador pc mandar enviar correo telefono abrir computer desktop send email laptop'],
  // ---- 3 armarlo
  ['armar', 'Armado paso a paso', '', 'Armarlo', 's: armar montar construir pegar ensamblar pasos instrucciones guia doblar assemble build glue fold steps instructions guide manual pegamento cola caliente orden order'],
  ['antes', 'Revisión antes de volar', '', 'Armarlo', 's: antes de volar comprobar revisar primer vuelo seguridad lista before flying preflight check first flight maiden safety checklist'],
  ['servos', 'Servos y mandos', 'Colocación, cableado y prueba', 'Armarlo', 's: servo servos mando mandos varilla cuerno colocar controls pushrod horn control surfaces place placement position linkage linkages mount bandeja soporte posicion'],
  ['cables', 'Cableado', '', 'Armarlo', 's: cables conectar receptor variador canal canales esquema emisora radio wiring wires connect receiver channels transmitter esc diagram the'],
  ['probar', 'Prueba de mandos', '', 'Armarlo', 's: probar palancas mando emisora alabeo cabeceo guinada sentido invertido test sticks transmitter roll pitch yaw direction reversed'],
  // ---- el archivo
  ['archivo', 'Nombre del avión', '', 'Menú', 's: nombre renombrar archivo copia name rename file copy'],
  ['guardar', 'Guardar avión', 'En este navegador', 'Menú', 's: guardar grabar salvar save store keep'],
  ['copia', 'Guardar una copia', '', 'Menú', 's: copia duplicar copiar copy duplicate clone'],
  ['json', 'Descargar diseño', 'Un archivo .json', 'Menú', 's: json archivo respaldo diseno exportar backup design file export'],
  ['abrir', 'Abrir diseño', 'Un archivo .json', 'Menú', 's: json abrir cargar importar open load import design file'],
  ['deshacer', 'Deshacer', '', 'Arriba', 's: deshacer atras volver error undo back mistake revert equivoque equivocado arrepenti wrong oops'],
  ['rehacer', 'Rehacer', '', 'Arriba', 's: rehacer redo again'],
  // ---- otro avión
  ['aviones', 'Cambiar avión', '', 'Tu avión', 's: elegir avion otro cambiar modelo nuevo catalogo galeria lista choose plane another airplane catalog gallery new list pick'],
  ['tengo', 'Con lo que tengo', '', 'Menú', 's: tengo equipo motor bateria lo que tengo mio usar have own motor battery gear equipment stuff i have'],
  ['modelo', 'Importar modelo 3D', 'STL, OBJ, 3MF o GLB', 'Menú', 's: modelo subir convertir stl obj 3mf glb step importar archivo 3d upload convert import model mesh my own'],
  ['mios', 'Mis aviones', '', 'Menú', 's: mis aviones guardados anteriores seguir continuar abrir my planes saved previous continue resume open borrar eliminar quitar perdido delete remove lost find donde esta mi avion where is my plane'],
  ['nuevo', 'Crear avión', '', 'Menú', 's: nuevo cero vacio empezar asistente new blank scratch start wizard otra vez over again de'],
  ['plantillas5', 'Plantillas sencillas', '', 'Menú', 's: plantillas sencillas ejemplo basico simple templates examples basic starter'],
  ['volante', 'Convertir en ala volante', '', 'Modo avanzado', 's: ala volante sin cola convertir flying wing tailless convert'],
  // ---- los demás
  ['comunidad', 'Comunidad', 'Aviones de otras personas', '', 's: comunidad gente otros compartidos community people others shared'],
  ['publicar', 'Publicar avión', '', 'Menú', 's: publicar compartir comunidad subir ensenar publish share post show community'],
  ['compartir', 'Copiar enlace', '', 'Arriba', 's: enlace compartir copiar mandar link url share copy send amigo amiga whatsapp friend'],
  ['sugerir', 'Sugerencias', '', '', 's: sugerencia sugerencias problema error fallo ayuda contacto opinion feedback suggestion bug problem help contact report'],
  ['donar', 'Donar', 'Es opcional', '', 's: donar donacion apoyar dinero kofi ko-fi cripto bitcoin donate donation support tip money crypto coffee'],
  // ---- la página
  ['ayuda', 'Ayuda', '', '', 's: ayuda como se usa que es acerca de instrucciones manual tutorial guia dudas preguntas help how about how to use faq manual guide questions instructions'],
  ['idioma', 'English', 'Cambiar de idioma', '', 's: idioma lengua ingles espanol language english spanish translate'],
  ['modo', 'Modo avanzado', '', 'Arriba', 's: modo avanzado simple facil experto opciones medidas mode advanced simple easy expert options'],
  ['simulador', 'Simulador', '', 'Arriba', 's: fly volar simulador simular picasim juego simulator sim game volar vuelo simulacion probar pilotar fly flying flight simulation test pilot'],
  ['inicio', 'Página de inicio', '', '', 's: inicio portada principal home front page main'],
  // ---- sólo en Avanzado
  ['perfil', 'Perfil del ala', 'Hay más de mil', 'Modo avanzado', 's: perfil perfiles aerodinamico naca clark airfoil airfoils aerofoil section profile'],
  ['alerones', 'Alerones y flaps', '', 'Modo avanzado', 's: alerones aleron flaps flap elevones flaperones spoiler ailerons aileron elevons flaperons'],
  ['angulos', 'Ángulos del ala', 'Diedro, incidencia y torsión', 'Modo avanzado', 's: angulo angulos diedro incidencia torsion flecha angle dihedral incidence twist washout sweep'],
  ['largueros', 'Largueros', '', 'Modo avanzado', 's: larguero largueros varilla carbono tubo refuerzo spar spars carbon rod tube stiffener wing joiner union'],
  ['estructura', 'Costillas y piel', 'Separación, grosor y tipo', 'Modo avanzado', 's: costillas piel pared hueca relleno estructura refuerzos ribs skin wall hollow structure infill costilla rib spacing thickness separacion grosor macizo geodesico esqueleto solid skeleton geodesic sheeting'],
  ['otraala', 'Añadir ala', '', 'Modo avanzado', 's: otra ala segunda anadir second wing add'],
  ['medcola', 'Medidas de la cola', '', 'Modo avanzado', 's: cola estabilizador timon profundidad direccion deriva elevator rudder stabilizer fin size'],
  ['medcuerpo', 'Medidas del cuerpo', '', 'Modo avanzado', 's: cuerpo fuselaje largo ancho alto pared body fuselage length width height wall'],
  ['tapa', 'Tapa de batería', '', 'Modo avanzado', 's: tapa trampilla escotilla bateria hatch cover door battery compartimento bay iman imanes magnet magnets access lid'],
  ['cortes', 'Cortes', '', 'Modo avanzado', 's: cortes cortar partir dividir trozos cut cuts split divide donde pieza where part'],
  ['juntas', 'Juntas', '', 'Modo avanzado', 's: juntas junta espiga encaje pegar union joint joints tenon peg fit glue pegamento wing joiner union pasador pasadores pin pins'],
  ['step', 'Archivos STEP', 'Para CAD', 'Hacerlo', 's: step cad fusion solidworks freecad formato format'],
  ['pesos', 'Pesos y posiciones', '', 'Modo avanzado', 's: pesos posiciones masas brazo motor servos weights positions masses arm'],
  ['piezas', 'Lista de piezas', 'Buscar, ver y esconder', 'Modo avanzado', 's: piezas lista buscar ocultar parts list find hide'],
  ['vistas', 'Vistas y rayos X', '', 'Modo avanzado', 's: vista vistas arriba lado frente perspectiva rayos x seccion capas view views top side front section layers xray'],
];
/* lo que la gente busca por su nombre y está dentro de una sección. Sólo en el buscador: la ayuda no los lista */
export const DETALLES = [
  ['soporteservo', 'Soporte del servo', 'En el ala, junto a la bisagra', 'Modo avanzado', 's: servo servos mount mounts mounting pocket bay tray soporte soportes hueco bolsillo bandeja'],
  ['bisagras', 'Bisagras', 'Varilla, tela o cinta', 'Modo avanzado', 's: bisagra bisagras hinge hinges hinging alambre pasador wire pin tape cinta ca mylar'],
  ['bancada', 'Soporte del motor', 'Cortafuegos, agujeros y carenado', 'Modo avanzado', 's: soporte motor bancada cortafuegos agujeros tornillos carenado motor mount mounts firewall holes screws bolts cowl cowling x-mount'],
  ['seccion', 'Sección del cuerpo', 'Redonda, cuadrada o de piso plano', 'Modo avanzado', 's: seccion redondez piso plano suelo fondo panza caja cuadrado redondo ovalo flat floor bottom box boxy square round oval cross-section cross section roundness'],
  ['derivas', 'Derivas de punta', '', 'Modo avanzado', 's: deriva derivas punta aleta aletas winglet winglets tip fin fins'],
];
/* dónde está en Avanzado, si no es lo mismo. (Lo de «Modo simple» cambia de modo y lo dice) */
export const AVANZADO = {
  partes: 'Partes', tamano: 'Alas', alas: 'Partes', forma: 'Partes', cuerpo: 'Partes', cola: 'Partes', motor: 'Partes', tren: 'Partes', cabina: 'Partes', colores: 'Partes', cg: 'Datos', datos: 'Datos', fuerza: 'Datos',
  imprimir: 'Arriba', foamboard: 'Arriba', balsa: 'Arriba', cama: 'Cortes', step: 'Imprimir', bajar: 'Arriba', comprar: 'Comprar', comprabat: 'Comprar', compramotor: 'Comprar', regla: 'Planos', plantillas: 'Planos', laser: 'Planos', cuter: 'Planos', armar: 'Modo simple', antes: 'Modo simple', servos: 'Servos', cables: 'Servos', probar: 'Servos', pc: '',
  aviones: 'Menú', volante: 'Menú', perfil: 'Alas', alerones: 'Alas', angulos: 'Alas', largueros: 'Alas', estructura: 'Alas', otraala: 'Alas', medcola: 'Cola', medcuerpo: 'Cuerpo', tapa: 'Cuerpo', cortes: 'Cortes', juntas: 'Cortes', pesos: 'Equilibrio', piezas: 'Piezas', vistas: 'Sobre el avión',
  soporteservo: 'Alas', bisagras: 'Alas', bancada: 'Motor', seccion: 'Cuerpo', derivas: 'Mandos', simulador: 'Arriba',
};
/* y en el teléfono, lo que cambia de sitio */
export const TELEFONO = { imprimir: 'Partes', foamboard: 'Partes', balsa: 'Partes', bajar: 'Abajo', rehacer: 'Menú', modo: 'Sobre el avión', comunidad: 'Menú', inicio: 'Menú', idioma: 'Menú', simulador: 'Menú' };
/* por qué se busca cada tipo de avión, además de su nombre */
export const TIPOS = {
  trainer: 's: entrenador facil easiest primero principiante aprender empezar trainer easy first beginner learn', trainer_low: 's: entrenador ala baja trainer low wing', easy_pusher: 's: planeador facil motor arriba principiante easy glider pusher beginner bixler', stol: 's: lento corto stol slow short takeoff', bush: 's: monte campo ruedas grandes bush tundra super cub',
  biplane: 's: biplano dos alas doble ala anos 30 antiguo biplane two wings vintage stearman', bipe_aero: 's: biplano dos alas acrobatico biplane two wings aerobatic pitts', triplane: 's: triplano tres alas baron rojo triplane three wings red baron fokker', parasol: 's: parasol montantes ala alta antiguo parasol vintage', gull: 's: gaviota gull stinson', golden_racer: 's: carreras anos 30 rapido racer race fast vintage gee bee',
  glider: 's: planeador velero sin motor termicas glider sailplane soaring thermal', motoglider: 's: motovelero planeador motorglider', sailplane_v: 's: velero planeador cola en v sailplane glider v-tail', sailplane_t: 's: velero planeador cola en t sin motor sailplane glider t-tail', sport: 's: deportivo rapido agil sport fast agile',
  warbird: 's: caza guerra spitfire helice warbird fighter war military', warbird_gull: 's: caza guerra corsair gaviota warbird fighter war gull', pylon: 's: carreras rapido velocidad pylon racer race fast speed', aero3d: 's: acrobatico 3d acrobacias aerobatic stunt', profile3d: 's: acrobatico 3d plano perfil flat profile aerobatic',
  jet_edf: 's: reactor turbina jet edf avion a reaccion caza turbine ducted fan fighter', delta_edf: 's: delta reactor turbina sin cola mirage jet edf turbine tailless', jet_twin_tail: 's: caza reactor turbina doble cola dos derivas f15 f18 f22 jet edf twin tail fighter turbine', canard: 's: canard alita delante pato canard rutan', tandem: 's: tandem dos alas two wings tandem',
  twin_body: 's: dos cuerpos gemelo gemelos doble fuselaje dos fuselajes dos motores twin fuselage twin body two bodies',
  twin_boom: 's: doble viga dos vigas doble larguero twin boom p38 dos tubos', delta_prop: 's: delta triangulo helice sin cola delta triangle propeller tailless', fw_zagi: 's: ala volante sin cola volante flying wing tailless zagi', fw_glider: 's: ala volante sin cola planeador ladera flying wing tailless glider slope',
  twin: 's: bimotor dos motores dos helices twin engine two motors', cargo: 's: carguero carga cuatro motores hercules cargo four engines c130 heavy', airliner: 's: pasajeros comercial boeing airbus turbinas airliner passenger jet turbine', amphibian: 's: agua hidroavion anfibio mar lago water seaplane amphibian lake icon', seaplane: 's: agua hidroavion barco casco mar lago water seaplane flying boat hull', floatplane: 's: agua hidroavion flotadores mar lago water floatplane floats', survey: 's: camara dron fotos largo alcance survey camera drone fpv mapping long range',
};
/* lo que no hacemos, y lo que más se le parece (un tipo de avión, o una línea de arriba) */
export const PARECIDOS = { 's: helicoptero helicopter dron drone quad cuadricoptero autogiro gyro': ['stol', 'twin', 'aero3d'], 's: cohete rocket misil': ['jet_edf', 'delta_edf', 'pylon'], 's: pajaro bird ornitoptero dragon': ['gull', 'glider', 'fw_glider'], 's: dirigible globo zeppelin blimp balloon': ['cargo', 'glider', 'stol'], 's: barco boat ship': ['seaplane', 'amphibian', 'floatplane'], 's: gasolina gas nitro': ['trainer', 'bush', 'sport'],
  's: bolt bolts tornillo tornillos goma gomas rubber': ['juntas', 'largueros', 'otraala'], 's: lightening aligerar aligerado': ['estructura', 'peso', 'balsa'], 's: vase jarron': ['estructura', 'imprimir', 'bajar'], 's: winglet winglets': ['forma', 'fw_zagi', 'volante'] };
