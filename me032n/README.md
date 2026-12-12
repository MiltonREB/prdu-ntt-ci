# ME03.2N experimental

Linux x86-64 AVX2. Preparar acl con la revisión de .github/workflows/me032n.yml y ejecutar OMP_WAIT_POLICY=PASSIVE bash me032n/run.sh desde la raíz limpia con al menos dos CPU disponibles. El argumento avx2 fuerza las mariposas de 256 bits. En reports/ME032N verificar sha256sum -c SHA256SUMS. Mantener las bibliotecas y deps/build juntas, incluir me032n.h y enlazar con -lme032n.

## Uso

me032n_batch mantiene la interfaz de M. El máximo de trabajadores es 1, 2 o 4. Para una sola fila desde 65536 hasta 4194304 elementos por operando se utiliza un equipo interno de dos o cuatro trabajadores según la disponibilidad y el máximo solicitado. Con un trabajador, lotes, longitudes inferiores o dentro de otra región paralela se delega en M. Consultar used después de una operación correcta. Se conservan las restricciones de separación, precisión y longitud de M. Para la ruta con signo se exige n por ambos máximos absolutos ≤ 499122176.

Los trabajadores comparten un único plan y vectores del hilo llamante. Una región OpenMP abarca las etapas grandes y los bloques independientes de 4096 posiciones. Para producto y correlación cruzada se agrupan las últimas etapas directas, el producto espectral y las primeras etapas de retorno dentro del bloque. La autocorrelación sincroniza las parejas espectrales reflejadas entre bloques. me032n_workspace(1) devuelve bytes de tablas y vectores del núcleo interno del hilo y los libera. Las rutas de respaldo conservan las cachés propias de M, consultables con me032m_workspace. El valor no incluye entradas, salidas ni RSS del proceso.

## Medición

op 0 es autocorrelación, 1 producto lineal, 2 correlación cruzada. Tres semillas por tamaño y operación. Se calientan los métodos antes de rotar su orden. Cada salida completa se verifica con ACL fuera del intervalo cronometrado. Los controles de frontera incluyen longitudes irregulares y rechazo de INT64_MIN. summary.csv muestra la mediana entre semillas de las medianas de rondas en microsegundos. gain2 y gain4 son medianas entre semillas de 100 × (1 − tiempo N / tiempo M de un trabajador). wins cuenta semillas con menor tiempo. NA indica ausencia de medida. El estado verde exige exactitud y ejecución completa. El ensayo compara paralelismo interno contra la referencia de M de un hilo. No evalúa bibliotecas externas de varios hilos.
