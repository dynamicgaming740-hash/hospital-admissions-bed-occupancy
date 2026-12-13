OPTIONS (SKIP=1, ERRORS=50, DIRECT=TRUE)
LOAD DATA
INFILE '../../data/processed/fact_admissions.csv'
TRUNCATE
INTO TABLE FACT_ADMISSIONS
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    admission_id,
    patient_id,
    department_id,
    admission_date_key,
    discharge_date_key,
    admission_date DATE "YYYY-MM-DD",
    discharge_date DATE "YYYY-MM-DD" NULLIF discharge_date=BLANKS,
    effective_discharge_date DATE "YYYY-MM-DD" NULLIF effective_discharge_date=BLANKS,
    admission_type,
    primary_diagnosis,
    stay_status,
    los_days,
    censored_los_days,
    bed_days_consumed,
    is_same_day_discharge,
    is_missing_discharge,
    is_overlap_adjusted,
    is_valid_for_metrics,
    dq_flag
)
