# Power BI Desktop Build Guide (`.pbix`)

Step-by-step instructions to build `powerbi/Hospital_Admissions_Occupancy.pbix` from the cleaned Star Schema tables in `data/processed/` (or from Oracle Database views in `sql/oracle/`).

---

## 1. Load Data in Power BI Desktop

### Option A: Load from `data/processed/*.csv` (Recommended for Local Build)
1. Open **Power BI Desktop** → **Home → Transform data** (opens Power Query Editor).
2. Create a Text Parameter named `ProjectRootPath`:
   - **Manage Parameters → New Parameter**
   - Name: `ProjectRootPath`, Type: `Text`, Current Value: `C:\Users\dynam\.gemini\antigravity\scratch\hospital-admissions-bed-occupancy\data\processed\` *(include the trailing `\`)*.
3. Create 5 Blank Queries (`New Source → Blank Query → Advanced Editor`) and paste each block from [power_query_m.pq](power_query_m.pq), naming them:
   - `DIM_DATE`
   - `DIM_DEPARTMENT`
   - `DIM_PATIENT`
   - `FACT_ADMISSIONS`
   - `FACT_DAILY_OCCUPANCY`
4. Verify in Power Query that `admission_date`, `discharge_date`, `effective_discharge_date`, and `full_date` have `Date` type (`YYYY-MM-DD`), and `los_days` / `occupied_beds` / `licensed_beds` are `Whole Number` (`Int64`).
5. Click **Close & Apply**.

### Option B: Load Directly from Oracle Database
1. **Home → Get Data → Oracle database** → enter your PDB service name (e.g., `localhost:1521/ORCLPDB1`).
2. Select `DIM_DATE`, `DIM_DEPARTMENT`, `DIM_PATIENT`, `FACT_ADMISSIONS`, and `FACT_DAILY_OCCUPANCY` created by `sql/oracle/01_ddl_star_schema.sql` and `02_load_data.sql`.

---

## 2. Configure Star Schema Relationships & Date Sorting

In **Model View**, verify all 5 relationships are **Many-to-one (`*:1`)** with **Single** cross-filter direction (from Dimension → Fact):

| Dimension (1-Side) | Fact (*-Side) | Join Keys | Active |
| :--- | :--- | :--- | :---: |
| `DIM_DATE[date_key]` | `FACT_ADMISSIONS[admission_date_key]` | `date_key = admission_date_key` | Yes |
| `DIM_DATE[date_key]` | `FACT_DAILY_OCCUPANCY[date_key]` | `date_key = date_key` | Yes |
| `DIM_DEPARTMENT[department_id]` | `FACT_ADMISSIONS[department_id]` | `department_id = department_id` | Yes |
| `DIM_DEPARTMENT[department_id]` | `FACT_DAILY_OCCUPANCY[department_id]` | `department_id = department_id` | Yes |
| `DIM_PATIENT[patient_id]` | `FACT_ADMISSIONS[patient_id]` | `patient_id = patient_id` | Yes |

> [!IMPORTANT]
> Do **not** create a direct relationship between `FACT_ADMISSIONS` and `FACT_DAILY_OCCUPANCY`. Keep `DIM_DATE` and `DIM_DEPARTMENT` as conformed dimensions filtering both facts.

In **Table View** (`DIM_DATE`):
1. Select `DIM_DATE` → **Table tools → Mark as date table** → Date column: `full_date`.
2. Select `DIM_DATE[month_name]` → **Column tools → Sort by column → `month_num`** (prevents alphabetical `Apr, Aug, Dec...` sorting).
3. Select `DIM_DATE[day_name]` → **Sort by column** or keep standard weekday labels.

---

## 3. Apply Theme & Create DAX Measures

1. Go to **View → Themes → Browse for themes** and select [hospital_theme.json](hospital_theme.json).
2. Click **Home → Enter Data**, name the table `_Measures`, and add all measures from [dax_measures.dax](dax_measures.dax). (After adding the first measure, right-click `Column1` in `_Measures` and **Hide** it so `_Measures` shows the calculator icon.)
3. Set measure number formats (**Measure tools → Format**):
   - `Bed Occupancy %`, `Same-Day Discharge Rate %`: **Percentage** (`0.00%`)
   - `ALOS (Days)`, `ALOS (Inpatient Only >=1d)`, `Bed Turnover Rate`: **Decimal Number** (`0.00`)
   - `Total Valid Admissions`, `Discharged Stays`, `Active Open Stays`, `Peak-Load Days (>=85%)`, `Critical Peak Days (>=92%)`, `Same-Day Discharges`, `Total Bed-Days Consumed`: **Whole Number** (`#,0`)

---

## 4. Build the 3 Report Pages

### Page 1: Executive Capacity Overview
- **Left Slicer Panel (or Top Slicer Bar):**
  - `DIM_DEPARTMENT[department_name]` (Dropdown / List)
  - `DIM_DATE[month_name]` (Dropdown / Tile)
  - `DIM_DATE[year_num]` (Dropdown)
  - `DIM_PATIENT[gender]` (Dropdown: `F`, `M`)
  - `FACT_ADMISSIONS[admission_type]` (Dropdown: `Emergency`, `Elective`, `Urgent`)
  *(Note on grain: `DIM_PATIENT[gender]` and `FACT_ADMISSIONS[admission_type]` filter `FACT_ADMISSIONS` measures such as Admissions, Discharges, and ALOS; `FACT_DAILY_OCCUPANCY` bed-census measures respond to `Year`, `Month`, and `Department`.)*
