# ME03.2D · selector experimental por hilo

Ejecutar `bash me032d/run.sh` desde la raíz con Linux x86-64 AVX2, g++, OpenMP, Python 3, unzip y patch. El script recompila B y C con nombres de símbolos separados, enlaza el selector D con ambas bibliotecas y deja los resultados en reports. Reemplaza los informes locales del mismo nombre. No modifica los núcleos. Las compilaciones se eliminan al finalizar.

La autocorrelación usa C. Polinomios y correlación cruzada comparten un historial por hilo de longitudes NTT efectivamente aceleradas. La primera longitud usa B. Al cambiar de longitud se usa C durante tres llamadas consecutivas al mismo tamaño y B desde la cuarta. La selección usa la potencia de dos que cubre n+m−1. Las entradas delegadas a ME03.1 no actualizan el historial. La API mantiene los códigos de ruta. me032_last_engine() indica 1 para B, 2 para C y 0 para ruta delegada, error o reinicio. me032_release() libera ambas cachés y reinicia el historial. me032_cache_bytes() suma el tamaño calculado de los datos de B y el de los vectores y tablas de C, sin asignador, objetos ni picos de reasignación. Presupone uso exclusivo mediante D.

Cada réplica verifica el conjunto de regresión en automático y con delegación forzada. La comprobación extra contrasta cada paso de las tres secuencias con B y la decisión prevista. Las entradas se reutilizan. No son casos estadísticamente independientes. Se prueban 100 semillas (320400 a 320499), datos densos con operandos de igual longitud, cinco tamaños de 256 a 4096, seis rondas y los seis órdenes posibles de B, C y D. Se reinician ambas cachés antes de cada implementación. Una CPU lógica, un hilo. El tiempo incluye la selección y las reconstrucciones dentro de la secuencia.

- fixed repite diez veces un tamaño previamente calentado.
- mixed recorre dos veces una permutación de los cinco tamaños después de calentar el ciclo.
- phase comienza con una llamada de calentamiento, mide ocho repeticiones del tamaño inicial, una permutación de cinco tamaños y ocho repeticiones de un tamaño final distinto.

Cada porcentaje es la mediana entre 100 semillas de 100 × (1 − mediana D / mediana referencia). Un valor negativo indica pérdida. Las victorias se cuentan por semilla. Los trabajos repiten las mismas semillas y GitHub asigna las máquinas. El estado verde indica corrección en las pruebas, sin imponer umbrales de velocidad.
