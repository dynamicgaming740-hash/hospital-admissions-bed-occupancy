# Final Submission Checklist

Verify every deliverable and verification check below before submitting your project.

---

## 1. Core Deliverables

| # | Required Deliverable | File / Location | Status |
| :---: | :--- | :--- | :---: |
| 1 | Problem statement & KPI definitions | [docs/problem_statement_and_kpis.md](../docs/problem_statement_and_kpis.md) | Done |
| 2 | ER / Star Schema diagram | [docs/star_schema_diagram.md](../docs/star_schema_diagram.md) & [star_schema_diagram.png](../docs/star_schema_diagram.png) | Done |
| 3 | Python cleaning script & notebook | [src/clean_admissions.py](../src/clean_admissions.py) & [notebooks/01_admissions_cleaning_and_eda.ipynb](../notebooks/01_admissions_cleaning_and_eda.ipynb) | Done |
| 4 | Oracle SQL scripts (DDL, load, views, queries) | [sql/oracle/](../sql/oracle/) + [ORACLE_EXECUTION_GUIDE.md](../sql/oracle/ORACLE_EXECUTION_GUIDE.md) | Done |
| 5 | Interactive Dashboard & Power BI (`.pbix`) | [dashboard/index.html](../dashboard/index.html) (live HTML) & [powerbi/POWER_BI_BUILD_GUIDE.md](../powerbi/POWER_BI_BUILD_GUIDE.md) | `.pbix` requires Power BI Desktop export |
| 6 | Data-quality report | [reports/data_quality_report.md](../reports/data_quality_report.md) | Done |
| 7 | Insights summary | [reports/insights_summary.md](../reports/insights_summary.md) + [reports/figures/](../reports/figures/) | Done |
| 8 | README, GitHub repository & demo video | [README.md](../README.md), [GitHub Repo](https://github.com/dynamicgaming740-hash/hospital-admissions-bed-occupancy), [demo_video_script.md](../docs/demo_video_script.md) | Repo public; record demo video |

---

## 2. Analytical & Edge-Case Verification Checks

- [x] **ALOS & Occupancy Parity:** Python (`run_all.py`) and SQL (`run_sql_verification.py`) agree with `0 / 2,190` daily occupancy mismatches (`ALOS = 3.76d`, `Occupancy = 74.10%`).
- [x] **Same-Day Discharge Rule Documented & Applied:** `los_days = 0`, `bed_days_consumed = 1` (`560` stays, `4.83%`).
- [x] **Missing Discharge Dates Handled:** `148` active stays censored through `2025-12-31` (`los_days = NULL`), `6` stale anomalies quarantined.
- [x] **Overlapping Stays Resolved:** `23` transfer overlaps truncated, `18` duplicate overlaps excluded, `0` residual overlaps in SQL `LAG` check.
- [x] **20-Patient Manual Verification:** `24 / 24` rows pass in [data/processed/manual_verification_20_patients.csv](../data/processed/manual_verification_20_patients.csv).
- [x] **Interactive Slicers & Drill-Down:** `Department`, `Month`, `Year`, `Admission Type`, `Gender`, row-click filtering, and monthly bar drill-down verified with `0` console errors in [dashboard/index.html](../dashboard/index.html).

---

## 3. Final Steps Before Submission (Manual Desktop Actions)

- [ ] **Build & Save `.pbix`:** Open Power BI Desktop, follow [powerbi/POWER_BI_BUILD_GUIDE.md](../powerbi/POWER_BI_BUILD_GUIDE.md), verify all KPIs match the reconciliation table (`11,744` admissions, `3.76` ALOS, `74.10%` occupancy, `44` peak-load days), and save `powerbi/Hospital_Admissions_Occupancy.pbix`.
- [ ] **Record Demo Video (`demo_video.mp4`):** Follow [docs/demo_video_script.md](../docs/demo_video_script.md) (2–3 min walkthrough of architecture, Python cleaning, SQL checks, and dashboard slicers/drill-down).
- [ ] **Push Final Assets & Confirm Public Repo:**
  ```powershell
  git add powerbi/Hospital_Admissions_Occupancy.pbix
  git commit -m "Add Power BI workbook (.pbix)"
  git push origin main
  ```
- [ ] **Final Sanity Run:** Run `python run_all.py` one last time if any data changes were made and confirm `exit 0`.
