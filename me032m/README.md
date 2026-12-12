# ME03.2M revisión 3 experimental

Linux x86-64 AVX2. Preparar acl y opcionalmente HEXL como en .github/workflows/me032m.yml y ejecutar OMP_WAIT_POLICY=PASSIVE bash me032m/run.sh desde la raíz limpia. El argumento avx2 fuerza G. En reports/ME032M verificar sha256sum -c SHA256SUMS. Mantener las bibliotecas y deps/build juntas. Incluir me032m.h y enlazar con -lme032m. El contrato de entradas y precisión sigue el de L e I.

## Lotes

me032m_batch recibe el máximo de trabajadores. Se distribuyen filas independientes. Por defecto usa un trabajador en 8 filas de 256 con AVX512F, OMP_WAIT_POLICY=PASSIVE explícito al iniciar y GOMP_SPINCOUNT sin definir. Usa el criterio de L en los demás casos. Esta decisión se basa en la campaña 48932492523 con OMP_WAIT_POLICY=PASSIVE. Para habilitar el aprendizaje experimental en el hilo llamar a me032m_learn(). me032m_reset() restaura el modo predeterminado. Solo aprende para lotes con al menos cuatro filas, 256 elementos por fila y 2048 en total. Cuatro trabajadores requieren ocho filas y 16384 elementos en total. Solo se usan opciones compatibles con la CPU y el máximo solicitado. Para otras configuraciones se delega en L, incluido el aprendizaje individual de productos si se inició con me032l_begin.

El selector guarda por hilo una configuración de operación, longitud, cantidad de filas y opciones de paralelismo. Cuenta seis usos de cada opción en orden rotado y descarta el primero. Para subir de uno a dos o cuatro trabajadores exige al menos un 3 % de ahorro respecto al mejor tiempo mediano retenido. Cambiar de configuración elegible reinicia el aprendizaje. me032m_selected devuelve 0 si no hay una decisión guardada. Usar entradas homogéneas y reiniciar tras cambios de carga.

me032m_workspace(workers,release) suma los bytes de tablas y vectores de las cachés de G, P y K interno en los hilos participantes de OpenMP. Si release es distinto de cero, libera esas cachés y reinicia el selector de trabajadores. Llamar entre lotes fuera de regiones paralelas. No mide RSS, otros equipos de hilos ni los búferes de la aplicación. Devuelve SIZE_MAX para argumentos inválidos o llamadas anidadas en una región activa.

## Resultados

op 0 es autocorrelación, 1 producto, 2 correlación cruzada. Los porcentajes positivos indican ahorro. Cada lote tiene ocho filas. train y batch usan el modo opcional. train registra los lotes de aprendizaje. batch compara ocho rondas posteriores en orden rotado con las opciones fijas disponibles y revisa todas las salidas con ACL. vs_L usa el máximo alcanzable por la regla de L. Las transiciones de equipos OpenMP afectan a estas mediciones.

series compara cuatro pares de series de 32 lotes consecutivos, alternando el orden y reiniciando M. Evalúa el modo predeterminado sin aprendizaje y conserva la memoria entre series. En raw.csv four_us registra el tiempo de L con máximo solicitado de cuatro. En summary.csv vs_L es la mediana de los cuatro ahorros porcentuales. Se verifica la salida final de cada serie.

single mide una fila con un hilo, cuatro rondas en caliente y dos semillas. Usa L sin calibración, con la ruta de I. HEXL calcula la convolución lineal por dos transformadas directas y una inversa, invirtiendo una entrada para correlación. PRDU dispone de autocorrelación especializada. Se incluyen conversiones y se verifica cada salida con ACL. La última longitud no admite la raíz negacíclica exigida por HEXL. NA indica medición ausente o no aplicable. El estado verde solo exige ejecución y exactitud.
