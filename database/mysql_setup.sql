-- Run once as the MySQL root user (MySQL Workbench or: mysql -u root -p < database/mysql_setup.sql)
CREATE DATABASE IF NOT EXISTS acadeno CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'acadeno'@'localhost' IDENTIFIED BY 'acadeno_pw';
GRANT ALL PRIVILEGES ON acadeno.* TO 'acadeno'@'localhost';
FLUSH PRIVILEGES;
-- The application then creates every table itself on first start (python -m app.seed).
-- Useful checks afterwards:
--   USE acadeno;  SHOW TABLES;
--   SELECT id, name, email, registered_at FROM subscribed_students;
