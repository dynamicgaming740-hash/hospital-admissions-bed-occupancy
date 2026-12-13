// ============================================================================
// Power Query M Scripts: Load Star Schema Tables from data/processed/
// Update the `ProjectRootPath` parameter to match your local repo path.
// ============================================================================

// Parameter: ProjectRootPath = "C:\path\to\hospital-admissions-bed-occupancy\data\processed\"

// --- 1. DIM_DATE ---
let
    Source = Csv.Document(File.Contents(ProjectRootPath & "dim_date.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"date_key", Int64.Type}, {"full_date", type date}, {"year_num", Int64.Type},
        {"quarter_num", Int64.Type}, {"month_num", Int64.Type}, {"month_name", type text},
        {"year_month", type text}, {"day_of_month", Int64.Type}, {"day_name", type text},
        {"is_weekend", Int64.Type}
    })
in
    Typed

// --- 2. DIM_DEPARTMENT ---
let
    Source = Csv.Document(File.Contents(ProjectRootPath & "dim_department.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"department_id", type text}, {"department_name", type text},
        {"licensed_beds", Int64.Type}, {"high_load_threshold_pct", type number},
        {"clinical_service_line", type text}
    })
in
    Typed

// --- 3. DIM_PATIENT ---
let
    Source = Csv.Document(File.Contents(ProjectRootPath & "dim_patient.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"patient_id", type text}, {"age", Int64.Type}, {"age_group", type text},
        {"gender", type text}, {"insurance_type", type text}
    })
in
    Typed

// --- 4. FACT_ADMISSIONS ---
let
    Source = Csv.Document(File.Contents(ProjectRootPath & "fact_admissions.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"admission_id", type text}, {"patient_id", type text}, {"department_id", type text},
        {"admission_date_key", Int64.Type}, {"discharge_date_key", Int64.Type},
        {"admission_date", type date}, {"discharge_date", type date},
        {"effective_discharge_date", type date}, {"admission_type", type text},
        {"primary_diagnosis", type text}, {"stay_status", type text},
        {"los_days", Int64.Type}, {"censored_los_days", Int64.Type},
        {"bed_days_consumed", Int64.Type}, {"is_same_day_discharge", Int64.Type},
        {"is_missing_discharge", Int64.Type}, {"is_overlap_adjusted", Int64.Type},
        {"is_valid_for_metrics", Int64.Type}, {"dq_flag", type text}
    })
in
    Typed

// --- 5. FACT_DAILY_OCCUPANCY ---
let
    Source = Csv.Document(File.Contents(ProjectRootPath & "fact_daily_occupancy.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"date_key", Int64.Type}, {"full_date", type date}, {"department_id", type text},
        {"occupied_beds", Int64.Type}, {"licensed_beds", Int64.Type}, {"occupancy_pct", type number},
        {"admissions_count", Int64.Type}, {"discharges_count", Int64.Type},
        {"same_day_count", Int64.Type}, {"is_high_load_day", Int64.Type},
        {"is_critical_peak_day", Int64.Type}
    })
in
    Typed
