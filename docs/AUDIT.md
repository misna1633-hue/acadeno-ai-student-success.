# Phase 1 - Technical audit (before the enterprise upgrade)

## Architecture today
React 18 + Vite + Recharts (frontend, 12 pages) -> FastAPI (6 routers, ~40 endpoints) -> SQLAlchemy -> SQLite (dev) / MySQL (planned).
ML: scikit-learn (Ridge / Logistic, K-Means) trained on a synthetic 48-column cohort; rule-based career, skill-gap, readiness, recommendation and assistant modules; optional LLM with rule fallback.
~4,800 lines. 28 unit tests pass; the API tests exist but cannot run in the build sandbox (FastAPI/SQLAlchemy not installable offline).

## Implemented
Login with Student/Staff tabs, first-admin setup, forced password change, student lifecycle (new / active / left), CSV import (single 48-column format, dry run), mentor rubrics, job-match checker, risk / performance / readiness models with explanations and what-if, admin overview, interventions.

## Gaps against the new brief
| # | Finding | Impact |
|---|---|---|
| 1 | Only 2 roles (admin, student). **No mentor role**; every admin sees every student | Cannot enforce mentor scoping |
| 2 | No cohorts table (cohort is free text); no mentor-student or mentor-cohort assignment | Cannot assign or scope |
| 3 | Legacy metric columns are NOT NULL, so unknown values are stored as 0 | Violates "unknown is not zero" |
| 4 | Students' profile endpoint returns risk probability, segment and drivers to the student | Leaks internal model detail |
| 5 | Imported students share one demo password; enrolled students get an on-screen temporary password | Not invitation-based |
| 6 | No audit log, no rate limiting or lockout | Security gap |
| 7 | No data-source provenance on students | Cannot tell synthetic from real data |
| 8 | Only one import format (48 columns), no column mapping, no import history, no background processing | Not usable for lean LMS/CSV data |
| 9 | Models need rich inputs (8 weekly activity values, 14 skill tests, mock interview) that a typical LMS export will not provide | Needs a common-schema model |
| 10 | No time-series storage, so "trends over time" cannot be real | Charts would be invented |
| 11 | No Alembic; schema upgrades are hand-written ALTERs in `migrate.py` | Needs migration tooling |
| 12 | No reports, no integration layer, no notes/follow-ups, no AI insights panel | Missing modules |
| 13 | The brief says MySQL in Part 1 and PostgreSQL in Part 2 | Both supported through `DATABASE_URL`; neither production DB is verified here |

## Risks of changing the code, and mitigations
- Altering NOT NULL columns in SQLite requires a table rebuild (FK rename gotchas). **Mitigation:** keep legacy columns, add nullable columns, track unknown legacy values in `students.unknown_fields`.
- Existing API contracts and tests are kept; new behaviour is added beside them. The legacy import endpoint stays.
- Role checks move from `admin_only` to scoped dependencies endpoint by endpoint; every change gets a test.

## Plan
2. DB + RBAC + audit + rate limits. 3. Invitations + import wizard. 4. Connectors + simulated LMS. 5. Common-schema intelligence + insights + analytics. 6-7. Dashboards. 8. Reports, tests, docs.
