# Enmienda de protocolo · muestreo de C08 y puerta de arranque

**Documento:** PRL06-PROTOCOL-AMENDMENT-20261212-SAMPLING
**Estado:** APROBADA CON CAMBIOS — decisión del propietario del 12 de diciembre de 2026
**Revisión:** 3 — incorpora las precisiones del propietario sobre afinidad, agregación y percentiles
**Alcance:** campañas de validación ejecutadas después de la fecha de aprobación
**No modifica:** la aprobación de la versión 1.0.0, que conserva su evidencia original

---

## 1. Motivo

La puerta C08 exige que la mediana pareada del candidato frente al brazo de referencia no supere
1,10 en cuatro longitudes y tres recuentos de hilos. En la campaña del release, la configuración
más ajustada fue 4096 con cuatro hilos, con ratios entre 1,06 y 1,09 según la corrida.

Al medir el mismo código con tres métodos distintos el mismo día y en la misma máquina, los
resultados discrepan:

| Método de muestreo | Ratio a 4096 con un hilo |
|---|---:|
| Lotes de llamadas en un proceso ya caliente | **0,90** (el candidato es más rápido) |
| Proceso limpio, segunda llamada cronometrada | **1,02** (empate) |
| Arnés de la campaña | **1,05 – 1,09** (el candidato es más lento) |

Datos de soporte, con 24 procesos limpios por brazo a 4096 con un hilo:

| Brazo | Preparación | Primera llamada | Segunda llamada | Fallos de página en la segunda |
|---|---:|---:|---:|---:|
| Candidato | 3.483 µs | 204,8 µs | 123,2 µs | 0 |
| Referencia | 574 µs | 130,1 µs | 120,8 µs | 0 |

La cifra de la campaña no se reproduce fuera de su propio arnés y depende de condiciones de
muestreo que el protocolo actual no fija. La puerta se llama «velocidad de transformada» y está
midiendo, en parte, arranque y varianza de una sola llamada.

---

## 2. Especificación definitiva del muestreo

| Parámetro | Valor aprobado |
|---|---|
| Calentamiento | **3 llamadas** sin cronometrar |
| Semillas | **36** |
| K a 4.096 | **50** |
| K a 100.000 | **20** |
| K a 500.000 | **5** |
| K a 4.194.304 | **5** |
| Agregación | **mediana de ratios pareados por semilla** |
| Afinidad | **según la cantidad de hilos** |
| Umbral C08 | **≤ 1,10, sin cambios** |
| Intervalo de confianza | **95 %, informativo** |
| Percentiles | **p10, p50 y p90** |
| Tiempos individuales | **conservación íntegra** |
| Compatibilidad histórica | **obligatoria** |

### 2.1 Unidad de muestra

Por cada semilla y por cada brazo:

1. Se crea el plan (o el motor) en un proceso limpio.
2. Se ejecutan **3 llamadas de calentamiento** sin cronometrar.
3. Se ejecutan **K llamadas cronometradas**.
4. La muestra del brazo es la **mediana de esas K llamadas**.

### 2.2 Agregación

Por cada semilla se calcula **un ratio pareado**:

```
ratio_semilla = muestra_candidato(semilla) / muestra_referencia(semilla)
```

La cifra de la configuración es la **mediana de los 36 ratios pareados**.

**No es el cociente de las medianas globales.** Son operaciones distintas y pueden dar resultados
distintos cuando los brazos tienen varianzas diferentes. La implementación actual ya calcula
ratios pareados por semilla y este documento lo fija explícitamente para que no se confunda.

### 2.3 Afinidad

La afinidad se fija **según la cantidad de hilos de la prueba**, no a un núcleo único:

| Hilos de la prueba | Núcleos asignados |
|---|---|
| 1 | 1 núcleo |
| 2 | 2 núcleos distintos |
| 4 | 4 núcleos distintos |

La selección usa la **topología física** del sistema (`/sys/devices/system/cpu/cpuN/topology`),
no identificadores lógicos consecutivos: con hyperthreading, dos CPU lógicos pueden compartir un
mismo núcleo físico y elegirlos daría dos hilos sobre un núcleo.

