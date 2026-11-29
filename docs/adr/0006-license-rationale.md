# ADR-0006: MIT rationale versus AGPL for white-label use

- Status: Accepted
- Date: 2026-11-29

## Context

ADR-0004 selected MIT for the core platform. Agencies and consultants need to fork, rebrand and host audits for clients without their client deliverables inheriting copyleft obligations. AGPL would extend network-use obligations to modified hosted instances and complicate white-label resale.

## Decision

Keep the core under MIT and document commercial services separately in `docs/COMMERCIAL.md`. Brand assets and support contracts are commercial, not license restrictions on the core code.

## Consequences

Forks are allowed, including closed-source derivatives. The project provides no warranty beyond the license text, so service quality must be sold through explicit contracts rather than implied by the license.
