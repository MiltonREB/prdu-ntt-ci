# ME03.2O revisión 2 experimental

Linux x86-64 AVX2. Preparar ACL y opcionalmente HEXL como en .github/workflows/me032o.yml. En un equipo con al menos cuatro CPU disponibles ejecutar OMP_WAIT_POLICY=PASSIVE bash me032o/run.sh desde la raíz limpia. El argumento avx2 desactiva la vía AVX512. En reports/ME032O verificar sha256sum -c SHA256SUMS, conservar juntas las bibliotecas y deps/build, incluir me032o.h y enlazar con -lme032o.

## Selección

me032o_batch conserva el contrato y los límites de precisión de N. A partir de ocho filas, el modo predeterminado usa N, que obtuvo mejores tiempos para ocho filas en la campaña 48933824796. El umbral se extrapola a lotes mayores. Para priorizar las tablas compartidas, llamar a me032o_compact(1) en el hilo de cálculo y volver al modo predeterminado con me032o_compact(0). Al cambiar de modo se conservan ambas cachés. Liberar la caché anterior con me032o_workspace(1) o con me032m_workspace(4,1) para la ruta por filas de N si se necesita recuperar memoria.

En la vía compartida, desde 65536 hasta 4194304 elementos por operando, con dos o cuatro trabajadores, todas las filas comparten tablas de raíces y cocientes. Si hay menos filas que hilos se forman grupos y cada grupo transforma una fila. Con al menos tantas filas como hilos se reparten filas completas, sin barreras internas. Solo se reservan vectores para las filas simultáneas. Cada hilo llamante conserva su propia memoria. me032o_workspace(1) devuelve los bytes de tablas y vectores retenidos por O y los libera. No se mide RSS ni la memoria de las rutas delegadas. El máximo no es un límite global para varios llamantes.

La cota conservadora se comprueba para todo el lote. Si no basta, se delega en N, que comprueba las filas individualmente. También se delegan las llamadas pequeñas, las anidadas y las de un trabajador. me032o_block permite escoger 1024, 4096 o 16384 posiciones por bloque y 0 restaura 4096. El ajuste es por hilo.

## Prueba

Cada fila del resumen corresponde a un tamaño, una cantidad de filas y una operación. 0 es autocorrelación, 1 producto lineal y 2 correlación cruzada. Dos semillas, calentamiento y orden rotado con una ronda por método. Se comprueban todas las salidas con AtCoder. Se incluyen conversiones de entrada y salida. La columna O_us usa 4096. Los porcentajes son medianas entre semillas de 100 × (1 − tiempo candidato / tiempo referencia) con la mediana de rondas de cada método. Positivo significa menor tiempo. gainN y gainHEXL comparan O con N y HEXL respectivamente. Las otras dos ganancias comparan los bloques alternativos con 4096.

Ambos motores PRDU tienen un máximo de cuatro trabajadores. N_workers muestra el uso efectivo de N y se exige que O use cuatro. Para cuatro u ocho filas compatibles se ejecuta Intel HEXL con cuatro trabajadores OpenMP y un plan independiente por hilo. La referencia externa usa dos transformadas directas y una inversa, con inversión de una entrada para correlaciones. PRDU dispone de autocorrelación especializada. NA indica ausencia de comparación. Los resultados son en caliente, no incluyen la creación de planes. Los registros MEM se leen después de las tres operaciones y antes de liberar las cachés. No representan el consumo total del proceso.

La revisión 2 evalúa con semillas nuevas. auto_vs_N y auto_vs_HEXL miden la política predeterminada, incluida la delegación de ocho filas. O_us, gainN, gainHEXL y los ensayos de bloques siguen midiendo la vía compartida explícita. Las pruebas alternan las dos vías en caliente y O_bytes solo mide los vectores y tablas de la vía compartida.
