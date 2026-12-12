# ME03.2G · ensayo de escalabilidad y producto polinómico

Biblioteca experimental Linux x86-64 con AVX2. Usar me032g.h y libme032g.so junto con deps/build. Se mantiene la disposición de lotes de F. Cada fila es independiente y mide de 1 a 65536 elementos. Para entradas mayores de 4096 se admite únicamente la ruta modular acelerada con cota suficiente n × max|a| × max|b| ≤ 499122176, con b=a en autocorrelación. Para ellas la ruta no disponible devuelve estado de fila 2. En longitudes menores se mantiene la delegación anterior. Las tablas y vectores pueden retener aproximadamente 2 MiB por hilo a longitud máxima. El máximo de hilos permitido es 1, 2 o 4. Desde cuatro filas y 2048 entradas totales se admiten dos hilos. Desde ocho filas y 16384 entradas totales se admiten cuatro si están disponibles. Umbrales experimentales, reparto estático.

## Reproducción

Preparar ACL como en me032f/README.md. Ejecutar bash me032g/run.sh desde la raíz en Linux con AVX2 y al menos dos CPU disponibles. Para probar las bibliotecas externas seguir el trabajo external de .github/workflows/me032g.yml e invocar bash me032g/run.sh external con HEXL_DIR definido. Los resultados en reports se reemplazan en cada ejecución. El subdirectorio ME032G contiene las dependencias, las fuentes reconstruidas y la biblioteca. Verificar con sha256sum -c SHA256SUMS dentro de él.

## Interpretación

En scaling se comparan lotes de ocho filas densas con límites de uno, dos y cuatro trabajadores y ACL con el mismo número efectivo que la última opción. Gauto indica el límite cuatro, no siempre cuatro trabajadores. Con dos activos, Gauto frente a G2 mide variación entre repeticiones. El planificador puede asignar CPU lógicas que compartan núcleo. Ver checks.log y host.txt. En 256 se ensayan 100 semillas. Se usan 10 en los demás tamaños hasta 4096 y tres en tamaños superiores. Los trabajos repiten entradas.

En external se ensaya una sola multiplicación por llamada, un hilo, cinco semillas por tamaño. Se usa el módulo 998244353 con datos de −30 a 30. ACL usa convolution con modint. HEXL v1.2.5 usa dos transformadas directas, multiplicación modular e inversa con longitud potencia de dos ≥ 2n−1. El relleno evita el plegado negacíclico. FLINT usa _nmod_poly_mul. Las cuatro rutas reciben enteros con signo y entregan coeficientes centrados. Las conversiones y asignaciones internas se cronometran. Los planes y búferes reutilizables se precalientan. Es una comparación de estas interfaces y cargas. No mide el rendimiento de una NTT aislada.

Cada combinación genera datos con mt19937 y semilla 320700 + índice + 101n. Se calienta una vez y se miden cuatro rondas de orden balanceado. Se contrasta toda la salida con ACL y siete coeficientes de la primera fila mediante suma directa. Se informa la mediana entre semillas de 100 × (1 − mediana de tiempo G / mediana de referencia). Valores negativos son pérdidas. El éxito de CI requiere exactitud y controles de ejecución, sin umbral de velocidad.