Se toma **un CPU lógico por núcleo físico** hasta completar la cantidad de hilos pedida. Si no hay
suficientes núcleos físicos disponibles, se usan los lógicos restantes y la configuración queda
marcada como `topology_available: false`.

Después de aplicar la afinidad se **verifica la máscara efectiva** con `os.sched_getaffinity(0)` y
se registra junto con la pedida. Cada configuración parte de la máscara inicial del proceso: la
afinidad se acumula, y sin ese reinicio una prueba de un hilo dejaría sin núcleos a la siguiente.

En Windows, con la máscara de afinidad del proceso. Fijar un solo núcleo con dos o cuatro hilos
mediría contención artificial y no es lo aprobado. Si una plataforma no admite afinidad, el informe
lo declara y la muestra se marca como no afinada.

### 2.4 Intervalo de confianza

Se publica un intervalo del **95 %** sobre la mediana de los ratios pareados, por remuestreo
bootstrap sobre las 36 semillas. Es **informativo**: se informa, no decide la puerta.

### 2.5 Percentiles y tiempos individuales

Cada muestra guarda sus **K tiempos individuales** y de ellos se publican **p10, p50 y p90**.

Los percentiles de lotes pequeños (K = 5) son **diagnóstico**, no estimaciones robustas de las
colas de la distribución. Sirven para detectar una muestra anómala, no para afirmar cómo se
comporta el percentil 90 real.

### 2.6 Compatibilidad histórica

- La clave `warm` de cada medición sigue conteniendo la mediana, con la misma forma que hoy, para
  que los lectores existentes y las evidencias anteriores sigan funcionando.
- Los campos nuevos se añaden aparte: tiempos individuales, percentiles e intervalo.
- Las campañas anteriores conservan su formato y no se reinterpretan con las reglas nuevas.

### 2.7 Lo que no cambia

- El umbral de 1,10.
- Las longitudes, los recuentos de hilos y la estructura de campaña primaria e independiente.
- La verificación de exactitud obligatoria antes de cronometrar.
- Las puertas C01 a C07 y C09 a C12.

---

## 3. Puerta nueva: C13, arranque

| Elemento | Definición |
|---|---|
| Métrica | tiempo desde la creación del motor hasta el primer resultado exacto |
| Presupuesto | **≤ 10.000 µs** |
| Medición | 24 procesos limpios, mediana |
| Estado actual medido | candidato 3.483 µs · referencia 574 µs |

C13 no sustituye a C08 ni la relaja: añade una medición que hoy no existe y que el producto
necesita declarar.

---

## 4. Re-medición

Se corren **dos campañas completas** con el mismo protocolo enmendado:

1. **Versión 1.0.0** — el release ya aprobado.
2. **Candidato J** — la línea v2.

Del informe deben publicarse las cuatro cifras juntas:

| | Protocolo actual | Protocolo enmendado |
|---|---:|---:|
| Versión 1.0.0 | 1,0531 / 1,0774 | por medir |
| Candidato J | 1,0622 / 1,0839 | por medir |

Si el release mejora igual que el candidato, la enmienda es metodológica. Si solo mejora el
candidato, la campaña se detiene y se investiga antes de publicar nada.

Los números del protocolo actual se conservan y se publican al lado de los nuevos.

---

## 5. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Parecer que se mueve el arco tras ver los resultados | La enmienda se escribe antes de re-medir, se aplica también al release que ya pasa, el umbral no se toca y las cifras viejas quedan publicadas |
| Que la campaña estuviera capturando un coste real con cachés frías | El arranque pasa a la puerta C13, medida y con presupuesto; no se ignora |
| Introducir errores en una re-certificación nueva | Las reglas se implementan en el arnés público, no en un script privado, y la enmienda fija las condiciones exactas |
| Confundir la mediana de ratios con el ratio de medianas | Queda fijado en 2.2 y se añade una prueba que compara ambos valores en un caso sintético conocido |
| Percentiles leídos como colas reales | Queda escrito en 2.5 que son diagnóstico |

---

## 6. Implementación

