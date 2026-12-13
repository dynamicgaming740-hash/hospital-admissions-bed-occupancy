-- ============================================================================
-- Oracle SQL Data Load Script
-- Loads reference dimensions & shows SQL*Loader / External Table / Staging load
-- ============================================================================

-- 1. Seed DIM_DEPARTMENT (Matches data/processed/dim_department.csv)
MERGE INTO DIM_DEPARTMENT tgt
USING (
    SELECT 'DEPT-01' AS department_id, 'General Medicine' AS department_name, 45 AS licensed_beds, 85.00 AS high_load_threshold_pct, 'Medical'        AS clinical_service_line FROM DUAL UNION ALL
    SELECT 'DEPT-02', 'Cardiology',       25, 85.00, 'Cardiac'        FROM DUAL UNION ALL
    SELECT 'DEPT-03', 'Orthopedics',      20, 85.00, 'Surgical'       FROM DUAL UNION ALL
    SELECT 'DEPT-04', 'Neurology',        35, 85.00, 'Neurosciences'  FROM DUAL UNION ALL
    SELECT 'DEPT-05', 'Emergency',        20, 85.00, 'Emergency Care' FROM DUAL UNION ALL
    SELECT 'DEPT-06', 'Pediatrics',       20, 80.00, 'Pediatric'      FROM DUAL
) src
ON (tgt.department_id = src.department_id)
WHEN MATCHED THEN
    UPDATE SET
        tgt.department_name = src.department_name,
        tgt.licensed_beds = src.licensed_beds,
        tgt.high_load_threshold_pct = src.high_load_threshold_pct,
        tgt.clinical_service_line = src.clinical_service_line
WHEN NOT MATCHED THEN
    INSERT (department_id, department_name, licensed_beds, high_load_threshold_pct, clinical_service_line)
    VALUES (src.department_id, src.department_name, src.licensed_beds, src.high_load_threshold_pct, src.clinical_service_line);

-- 2. Populate DIM_DATE for FY 2025 (365 days) via CONNECT BY generator
MERGE INTO DIM_DATE tgt
USING (
    SELECT
        TO_NUMBER(TO_CHAR(d, 'YYYYMMDD')) AS date_key,
        d AS full_date,
        EXTRACT(YEAR FROM d) AS year_num,
        TO_NUMBER(TO_CHAR(d, 'Q')) AS quarter_num,
        EXTRACT(MONTH FROM d) AS month_num,
        TO_CHAR(d, 'Mon', 'NLS_DATE_LANGUAGE=ENGLISH') AS month_name,
        TO_CHAR(d, 'YYYY-MM') AS year_month,
        EXTRACT(DAY FROM d) AS day_of_month,
        TO_CHAR(d, 'Dy', 'NLS_DATE_LANGUAGE=ENGLISH') AS day_name,
        CASE WHEN TO_CHAR(d, 'DY', 'NLS_DATE_LANGUAGE=ENGLISH') IN ('SAT', 'SUN') THEN 1 ELSE 0 END AS is_weekend
    FROM (
        SELECT DATE '2025-01-01' + LEVEL - 1 AS d
        FROM DUAL
        CONNECT BY LEVEL <= (DATE '2025-12-31' - DATE '2025-01-01' + 1)
    )
) src
ON (tgt.date_key = src.date_key)
WHEN NOT MATCHED THEN
    INSERT (date_key, full_date, year_num, quarter_num, month_num, month_name, year_month, day_of_month, day_name, is_weekend)
    VALUES (src.date_key, src.full_date, src.year_num, src.quarter_num, src.month_num, src.month_name, src.year_month, src.day_of_month, src.day_name, src.is_weekend);

COMMIT;

-- 3. Load DIM_PATIENT, FACT_ADMISSIONS, and FACT_DAILY_OCCUPANCY from processed CSVs
-- Option A (Command Line): Run SQL*Loader with the provided .ctl files:
--   sqlldr userid=hospital_bi/password@ORCLPDB1 control=sql/oracle/sqlldr_controls/load_dim_patient.ctl
--   sqlldr userid=hospital_bi/password@ORCLPDB1 control=sql/oracle/sqlldr_controls/load_fact_admissions.ctl
--   sqlldr userid=hospital_bi/password@ORCLPDB1 control=sql/oracle/sqlldr_controls/load_fact_daily_occupancy.ctl
--
-- Option B (Oracle SQL Developer): Right-click DIM_PATIENT, FACT_ADMISSIONS, and
--   FACT_DAILY_OCCUPANCY -> Import Data -> select corresponding CSV in data/processed/.

-- 4. Post-load row count verification
SELECT 'DIM_DATE' AS table_name, COUNT(*) AS row_count FROM DIM_DATE UNION ALL
SELECT 'DIM_DEPARTMENT', COUNT(*) FROM DIM_DEPARTMENT UNION ALL
SELECT 'DIM_PATIENT', COUNT(*) FROM DIM_PATIENT UNION ALL
SELECT 'FACT_ADMISSIONS', COUNT(*) FROM FACT_ADMISSIONS UNION ALL
SELECT 'FACT_DAILY_OCCUPANCY', COUNT(*) FROM FACT_DAILY_OCCUPANCY;
