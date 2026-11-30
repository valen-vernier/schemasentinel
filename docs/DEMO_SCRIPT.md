# Guion de demo (45–60 segundos)

Objetivo: mostrar una auditoría repetible de solo lectura, el puntaje antes/después y que el SQL sugerido nunca se ejecuta. Todos los números mencionados están verificados en [PROJECT_FACTS.md](PROJECT_FACTS.md). Las bases son sintéticas.

| Tiempo | Qué hacer en pantalla | Qué decir |
| --- | --- | --- |
| 0–5 s | Abrir la UI en `http://localhost:5173` con la sesión ya iniciada. | "SchemaSentinel audita PostgreSQL y MySQL con una conexión de solo lectura y entrega un informe en español." |
| 5–12 s | Conexiones → Nueva conexión. Completar `demo-postgres:5432`, base `demo`, usuario `demo_ro`; no mostrar la contraseña. | "El rol es de solo lectura; el conector verifica permisos antes de leer y nunca ejecuta el SQL que sugiere." |
| 12–20 s | Iniciar el escaneo y dejar visible el progreso en vivo: `connecting → introspecting → analyzing:<rule_id> → scoring → reporting → done`. | "Cada regla se ejecuta como plugin; el progreso se transmite por WebSocket y los hallazgos se guardan con evidencia enmascarada." |
| 20–32 s | Abrir el detalle del scan: score **23.40**, **104** hallazgos. Recorrer las categorías: data_quality 11, design 42, indexes 21, maintenance 16, performance 2, pii 12. | "La base con defectos cae en la banda crítica. Los hallazgos están priorizados por severidad y categoría." |
| 32–42 s | Abrir un hallazgo con SQL sugerido; resaltar que es texto advisory. | "El SQL es una sugerencia para el dueño de la base: requiere revisión, backup y ventana de mantenimiento. SchemaSentinel no lo ejecuta." |
| 42–55 s | Volver a Conexiones y escanear `demo-postgres-clean:5432`, base `demo_clean`, mismo rol `demo_ro`. Mostrar score **100.00** y **0** hallazgos. | "La base limpia, con las mismas reglas, obtiene 100.00 y cero hallazgos: el antes/después se puede repetir y explicar al cliente." |
| 55–60 s | Mostrar el informe PDF de ejemplo y la URL del repositorio. | "Informes PDF, HTML y XLSX, CLI standalone y código abierto bajo licencia MIT." |

Notas de grabación:

- Usar los datos de ejemplo de `docs/samples/` si el stack no está levantado; no hay que mostrar datos reales.
- Para reproducir los 11 hallazgos de calidad de datos en la base con defectos, importar el YAML de reglas que usa `scripts/smoke.py` (`import_demo_quality_rules`, líneas 385–467).
- No mostrar `.env`, tokens, DSNs con contraseñas reales ni valores de PII sin enmascarar.
- Guardar el resultado como `docs/assets/demo.gif` y reemplazar el placeholder del README.

Versión MySQL del mismo guion: score **35.65** con **80** hallazgos en la base con defectos y **100.00** con **0** hallazgos en la limpia; mismas categorías verificadas en [PROJECT_FACTS.md](PROJECT_FACTS.md).
