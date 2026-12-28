# Tipos v3 construidos de verdad

Lo escribe `docs/avion/tests/test_v3_types.py PUERTO --table`. 56/56 diseños sin fallos. Tiempos con 3 procesos y prioridad baja; «carga» = carga media de la máquina al empezar.
«Desvío» = diferencia entre la caja de cada pieza en la vista previa y la de la pieza real, sin contar las espigas y recortes que quedan dentro de otra pieza (lista SLACK del programa).

| Tipo | Envergadura | Piezas | Impreso / objetivo (g) | Previa (g) | Desvío máx (mm) | Solape máx (mm³) | /build (s) | /export (s) | Foam: planchas (s) | Carga | Resultado |
|---|---|---|---|---|---|---|---|---|---|---|---|
| aero3d | 1000 (def) | 29 | 836 / 1090 | 815 | v2 | 141.39 | 35.4 | 38.8 | 3 (0.7) | 17 | bien; heredado de v2: solape htail_R1 ∩ htail_key: 141.4 mm³; solape htail_L1 ∩ htail_key: 141.4 mm³ |
| airliner | 1450 (def) | 45 | 1306 / 2070 | 1234 | 0.6 | 0.0 | 77.0 | 72.4 | 6 (2.9) | 20 | bien |
| bipe_aero | 900 (def) | 42 | 913 / 1510 | 910 | 0.6 | 0.0 | 44.35 | 42.1 | 4 (3.4) | 18 | bien |
| biplane | 750 (min) | 37 | 582 / 980 | 581 | 0.6 | 0 | 61.05 | 37.2 | 3 (1.5) | 44 | bien |
| biplane | 1000 (def) | 46 | 1083 / 1630 | 1053 | 0.6 | 0 | 54.66 | 67.2 | 4 (2.7) | 20 | bien |
| biplane | 1400 (max) | 55 | 2169 / 3050 | 2102 | 0.6 | 0 | 127.45 | 156.9 | 8 (13.8) | 29 | bien |
| bush | 1200 (def) | 34 | 879 / 1400 | 905 | 0.6 | 0 | 45.32 | 51.0 | 4 (3.2) | 34 | bien |
| canard | 750 (min) | 27 | 339 / 620 | 334 | 0.6 | 0.0 | 48.05 | 40.4 | 2 (2.2) | 35 | bien |
| canard | 1000 (def) | 29 | 609 / 1000 | 593 | 0.6 | 0 | 65.93 | 66.6 | 3 (4.1) | 38 | bien |
| canard | 1400 (max) | 41 | 1298 / 1940 | 1204 | 0.6 | 0 | 31.25 | 50.6 | 6 (3.5) | 27 | bien |
| cargo | 1600 (def) | 40 | 1316 / 1950 | 1288 | 0.6 | 0 | 67.37 | 68.5 | 6 (4.1) | 44 | bien |
| delta_edf | 650 (min) | 32 | 717 / 1310 | 697 | 0.9 | 0 | 49.71 | 49.0 | 3 (2.0) | 31 | bien |
| delta_edf | 800 (def) | 36 | 1114 / 2030 | 1038 | 0.9 | 0 | 45.64 | 35.1 | 4 (1.7) | 46 | bien |
| delta_edf | 1000 (max) | 43 | 1901 / 3110 | 1685 | 0.9 | 0 | 77.14 | 66.4 | 6 (4.5) | 30 | bien |
| delta_prop | 800 (def) | 24 | 926 / 1190 | 834 | 0.0 | 0.0 | 32.44 | 32.2 | 4 (1.0) | 25 | bien |
| easy_pusher | 1300 (def) | 28 | 605 / 930 | 605 | 0.0 | 0 | 68.85 | 87.5 | 3 (2.7) | 23 | bien |
| floatplane | 1300 (def) | 42 | 1176 / 1740 | 1183 | 0.5 | 0 | 64.04 | 142.8 | 5 (7.4) | 47 | bien |
| fw_glider | 1200 (def) | 17 | 454 / 590 | 475 | v2 | 0.0 | 32.45 | 26.7 | 4 (0.5) | 56 | bien |
| fw_zagi | 900 (def) | 14 | 359 / 570 | 398 | v2 | 0.0 | 31.86 | 29.8 | 2 (2.0) | 59 | bien |
| glider | 1500 (def) | 26 | 582 / 760 | 566 | v2 | 0.18 | 70.3 | 56.5 | 3 (2.5) | 60 | bien; heredado de v2: foam: El perfil es demasiado fino para un ala plegada en la punta: 8.9 mm < 2·5 + 2 = 12 mm. Usa KFm (kfm2), una plancha más fina o un perfil más grueso. |
| golden_racer | 1000 (def) | 34 | 670 / 1050 | 650 | 0.6 | 0 | 79.61 | 78.7 | 3 (4.2) | 55 | bien |
| gull | 1150 (def) | 35 | 788 / 1190 | 778 | 0.6 | 0 | 119.51 | 115.9 | 4 (7.3) | 44 | bien |
| jet_edf | 700 (min) | 28 | 548 / 1200 | 565 | 0.9 | 0.0 | 63.56 | 54.2 | 3 (2.2) | 40 | bien |
| jet_edf | 900 (def) | 32 | 898 / 1940 | 885 | 0.6 | 0.0 | 282.77 | 254.8 | 4 (4.2) | 57 | bien |
| jet_edf | 1200 (max) | 48 | 1700 / 3130 | 1605 | 0.8 | 0 | 90.59 | 84.5 | 7 (5.1) | 31 | bien |
| jet_twin_tail | 900 (def) | 42 | 1253 / 2720 | 1209 | 0.6 | 0.0 | 100.3 | 183.9 | 5 (4.9) | 58 | bien |
| motoglider | 1300 (def) | 23 | 532 / 740 | 530 | v2 | 0.18 | 77.72 | 65.6 | 3 (2.3) | 70 | bien; heredado de v2: foam: El perfil es demasiado fino para un ala plegada en la punta: 9.8 mm < 2·5 + 2 = 12 mm. Usa KFm (kfm2), una plancha más fina o un perfil más grueso. |
| parasol | 1100 (def) | 38 | 834 / 1220 | 814 | 0.6 | 0 | 88.75 | 86.4 | 4 (8.1) | 69 | bien |
| profile3d | 950 (def) | 23 | 812 / 1320 | 838 | 0.6 | 0.0 | 46.69 | 45.3 | 3 (1.7) | 58 | bien |
| pylon | 950 (def) | 21 | 387 / 730 | 384 | 0.5 | 0.0 | 65.38 | 51.1 | 2 (1.6) | 53 | bien |
| sailplane_t | 1400 (min) | 26 | 371 / 560 | 366 | 0.5 | 0.0 | 117.73 | 103.4 | 2 (1.9) | 58 | bien |
| sailplane_t | 1900 (def) | 29 | 686 / 920 | 674 | 0.5 | 0.0 | 67.55 | 69.2 | 3 (3.6) | 37 | bien |
| sailplane_t | 2400 (max) | 44 | 1181 / 1460 | 1128 | 0.5 | 0.0 | 84.22 | 58.9 | 5 (3.9) | 44 | bien |
| sailplane_v | 1800 (def) | 26 | 618 / 910 | 597 | 0.0 | 0.0 | 73.05 | 68.4 | 3 (2.7) | 48 | bien |
| seaplane | 1000 (min) | 28 | 546 / 890 | 534 | 0.1 | 0.0 | 103.14 | 100.6 | 3 (3.9) | 47 | bien |
| seaplane | 1250 (def) | 29 | 864 / 1350 | 857 | 0.1 | 0.0 | 78.14 | 81.7 | 4 (5.5) | 68 | bien |
| seaplane | 1450 (max) | 35 | 1208 / 1750 | 1169 | 0.1 | 0.0 | 65.08 | 60.5 | 5 (2.6) | 21 | bien |
| sport | 1000 (def) | 23 | 645 / 1000 | 629 | v2 | 0 | 44.19 | 95.4 | 3 (1.1) | 58 | bien |
| stol | 1000 (def) | 22 | 506 / 710 | 496 | v2 | 0 | 40.07 | 96.8 | 3 (0.9) | 34 | bien |
| survey | 1300 (min) | 30 | 527 / 1050 | 533 | 0.6 | 0.0 | 21.3 | 17.8 | 3 (1.3) | 16 | bien |
| survey | 1700 (def) | 33 | 932 / 1730 | 941 | 0.6 | 0.0 | 41.42 | 35.4 | 5 (2.7) | 34 | bien |
| survey | 2400 (max) | 49 | 2004 / 3360 | 1948 | 1.8 | 0.0 | 38.07 | 28.6 | 9 (4.0) | 20 | bien |
| tandem | 850 (def) | 30 | 601 / 1020 | 602 | 3.0 | 0 | 57.02 | 127.7 | 3 (5.1) | 31 | bien |
| trainer | 1000 (def) | 23 | 551 / 740 | 536 | v2 | 149.8 | 68.54 | 57.9 | 3 (1.4) | 44 | bien; heredado de v2: solape vtail_1 ∩ fus_4: 149.8 mm³ |
| trainer_low | 1100 (def) | 32 | 715 / 1080 | 691 | 0.6 | 0 | 45.01 | 92.4 | 3 (2.2) | 45 | bien |
| triplane | 650 (min) | 42 | 575 / 950 | 557 | 0.6 | 0 | 87.85 | 90.3 | 3 (6.4) | 43 | bien |
| triplane | 850 (def) | 43 | 995 / 1570 | 968 | 0.6 | 0 | 306.74 | 259.7 | 5 (4.1) | 32 | bien |
| triplane | 1150 (max) | 58 | 1898 / 2750 | 1815 | 0.6 | 0 | 126.12 | 123.6 | 8 (7.9) | 59 | bien |
| twin | 1000 (min) | 35 | 515 / 890 | 494 | 0.6 | 0 | 40.82 | 36.9 | 2 (1.5) | 12 | bien |
| twin | 1300 (def) | 36 | 859 / 1390 | 839 | 0.6 | 0.0 | 2.54 | 115.0 | 4 (3.8) | 42 | bien |
| twin | 1700 (max) | 45 | 1583 / 2380 | 1488 | 0.6 | 0 | 50.26 | 47.7 | 6 (4.2) | 17 | bien |
| twin_boom | 1200 (def) | 34 | 716 / 1250 | 715 | 0.6 | 0 | 43.22 | 50.2 | 3 (2.2) | 62 | bien |
| warbird | 800 (min) | 26 | 392 / 670 | 390 | 0.6 | 0.0 | 43.13 | 40.7 | 2 (0.6) | 22 | bien |
| warbird | 1100 (def) | 31 | 783 / 1200 | 762 | 0.6 | 0.0 | 81.36 | 118.5 | 4 (3.5) | 59 | bien |
| warbird | 1600 (max) | 45 | 1827 / 2540 | 1690 | 0.6 | 0.0 | 70.58 | 66.3 | 7 (4.8) | 11 | bien |
| warbird_gull | 1150 (def) | 31 | 834 / 1270 | 818 | 0.6 | 0 | 54.49 | 59.2 | 4 (4.2) | 40 | bien |

Notas de esta tabla (22 dic 2026): es la suma de varias pasadas del mismo día, no una sola. Los diseños que cambiaron al arreglar algo (gull, triplane, biplane máx., canard mín., sailplane_t mín., seaplane mín., jet_edf) se repitieron con el código final; el resto se construyó antes de los últimos retoques (volumen exacto, hilos de OCC, apoyacabezas). Las cajas se vuelven a juzgar con las tolerancias finales. Los tiempos no sirven para el límite de 25 s: procesos fijados a 4 núcleos y otros equipos trabajando a la vez; `twin` (def) salió de la caché.
