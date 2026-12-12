# ME03.2F · lotes independientes

F es una biblioteca de lotes sobre la versión E. No cambia los núcleos. La cabecera me032f.h define la interfaz C para autocorrelación, producto polinómico y correlación cruzada lineal con enteros de 64 bits. Cada fila tiene n entradas por operando y 2n−1 salidas. Usar regiones válidas, contiguas y disjuntas. En autocorrelación pasar b nulo. Se solicita la política automática de E, con su retorno a ME03.1 para casos no acelerables. En caso de fallo por fila se conservan las demás filas y se entrega el estado de cada una.

El límite de hilos es 1 o 2. Con dos permitidos se usa reparto estático OpenMP cuando hay al menos 4 filas, 2048 datos por operando en total, dos CPU lógicas disponibles y la llamada no está en una región paralela activa. El umbral es experimental y no se ha optimizado. Cada hilo retiene la caché de E. Dos hilos pueden retener hasta 262128 bytes de tablas y vectores juntos, además de entradas, salidas y otros gastos. No se ha validado la concurrencia de todas las rutas delegadas.

## Reproducción

En Linux x86-64 AVX2 con dos CPU, g++, OpenMP, Python 3, unzip y patch, desde la raíz de la rama ejecutar en un árbol limpio

```bash
git clone https://github.com/atcoder/ac-library.git acl
git -C acl checkout --detach d8ca7f26686f6c78d15d13ca438ea866526e87fb
bash me032f/run.sh
```

El script comprueba los hashes del paquete B y de las cabeceras ACL v1.5.1. Aplica los parches C y E a copias temporales. Los resultados quedan en reports. En reports/ME032F se incluyen las fuentes de E y F, las bibliotecas Linux, las dependencias y el manifiesto. Conservar libme032f.so y libme032.so junto a deps/build. Verificar con sha256sum -c SHA256SUMS dentro del directorio ME032F. AtCoder solo se usa en el comparador.

## Medición

Cada lote tiene ocho pares independientes de longitud común, con valores de −30 a 30, o solo ocho vectores para autocorrelación. Se usan las semillas 320600 a 320699, 20 por longitud de 256 a 4096 en potencias de dos, repetidas en ambos trabajos. Los controles adicionales verifican los umbrales, solapamiento de búferes, fallos parciales y filas impares. La suma directa escolar verifica una fila rotatoria por semilla y operación. La cota máxima 4096 × 30² permite reconstruir el signo con un módulo. Cada salida se compara con AtCoder y se comprueban las entradas fuera del tiempo medido.

Se compila con -O3, C++17, AVX2 en el comparador y funciones AVX2 especializadas en E. ACL usa convolution con modint998244353, conversión de entrada y salida centrada. Para correlación se invierte la primera entrada. En autocorrelación ACL realiza una convolución general y E explota la simetría. La prueba incluye las asignaciones internas de ACL y permite reutilizar planes calientes de E. Mide aplicaciones completas de estas interfaces en esta carga. No mide NTT aislada, ni el mejor algoritmo posible de cada biblioteca.

E1 recorre secuencialmente las ocho filas con E. F1 y F2 usan la misma API de lotes con uno y dos hilos. ACL1 y ACL2 usan el mismo adaptador externo con una y dos vías de ejecución entre filas. Se intenta seleccionar núcleos separados según la topología visible. Se registra en checks.log la afinidad disponible. No se garantiza aislamiento físico. Se calienta cada método, se alterna el orden en cinco rondas y se mide tiempo de pared por lote. summary.csv informa mediana entre semillas de 100 × (1 − mediana candidato / mediana referencia) y victorias estrictas. Las comprobaciones repetidas de coeficientes no son casos independientes. El estado verde exige corrección, no velocidad mínima.
