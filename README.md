# PRDU-NTT CI

Public CI mirror for the PRL-06 validation campaign.

This repository contains only what the campaign needs: the frozen NTT source bundle, the SDK sources, the protocols and the workflow. The candidate evidence, audit records and historical reports remain in the private repository.

## Sobre el informe de este repositorio

El job `report` evalúa las doce puertas contra **este** árbol, que contiene solo lo que la
campaña necesita: el bundle congelado, las fuentes del SDK, los protocolos y el workflow.
La evidencia del candidato —SBOM, avisos, inventarios, manifiestos y auditorías— permanece en
el repositorio privado.

Por eso el informe de una ejecución de este espejo marca **C10 como BLOCKED**: no es un fallo
del producto ni una contradicción con la matriz privada, es que aquí no está la evidencia.
Las demás puertas, incluida C08, se miden aquí y son válidas.
