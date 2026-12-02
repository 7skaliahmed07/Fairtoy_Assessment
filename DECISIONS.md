# Technical Decisions

## 1. Project structure

The existing FairToy application was reused instead of creating a new application.

The solution adds a small data pipeline and analytical layer while keeping the existing FastAPI backend and React frontend.

## 2. Data ingestion

Three source types are considered:

- Operational catalogue and supplier data
- Child-labour API responses
- Factory inspection CSV files

Raw data is stored separately from processed data.

The original catalogue CSV files are used for the local implementation. A local mock labour API and a clearly labelled synthetic inspection CSV are used because the original external source data and connection details were not available.

The PostgreSQL extraction function is included, but a real operational database connection has not been configured.

## 3. Storage

The solution uses:

- Raw files to retain ingested source data
- Processed CSV files for cleaned and standardized data
- SQLite for the local analytical warehouse

The existing FairToy application database remains separate from the analytical warehouse.

SQLite was selected for the local analytical warehouse to keep the assignment easy to run without requiring another database service.

## 4. Analytical model

The warehouse uses dimension and fact tables.

Dimensions:

- `dim_supplier`
- `dim_factory`
- `dim_toy`

Facts:

- `fact_factory_labour`
- `fact_inspection`
- `fact_supplier_risk`
- `fact_toy_risk`

The fact table grains are:

- One row per factory and labour assessment date
- One row per factory inspection
- One row per supplier and risk assessment date
- One row per finisher, toy and risk assessment date

## 5. Data quality

The catalogue processing reuses the existing FairToy CSV validation.

It checks required columns, duplicate identifiers, missing values, numeric values and relationships between suppliers, factories, parts and toys.

Inspection processing checks required columns, duplicate inspection identifiers, factory references and inspection dates.

Labour processing checks the required factory information, prevalence value and refresh date.

## 6. Repeatability and history

The pipeline can be run using:

`make pipeline`

Dimension records are updated rather than duplicated.

Fact records use their business keys to avoid duplicate records when the pipeline is repeated.

Risk assessments are stored by assessment date. Re-running an assessment on the same date updates that date's records, while assessments from different dates are retained.

## 7. Reporting

The API exposes supplier risk, toy risk and historical trend information through:

`GET /api/analytics/reports`

The existing React application displays the analytical reports on the Analytics page.

The current local data contains no active supplier flags. Therefore, all current toy risk records are classified as CLEAR. Only one assessment date is available, so a meaningful historical trend cannot yet be demonstrated.

Labour and inspection facts are stored separately and are not currently included in the risk calculation.

## 8. Local execution

The application runs through Docker Compose.

The FairToy frontend is available on port 5180 and the backend on port 8010 to avoid conflicts with other local applications.

The operational SQLite database is persisted using a Docker volume. Raw warehouse files and the analytical SQLite database are persisted using a host bind mount.

## 9. Known limitations

- The real operational PostgreSQL database is not connected.
- The local labour API data is synthetic.
- The inspection CSV is synthetic.
- Risk calculations currently use the existing supplier flags.
- Historical reporting currently has one assessment date.

These limitations should be revisited when the original source systems and data become available.