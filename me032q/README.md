# ME03.2Q · selector experimental para Linux x86-64 AVX2

Ejecutar desde la raíz con ACL en acl/ (revisión y dependencias en .github/workflows/me032q.yml). Usar OMP_WAIT_POLICY=PASSIVE bash me032q/run.sh run1. Sin argumento se realiza una prueba reducida. Los informes y las bibliotecas quedan en reportsQ/. Verificar allí con sha256sum -c SHA256SUMS.

La API me032q_batch antepone el modo al contrato de O. me032q_route indica la ruta elegida antes de ejecutar. Q0 prioriza latencia, Q1 intenta reducir CPU en lotes medianos y autocorrelaciones pequeñas y Q2 limita el trabajo a un hilo mediante P1. No hay garantía de memoria mínima. El selector es determinista por forma y presupuesto, con calibración heredada cuando usa P0. Los núcleos anteriores permanecen intactos.

Reglas fijadas a partir del ensayo P. Con una CPU se usa P1. Con una fila desde 524288 se usa O. Para cuatro o más filas hasta 65536 se usa J. Q1 amplía J a lotes de cuatro a siete filas y aplica P1 a una fila de autocorrelación hasta 65536. El resto usa P0.

Evaluar por separado las 27 configuraciones previas con semillas nuevas y 18 configuraciones reservadas (lista new en measure.py). Comparar Q0 y Q1 contra P0 por pares dentro de cada réplica. Ahorro porcentual = 100 × (1 − Q/P0). Informar mediana de los pares, victorias, peores pérdidas y CPU acumulada entre hilos. Q2 es un control serial. Se admite que dos políticas elijan el mismo núcleo. En esos casos las diferencias reflejan principalmente ruido.

Métricas y referencia como en me032p/README.md. Cada fila resume 12 llamadas, las cinco últimas para tiempo en caliente y CPU. El RSS incluye intérprete, datos y validación. ACL verifica todos los coeficientes y siete por fila se cotejan por suma directa. La prueba falla si hay discrepancias. La mejora de velocidad se analiza aparte.
