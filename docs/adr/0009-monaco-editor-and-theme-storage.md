# ADR-0009: Monaco editor and white-label theme storage

- Status: Accepted
- Date: 2026-11-29

## Context

The UI edits declarative YAML quality rules. A plain textarea gives no syntax feedback, while a full IDE bundle would hurt initial load time. Agencies also need per-organization branding without editing global stylesheets.

## Decision

Use Monaco loaded as a lazy frontend chunk for the declarative YAML rule editor. The organization API carries `organizations.white_label` as an allowlisted map, while the current UI theme toggle stores `light` or `dark` in local storage. Applying organization CSS variables to the editor and report shell remains future work; arbitrary CSS, scripts, URLs and font imports must be rejected when that layer is added.

## Consequences

Developers get YAML syntax highlighting with a bounded bundle cost. Local light/dark preference works without organization context; organization-level white-label rendering still needs versioned keys and sanitization before it can be enabled.