- **Top Section — KPI Cards (Expected FY 2025 Baseline with All Filters Cleared):**
  - `Total Valid Admissions`: **`11,744`**
  - `Discharged Stays`: **`11,596`**
  - `ALOS (Days)`: **`3.76`** *(and `ALOS (Inpatient Only >=1d)`: **`3.95`**)*
  - `Bed Occupancy %`: **`74.10%`**
  - `Peak-Load Days (>=85%)`: **`44`** *(`Critical Peak Days (>=92%)`: **`11`**)*
  - `Same-Day Discharges`: **`560`** *(`4.83%`)* | `Active Open Stays`: **`148`**
- **Middle Section — 4 Core Charts:**
  1. **Bed Occupancy Trends (with Date Drill-Down):** Line chart with X-axis hierarchy `DIM_DATE[year_num]` → `quarter_num` → `month_name` → `full_date` and Y-axis `[Bed Occupancy %]`. Add Analytics pane constant lines at `0.85` (Amber) and `0.92` (Red). Turn on the **Drill down (`↓`)** icon on the visual header.
  2. **Monthly Admission Trends & Bed Occupancy %:** Line and clustered column chart with X-axis `DIM_DATE[month_name]`, Column Y-axis `[Total Valid Admissions]`, Line Y-axis `[Bed Occupancy %]`.
  3. **Department-wise Admissions:** Clustered bar chart with Y-axis `DIM_DEPARTMENT[department_name]` and X-axis `[Total Valid Admissions]`.
  4. **Average Stay & Occupancy by Department:** Clustered bar chart with Y-axis `DIM_DEPARTMENT[department_name]` and X-axis `[Bed Occupancy %]` + `[ALOS (Days)]` (apply conditional bar color via `[Occupancy Status Color]`).
- **Bottom Section — Analysis:**
  - **Top Peak-Load Days Table:** Columns = `DIM_DATE[full_date]`, `DIM_DATE[day_name]`, `[Occupied Bed-Days]`, `[Bed Occupancy %]`, `[Peak Day Rank]`. Add visual-level filter: `Peak Day Rank <= 15` (top day: `2025-11-13` at `97.58%`).
  - **Highest Occupancy & Summary Callouts:** Highlight top department (**Emergency**: `80.81%`), peak month (**Nov 2025**: `84.67%`) vs. lowest month (**Apr 2025**: `65.64%`), and data-quality counts.

### Page 2: Department & Diagnosis Drill-Down (Grain-Safe Setup)
> [!WARNING]
> Do **not** place `Bed Occupancy %` (from `FACT_DAILY_OCCUPANCY`) inside a visual that drills down into `FACT_ADMISSIONS[primary_diagnosis]`. Because `FACT_DAILY_OCCUPANCY` has no diagnosis column, `Bed Occupancy %` cannot filter by diagnosis and will repeat the department total on every diagnosis row.

Build Page 2 with two separate visuals matched to their proper grain:
1. **Department → Primary Diagnosis Drill-Down Matrix (Episode Grain — `FACT_ADMISSIONS`):**
   - **Rows:** Hierarchy `DIM_DEPARTMENT[department_name]` → `FACT_ADMISSIONS[primary_diagnosis]`
   - **Values:** `[Total Valid Admissions]`, `[Discharged Stays]`, `[ALOS (Days)]`, `[Same-Day Discharges]`, `[Total Bed-Days Consumed]`
   - Turn on **+/- icons** and **Drill down (`↓`)** so clicking any department expands into its 5 clinical diagnoses with accurate stay counts, ALOS, and bed-days consumed.
2. **Department × Month Bed Occupancy Heatmap Matrix (Daily Census Grain — `FACT_DAILY_OCCUPANCY`):**
   - **Rows:** `DIM_DEPARTMENT[department_name]`
   - **Columns:** `DIM_DATE[month_name]`
   - **Values:** `[Bed Occupancy %]`, `[Peak-Load Days (>=85%)]`
   - Enable **Cell elements → Background color** using `[Occupancy Status Color]` or a 3-color gradient (`#0D9488` → `#D97706` → `#DC2626`).

### Page 3: Data Quality & 20-Patient Audit
1. **DQ Flag Breakdown Bar Chart:** Y-axis `FACT_ADMISSIONS[dq_flag]`, X-axis `COUNTROWS(FACT_ADMISSIONS)` (`CLEAN`: `11,013`, `SAME_DAY_DISCHARGE`: `560`, `ACTIVE_OPEN_STAY`: `148`, `TRANSFER_OVERLAP_ADJUSTED`: `23`, `DUPLICATE_OVERLAP`: `18`, `MISSING_DISCHARGE_ANOMALY`: `6`).
2. **20-Patient Manual Audit Table:** Import `data/processed/manual_verification_20_patients.csv` as an audit reference table and display `patient_id`, `admission_id`, `department_name`, `stay_status`, `expected_los_days`, `los_days`, `dq_flag`, and `verification_passed` (`24 / 24` PASS).

---

## 5. Pre-Save Reconciliation Check & Save

Before saving, verify all unfiltered KPIs in Power BI match `reports/data_quality_metrics.json`:

| Department | Valid Admissions | ALOS (Days) | Bed Occupancy % |
| :--- | :---: | :---: | :---: |
| Emergency | 1,868 | 3.09 | 80.81% |
| Cardiology | 1,657 | 4.23 | 77.40% |
| Neurology | 2,410 | 3.99 | 75.82% |
| General Medicine | 2,772 | 4.31 | 73.58% |
| Orthopedics | 1,367 | 3.79 | 71.82% |
| Pediatrics | 1,670 | 2.75 | 63.67% |
| **Hospital Total** | **11,744** | **3.76** | **74.10%** |

Save as **`powerbi/Hospital_Admissions_Occupancy.pbix`**.
