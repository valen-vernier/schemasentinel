# SchemaSentinel — one-pager (es-AR)

_ Hoja de venta de una página. Precios sugeridos por el dueño del proyecto; no son cotizaciones firmes ni conversiones de moneda verificadas. Cifras técnicas: [PROJECT_FACTS.md](../PROJECT_FACTS.md). _

## El problema

Las bases de datos crecen sin dueño explícito: índices que nadie revisa, columnas con formatos mezclados, datos nulos o duplicados, tablas sin claves, consultas lentas y datos personales sin clasificar. Un script SQL ad hoc muestra síntomas, pero no deja un entregable que se pueda explicar, repetir y priorizar frente a un cliente o a un comité.

## La solución

SchemaSentinel se conecta en **solo lectura** a PostgreSQL o MySQL, ejecuta un catálogo de **40 IDs de regla** (**36 plugins registrados**) y entrega un informe en español con score por categoría, severidad, evidencia enmascarada y SQL sugerido. El SQL **nunca se ejecuta automáticamente**: lo revisa el dueño de la base.

**Antes / después, demo sintética verificada en CI:**

| Motor | Base con defectos | Base limpia | Hallazgos (con defectos → limpia) |
| --- | ---: | ---: | --- |
| PostgreSQL | 23.40 | 100.00 | 104 → 0 |
| MySQL | 35.65 | 100.00 | 80 → 0 |

Informes reales: [PDF PostgreSQL con defectos](../samples/postgres_flawed_report.pdf) · [HTML](../samples/postgres_flawed_report.html) · [XLSX](../samples/postgres_flawed_report.xlsx).

## Paquetes sugeridos (USD)

| Paquete | Precio sugerido | Para quién |
| --- | --- | --- |
| Auditoría | USD 250–600 (pago único) | Una conexión, informe PDF, revisión; entrega objetivo 48 h. |
| Auditoría + remediación | USD 600–1800 (pago único) o USD 20–35/h | Cuando además se acompaña la aplicación de correcciones. |
| Monitoreo mensual | USD 60–150 por base/mes | Escaneos programados, tendencias y alertas. |
| Licencia self-hosted | USD 400–1000 (pago único) | Instalación on-premise del núcleo MIT. |
| White-label | USD 800–2000 (pago único) | Agencias y consultoras que entregan con marca propia. |

## Público objetivo

- PyMEs sin DBA dedicado.
- Agencias de software que gestionan varios clientes.
- Startups antes de due diligence.
- Empresas que mapean datos personales bajo Ley 25.326 / GDPR.
- Consultores y auditores independientes.

## Diferenciales

- **On-premise y CLI**: sin enviar datos a un SaaS; la CLI funciona standalone.
- **Informes en español (es-AR)**: listos para el equipo que decide.
- **SQL accionable**: sugerencias concretas, inertes y nunca auto-ejecutadas.
- **Verificable**: 7 jobs de CI, 84.24% de cobertura combinada y matriz positiva/negativa por regla. Ver [PROJECT_FACTS.md](../PROJECT_FACTS.md).

## Cómo empezar

1. Definir alcance y crear el rol `sentinel_ro` con el script de [SECURITY.md](../SECURITY.md) o de la [propuesta plantilla](PROPUESTA_PLANTILLA.md).
2. Configurar conexión y reglas de calidad de datos.
3. Ejecutar el escaneo y revisar el informe en español.
4. Priorizar correcciones con el dueño de la base; el monitoreo mensual muestra la tendencia.

Repositorio: <https://github.com/valen-vernier/schemasentinel>
