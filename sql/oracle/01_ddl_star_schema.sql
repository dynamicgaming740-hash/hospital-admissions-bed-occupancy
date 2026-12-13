-- ============================================================================
-- Oracle SQL DDL: Hospital Admissions & Bed Occupancy Star Schema
-- Target: Oracle Database 19c / 21c+
-- ============================================================================

-- Drop tables in dependency order if re-running cleanly
BEGIN
    EXECUTE IMMEDIATE 'DROP TABLE FACT_DAILY_OCCUPANCY CASCADE CONSTRAINTS PURGE';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP TABLE FACT_ADMISSIONS CASCADE CONSTRAINTS PURGE';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP TABLE DIM_PATIENT CASCADE CONSTRAINTS PURGE';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP TABLE DIM_DEPARTMENT CASCADE CONSTRAINTS PURGE';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP TABLE DIM_DATE CASCADE CONSTRAINTS PURGE';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/

-- ----------------------------------------------------------------------------
-- 1. DIM_DATE: Conformed Calendar Dimension (2025-01-01 .. 2025-12-31)
-- ----------------------------------------------------------------------------
CREATE TABLE DIM_DATE (
    date_key      NUMBER(8)     NOT NULL,
    full_date     DATE          NOT NULL,
    year_num      NUMBER(4)     NOT NULL,
    quarter_num   NUMBER(1)     NOT NULL,
    month_num     NUMBER(2)     NOT NULL,
    month_name    VARCHAR2(10)  NOT NULL,
    year_month    CHAR(7)       NOT NULL,
    day_of_month  NUMBER(2)     NOT NULL,
    day_name      VARCHAR2(10)  NOT NULL,
    is_weekend    NUMBER(1)     NOT NULL CHECK (is_weekend IN (0, 1)),
    CONSTRAINT pk_dim_date PRIMARY KEY (date_key),
    CONSTRAINT uq_dim_date_full UNIQUE (full_date)
);

-- ----------------------------------------------------------------------------
-- 2. DIM_DEPARTMENT: Clinical Departments & Licensed Bed Capacity
-- ----------------------------------------------------------------------------
CREATE TABLE DIM_DEPARTMENT (
    department_id            VARCHAR2(15)  NOT NULL,
    department_name          VARCHAR2(60)  NOT NULL,
    licensed_beds            NUMBER(5)     NOT NULL CHECK (licensed_beds > 0),
    high_load_threshold_pct  NUMBER(5,2)   DEFAULT 85.00 NOT NULL,
    clinical_service_line    VARCHAR2(40)  NOT NULL,
    CONSTRAINT pk_dim_department PRIMARY KEY (department_id),
    CONSTRAINT uq_dim_department_name UNIQUE (department_name)
);

-- ----------------------------------------------------------------------------
-- 3. DIM_PATIENT: Patient Demographics
-- ----------------------------------------------------------------------------
CREATE TABLE DIM_PATIENT (
    patient_id      VARCHAR2(20)  NOT NULL,
    age             NUMBER(3)     NOT NULL CHECK (age BETWEEN 0 AND 125),
    age_group       VARCHAR2(10)  NOT NULL,
    gender          CHAR(1)       NOT NULL CHECK (gender IN ('M', 'F', 'O')),
    insurance_type  VARCHAR2(30)  NOT NULL,
    CONSTRAINT pk_dim_patient PRIMARY KEY (patient_id)
);

