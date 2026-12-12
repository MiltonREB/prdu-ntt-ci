# ME03.3E2 · Tabla inversa opcional

Mismo protocolo de me033e/README.md, con tres semillas nuevas y solo la inversa negacíclica. INV512 añade a P512 un segundo Plan con generador inverso para evitar la inversión de posiciones posterior a la DIT. Se conserva la tabla directa para poder usar ambas direcciones. El coste de preparación y memoria incluye los dos planes. P512 mantiene el ordenamiento explícito. La referencia escalar es la misma. Se necesita AVX512F e IFMA para ambas variantes de PRDU. Ejecutar bash me033e2/run.sh run1 con las dependencias de .github/workflows/me033e2.yml.
