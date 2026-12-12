# ME03.2L experimental

Linux x86-64 AVX2. Preparar ACL en acl con la revisión de .github/workflows/me032l.yml y ejecutar bash me032l/run.sh desde la raíz limpia. El argumento avx2 fuerza la ruta G de I. En reports/ME032L ejecutar sha256sum -c SHA256SUMS y conservar las bibliotecas y deps/build juntas. Incluir me032l.h y enlazar con -lme032l. Las reglas de memoria, entradas y precisión de I siguen vigentes.

## Calibración

Cada hilo tiene una serie activa. Llamar a me032l_begin(n, llamadas_previstas, nullptr) al iniciar una serie de productos densos homogéneos. Ejecutar me032l_batch con la misma firma de I. Las correlaciones, los lotes, los tamaños distintos y varios trabajadores delegan en I. Cambiar de serie descarta la decisión anterior de ese hilo.

Solo se aprende con AVX512F y potencias de dos de 256 a 262144. Sin perfil válido, por debajo de 256 llamadas previstas se usa I. Para series largas las primeras 18 llamadas útiles alternan I y J2 en pares, invirtiendo el orden entre pares. Tras descartar el primer par, se exige que J2 gane al menos seis de ocho y que la mediana de reducción sea al menos 3 %. Los pares pueden usar datos diferentes. Si el coste de los datos varía de forma sistemática, la selección puede sesgarse. Tras 512 usos de la decisión se repite el aprendizaje. El umbral es experimental.

## Reutilización

me032l_export guarda en un búfer de 64 bytes una decisión completa y devuelve 1. Devuelve 0 si no está lista. La aplicación puede persistir esos bytes y pasarlos a me032l_begin en otro proceso. Validar primero la longitud del búfer. Un retorno 2 confirma la restauración. Se comprueban fabricante y firma CPUID, ruta de instrucciones, tamaño, revisión de formato, huella de bibliotecas y código, y suma de control. La comprobación detecta corrupción accidental y no autentica el origen. Usar perfiles propios. Los registros carecen de datos de entrada. La firma puede coincidir entre equipos de la misma familia. Reaprender tras cambios de carga o afinidad.

## Medición

Un proceso entrena cinco perfiles y otro evalúa con semillas distintas, en el mismo núcleo lógico. Cada fila de test.csv mide cuatro series de producto con vectores idénticos y orden rotado. Se incluyen la preparación de cada selector, la calibración de K, el aprendizaje de L y la validación en memoria del perfil para reuse. Quedan fuera la lectura de disco y el entrenamiento anterior del perfil. El coste de planes ya residentes puede variar. Cada tamaño y longitud se repite cuatro veces. summary.csv presenta la mediana de 100 × (1 − tiempo candidato / tiempo de referencia). Positivo significa menor tiempo. Los controles usan ACL en cada una de 90 entradas variables y al final de cada serie. Si restored vale 0 se mide la ruta de respaldo. El éxito de CI exige exactitud, no velocidad.
