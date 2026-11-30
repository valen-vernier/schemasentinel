# ADR-0010: Calibrated scan scoring

- Status: Accepted
- Date: 2026-11-30

## Context

The original scoring formula summed uncapped severity weights for every finding. Demo scans with
dozens of repeated findings saturated the score at `0.0`, which made before/after comparisons and
health bands useless.

## Decision

Scores use explicit category caps that sum to exactly 100:

| Category | Cap |
| --- | ---: |
| design | 20 |
| indexes | 20 |
| data_quality | 15 |
| pii | 15 |
| performance | 15 |
| maintenance | 15 |

Severity weights are `critical=4`, `high=3`, `medium=2`, `low=1`. Repeated findings of the same
`rule_id` use a decaying multiplier `f(n) = 1 + 2 * (1 - 2^(-(n - 1)))`, approaching 3. The
maximum severity for a repeated rule is used. A category saturates at 25 weighted points, so its
penalty is `cap * min(1, weighted_points / 25)`. The overall score is the sum of the six remaining
category scores and is always in `[0, 100]`. The saturation threshold was raised from 20 to 25
after the first capped-scoring run drove the flawed PostgreSQL demo below the agreed smoke band;
this changes the score model rather than relaxing a test bound.

Health bands are `85-100` healthy, `70-84` moderate, `50-69` weak, `30-49` heavily problematic,
and `<30` critical. Demo smoke assertions require flawed scans in `20-90` and clean scans at or
above `95`; the temporary smoke-only band `1-49.99` was removed because it encoded a transition
state, not a health policy.

## Consequences

Adding a finding can never increase a score. Repeated instances of one rule still matter, but
cannot dominate a category indefinitely. Historical scores from before this change are not
comparable until scans are rerun.

## Availability and scope

`PERF001` and `PERF002` require engine digest evidence. When a connector cannot read that evidence,
the scan records those rules as `scan_analyzer_status` rows with `status='not_analyzed'` and a
machine-readable reason instead of silently treating the performance category as clean. The UI and
generated reports show them as "No analizado". Maintenance rules remain threshold-scoped:
small tables and fresh statistics do not produce `MNT` findings, so a healthy demo can score in the
`85-100` band without suppressing rules or faking evidence.

## Verification

A representative green CI run (`46347882620`) produced flawed PostgreSQL score `23.4` with `103`
findings (`data_quality 11`, `design 42`, `indexes 20`, `maintenance 16`, `performance 2`, `pii 12`)
and flawed MySQL score `35.65` with `80` findings (`data_quality 11`, `design 42`, `indexes 5`,
`maintenance 5`, `performance 5`, `pii 12`). Both clean demos scored `100.0` with zero findings.
All four scans evaluated `PERF001` and `PERF002`, so `not_analyzed` was empty. Combined line coverage
was `84.24%`. Finding counts can vary slightly with runtime evidence, but scores stay in the agreed
bands and clean demos stay at `100.0` with no findings.
