# ME03.2P experimental

Linux x86-64 AVX2. Preparar ACL, HEXL y las dependencias de .github/workflows/me032p.yml. Ejecutar OMP_WAIT_POLICY=PASSIVE bash me032p/run.sh run1 con cuatro CPU disponibles. Sin HEXL_DIR se omiten HEXL, FFTW y FLINT. Con argumento local se reduce la cuadrícula. En reports/ME032P ejecutar sha256sum -c SHA256SUMS y mantener las bibliotecas y deps/build juntas. Incluir me032p_policy.h y enlazar con -lme032p_policy. libme032p.so es un núcleo interno anterior.

## Política

prdu_p_batch añade un primer argumento a la interfaz de O. Conserva su contrato de precisión, límites y memoria. El modo 0 prioriza rendimiento usando O y desde ocho filas N. El modo 1 limita el equipo a un trabajador, favoreciendo la reutilización de una sola caché. El modo 2 usa tablas compartidas, con máximo de dos trabajadores para tres a siete filas. Los nombres expresan una intención, no garantizan el mínimo de tiempo o memoria. Las cachés se conservan al cambiar de modo. El reinicio prdu_p_reset solo descarta la decisión de bloque del hilo.

Con la vía compartida se excluye la primera llamada del aprendizaje, se alternan 4096 y 16384 posiciones en las seis siguientes y se elige 16384 si ahorra más del 2 % en mediana. El aprendizaje se reinicia al cambiar de forma, operación o equipo en esa vía. Las llamadas pequeñas y los casos sin paralelismo se delegan en N. G y H se compilan con el límite ampliado de I. K calibra solo en producto individual con límite de un trabajador. L recibe la longitud prevista de 12 llamadas en ese caso. Los motores se usan con sus políticas predeterminadas, sin perfiles previos.

## Medición

Cada combinación se ejecuta en un proceso hijo distinto, en orden aleatorio reproducible. El límite de CPU se aplica con afinidad. Las entradas son enteros uniformes de −10 a 10. op 0 es autocorrelación, 1 producto y 2 correlación cruzada. Se comprueban las salidas completas de cada llamada con ACL y siete coeficientes por fila mediante suma directa. La propia ACL solo dispone del control independiente parcial. FFTW y SciPy calculan en doble precisión y redondean. Las referencias externas aplican convolución general con inversión de la primera entrada para correlaciones. Se reparten filas entre hilos. SciPy usa su parámetro workers, para el que se informa el límite solicitado. En PRDU la autocorrelación usa simetría.

Cada fila de metrics.csv resume 12 llamadas con las mismas entradas. cold_us incluye la preparación de planes y calibración explícita, no la carga de bibliotecas ni la generación de vectores. total12_us suma los tiempos de ejecución sin validación. median_us, min_us, max_us, cpu_us y cv_pct usan las últimas cinco. La CPU se mide por proceso, sumando hilos. base_kib y peak_kib son máximos RSS antes y después del ensayo, incluido intérprete, datos y validación. No miden memoria exclusiva del núcleo. El éxito de CI exige igualdad de resultados, no mejoras de rendimiento.
