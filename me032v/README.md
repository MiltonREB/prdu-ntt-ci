# ME03.2V · salida fusionada de la DIT

Desde la raíz con ACL y las dependencias de .github/workflows/me032v.yml, ejecutar OMP_WAIT_POLICY=PASSIVE bash me032v/run.sh run1 en Linux AVX2 con cuatro CPU. El modo local sin argumento usa una cuadrícula reducida y omite FFTW si falta la cabecera. Verificar con sha256sum -c SHA256SUMS en reportsV. Conservar las bibliotecas junto con deps/build.

me032v_batch conserva el contrato y la calibración de bloques de U. Reemplaza la escritura intermedia de las últimas mariposas DIT por normalización, centrado y escritura al destino. Cada hilo posee columnas disjuntas. Para autocorrelación se omiten las ramas superiores que no intervienen en la salida simétrica. Se generan versiones AVX2 y AVX-512F. me032va_batch conserva el selector de UA con T para 4 o más filas entre 65536 y 131072 y V en los demás casos.

Se contrastan diez formas de control y 27 configuraciones cronometradas. Doce llamadas en proceso aislado por método, orden aleatorio reproducible, mediana de las últimas cinco para tiempo y CPU. Pico RSS del proceso completo. Se compara cada salida con ACL y se cotejan siete coeficientes por fila con suma directa. La primera llamada incluye preparación de planes. La verificación queda fuera del tiempo.

En una fila se miden FFTW de doble precisión con FFTW_ESTIMATE y redondeo a entero, con 1 y 4 hilos solicitados al plan, usando espectro de potencia para autocorrelación. Para esas dos referencias used indica hilos solicitados. El paralelismo efectivo puede variar con el plan y la fase. La columna cpu_us suma el tiempo del proceso. La comparación con FFTW cubre solo cuatro longitudes de una fila. Los modos V y VA comparten núcleo en esas longitudes.
