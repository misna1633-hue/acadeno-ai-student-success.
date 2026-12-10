# Acadeno AI – Student Success & Career Intelligence (fresh install)

This copy has **no demo accounts, no sample students and no sample cohorts**. The database starts empty. You create the admin, then add mentors, cohorts and students yourself.

## 1. Run it
**Backend** (terminal 1, folder `backend`):
```
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
python -m pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
python -m uvicorn app.main:app --reload --port 8000
```
**Frontend** (terminal 2, folder `frontend`):
```
npm install
npm run dev
```
Open http://localhost:5173.

## 2. Create the admin
On first start the login page shows a **first-time setup** screen: enter your name, e-mail and a strong password. Optionally set `SETUP_CODE` in `.env` first so only people who know the code can create the admin.
(Alternative: `python -m app.create_admin` in the backend folder.)

## 3. Build your data from the admin interface
1. **Cohort** – create each cohort with its duration (3 or 6 months) and start date.
2. **Data & Integrations → Enrolment → Add mentor** – each mentor gets an activation e-mail and chooses their own password.
3. **Enrolment → Students** – add students one by one (choose the mentor; the mentor is notified) or import a CSV under **Data Import**.
4. Everyone activates through the link in their e-mail. They must accept the privacy notice.

## 4. Settings in `backend/.env`
| Setting | What to do |
|---|---|
| `DATABASE_URL` | SQLite file for a small pilot, MySQL for larger use |
| `JWT_SECRET` | a long random string (required for real use) |
| `APP_BASE_URL` | the real address of the app (activation links are built from it) |
| `EMAIL_BACKEND=smtp` + `SMTP_*` | real e-mail; use an app password, never your normal password |
| `INSTITUTE_NAME`, `PRIVACY_CONTACT`, `PRIVACY_VERSION` | shown on the privacy notice (`/privacy`) and at activation |
| `LLM_PROVIDER` | `rules` (default, no external AI), `ollama`, `anthropic` or `gemini` (needs `GEMINI_API_KEY`) |
| `DEMO_MODE` | keep `false` |
| `ENABLE_SIMULATED_LMS` | keep off: the simulator invents students |

Restart the backend after any change to `.env`. Never share or commit `.env`.

## 5. Privacy
- `/privacy` shows the notice (public). Edit the wording in `frontend/src/components/Privacy.jsx` and have your legal adviser review it. It is written for India's DPDP Act, 2023, but it is a starting point, not legal advice.
- Account activation requires ticking "I have read the privacy notice"; the date and version are stored per user. Raise `PRIVACY_VERSION` when you change the notice.
- Under every AI feature a line says the text is AI-generated and names the external service when one is used.

## 6. Before going live
HTTPS only · `npm run build` and serve the static files · run uvicorn without `--reload` under a service manager · daily database backups (test a restore) · `DEMO_MODE=false` · SMTP tested with the test-email button on the Data Import page · revoke any key you ever pasted into a chat.

## 7. About the scoring models
`backend/models_store/` holds the trained scoring models. They were trained on synthetic data and contain **no student records**. Students without a weekly record are scored by transparent rules (`app/ml/lean.py`). If the models ever need retraining (for example a different scikit-learn version), the app regenerates a synthetic training file in `backend/data/` for that purpose only; it never loads it into your database. After a few real cohorts, retrain on anonymised real data with `python scripts/retrain.py`.
