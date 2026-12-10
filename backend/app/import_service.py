"""Applies a validated import job to the database. Runs in a background task with its own session."""
import logging
from datetime import datetime

from sqlalchemy import select

from . import audit, cohort_duration, lifecycle
from .db import SessionLocal
from .import_logic import has_metrics, row_updates
from .migrate import LEGACY_METRICS, new_student
from .ml import common_import as ci
from .models import Cohort, ImportJob, Student, User
from .rbac import allowed, mentor_courses
from .security import hash_password

log = logging.getLogger("import")
MENTOR_LEGACY_COLS = {"attendance_pct", "avg_assessment_score", "assignments_submitted_pct", "lms_logins_per_week"}


def _resolve_mentor(db, ref):
    """Active mentor by e-mail (a numeric id is still accepted for old files). None if missing, inactive or not a mentor."""
    if ref is None:
        return None
    ref = str(ref).strip()
    q = select(User).where(User.role == "mentor", User.is_active == True, User.account_status != "deactivated")  # noqa: E712
    return db.scalar(q.where(User.id == int(ref))) if ref.isdigit() else db.scalar(q.where(User.email == ref.lower()))


def mentor_errors(db, actor, rows):
    """Row errors for mentor_email values that cannot be used. Used by the preview and again when processing."""
    out, cache = [], {}
    for item in rows:
        ref = item["data"].get("mentor_email")
        if not ref:
            continue
        if actor is not None and actor.role == "mentor":
            if ref.lower() != actor.email.lower():
                out.append({"row": item["row"], "column": "mentor_email", "message": "only an admin can assign students to another mentor"})
            continue
        if ref not in cache:
            cache[ref] = _resolve_mentor(db, ref)
        if cache[ref] is None:
            out.append({"row": item["row"], "column": "mentor_email", "message": f"mentor '{ref}' does not exist or is not active"})
    return out