| Fichero | Cambio |
|---|---|
| `sdk/python/scripts/benchmark_expanded.py` | calentamiento de 3 llamadas, lote K por longitud, tiempos individuales, percentiles e intervalo |
| `sdk/python/scripts/independent_holdout.py` | hereda las reglas del arnés principal; no requiere cambios propios |
| `sdk/python/scripts/benchmark_holdout.py` | **fuera de alcance**: es el holdout de la política de PRL-05, con 24 semillas y su propio protocolo; no se toca |
| `sdk/python/scripts/audit_*.py` | lectura del formato nuevo manteniendo el antiguo |
| `prl/evidence/PRL06_PROTOCOL.md` | sección de C08 actualizada con esta enmienda |
| `prdu-ntt-bench/harness/run.py` | lote por longitud y calentamiento declarado; los tres adaptadores publican la mediana del lote en lugar del promedio |
| `prdu-ntt-bench/harness/adapters/*.cpp` | tres llamadas de calentamiento sin cronometrar y mediana de las llamadas medidas |
| resultado de la campaña | declara `process_policy` y `sampling_amendment` con revisión, lote, agregación, intervalo, afinidad y percentiles |

---

## 7. Decisión del propietario

- [ ] APROBADA
- [ ] RECHAZADA
- [x] **APROBADA CON CAMBIOS**

**Cambios del propietario, 12 de diciembre de 2026:**

1. Se mantienen **tres llamadas de calentamiento** y **36 semillas**.
2. Lote **K = 50, 20, 5 y 5** para 4096, 100000, 500000 y 4194304: el propietario elevó de 2 a 5 la
   longitud mayor.
3. **La afinidad depende de la cantidad de hilos**; no se fija un núcleo único para 2 y 4 hilos.
4. **Agregación: mediana de ratios pareados por semilla**, sin confundirla con el ratio de medianas.
5. **Intervalo de confianza del 95 % informativo.**
6. Los percentiles de lotes pequeños son **diagnóstico**, no estimación de colas.
7. **Conservación íntegra** de los tiempos individuales y **compatibilidad histórica obligatoria**.

Firma: *Milton Roberto Escobar Brunaud*  Fecha: 2026-12-12

---

*Este documento es una propuesta técnica aprobada por el propietario. No modifica por sí mismo
ninguna puerta hasta que la implementación esté verificada y la campaña se ejecute.*


---

## 8. Resultado de la re-medición

Ejecutada el 12 de diciembre de 2026, con las dos versiones y el mismo arnés enmendado.

| | Protocolo actual | Protocolo enmendado |
|---|---:|---:|
| Versión 1.0.0 · Linux | 1,0531 / 1,0774 | **1,0324 / 1,0770** |
| Versión 1.0.0 · Windows | 1,0300 / 1,0394 | **1,0283 / 1,0151** |
| Candidato J · Linux | 1,0622 / 1,0839 | **1,0274 / 1,0348** |
| Candidato J · Windows | 1,0219 / 1,0317 | **1,0332 / 1,0309** |

Las cuatro campañas pasaron, sin fallos de exactitud y sin ningún ratio por encima de 1,10. El job
de release verificó cuatro sujetos SLSA en cada corrida enmendada.

**Lectura:** la enmienda mejora a las dos versiones —el release 2,1 puntos en el primario de Linux
y 2,4 en el independiente de Windows; el candidato 3,5 y 4,9— así que es metodológica y no un
artefacto a favor de uno. La peor configuración baja de 1,0774 a 1,0770 en el release y de 1,0839 a
1,0348 en el candidato.

**Advertencia registrada:** a 4.096 con un hilo la referencia calibrada fue `n093_ws` en la campaña
del release y `n093` en la del candidato, porque la calibración no distingue los brazos en esa
longitud. J sustituye a `n093`, así que gana con facilidad a una referencia contra la que el release
no compitió. Parte de la mejora del candidato es a quién venció, no cuánto mejoró.

**Coste declarado:** la enmienda triplica la duración de cada campaña, de unos 45 a unos 70 minutos,
porque el lote de la longitud mayor pasa de una llamada por muestra a cinco.
