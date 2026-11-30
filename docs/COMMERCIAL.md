# Comercial — SchemaSentinel (es-AR)

Documento interno de posicionamiento y entrega. La UI y los informes de usuario están en español (es-AR); el código y la documentación de desarrollo están en inglés. Todas las cifras técnicas verificadas están en [PROJECT_FACTS.md](PROJECT_FACTS.md).

## Propuesta de valor

La mayoría de los equipos sabe que su base de datos tiene problemas, pero no puede mostrarle a un cliente una lista priorizada, con evidencia y lenguaje técnico correcto. SchemaSentinel convierte una conexión de solo lectura en un informe accionable: salud, diseño, índices, calidad de datos, PII, rendimiento y mantenimiento, con severidad, evidencia enmascarada y SQL sugerido que **nunca se ejecuta automáticamente**.

Demo verificada en CI: PostgreSQL **23.40 → 100.00** (104 → 0 hallazgos) y MySQL **35.65 → 100.00** (80 → 0 hallazgos) entre la base con defectos y la limpia. Son datos sintéticos; ver [PROJECT_FACTS.md](PROJECT_FACTS.md) y [informes de ejemplo](samples/README.md).

## Público objetivo

- PyMEs con una o dos bases PostgreSQL/MySQL y sin DBA dedicado.
- Agencias de software que ya gestionan sistemas de clientes y quieren un entregable repetible.
- Startups que se preparan para due diligence y necesitan ordenar deudas técnicas.
- Organizaciones que mapean datos personales bajo Ley 25.326 o GDPR (PII, CUIT/CUIL, DNI, teléfono).
- Consultores y auditores independientes que necesitan evidencia sin armar un pipeline de reportes propio.

## Paquetes sugeridos

Precios **sugeridos por el dueño del proyecto**, no cotizaciones firmes. No incluyen IVA ni impuestos locales; cualquier conversión a ARS queda **unverified** hasta consultar la cotización vigente. Ajustar por cantidad de conexiones, volumen, entorno y SLA antes de emitir una propuesta.

| Paquete | Alcance sugerido | Precio sugerido (USD) |
| --- | --- | --- |
| Auditoría | 1 conexión, escaneo de solo lectura, informe PDF en español, sesión de revisión. Entrega objetivo: 48 h. | USD 250–600 (pago único) |
| Auditoría + remediación | Auditoría más acompañamiento para aplicar correcciones revisadas por el dueño de la base. SchemaSentinel no ejecuta el SQL. | USD 600–1800 (pago único) o USD 20–35/h |
| Monitoreo mensual | Escaneos programados por base, tendencias y alertas por umbral. | USD 60–150 por base/mes |
| Licencia self-hosted | Despliegue on-premise del núcleo MIT con instalación y configuración asistidas. | USD 400–1000 (pago único) |
| White-label | Marca propia del entregable y del flujo de auditoría para agencias/consultoras. | USD 800–2000 (pago único) |

Incluido en todos: conexión de solo lectura, reglas del catálogo, evidencia enmascarada, score por categoría e informe en español. El código del núcleo es MIT ([ADR-0004](adr/0004-license.md), [ADR-0006](adr/0006-license-rationale.md)); se cobra el servicio operativo, no la licencia del software.

## Diferenciales

- **On-premise y CLI**: se puede ejecutar sin enviar datos a un SaaS; la CLI funciona de forma standalone.
- **Informes en español (es-AR)**: pensados para el equipo que va a tomar la decisión, no sólo para un DBA.
- **SQL accionable pero inerte**: sugerencias concretas, nunca ejecutadas por la plataforma.
- **Repetible y verificable**: 7 jobs de CI, cobertura combinada 84.24% y reglas con matriz positiva/negativa; ver [PROJECT_FACTS.md](PROJECT_FACTS.md).

## Posicionamiento white-label

"SchemaSentinel es el motor de auditoría; vos sos dueño de la relación con el cliente, la marca y la recomendación final."

El campo `organizations.white_label` existe y se expone en la API, pero el rendering por organización hoy no está implementado: la UI sólo persiste tema claro/oscuro local ([ADR-0009](adr/0009-monaco-editor-and-theme-storage.md)). La marca se entrega hoy mediante forks, report shells propios o plantillas acordadas; no prometer theming por organización como funcionalidad disponible.

## Material de venta

- [Propuesta de plantilla](commercial/PROPUESTA_PLANTILLA.md)
- [One-pager](commercial/ONE_PAGER.md)
- [Borradores de LinkedIn](commercial/PITCH_LINKEDIN.md)

## Renovación y retención

- Mostrar tendencias: la diferencia de score y los hallazgos recurrentes justifican el monitoreo mensual mejor que un PDF aislado.
- Revisar umbrales en cada renovación para que las reglas reflejen el esquema y la tolerancia al riesgo actuales.
- Medir retención por scans programados activos y descargas de informes, no sólo por pago.
- Registrar los motivos de baja y devolver los falsos positivos recurrentes al ajuste de reglas.
