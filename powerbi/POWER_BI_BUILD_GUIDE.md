# Power BI Desktop Build Guide (`.pbix`)

Follow these steps to assemble the **Hospital Admissions & Bed Occupancy Dashboard** in **Power BI Desktop** using the pre-cleaned Star Schema tables, theme, and DAX measures in this folder.

---

## Step 1: Load the Star Schema Data
1. Open **Power BI Desktop**.
2. Click **Get Data -> Text/CSV** (or connect directly to your **Oracle Database** tables created via `sql/oracle/`).
3. Load all 5 processed CSV files from `data/processed/`:
   - `dim_date.csv` -> rename query to `DIM_DATE`
   - `dim_department.csv` -> rename query to `DIM_DEPARTMENT`
   - `dim_patient.csv` -> rename query to `DIM_PATIENT`
   - `fact_admissions.csv` -> rename query to `FACT_ADMISSIONS`
   - `fact_daily_occupancy.csv` -> rename query to `FACT_DAILY_OCCUPANCY`
   *(Tip: You can also paste the typed M queries from `powerbi/power_query_m.pq` into Power Query's Advanced Editor.)*
4. Click **Close & Apply**.

## Step 2: Configure the Star Schema Model Relationships
In **Model View**, verify the following **Single-Direction (`1 -> *`)** relationships:

| From (1-Side) | To (*-Side) | Join Column | Active |
| :--- | :--- | :--- | :---: |
| `DIM_DATE[date_key]` | `FACT_ADMISSIONS[admission_date_key]` | `date_key = admission_date_key` | Yes |
| `DIM_DATE[date_key]` | `FACT_DAILY_OCCUPANCY[date_key]` | `date_key = date_key` | Yes |
| `DIM_DEPARTMENT[department_id]` | `FACT_ADMISSIONS[department_id]` | `department_id = department_id` | Yes |
| `DIM_DEPARTMENT[department_id]` | `FACT_DAILY_OCCUPANCY[department_id]` | `department_id = department_id` | Yes |
| `DIM_PATIENT[patient_id]` | `FACT_ADMISSIONS[patient_id]` | `patient_id = patient_id` | Yes |

- Mark `DIM_DATE` as a **Date Table** (`Table tools -> Mark as date table -> full_date`), and sort `DIM_DATE[month_name]` by `DIM_DATE[month_num]`.

## Step 3: Apply Theme & Add DAX Measures
1. Go to **View -> Themes -> Browse for themes** and select `powerbi/hospital_theme.json`.
2. Create a dedicated `_Measures` table (Enter Data -> blank table) and add the measures from `powerbi/dax_measures.dax`.
3. Format:
   - `Bed Occupancy %`, `Same-Day Discharge Rate %` as `0.00%`
   - `ALOS (Days)`, `ALOS (Inpatient Only >=1d)`, `Bed Turnover Rate` as `0.00`

## Step 4: Build the 3 Report Pages (with Slicers & Drill-Down)

### Page 1: Executive Capacity Overview
- **Top Slicer Bar:**
  - `DIM_DEPARTMENT[department_name]` (Dropdown / Tile slicer)
  - `DIM_DATE[month_name]` (Tile slicer)
  - `FACT_ADMISSIONS[admission_type]` (Dropdown slicer)
- **KPI Cards (Top Row):** `Total Valid Admissions` (`12,116`), `ALOS (Days)` (`3.75`), `Bed Occupancy %` (`76.22%`), `Peak-Load Days (>=85%)` (`69`), `Same-Day Discharges` (`513`), `Active Open Stays` (`141`).
- **Visual 1 (Line Chart with Drill-Down):**
  - X-axis hierarchy: `Year -> Quarter -> Month -> Day` (`DIM_DATE[year_num]`, `quarter_num`, `month_name`, `full_date`)
  - Y-axis: `Bed Occupancy %`
  - Analytics Pane: Constant Reference Lines at `85%` (High Load, Amber) and `92%` (Critical Peak, Red).
- **Visual 2 (Clustered Bar Chart):** `DIM_DEPARTMENT[department_name]` vs `Bed Occupancy %` (conditional formatting via `[Occupancy Status Color]`) & `ALOS (Days)`.
- **Visual 3 (Table — Top Peak-Load Days):** `DIM_DATE[full_date]`, `DIM_DATE[day_name]`, `Occupied Bed-Days`, `Bed Occupancy %`, `Peak Day Rank` filtered to `Peak Day Rank <= 15`.

### Page 2: Department Drill-Down & Matrix
- **Matrix Visual:** Rows = `DIM_DEPARTMENT[department_name]` -> `FACT_ADMISSIONS[primary_diagnosis]` (enables department-to-diagnosis drill-down); Columns = `DIM_DATE[month_name]`; Values = `Bed Occupancy %`, `ALOS (Days)`.

### Page 3: Data Quality & 20-Patient Audit
- **Bar Chart:** `FACT_ADMISSIONS[dq_flag]` vs `COUNTROWS(FACT_ADMISSIONS)` showing `CLEAN`, `SAME_DAY_DISCHARGE`, `ACTIVE_OPEN_STAY`, `TRANSFER_OVERLAP_ADJUSTED`, `DUPLICATE_OVERLAP`, and `MISSING_DISCHARGE_ANOMALY`.
- **Audit Table:** Load `data/processed/manual_verification_20_patients.csv` to display the `24/24 PASS` manual patient verification log directly inside the report.

## Step 5: Save
Save the finished workbook as `powerbi/Hospital_Admissions_Occupancy.pbix`.
