# Models, algorithms and technology - what is used and why

## 1. The pipeline

```
Data  ->  Analysis  ->  ML prediction  ->  AI recommendation  ->  Action
CSV/MySQL  EDA + features  scikit-learn       rules + LLM            interventions board
```

## 2. Models in the system

| # | Module (from the project plan) | Technique | Library | Type |
|---|---|---|---|---|
| 1 | Student performance prediction | **Ridge Regression** vs Random Forest vs Gradient Boosting vs tuned Gradient Boosting (+ XGBoost if installed). Best by 5-fold CV RMSE | scikit-learn | Supervised regression |
| 2 | Engagement / risk detection | **Logistic Regression** vs Random Forest vs Gradient Boosting vs tuned GB (+ XGBoost). Best by CV ROC-AUC, threshold tuned with F2 (recall first) | scikit-learn | Supervised classification |
| 3 | Risk groups / segments | **K-Means (k=4)** on standardised attendance, assessment, activity, trend, projects, skill mean | scikit-learn | Unsupervised clustering |
| 4 | Placement readiness score | **Transparent weighted formula** (6 components, weights sum to 100). No black box | pure Python | Rule-based |
| 5 | Readiness validation | **1-D Logistic Regression** maps the readiness score to placement probability and checks ROC-AUC against past outcomes | scikit-learn | Calibration |
| 6 | Skill-gap analysis | **Weighted requirement coverage**: sum(weight x min(score/required, 1)) / sum(weight) | pure Python | Rule-based |
| 7 | Job-role recommendation | **Fit = 70% weighted coverage + 30% cosine similarity** of the student skill vector with each role vector | pure Python | Similarity |
| 8 | Explainability | **Occlusion explanations**: replace one feature with the cohort median and measure the change in prediction. Plus permutation importance on the hold-out set | scikit-learn / NumPy | Model-agnostic XAI |
| 9 | What-if simulator | Re-runs models 1, 2 and 4 with changed habits (attendance, submissions, LMS hours, ...) | scikit-learn | Simulation |
| 10 | AI recommendations | **Rule engine** builds grounded recommendations; an **LLM** (Claude, via the Anthropic Messages API) rewrites them as a personalised JSON plan. Output is validated; on any failure the rule output is used | urllib | GenAI + guardrails |
| 11 | AI student assistant | Intent router + **LLM grounded on the student's own data** (prompt contains only that student's facts; off-topic is steered back). Offline mode answers from the same data with templates | urllib | GenAI / NLP |

### Features (14)
Base: attendance %, assessment average, assignments submitted %, late submissions, projects completed, project quality, LMS logins/week, LMS hours/week, forum posts, days since last login.
Engineered from the 8 weekly activity values: **activity mean, activity trend (regression slope), recent drop (last 3 vs first 3 weeks), volatility**.

### Evaluation protocol
80/20 hold-out split (stratified for risk). Candidates compared by 5-fold CV on the training part, the winner is scored on the untouched test part, then refit on all data for deployment.
Metrics: R2 / MAE / RMSE vs a mean-predictor baseline (regression); ROC-AUC, PR-AUC, precision, recall, F1, confusion matrix (classification).

### Results on the bundled synthetic cohort (600 students)
| Model | Result |
|---|---|
| Performance (Ridge) | R2 0.80, MAE 5.2 points, RMSE 6.6 (mean-baseline RMSE is 14.8) |
| Risk (Logistic) | ROC-AUC 0.89, recall 0.74, precision 0.45, F1 0.56 at threshold tuned for recall |
| Readiness vs outcomes | ROC-AUC 0.83; placement rate rises from 12% (Early stage) to 90% (Placement ready) |

> **Honest note.** The data is synthetic and was generated with mostly linear relationships, so the linear models win on cross-validation and tree models are close behind. That is expected and the pipeline re-selects automatically when you plug in real data. Do not quote these numbers as real-world accuracy.