-- ----------------------------------------------------------------------------
-- 4. FACT_ADMISSIONS: Admission Episode Grain (with DQ Audit Flags)
-- ----------------------------------------------------------------------------
CREATE TABLE FACT_ADMISSIONS (
    admission_id              VARCHAR2(20)   NOT NULL,
    patient_id                VARCHAR2(20)   NOT NULL,
    department_id             VARCHAR2(15)   NOT NULL,
    admission_date_key        NUMBER(8)      NOT NULL,
    discharge_date_key        NUMBER(8)      NULL,
    admission_date            DATE           NOT NULL,
    discharge_date            DATE           NULL,
    effective_discharge_date  DATE           NULL,
    admission_type            VARCHAR2(20)   NOT NULL,
    primary_diagnosis         VARCHAR2(120)  NOT NULL,
    stay_status               VARCHAR2(15)   NOT NULL CHECK (stay_status IN ('DISCHARGED', 'ACTIVE', 'EXCLUDED')),
    los_days                  NUMBER(5)      NULL CHECK (los_days >= 0),
    censored_los_days         NUMBER(5)      NULL CHECK (censored_los_days >= 0),
    bed_days_consumed         NUMBER(5)      DEFAULT 0 NOT NULL CHECK (bed_days_consumed >= 0),
    is_same_day_discharge     NUMBER(1)      DEFAULT 0 NOT NULL CHECK (is_same_day_discharge IN (0, 1)),
    is_missing_discharge      NUMBER(1)      DEFAULT 0 NOT NULL CHECK (is_missing_discharge IN (0, 1)),
    is_overlap_adjusted       NUMBER(1)      DEFAULT 0 NOT NULL CHECK (is_overlap_adjusted IN (0, 1)),
    is_valid_for_metrics      NUMBER(1)      DEFAULT 1 NOT NULL CHECK (is_valid_for_metrics IN (0, 1)),
    dq_flag                   VARCHAR2(35)   NOT NULL,
    CONSTRAINT pk_fact_admissions PRIMARY KEY (admission_id),
    CONSTRAINT fk_fact_adm_patient FOREIGN KEY (patient_id) REFERENCES DIM_PATIENT (patient_id),
    CONSTRAINT fk_fact_adm_dept FOREIGN KEY (department_id) REFERENCES DIM_DEPARTMENT (department_id),
    CONSTRAINT fk_fact_adm_adm_date FOREIGN KEY (admission_date_key) REFERENCES DIM_DATE (date_key),
    CONSTRAINT fk_fact_adm_dis_date FOREIGN KEY (discharge_date_key) REFERENCES DIM_DATE (date_key)
);

CREATE INDEX idx_fact_adm_dept_date ON FACT_ADMISSIONS (department_id, admission_date_key);
CREATE INDEX idx_fact_adm_patient ON FACT_ADMISSIONS (patient_id, admission_date);
CREATE INDEX idx_fact_adm_status ON FACT_ADMISSIONS (stay_status, is_valid_for_metrics);

-- ----------------------------------------------------------------------------
-- 5. FACT_DAILY_OCCUPANCY: Daily Bed Census Grain (Department x Date)
-- ----------------------------------------------------------------------------
CREATE TABLE FACT_DAILY_OCCUPANCY (
    date_key              NUMBER(8)    NOT NULL,
    full_date             DATE         NOT NULL,
    department_id         VARCHAR2(15) NOT NULL,
    occupied_beds         NUMBER(5)    NOT NULL CHECK (occupied_beds >= 0),
    licensed_beds         NUMBER(5)    NOT NULL CHECK (licensed_beds > 0),
    occupancy_pct         NUMBER(6,2)  NOT NULL,
    admissions_count      NUMBER(4)    DEFAULT 0 NOT NULL,
    discharges_count      NUMBER(4)    DEFAULT 0 NOT NULL,
    same_day_count        NUMBER(4)    DEFAULT 0 NOT NULL,
    is_high_load_day      NUMBER(1)    DEFAULT 0 NOT NULL CHECK (is_high_load_day IN (0, 1)),
    is_critical_peak_day  NUMBER(1)    DEFAULT 0 NOT NULL CHECK (is_critical_peak_day IN (0, 1)),
    CONSTRAINT pk_fact_daily_occ PRIMARY KEY (date_key, department_id),
    CONSTRAINT fk_fact_occ_date FOREIGN KEY (date_key) REFERENCES DIM_DATE (date_key),
    CONSTRAINT fk_fact_occ_dept FOREIGN KEY (department_id) REFERENCES DIM_DEPARTMENT (department_id)
);

CREATE INDEX idx_fact_occ_peak ON FACT_DAILY_OCCUPANCY (is_high_load_day, occupancy_pct DESC);

COMMENT ON TABLE FACT_ADMISSIONS IS 'Episode-level hospital admissions with cleaned LOS and DQ flags.';
COMMENT ON TABLE FACT_DAILY_OCCUPANCY IS 'Daily midnight-census + same-day bed occupancy snapshot by department.';
