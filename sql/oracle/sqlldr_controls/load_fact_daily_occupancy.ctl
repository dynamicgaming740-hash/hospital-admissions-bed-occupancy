OPTIONS (SKIP=1, ERRORS=50, DIRECT=TRUE)
LOAD DATA
INFILE '../../data/processed/fact_daily_occupancy.csv'
TRUNCATE
INTO TABLE FACT_DAILY_OCCUPANCY
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    date_key,
    full_date DATE "YYYY-MM-DD",
    department_id,
    occupied_beds,
    licensed_beds,
    occupancy_pct,
    admissions_count,
    discharges_count,
    same_day_count,
    is_high_load_day,
    is_critical_peak_day
)
