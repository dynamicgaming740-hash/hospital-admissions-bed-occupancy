OPTIONS (SKIP=1, ERRORS=50, DIRECT=TRUE)
LOAD DATA
INFILE '../../data/processed/dim_patient.csv'
TRUNCATE
INTO TABLE DIM_PATIENT
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    patient_id,
    age,
    age_group,
    gender,
    insurance_type
)
