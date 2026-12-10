-- Acadeno AI Student Success & Career Intelligence System - MySQL 8 schema
-- The application creates these tables automatically (SQLAlchemy); backend/app/models.py is the source of truth.
-- NOTE: this file documents the ORIGINAL core tables only. Tables/columns added by the enterprise upgrade (cohorts, cohort_mentors,
-- audit_logs, invitations, email_outbox, import_jobs, sync_runs, mentor_notes, assessment_results, weekly_metrics, and the nullable
-- common-schema columns) are created by the app / Alembic and are NOT repeated here. Do not create the schema from this file for the new version.
CREATE DATABASE IF NOT EXISTS acadeno CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE acadeno;

CREATE TABLE students (
  student_id VARCHAR(16) PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  email VARCHAR(160) NOT NULL UNIQUE,
  course VARCHAR(60) NOT NULL,
  cohort VARCHAR(30) NOT NULL,
  attendance_pct DOUBLE NOT NULL,
  avg_assessment_score DOUBLE NOT NULL,
  assignments_submitted_pct DOUBLE NOT NULL,
  late_submissions INT NOT NULL,
  projects_completed INT NOT NULL,
  project_quality_score DOUBLE NOT NULL,
  lms_logins_per_week DOUBLE NOT NULL,
  lms_hours_per_week DOUBLE NOT NULL,
  forum_posts INT NOT NULL,
  days_since_last_login INT NOT NULL,
  mock_interview_score DOUBLE NOT NULL,
  resume_score DOUBLE NOT NULL,
  certifications INT NOT NULL,
  weekly_activity JSON NOT NULL,
  INDEX ix_students_course (course),
  INDEX ix_students_cohort (cohort)
);

CREATE TABLE student_skills (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(16) NOT NULL,
  skill VARCHAR(40) NOT NULL,
  score DOUBLE NOT NULL,
  UNIQUE KEY uq_student_skill (student_id, skill),
  FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE predictions (
  student_id VARCHAR(16) PRIMARY KEY,
  predicted_score DOUBLE NOT NULL,
  risk_prob DOUBLE NOT NULL,
  risk_level VARCHAR(10) NOT NULL,
  segment VARCHAR(40) NOT NULL,
  readiness_score DOUBLE NOT NULL,
  readiness_band VARCHAR(30) NOT NULL,
  target_role VARCHAR(60) NOT NULL,
  placement_prob DOUBLE NOT NULL,
  model_version VARCHAR(20) NOT NULL,
  computed_at DATETIME NOT NULL,
  INDEX ix_predictions_risk (risk_level),
  FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE job_roles (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(60) NOT NULL UNIQUE,
  description VARCHAR(255) NOT NULL,
  project VARCHAR(400) NOT NULL,
  skills JSON NOT NULL            -- {"python": [75, 3], ...} = [required level, importance weight]
);

CREATE TABLE users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  email VARCHAR(160) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  full_name VARCHAR(120) NOT NULL,
  role VARCHAR(10) NOT NULL,      -- admin | student
  student_id VARCHAR(16) NULL,
  is_demo BOOLEAN NOT NULL DEFAULT FALSE,
  FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE SET NULL
);

CREATE TABLE interventions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(16) NOT NULL,
  category VARCHAR(40) NOT NULL,
  action TEXT NOT NULL,
  priority VARCHAR(10) NOT NULL,
  status VARCHAR(15) NOT NULL DEFAULT 'open',
  note TEXT,
  created_by VARCHAR(120) NOT NULL,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  INDEX ix_interventions_status (status),
  FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE chat_messages (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(16) NOT NULL,
  role VARCHAR(10) NOT NULL,
  content TEXT NOT NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE recommendation_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(16) NOT NULL,
  source VARCHAR(40) NOT NULL,
  payload JSON NOT NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

-- Handy analytics queries
-- High-risk students in the newest cohort:
--   SELECT s.student_id, s.name, p.risk_prob FROM students s JOIN predictions p USING (student_id)
--   WHERE p.risk_level='high' AND s.cohort='Jul-2026' ORDER BY p.risk_prob DESC;
-- Average readiness by course:
--   SELECT s.course, ROUND(AVG(p.readiness_score),1) AS avg_readiness FROM students s JOIN predictions p USING (student_id) GROUP BY s.course;

-- ---- added: mentor assessments and job-match history ----
CREATE TABLE mentor_assessments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(16) NOT NULL,
  kind VARCHAR(12) NOT NULL,            -- project | interview | resume
  title VARCHAR(160),
  ratings JSON NOT NULL,                -- {"criterion": 1-5}
  score DOUBLE NOT NULL,                -- 0-100
  comments TEXT,
  changes JSON NOT NULL,                -- fields updated on students
  assessor VARCHAR(120),
  created_at DATETIME NOT NULL,
  INDEX ix_mentor_student (student_id),
  FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE job_match_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(16) NOT NULL,
  job_title VARCHAR(160),
  score DOUBLE NOT NULL,
  verdict VARCHAR(40) NOT NULL,
  payload JSON NOT NULL,
  created_at DATETIME NOT NULL,
  INDEX ix_jobmatch_student (student_id),
  FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

-- ---- added: student registry and activity ----
CREATE TABLE subscribed_students (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  email VARCHAR(160) NOT NULL UNIQUE,
  registered_at DATETIME NOT NULL
);

CREATE TABLE user_activity (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  day DATE NOT NULL,
  UNIQUE KEY uq_user_day (user_id, day),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
