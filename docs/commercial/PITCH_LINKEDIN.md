# Borradores de LinkedIn (es-AR)

> **BORRADOR — NO PUBLICADO.** Textos listos para revisar y publicar. Sólo usan cifras verificadas en [PROJECT_FACTS.md](../PROJECT_FACTS.md) y datos sintéticos de [docs/samples](../samples/README.md). No mencionan clientes reales, precios cerrados ni resultados de engagements.

## Borrador 1 — antes/después

Auditar una base no debería ser un script que alguien ejecuta a las 23 h y nadie puede explicar.

En la demo de SchemaSentinel usamos dos bases PostgreSQL sintéticas: una con defectos deliberados y una limpia. Mismo motor, mismas reglas de solo lectura.

- Con defectos: score 23.40, 104 hallazgos.
- Limpia: score 100.00, 0 hallazgos.

Los hallazgos se dividen en indexes, design, data_quality, pii, performance y maintenance, y cada uno incluye evidencia enmascarada y SQL sugerido. Ese SQL se muestra como texto: nunca se ejecuta automáticamente.

Código e informes reales de ejemplo: https://github.com/valen-vernier/schemasentinel

## Borrador 2 — por qué importa el detalle

La mayoría de los informes de bases de datos dicen "hay problemas". La pregunta útil es: ¿qué está mal, cuánto importa y qué haría falta revisar?

En la demo MySQL de SchemaSentinel, la base con defectos obtuvo 35.65 con 80 hallazgos: data_quality 11, design 42, indexes 5, maintenance 5, performance 5 y pii 12. La base limpia, 100.00 con 0 hallazgos.

Ese desglose permite priorizar: primero lo crítico, después lo que requiere ventana de mantenimiento y lo que se acepta como riesgo documentado. El SQL sugerido es una recomendación para el dueño de la base, no una acción automática.

Informe PDF de ejemplo: https://github.com/valen-vernier/schemasentinel/blob/master/docs/samples/mysql_flawed_report.pdf

## Borrador 3 — puerta abierta para agencias y PyMEs

Herramienta nueva de código abierto para quienes no tienen DBA dedicado: SchemaSentinel.

- PostgreSQL y MySQL mediante conexión de solo lectura.
- 40 IDs de regla catalogados, 36 plugins registrados.
- Informes HTML, PDF y XLSX en español (es-AR).
- CLI standalone, despliegue on-premise y licencia MIT.
- Verificación pública: 7 jobs de CI y 84.24% de cobertura combinada.

La diferencia no es sólo el puntaje: es poder mostrar al cliente qué se revisó, qué evidencia se guardó y qué sugerencia SQL quedó para su aprobación.

Repositorio: https://github.com/valen-vernier/schemasentinel
