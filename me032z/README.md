# ME03.2Z
Desde la raíz en Linux AVX2 con dependencias de .github/workflows/me032z.yml ejecutar OMP_WAIT_POLICY=PASSIVE bash me032z/run.sh run1. Sin argumento se ejecuta la prueba reducida. Verificar con sha256sum -c SHA256SUMS en reportsZ.

La API de me032z.h conserva la firma y los controles de Y. La copia de la segunda entrada ocupa 2n bytes si sus magnitudes son como máximo 32767 y caben en el presupuesto por hilo llamador. En otro caso se recalcula sin usar la copia. El presupuesto excluye tablas, vectores de trabajo y otros gastos del proceso. Se compara la entrada completa antes de reutilizar. me032z_clear libera la sesión.

Las llamadas con copia activa usan bloques de 4096. Sin copia se miden 4096, 16384, 16384 y 4096. Se cambia a 16384 si reduce el tiempo agregado más de 3 %. Dos tiempos sucesivos superiores al 115 % de la referencia reinician la selección. Son umbrales experimentales. Los trabajadores se fijan externamente para comparar con igual presupuesto.

Se sigue el protocolo de me032y/README.md con nuevas semillas, incorporando Z y controles de magnitud y límite de memoria. copy_peak_bytes registra el máximo de la copia al finalizar cada llamada para Y y Z, y -1 en las demás variantes. blocks contiene b y doce códigos para Z, 1 para 4096 y 4 para 16384. Cada método se ejecuta en un proceso separado. La planificación de FFTW está incluida en la primera llamada.
