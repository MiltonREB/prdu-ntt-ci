# PRL-06 — Enmienda prospectiva: sonda de saturación del contenedor

**Fecha:** 2026-12-11
**Ámbito:** campañas futuras de C07. No reescribe ningún resultado histórico.

## Motivo

La campaña hospedada del 11-12-2026 (run `48792692731`, `ubuntu-latest`) falló el paso
`Build and exercise private Docker image` con:

```
AssertionError: native saturation failed with HTTP statuses [200, 200, 200, 200, 200, 200, 200, 200, 200, 200]
```

La imagen se construyó y arrancó correctamente; 40 de las 41 comprobaciones del API pasaron. La única que
falló fue `native-saturation`, que exige observar **a la vez** respuestas 200 y 503.

## Causa medida

La sonda lanzaba **10** peticiones simultáneas de longitud 2^20 contra un servicio con 1 trabajador, cola
de 8 y semáforo de admisión de 9 con 50 ms de espera. La primera llamada construye el plan (≈100–200 ms);
las siguientes reutilizan el plan en caché y tardan ≈20–30 ms. En un runner rápido, una plaza se libera
dentro de la ventana de 50 ms y la décima petición **también** es admitida. Las latencias observadas
(53–200 ms) confirman ese solapamiento.

No es un defecto del producto: el límite de admisión funciona; la sonda de 10 no lo ejerce en hardware
rápido.

## Cambio prospectivo

La sonda pasa a lanzar **32** peticiones simultáneas de 2^20, con barrera de sincronización. La aceptación
sigue exigiendo:

- al menos una respuesta **200** con salida completa y longitud declarada correcta;
- al menos una respuesta **503** de capacidad;
- todas las respuestas válidas y ninguna distinta de 200/503.

Con 32 peticiones y 9 plazas, el límite se ejerce con independencia de la velocidad del runner.

## Lo que no cambia

- El límite del contenedor (1 GiB, 2 CPU) y el contrato del API.
- Las 32 peticiones secuenciales de estabilidad y el resto de comprobaciones.
- Los resultados históricos de C07, que se conservan intactos.

## Evidencia

- `prl/evidence/PRL06_C07_SATURATION_AMENDMENT_20261211.json` (registro máquina).
- Resultado del run fallido: artefacto `prl06-audit-Linux`, `prl06-results/docker/api-result.json`.
