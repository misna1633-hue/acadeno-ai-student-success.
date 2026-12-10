# Enterprise upgrade: what changed, what is done, what is not

## Honest status
| Area | State |
|---|---|
| Pure logic (scoring, import mapping/validation, access rule, tokens, rate limiter, insights, reports, PDF, connectors) | Implemented and **unit-tested (62 tests pass)** |
| FastAPI routers, SQLAlchemy models, background tasks | Implemented, **never executed** (FastAPI/SQLAlchemy could not be installed where this was written). Syntax and undefined-name checks only |
| `tests/test_api.py` (≈20 end-to-end tests of the new flows) | Written, **never run** - expect to fix small errors on first run |
| Alembic | Scaffold + baseline written, **untested** |
| PostgreSQL / MySQL | Supported through `DATABASE_URL`, **untested** (SQLite is the only engine the models were designed against) |
| React UI | All files compile and bundle (esbuild); **never opened in a browser**. Icon names come from lucide-react and fall back to a circle if one does not exist |
| Real LMS, SSO (OIDC/SAML) | **Not built.** `real_lms_connector.py` is a placeholder that refuses to run; SSO is out of scope and deliberately separate |
| New ML model | **Not trained.** Sparse (CSV/LMS) students use an explicit weighted formula, not an unevaluated model |

## Phases
1. **Audit** - `docs/AUDIT.md`.
2. **Database & backend** - nullable common schema, `cohorts`, `cohort_mentors`, `audit_logs`, `invitations`, `email_outbox`, `import_jobs`, `sync_runs`, `mentor_notes`, `assessment_results`, `weekly_metrics`; provenance in `students.data_source` (`SYNTHETIC_TRAINING`, `CSV_IMPORT`, `SIMULATED_LMS`, `REAL_LMS`, `MANUAL`); RBAC in `app/rbac.py` and `app/access_rules.py`; audit in `app/audit.py`; rate limit + lockout in `app/ratelimit.py`.
3. **Provisioning & import** - `app/invitations.py`, `tokens.py`, `emailer.py`; wizard `routers/imports.py` + `import_service.py` + `ml/common_import.py`; waves in `routers/management.py`.
4. **LMS-ready** - `app/integrations/` (base, csv, simulated, real placeholder, mapping, validation, sync) + `routers/integrations.py`.
5. **Intelligence** - `ml/lean.py` (risk with contributing factors, six skill categories, readiness, engagement), `ml/engine.py` (full vs lean selection), `analytics2.py`, `ai/insights.py`.
6. **Admin dashboard** - `frontend/src/components/Layout.jsx`, `pages/Dashboard.jsx`, `Analytics.jsx`, `Reports.jsx`, `DataImport.jsx`, `Integration.jsx`, `Users.jsx`, `Mentors.jsx`, `SettingsPage.jsx`.
7. **Mentor & student views** - same shell with a reduced menu; mentor notes/follow-ups in the student profile; students get a redacted profile.
8. **Reports & final** - `reports.py`, `pdfmini.py`, `routers/reports.py`; tests; docs.

## Roles (all enforced in the API)
* **Admin**: everything. **Mentor**: only students where `students.mentor_id = me` or the student's cohort is one of the mentor's cohorts. Out-of-scope students return **404** (so ids cannot be probed). Bulk import needs `can_import`; individual enrolment needs `can_add_students`. **Student**: own record only; the response omits risk probability, risk level, segment, risk drivers, placement probability and model features.
* Mentor notes are visible to staff only.

## Accounts and invitations
Accounts are created `pending` with an unusable random password. An invitation holds a 256-bit URL-safe token; **only its SHA-256 hash is stored**. Links are single use, expire after `INVITE_TTL_HOURS` (default 72), and a newer invitation revokes older ones. Students must also type their student ID (5 wrong tries revoke the link). Mail goes through a DB outbox with retry (3 attempts) and failure status; sent bodies are blanked when `DEMO_MODE=false`. No password is ever e-mailed. Statuses: pending, invited, active, expired (derived), deactivated.

## How scores work
* **Full record** (synthetic seed and the 48-column import): trained scikit-learn models, unchanged. Stored with `model_family=full`.
* **Common schema** (CSV wizard, LMS): `ml/lean.py`, `model_family=lean`, version `lean-rules-1.0`. Health = weighted mean of attendance (30%), academic (35%), engagement (20%), assignments (15%) over the **known** fields only; weights are re-normalised. Health < 50 → high, < 65 → medium. Below 40% data completeness the level is `unknown`. Unknown is never treated as 0. The constants (weights, thresholds, engagement targets of 20 logins and 150 events per 30 days, skill benchmark 70) are policy choices; review them with your academic team.
* Skills: Programming = coding score, Technical = assessment score, Aptitude, Communication, Problem Solving = mean(coding, aptitude) (a proxy), Domain Knowledge = average marks.
* `placement_prob` for lean students is the readiness score / 100 and is **not calibrated**; the UI shows readiness, not a probability.
* Importing a CSV never retrains a model.

## Legacy behaviour kept
The 48-column CSV import, mentor rubrics, job match, assistant, what-if, interventions, registry, mark-as-left and reinstate still work. The legacy `NOT NULL` columns stay; values that were never provided are listed in `students.unknown_fields` so they are treated as unknown. The synthetic seed rows get common-schema fields derived from their full record (documented proxies, e.g. coding = mean(Python, DSA)); they are labelled `SYNTHETIC_TRAINING` and are never copied into production data automatically. Their weekly history is a synthetic activity index only.

## Known limitations / future work
* Rate limiting and lockout are in memory (single process). Use Redis for several workers.
* Background tasks use FastAPI `BackgroundTasks` (lost if the process dies mid-job); use Celery/RQ for large imports.
* The "date filter" applies to the weekly trend charts only; KPI values are current snapshots.
* Students cannot yet see their own simulated/LMS weekly history; student view for common-schema records is a skills and readiness summary.
* No MFA, no password-reset-by-e-mail flow (an admin resends an invitation instead), no CSRF concerns because tokens are sent in headers, not cookies.
* Reports: PDF is a simple table layout (Latin-1 characters only).
* `database/schema.sql` documents only the original tables; models.py and Alembic are authoritative.
* Upgrading an existing database: start the API once (adds columns, backfills cohorts and provenance), then `alembic stamp head` or `alembic upgrade head`.
