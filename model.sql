/* Star schema for job adverts.
   Fact: fact_job_posting
   Dimensions: date, company, country, role, job_type, pay_basis
   Run load_real_jobs.py first. Re-running rebuilds the model tables. */

USE job_match;

DROP TABLE IF EXISTS fact_job_posting;
DROP TABLE IF EXISTS dim_date, dim_company, dim_country, dim_role, dim_job_type, dim_pay_basis;

-- Staging: clean the raw data once
CREATE OR REPLACE VIEW stg_jobs AS
SELECT
    post_id,
    COALESCE(NULLIF(LEFT(TRIM(company_name), 255), ''), 'Unknown') AS company_name,
    country AS country_code,
    COALESCE(search_title, 'Unknown') AS role_name,
    LEFT(TRIM(job_title), 500) AS job_title,
    COALESCE(job_title LIKE CONCAT('%', search_title, '%'), 0) AS title_matches,
    DATE(FROM_UNIXTIME(JSON_VALUE(raw_json, '$.pubDate' RETURNING UNSIGNED))) AS published_date,
    COALESCE(JSON_VALUE(raw_json, '$.employmentType'), 'Unknown') AS employment_type,
    COALESCE(JSON_VALUE(raw_json, '$.seniority[0]'), 'Unknown') AS seniority,
    COALESCE(currency, 'Unknown') AS currency,
    COALESCE(JSON_VALUE(raw_json, '$.salaryPeriod'), 'Unknown') AS salary_period,
    min_salary,
    max_salary
FROM raw_job_posts;

-- Dimensions
CREATE TABLE dim_date (
    date_key INT PRIMARY KEY, full_date DATE, year_num INT,
    month_num INT, month_name VARCHAR(10), day_name VARCHAR(10));
INSERT INTO dim_date
SELECT DISTINCT CAST(DATE_FORMAT(published_date, '%Y%m%d') AS UNSIGNED), published_date,
       YEAR(published_date), MONTH(published_date),
       MONTHNAME(published_date), DAYNAME(published_date)
FROM stg_jobs WHERE published_date IS NOT NULL;

CREATE TABLE dim_company (
    company_key INT AUTO_INCREMENT PRIMARY KEY, company_name VARCHAR(255) NOT NULL UNIQUE);
INSERT INTO dim_company (company_name) SELECT DISTINCT company_name FROM stg_jobs;

CREATE TABLE dim_country (
    country_key INT AUTO_INCREMENT PRIMARY KEY, country_code VARCHAR(60) NOT NULL UNIQUE);
INSERT INTO dim_country (country_code) SELECT DISTINCT country_code FROM stg_jobs;

CREATE TABLE dim_role (
    role_key INT AUTO_INCREMENT PRIMARY KEY, role_name VARCHAR(150) NOT NULL UNIQUE);
INSERT INTO dim_role (role_name) SELECT DISTINCT role_name FROM stg_jobs;

CREATE TABLE dim_job_type (
    job_type_key INT AUTO_INCREMENT PRIMARY KEY,
    employment_type VARCHAR(60) NOT NULL, seniority VARCHAR(60) NOT NULL,
    UNIQUE (employment_type, seniority));
INSERT INTO dim_job_type (employment_type, seniority)
SELECT DISTINCT employment_type, seniority FROM stg_jobs;

CREATE TABLE dim_pay_basis (
    pay_basis_key INT AUTO_INCREMENT PRIMARY KEY,
    currency VARCHAR(10) NOT NULL, salary_period VARCHAR(30) NOT NULL,
    UNIQUE (currency, salary_period));
INSERT INTO dim_pay_basis (currency, salary_period)
SELECT DISTINCT currency, salary_period FROM stg_jobs;

-- Fact
CREATE TABLE fact_job_posting (
    posting_key INT AUTO_INCREMENT PRIMARY KEY,
    post_id CHAR(64) NOT NULL UNIQUE,
    date_key INT, company_key INT NOT NULL, country_key INT NOT NULL,
    role_key INT NOT NULL, job_type_key INT NOT NULL, pay_basis_key INT NOT NULL,
    job_title VARCHAR(500), title_matches BOOLEAN NOT NULL,
    min_salary DECIMAL(14,2), max_salary DECIMAL(14,2),
    FOREIGN KEY (date_key) REFERENCES dim_date(date_key),
    FOREIGN KEY (company_key) REFERENCES dim_company(company_key),
    FOREIGN KEY (country_key) REFERENCES dim_country(country_key),
    FOREIGN KEY (role_key) REFERENCES dim_role(role_key),
    FOREIGN KEY (job_type_key) REFERENCES dim_job_type(job_type_key),
    FOREIGN KEY (pay_basis_key) REFERENCES dim_pay_basis(pay_basis_key));

INSERT INTO fact_job_posting (post_id, date_key, company_key, country_key, role_key,
    job_type_key, pay_basis_key, job_title, title_matches, min_salary, max_salary)
SELECT s.post_id, d.date_key, c.company_key, n.country_key, r.role_key,
       t.job_type_key, p.pay_basis_key, s.job_title, s.title_matches,
       s.min_salary, s.max_salary
FROM stg_jobs s
LEFT JOIN dim_date d ON d.full_date = s.published_date
JOIN dim_company c ON c.company_name = s.company_name
JOIN dim_country n ON n.country_code = s.country_code
JOIN dim_role r ON r.role_name = s.role_name
JOIN dim_job_type t ON t.employment_type = s.employment_type AND t.seniority = s.seniority
JOIN dim_pay_basis p ON p.currency = s.currency AND p.salary_period = s.salary_period;

SELECT (SELECT COUNT(*) FROM raw_job_posts) AS raw_rows,
       (SELECT COUNT(*) FROM fact_job_posting) AS fact_rows;