### Added modules
| # | Module | Technique |
|---|---|---|
| 12 | CSV import | Column and range validation with row-level error reports; dry-run before saving; in-place upsert; predictions recomputed after import |
| 13 | Mentor rubrics | Structured 1-5 ratings mapped linearly to 0-100 (1 = 0, 5 = 100); project score = running average weighted by projects done; interview = 60% latest + 40% history; resume = latest review |
| 14 | Job-compatibility checker | Lexicon-based skill extraction (about 24 skill families, 150+ synonyms). JD skills weighted required = 2 and preferred = 1, plus 0.5 if mentioned twice or more. Score = 55% skill coverage + 15% assessed proficiency (JD skills vs the student's tested scores, target 70) + 10% experience years + 20% resume quality (6 checks). Weights are renormalised when a component does not apply. Bands: 75+ strong, 55-75 good with gaps, 35-55 partial, below 35 low |

Limits of the job matcher: it matches known skill terms, not meaning, so unusual skills or wording can be missed, and it cannot read PDF or Word files. Treat the score as guidance for improving a resume, not a hiring decision.

## 3. Technology stack

| Layer | Used |
|---|---|
| Data science | Python 3.11+, Pandas, NumPy, Matplotlib |
| ML | scikit-learn (optional XGBoost), joblib |
| GenAI | Anthropic Claude via REST; prompt engineering with strict JSON output, validation and rule-based fallback |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2, PyJWT (JWT auth), PBKDF2 password hashing |
| Database | **MySQL 8** (SQLite supported for quick start) |
| Frontend | React 18, Vite, React Router, Recharts |
| Deployment | Docker Compose (MySQL + API + Nginx-served React) |

## 4. Database tables
`students`, `student_skills`, `predictions` (cached ML output), `job_roles` (structured role/skill requirements), `users`, `interventions` (action tracking), `chat_messages`, `recommendation_logs`, `mentor_assessments`, `job_match_logs`, `user_activity`. `students.status` is `new`, `active` or `left`; `users.is_active` and `users.must_change_password` control sign-in. (`subscribed_students` is a legacy table from an earlier version and is no longer used.) DDL in `database/schema.sql`.

## 5. API summary
| Method | Path | Who |
|---|---|---|
| POST | `/api/auth/login`, GET `/api/auth/me`, GET `/api/auth/demo` | all |
| GET | `/api/admin/overview`, `/filters`, `/students`, `/model-insights`, `/interventions` | admin |
| POST/PATCH | `/api/admin/interventions`, `/interventions/auto`, `/interventions/{id}` | admin |
| GET | `/api/students/{id}/profile?role=` | admin or that student |
| POST | `/api/students/{id}/recommendations`, `/assistant`, `/what-if`, `/job-match` | admin or that student |
| GET | `/api/students/{id}/assessments`, `/job-matches` | admin or that student |
| GET/POST | `/api/admin/import/template`, `/api/admin/import` (dry_run flag) | admin |
| GET/POST | `/api/admin/rubrics`, `/api/admin/assessments` | admin |
| GET/POST | `/api/admin/registry`, `/registry/{id}/leave`, `/reinstate`, `/reset-password`, `/api/admin/system-users` | admin |
| GET/POST | `/api/auth/setup-status`, `/api/auth/setup` (first admin only), `/api/auth/change-password` | public / logged in |
| GET | `/api/roles`, `/api/health` | logged in / public |

Interactive docs: `http://localhost:8000/docs`.

## 6. Privacy and ethics
Only synthetic data ships with the project. Predictions are decision support for mentors, not decisions: every risk flag shows its drivers, the readiness score shows every component, and the assistant never promises placement. Students can only read their own data (enforced in the API).


## Addendum - scoring for sparse (CSV / LMS) data
The trained models above need a rich learning record. For students imported through the common-schema CSV or an LMS the platform uses a **transparent weighted score** (`backend/app/ml/lean.py`) instead of inventing the missing inputs: risk health = weighted mean of attendance 30%, academic 35%, engagement 20%, assignments 15% over the fields that are known; high < 50, medium < 65; fewer than 40% of the weight known => "unknown". Each prediction row stores `model_family` (full | lean), `model_version` and `data_completeness`. It is deliberately not machine learning: it has not been validated against outcomes, so treat it as a rule-of-thumb to help a mentor decide whom to talk to first. See `docs/ENTERPRISE_UPGRADE.md`.