def process_job(job_id: int, predictor_getter=None):
    from .services import next_student_id  # local: avoid import cycle

    with SessionLocal() as db:
        job = db.get(ImportJob, job_id)
        if job is None or job.status != "processing":
            return
        actor = db.get(User, job.created_by) if job.created_by else None
        opts = job.options or {}
        errors = []
        created = updated = skipped = 0
        try:
            df = ci.parse(job.csv_text or "")
            res = ci.validate_rows(df, job.mapping or {})
            errors.extend(res["errors"])
            skipped = res["error_rows"]
            by_id = {s.student_id: s for s in db.scalars(select(Student)).all()}
            by_email = {s.email: s for s in by_id.values()}
            mcourses = mentor_courses(db, actor) if actor and actor.role == "mentor" else []
            cohorts = {cohort_duration.norm(c.name): c for c in db.scalars(select(Cohort)).all()}
            touched, new_users, assigned = [], [], {}
            bad_rows = {e["row"] for e in mentor_errors(db, actor, res["rows"])}
            for e in mentor_errors(db, actor, res["rows"]):
                errors.append(e)
            skipped += len(bad_rows)
            for item in res["rows"]:
                d, rn = item["data"], item["row"]
                if rn in bad_rows:
                    continue
                mentor = _resolve_mentor(db, d["mentor_email"]) if (d.get("mentor_email") and (not actor or actor.role == "admin")) else None
                st = by_id.get(d.get("student_id")) if d.get("student_id") else None
                st = st or by_email.get(d["email"])
                if st is not None:
                    if st.status == "archived":
                        skipped += 1
                        errors.append({"row": rn, "column": "student_id", "message": "this student is archived; restore them before importing new data"})
                        continue
                    if not opts.get("update_existing", True):
                        skipped += 1
                        errors.append({"row": rn, "column": "email", "message": "student already exists (updates are switched off)"})
                        continue
                    if actor and actor.role == "mentor" and not allowed("mentor", actor.id, None, [], st.mentor_id, st.cohort_id, st.student_id, mcourses, st.course):
                        skipped += 1
                        errors.append({"row": rn, "column": "student_id", "message": "this student is not assigned to you"})
                        continue
                else:
                    if d.get("student_id") and d["student_id"] in by_id:
                        skipped += 1
                        errors.append({"row": rn, "column": "student_id", "message": "id belongs to another student"})
                        continue
                    sid = d.get("student_id") or next_student_id(db)
                    st = new_student(sid, d["name"], d["email"], d.get("course") or "Unassigned", d.get("cohort") or "Unassigned")
                    st.data_source = job.source
                    st.unknown_fields = list(LEGACY_METRICS)
                    db.add(st)
                    nu = User(email=d["email"], password_hash=hash_password(__import__("secrets").token_urlsafe(32)), full_name=d["name"],
                              role="student", student_id=sid, account_status="pending", created_by=job.created_by)
                    db.add(nu)
                    new_users.append(nu)
                    db.flush()
                    by_id[sid], by_email[d["email"]] = st, st
                    if actor and actor.role == "mentor":
                        lifecycle.record_assignment(db, st, actor.id, actor.id, "csv import")
                    created += 1
                    d["_new"] = True
                if d.get("_new") is None:
                    updated += 1
                    st.name = d["name"]
                    if d.get("course"):
                        st.course = d["course"]
                if d.get("cohort"):
                    c = cohorts.get(cohort_duration.norm(d["cohort"]))
                    if c is None and (not actor or actor.role == "admin"):
                        c = Cohort(name=d["cohort"])
                        choice = opts.get("cohort_duration", "auto")      # auto = from the month in the name (May/Sep 3, Jul 6); Jan stays unset
                        months = cohort_duration.suggest(c.name) if choice == "auto" else int(choice) if choice in ("3", "6") else None
                        cohort_duration.apply(c, None, months, None)
                        db.add(c)
                        db.flush()
                        cohorts[cohort_duration.norm(c.name)] = c
                    if c is not None and c.status == "archived":
                        c = None  # never put students into an archived cohort
                        errors.append({"row": rn, "column": "cohort", "message": f"cohort '{d['cohort']}' is archived; the student was imported without a cohort change"})
                    if c is not None:
                        st.cohort, st.cohort_id = c.name, c.id
                if mentor is not None:
                    if st.mentor_id != mentor.id:
                        assigned.setdefault(mentor.id, []).append(st.student_id)
                    lifecycle.record_assignment(db, st, mentor.id, actor.id if actor else None, "csv import")
                elif d.get("_new") and actor is not None and actor.role == "mentor":
                    assigned.setdefault(actor.id, [])
                up, legacy = row_updates(d)
                for k, v in up.items():
                    setattr(st, k, v)
                if legacy and st.unknown_fields:
                    st.unknown_fields = [f for f in st.unknown_fields if f not in legacy]
                if has_metrics(d):
                    st.last_activity_at = datetime.utcnow()
                    if st.status == "new":
                        st.status = "active"
                if st.status != "left" and st.data_source in ("MANUAL", None):
                    st.data_source = job.source
                st.updated_at = datetime.utcnow()
                touched.append(st)
            _apply_weekly(db, df, job.mapping or {}, touched, errors)
            db.commit()
            _notify(db, job, opts, new_users, assigned)
            try:  # scoring lives in the intelligence engine; an import must never fail because scoring failed
                from .ml.engine import score_after_import
                score_after_import(db, touched)
            except Exception as e:  # noqa: BLE001
                log.warning("scoring after import skipped: %s", e)
                errors.append({"row": 0, "column": "", "message": f"Students were saved but scoring was skipped: {e}"})
            job.status = "done"
        except Exception as e:  # noqa: BLE001
            db.rollback()
            log.exception("import %s failed", job_id)
            job = db.get(ImportJob, job_id)
            job.status = "failed"
            errors.append({"row": 0, "column": "", "message": f"Import stopped: {e}"})
        job.created_count, job.updated_count, job.skipped_count = created, updated, skipped
        job.error_count, job.errors = len(errors), errors[:500]
        job.finished_at = datetime.utcnow()
        job.csv_text = None  # raw personal data is not kept after processing
        db.commit()
        audit.log(db, actor, "import_" + job.status, "import", job.id,
                  {"file": job.filename, "created": created, "updated": updated, "skipped": skipped})


WEEK_COL = __import__("re").compile(r"^week[\s_\-]*(\d{1,2})(?:[\s_\-]*activity)?$", __import__("re").I)


