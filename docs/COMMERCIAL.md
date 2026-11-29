# Commercial notes

Internal English sales and delivery note. Client-facing UI, reports and proposals default to Spanish (es-AR), with Spanish rule titles and recommendations in the analyzer source and developer-facing English summaries in `docs/RULES_CATALOG.md`.

## Target audience

- SMEs with one or two PostgreSQL or MySQL databases and no dedicated DBA, needing a clear pre-production or quarterly health check.
- Digital agencies that already manage client systems and want a repeatable audit deliverable they can resell under their own brand.
- Independent consultants and auditors who need evidence, severity and remediation text without building a custom reporting pipeline.
- SaaS teams with regulated or Argentine local data, especially where CUIT/CUIL, DNI and phone validation plus PII classification matter.

## Service packages

Prices below are **suggestions, not quotes**. They are indicative as of 2026-11-29 and must be recalculated with current FX, scope, connection count, data volume and SLA before any proposal is issued.

| Package | Best for | Scope | Suggested USD | Suggested ARS |
| --- | --- | --- | --- | --- |
| Starter Diagnostic | SME or first engagement | One connection, one full scan, Spanish PDF report, 60-minute review call | USD 490 one-off | ARS 700,000 one-off |
| Monthly Audit | SME or product team | Up to 5 connections, weekly scheduled scans, trend report, alert thresholds | USD 990 per month | ARS 1,400,000 per month |
| Agency White-Label | Agencies and consultants | Up to 25 client workspaces, org-level branding, reusable report template, API access | USD 2,900 per month | ARS 4,200,000 per month |
| Enterprise On-Prem | Regulated or large teams | Unlimited connections, on-prem deployment, SSO integration, SLA, priority support | USD 7,500+ per month | ARS 11,000,000+ per month |

Included baseline in every package: read-only scan, catalog findings from the rules catalog, masked evidence, category score and a Spanish user-facing report. Suggested SQL remains advisory and is never executed by SchemaSentinel.

## White-label positioning

The MIT core lets agencies fork, rebrand and self-host without copyleft obligations on client deliverables. Sell the operational wrapper: setup, read-only role hardening, curated rule thresholds, Spanish report templates, scheduled scans and interpretation of findings. `organizations.white_label` exists as an allowlisted payload for future per-workspace theming; current UI theming is a local light/dark preference, so agency branding is delivered through forks or separate report shells today.

Positioning line: "SchemaSentinel is the audit engine; you own the client relationship, the brand and the final recommendation."

## Sales pitch

Most teams know their database has problems but cannot show a client a prioritized, evidence-backed list. SchemaSentinel turns a read-only connection into a Spanish report that separates index, design, data-quality, PII, performance and maintenance issues, with severity and advisory SQL. It is fast to deploy, safe to point at production because it never writes, and easy to resell because the core license permits white-label use.

## One-page sample proposal template

```text
Propuesta de auditoría de base de datos - SchemaSentinel

Cliente: <nombre>
Fecha: <fecha>
Contacto técnico: <nombre y correo>

1. Contexto
<Breve descripcion del sistema, motores y entorno.>

2. Alcance
- Motores: PostgreSQL / MySQL
- Conexiones incluidas: <n>
- Base de datos de destino: <nombres o entornos>
- Ventana de escaneo acordada: <horario>

3. Entregables
- Escaneo de solo lectura con el catalogo de reglas vigente
- Informe PDF en espanol con hallazgos, severidad, evidencia enmascarada y SQL sugerido
- Sesion de revision de 60 minutos con el equipo tecnico
- Plan de priorizacion de correcciones

4. Supuestos
- El cliente crea un rol de solo lectura segun docs/SECURITY.md
- SchemaSentinel no ejecuta SQL sugerido ni modifica datos
- El acceso se restringe a las IPs acordadas

5. Inversion sugerida
Paquete: <Starter / Monthly / Agency / Enterprise>
Importe sugerido: <USD/ARS segun lista interna, no cotizacion firme>

6. Cronograma sugerido
Dia 1: alta de conexiones y verificacion de permisos
Dia 2: ejecucion y validacion de hallazgos
Dia 3: entrega del informe y sesion de revision

7. Aceptacion
El informe se considera entregado cuando el cliente recibe el PDF y el plan de priorizacion.

8. Proximos pasos
Firmar alcance, crear el rol de solo lectura y agendar la ventana de escaneo.
```

## Renewal and retention

- Lead with trend value: score deltas and recurring findings justify monthly packages better than a one-off PDF.
- Review thresholds at every renewal so rules reflect the client's current schema and risk tolerance.
- Suggest annual prepayment with a discount approved by finance; keep the percentage out of public price lists.
- Track retention by active scheduled scans and report downloads, not only by invoice payment.
- Starter engagements should include a clear conversion path to Monthly Audit after the review call.
- Agency White-Label renews when the agency keeps client workspaces active; provide reusable templates to reduce their setup cost.
- Record churn reasons in the CRM and feed repeated false-positive complaints back into rule tuning.
