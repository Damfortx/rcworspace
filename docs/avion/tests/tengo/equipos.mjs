// Lo que la gente suele tener en el cajón: 17 equipos para mirar de un vistazo qué sale, y para las comparaciones con el taller
export const EQUIPOS = {
 '1 A2212 1000 + 3S2200 + 10x4.5 + 30A + 9g (el kit barato)': { con:['print3d'], motor:{id:'a2212_1000'}, bat:[{s:3,mah:2200}], hel:[[10,4.5]], esc:30, servo:'9g' },
 '2 A2212 1400 + 3S1500, foamboard': { con:['foamboard'], motor:{id:'a2212_1400'}, bat:[{s:3,mah:1500}], esc:30, servo:'9g' },
 '3 1806 2300 + 2S850 + 5x3 (mini)': { con:['foamboard'], motor:{id:'m1806'}, bat:[{s:2,mah:850,g:47}], hel:[[5,3]], esc:20, servo:'5g' },
 '4 X2216 1250 + 3S2200, 40A': { con:['print3d'], motor:{id:'x2216_1250'}, bat:[{s:3,mah:2200}], esc:40, servo:'mg90' },
 '5 D3542 1000 + 4S3300 + 12x6 (la que quema)': { con:['print3d'], motor:{id:'d3542_1000'}, bat:[{s:4,mah:3300}], hel:[[12,6]], esc:60, servo:'mg90' },
 '6 AT2820 880 + 4S4000': { con:['print3d'], cama:'256', motor:{id:'at2820_880'}, bat:[{s:4,mah:4000}], esc:60, servo:'mg90' },
 '7 EDF 64 4S + 4S2200': { con:['print3d'], motor:{edf:64,s:4}, bat:[{s:4,mah:2200}], esc:80, servo:'9g' },
 '8 EDF 50 3S? + 4S1500': { con:['foamboard'], motor:{edf:50,s:4}, bat:[{s:4,mah:1500}], servo:'9g' },
 '9 2 motores 2205 2300 de dron + 4S1500': { con:['foamboard'], motor:{talla:'2205',kv:2300,s:4,a:28}, n:4, bat:[{s:4,mah:1500}], servo:'9g' },
 '10 sólo batería 3S2200': { con:['print3d'], bat:[{s:3,mah:2200}] },
 '11 nada, sólo cama 180': { con:['print3d'], cama:'180' },
 '12 balsa, D2836 1120 + 3S2200': { con:['balsa'], motor:{id:'d2836_1120'}, bat:[{s:3,mah:2200}], servo:'9g' },
 '13 PLA normal, A2212 1000': { con:['print3d'], fil:'pla', motor:{id:'a2212_1000'}, bat:[{s:3,mah:2200}], servo:'9g' },
 '14 3536 910 a mano + 4S2200': { con:['print3d'], motor:{talla:'3536',kv:910}, bat:[{s:4,mah:2200}], servo:'9g' },
 '15 A2212 2200 + 3S2200 + 6x4': { con:['foamboard'], motor:{talla:'2212',kv:2200,s:3}, bat:[{s:3,mah:2200}], hel:[[6,4]], esc:30, servo:'9g' },
 '16 dos A2212 1000 + 3S3300': { con:['print3d'], motor:{id:'a2212_1000'}, n:2, bat:[{s:3,mah:3300}], servo:'9g' },
 '17 sólo servos y 2S1000, sin motor': { con:['foamboard'], motor:null, bat:[{s:2,mah:1000}], servo:'9g' },
 '18 motor flojo y batería pequeña': { con: ['print3d'], motor: { id: 'm1806' }, bat: [{ s: 2, mah: 300 }], servo: '5g' },
 '19 AT2814 + 4S3300 + 2S y 3S sueltas': { con: ['print3d', 'foamboard'], cama: '300', motor: { id: 'at2814_1050' }, bat: [{ s: 4, mah: 3300 }, { s: 2, mah: 850 }, { s: 3, mah: 1300 }], hel: [[10, 5], [12, 6]], esc: 60, servo: 'mg90' },
 '20 balsa sin motor propio': { con: ['balsa'], bat: [{ s: 3, mah: 1300 }], servo: '9g' },
};

// Equipos que se quedan cortos (o largos) para muchos aviones tal cual: los que ahora se adaptan
export const JUSTOS = {
 'A2212 1400 + 3S2200': { motor: { id: 'a2212_1400' }, bat: [{ s: 3, mah: 2200 }], servo: '9g' },
 '1806 + 2S450': { motor: { id: 'm1806' }, bat: [{ s: 2, mah: 450 }], servo: '5g' },
 'un solo D2836 + 3S2200': { motor: { id: 'd2836_1120' }, bat: [{ s: 3, mah: 2200 }], servo: '9g' },
 'EDF 64 + 4S2200': { motor: { edf: 64 }, bat: [{ s: 4, mah: 2200 }], servo: '9g' },
 'EDF 50 + 3S1500': { motor: { edf: 50, s: 3 }, bat: [{ s: 3, mah: 1500 }], servo: '9g' },
 'A2212 1000 + 3S1300': { motor: { id: 'a2212_1000' }, bat: [{ s: 3, mah: 1300 }], servo: '9g' },
 'D2826 1400 + 2S1300': { motor: { id: 'd2826_1400' }, bat: [{ s: 2, mah: 1300 }], servo: '9g' },
 '2205 2300 + 3S850': { motor: { talla: '2205', kv: 2300, s: 4, a: 28 }, bat: [{ s: 3, mah: 850 }], servo: '5g' },
 'D3536 1000 + 3S3300': { motor: { id: 'd3536_1000' }, bat: [{ s: 3, mah: 3300 }], servo: 'mg90' },
};
