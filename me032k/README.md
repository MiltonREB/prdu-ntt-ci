# ME03.2K experimental

Linux x86-64 AVX2. Preparar ACL y opcionalmente HEXL como en .github/workflows/me032k.yml. Desde la raíz limpia ejecutar bash me032k/run.sh o bash me032k/run.sh avx2. En reports/ME032K verificar sha256sum -c SHA256SUMS y conservar juntas las bibliotecas y deps/build.

## Uso

Incluir me032k_auto.h y enlazar con -lme032k_auto. El nombre libme032k.so ya designa un núcleo privado de J2, que requiere AVX512F. Usar solo la interfaz automática. me032k_auto_batch sigue el contrato de me032i_batch, incluidos los límites de precisión y longitud. Por defecto delega en I. La calibración es optativa para productos repetidos de un par de vectores con un trabajador. Las correlaciones, los lotes y las demás configuraciones siguen en I.

En el hilo de cálculo, llamar una vez a me032k_tune(n) antes de repetir el producto. Devuelve 0 para I, 1 para J2 o −1 si falla. me032k_choice(n) consulta la decisión y me032k_reset() borra las decisiones del hilo. Recalibrar si se cambia de procesador. Se reutilizan las tablas por hilo de I y J2. Tener ambos planes residentes puede requerir más memoria que I solo.

Solo se calibran potencias de dos entre 256 y 262144 en equipos AVX512F. En las longitudes superiores I fue más rápido en ambas réplicas AVX512 de J2. Sin AVX512F ambos delegan en G. J2 emplea IFMA desde 1024 si está disponible. La calibración usa vectores sintéticos densos, dos pares de calentamiento y ocho pares medidos con orden alternado. Se comparan todas las salidas. Para elegir J2 se exigen seis victorias y una reducción mediana de al menos 3 %.

## Interpretación

La evaluación usa semillas separadas, un hilo fijado, planes calientes y producto lineal centrado con signo. ACL comprueba todas las salidas y se verifican siete coeficientes por semilla mediante suma directa. Se mide dos veces cada posición de cada método en el orden de ejecución por semilla. HEXL se omite a longitud máxima por la restricción de su NTT negacíclica. El éxito de CI exige exactitud y ejecución completa.

summary.csv resume medianas entre semillas de 100 × (1 − tiempo K / tiempo de referencia) usando la mediana de rondas por semilla. Un porcentaje positivo indica ahorro. K_us excluye la calibración. tune_us mide una invocación en el estado de caché del ensayo. break_even_calls estima el coste de calibrar dividido por el ahorro mediano en ns cuando se eligió J2 y hay ahorro. NA indica ausencia de estimación o comparación. net100_pct y net1000_pct modelan el ahorro respecto a I al repartir la calibración entre 100 y 1000 llamadas. Son proyecciones y no ejecuciones de esos lotes. Al elegir I las diferencias de tiempo reflejan la variabilidad de la medición y el coste del selector.

## Series cronometradas

series.csv registra tiempos reales acumulados a 100 y 1000 productos de los mismos vectores. Se cobra una calibración por serie de K. choice=0 corresponde a I y choice=1 a J2. Se alterna qué motor empieza en cada una de cuatro repeticiones, sin vaciar los planes entre series. Las dos lecturas pertenecen a la misma serie. Se comprueba la igualdad de la última salida y el aislamiento del selector entre hilos. A diferencia de summary.csv, estos datos incluyen el coste de calibrar en el intervalo medido.
