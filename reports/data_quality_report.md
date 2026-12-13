# Data Quality Report

Generated automatically by `src/clean_admissions.py`.

## 1. Pipeline Volume & Reconciliation

| Stage / Check | Record Count | Action Taken |
| :--- | :---: | :--- |
| Raw EHR CSV rows ingested | 12,146 | Loaded from `data/raw/hospital_admissions_raw.csv` |
| Exact `admission_id` duplicates removed | 4 | Dropped exact duplicate rows (`keep='first'`) |
| Non-ISO date strings standardized | 2,768 | Parsed `MM/DD/YYYY` & `DD-Mon-YYYY` to `YYYY-MM-DD` |
| Deduplicated admission records | 12,142 | Loaded into `FACT_ADMISSIONS` with DQ flags |
| Valid admissions for KPIs | 12,116 | `DISCHARGED` + `ACTIVE` stays |
| Excluded anomaly records | 26 | Quarantined from occupancy & ALOS metrics |

## 2. Edge-Case Audit Summary

| DQ Flag | Count | Business Rule Applied |
| :--- | :---: | :--- |
| `CLEAN` | 11,444 | Standard multi-day discharged stays (`los_days >= 1`) |
| `SAME_DAY_DISCHARGE` | 513 | `admission_date == discharge_date` -> `los_days = 0`, `bed_days_consumed = 1` |
| `ACTIVE_OPEN_STAY` | 140 | Missing discharge in late Dec 2025 (`Active`) -> censored through `2025-12-31`, `los_days = NULL` |
| `TRANSFER_OVERLAP_ADJUSTED` | 19 | Cross-department overlapping stay -> prior stay truncated to transfer admission date |
| `DUPLICATE_OVERLAP` | 20 | Same-patient same-department overlapping entry -> excluded (`is_valid_for_metrics = 0`) |
| `MISSING_DISCHARGE_ANOMALY` | 6 | Stale missing discharge >45 days without `Active` status -> excluded |

## 3. Manual Verification (20 Patient Audit)

- **Result:** **24 / 24** patient verification rows matched manual hand calculations (`100% PASS`).
- Full audit log saved to `data/processed/manual_verification_20_patients.csv`.

| Patient ID | Admission ID | Department | Expected Status | Actual Status | Expected LOS | Actual LOS | DQ Flag | Pass |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- | :---: |
| `PAT-V001` | `ADM-V001` | General Medicine | DISCHARGED | DISCHARGED | 4 | 4 | `CLEAN` | **PASS** |
| `PAT-V002` | `ADM-V002` | Surgery | DISCHARGED | DISCHARGED | 3 | 3 | `CLEAN` | **PASS** |
| `PAT-V003` | `ADM-V003` | Cardiology | DISCHARGED | DISCHARGED | 6 | 6 | `CLEAN` | **PASS** |
| `PAT-V004` | `ADM-V004` | Emergency & ICU | DISCHARGED | DISCHARGED | 5 | 5 | `CLEAN` | **PASS** |
| `PAT-V005` | `ADM-V005` | Orthopedics | DISCHARGED | DISCHARGED | 1 | 1 | `CLEAN` | **PASS** |
| `PAT-V006` | `ADM-V006` | Pediatrics | DISCHARGED | DISCHARGED | 2 | 2 | `CLEAN` | **PASS** |
| `PAT-V007` | `ADM-V007` | General Medicine | DISCHARGED | DISCHARGED | 14 | 14 | `CLEAN` | **PASS** |
| `PAT-V008` | `ADM-V008` | Surgery | DISCHARGED | DISCHARGED | 5 | 5 | `CLEAN` | **PASS** |
| `PAT-V009` | `ADM-V009` | Cardiology | DISCHARGED | DISCHARGED | 2 | 2 | `CLEAN` | **PASS** |
| `PAT-V010` | `ADM-V010` | Orthopedics | DISCHARGED | DISCHARGED | 7 | 7 | `CLEAN` | **PASS** |
| `PAT-V011` | `ADM-V011` | Emergency & ICU | DISCHARGED | DISCHARGED | 0 | 0 | `SAME_DAY_DISCHARGE` | **PASS** |
| `PAT-V012` | `ADM-V012` | Pediatrics | DISCHARGED | DISCHARGED | 0 | 0 | `SAME_DAY_DISCHARGE` | **PASS** |
| `PAT-V013` | `ADM-V013` | Surgery | DISCHARGED | DISCHARGED | 0 | 0 | `SAME_DAY_DISCHARGE` | **PASS** |
| `PAT-V014` | `ADM-V014` | General Medicine | ACTIVE | ACTIVE | NULL | NULL | `ACTIVE_OPEN_STAY` | **PASS** |
| `PAT-V015` | `ADM-V015` | Cardiology | ACTIVE | ACTIVE | NULL | NULL | `ACTIVE_OPEN_STAY` | **PASS** |
| `PAT-V016` | `ADM-V016` | General Medicine | EXCLUDED | EXCLUDED | NULL | NULL | `MISSING_DISCHARGE_ANOMALY` | **PASS** |
| `PAT-V017` | `ADM-V017A` | Cardiology | DISCHARGED | DISCHARGED | 5 | 5 | `CLEAN` | **PASS** |
| `PAT-V017` | `ADM-V017B` | Cardiology | EXCLUDED | EXCLUDED | NULL | NULL | `DUPLICATE_OVERLAP` | **PASS** |
| `PAT-V018` | `ADM-V018A` | Surgery | DISCHARGED | DISCHARGED | 4 | 4 | `CLEAN` | **PASS** |
| `PAT-V018` | `ADM-V018B` | Surgery | EXCLUDED | EXCLUDED | NULL | NULL | `DUPLICATE_OVERLAP` | **PASS** |
| `PAT-V019` | `ADM-V019A` | Emergency & ICU | DISCHARGED | DISCHARGED | 2 | 2 | `TRANSFER_OVERLAP_ADJUSTED` | **PASS** |
| `PAT-V019` | `ADM-V019B` | Orthopedics | DISCHARGED | DISCHARGED | 5 | 5 | `CLEAN` | **PASS** |
| `PAT-V020` | `ADM-V020A` | Emergency & ICU | DISCHARGED | DISCHARGED | 1 | 1 | `TRANSFER_OVERLAP_ADJUSTED` | **PASS** |
| `PAT-V020` | `ADM-V020B` | Cardiology | DISCHARGED | DISCHARGED | 5 | 5 | `CLEAN` | **PASS** |