def _apply_weekly(db, df, mapping, touched, errors):
    """Optional columns week_1 ... week_24 (a 0-100 activity value per course week). They fill the student's progress chart and,
    when the cohort has a start date, one weekly record per week for the analytics. Blank cells mean 'not recorded'."""
    from datetime import date, timedelta
    from .models import WeeklyMetric
    cols = sorted(((int(m.group(1)), c) for c in df.columns if (m := WEEK_COL.match(str(c).strip()))), key=lambda t: t[0])
    email_col = mapping.get("email")
    if not cols or not email_col or email_col not in df.columns:
        return
    by_email = {t.email: t for t in touched}
    parsed = []
    for _, row in df.iterrows():
        st = by_email.get(str(row[email_col]).strip().lower()) or by_email.get(str(row[email_col]).strip())
        if st is None:
            continue
        vals = []
        for n, c in cols:
            raw = str(row[c]).strip()
            try:
                v = float(raw) if raw != "" else None
            except ValueError:
                v = None
            if v is not None and 0 <= v <= 100:
                vals.append((n, v))
        if vals:
            st.weekly_activity = [0.0] * 8      # keep CSV students on the common-schema engine (a full weekly record would switch them to the legacy model, which has no scores for them)
            parsed.append((st, vals))
    # optional column cohort_start_date (YYYY-MM-DD): fills in a cohort that has no start date yet, so weeks are dated exactly
    sd_col = next((c for c in df.columns if str(c).strip().lower() == "cohort_start_date"), None)
    if sd_col is not None:
        for st, _ in parsed:
            c = db.get(Cohort, st.cohort_id) if st.cohort_id else None
            if c is not None and c.start_date is None:
                try:
                    row = df[df[email_col].astype(str).str.strip().str.lower() == st.email.lower()].iloc[0]
                    cohort_duration.apply(c, date.fromisoformat(str(row[sd_col]).strip()[:10]), None, None)   # also calculates the end date
                except (ValueError, IndexError):
                    pass
    last_n = max((n for _, vals in parsed for n, _ in vals), default=0)
    today = date.today()
    anchor = today - timedelta(days=today.weekday() + 7)       # Monday of the last full week
    undated = set()
    for st, vals in parsed:
        c = db.get(Cohort, st.cohort_id) if st.cohort_id else None
        start = c.start_date if c is not None and c.start_date else None
        if start is None:
            undated.add(st.cohort or "no cohort")
        for n, v in vals:
            wk = (start + timedelta(weeks=n - 1)) if start else (anchor - timedelta(weeks=last_n - n))
            wk = wk - timedelta(days=wk.weekday())
            wm = db.scalar(select(WeeklyMetric).where(WeeklyMetric.student_id == st.student_id, WeeklyMetric.week_start == wk))
            if wm is None:
                wm = WeeklyMetric(student_id=st.student_id, week_start=wk, source="CSV_IMPORT")
                db.add(wm)
            wm.activity_count = int(round(v))
    if undated:
        errors.append({"row": 0, "column": "week_*", "message": "These cohorts have no start date, so their weeks were dated to end with last week: " + ", ".join(sorted(undated)) + ". Set the cohort start date and import again for exact dates."})


def _notify(db, job, opts, new_users, assigned):
    """Queue student activation mails (if requested) and one summary mail per mentor who received students; then deliver."""
    from . import emailer, invitations
    from .config import settings

    if opts.get("send_invitations"):
        for u in new_users:
            invitations.create_invitation(db, u, created_by=job.created_by, wave=f"Import {job.id}")
    if new_users:
        from .routers import notifications as _n
        sts = [x for x in db.scalars(select(Student).where(Student.student_id.in_([u.student_id for u in new_users if u.student_id]))).all()]
        _n.notify_covering_mentors(db, sts, skip_ids=set(assigned))
    for mid, sids in assigned.items():
        m = db.get(User, mid)
        if m is None or not sids:
            continue
        from .routers import notifications
        notifications.add(db, m.id, f"{len(sids)} new student(s) assigned to you", "/students", "assignment")
        emailer.queue_email(db, m.email, f"{len(sids)} new student(s) assigned to you",
                            f"Hello {m.full_name},\n\n{len(sids)} student(s) were assigned to you in Acadeno AI. "
                            f"Sign in to see them: {settings.APP_BASE_URL}/students\n", kind="assignment")
    db.commit()
    try:
        emailer.deliver_pending(db)
    except Exception as e:  # noqa: BLE001 - a mail problem must never fail an import
        log.warning("mail delivery failed: %s", e)
