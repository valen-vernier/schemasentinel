"""Privacy analyzers (PII001-PII006) using masked aggregate evidence only."""

from __future__ import annotations

from app.analyzers.base import Engine, FindingDraft, ScanContext, Severity, draft, register_analyzer

BOTH: frozenset[Engine] = frozenset({"postgres", "mysql"})


class _PatternPiiAnalyzer:
    """Shared implementation for pattern-based PII classification rules."""

    rule_id: str = "PII000"
    category: str = "pii"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH
    pattern: str = ""
    name_hints: tuple[str, ...] = ()

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_ratio = context.float_config(self.rule_id, "min_match_ratio", 0.3)
        findings: list[FindingDraft] = []
        for (object_ref, column_name), sample in context.samples.items():
            matched = sample.pattern_counts.get(self.pattern, 0)
            ratio = matched / sample.sampled_rows if sample.sampled_rows else 0.0
            name_hint = any(hint in column_name.lower() for hint in self.name_hints)
            if ratio < min_ratio and not name_hint:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    f"{object_ref}.{column_name}",
                    f"Dato sensible detectado: {column_name}",
                    self.description(ratio, sample.sampled_rows),
                    "Clasificar la columna como sensible, restringir el acceso y enmascarar los valores "
                    "fuera del almacén de producción.",
                    evidence={
                        "pattern": self.pattern,
                        "match_ratio": round(ratio, 4),
                        "sampled_rows": sample.sampled_rows,
                        "masked_examples": dict(list(sample.masked_counts.items())[:5]),
                    },
                    suggested_sql=(
                        f"-- Plantilla de vista enmascarada; no se ejecuta.\n"
                        f"CREATE VIEW v_{object_ref.split('.')[-1]}_masked AS "
                        f"SELECT '<enmascarado>' AS {column_name} FROM {object_ref};"
                    ),
                )
            )
        return findings

    def description(self, ratio: float, sampled_rows: int) -> str:
        """Return the Spanish rule description."""
        return f"El {ratio:.1%} de {sampled_rows} valores muestreados coincide con el patrón '{self.pattern}'."


@register_analyzer
class EmailPiiAnalyzer(_PatternPiiAnalyzer):
    """PII001: email-like columns."""

    rule_id = "PII001"
    severity: Severity = "high"
    pattern = "email"
    name_hints = ("email", "correo", "mail")

    def description(self, ratio: float, sampled_rows: int) -> str:
        """Describe the email evidence."""
        return f"El {ratio:.1%} de {sampled_rows} valores muestreados tiene formato de correo electrónico."


@register_analyzer
class PhonePiiAnalyzer(_PatternPiiAnalyzer):
    """PII002: phone-like columns."""

    rule_id = "PII002"
    pattern = "phone"
    name_hints = ("phone", "telefono", "celular", "movil")

    def description(self, ratio: float, sampled_rows: int) -> str:
        """Describe the phone evidence."""
        return f"El {ratio:.1%} de {sampled_rows} valores muestreados tiene formato de teléfono."


@register_analyzer
class DniPiiAnalyzer(_PatternPiiAnalyzer):
    """PII003: DNI-shaped identifiers."""

    rule_id = "PII003"
    severity: Severity = "high"
    pattern = "dni"
    name_hints = ("dni", "documento")

    def description(self, ratio: float, sampled_rows: int) -> str:
        """Describe the DNI evidence."""
        return f"El {ratio:.1%} de {sampled_rows} valores muestreados coincide con un formato de DNI."


@register_analyzer
class CuitPiiAnalyzer(_PatternPiiAnalyzer):
    """PII004: CUIT/CUIL identifiers with valid check digit."""

    rule_id = "PII004"
    severity: Severity = "high"
    pattern = "cuit_valid"
    name_hints = ("cuit", "cuil")

    def description(self, ratio: float, sampled_rows: int) -> str:
        """Describe the CUIT/CUIL evidence."""
        return f"El {ratio:.1%} de {sampled_rows} valores muestreados es un CUIT/CUIL con dígito válido."


@register_analyzer
class PaymentCardPiiAnalyzer(_PatternPiiAnalyzer):
    """PII005: card-like numbers passing Luhn."""

    rule_id = "PII005"
    severity: Severity = "critical"
    pattern = "credit_card_luhn"
    name_hints = ("card", "tarjeta", "pan")

    def description(self, ratio: float, sampled_rows: int) -> str:
        """Describe the payment-card evidence without exposing BIN digits."""
        return f"El {ratio:.1%} de {sampled_rows} valores muestreados pasa la validación Luhn de tarjeta."


@register_analyzer
class UnmaskedEvidenceAnalyzer:
    """PII006: renderer configuration that would expose unmasked examples."""

    rule_id = "PII006"
    category = "pii"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        settings = context.settings.get(self.rule_id)
        if settings is None or not settings.enabled:
            return []
        if settings.config.get("show_unmasked") is not True:
            return []
        return [
            draft(
                context,
                self.rule_id,
                self.category,
                self.severity,
                context.snapshot.database,
                "Renderizado de evidencia sin enmascarar",
                "La configuración solicita mostrar ejemplos sin enmascarar, lo que puede filtrar "
                "datos personales en reportes y exportaciones.",
                "Aplicar la función de enmascaramiento y el límite de filas en cada renderizador.",
                evidence={"show_unmasked": True},
            )
        ]
