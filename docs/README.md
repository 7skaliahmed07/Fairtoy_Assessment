# FairToy: Data Engineering and Supplier Risk Analytics

## 1. Project Overview

FairToy is a data engineering project designed to help Finishers understand supplier and toy exposure risks.

The project collects data from multiple sources, processes and validates the data, stores it in operational and analytical databases, and calculates supplier and toy risk based on supplier flags and catalogue relationships.

The solution includes:

- Data ingestion from CSV files and an external Labour API.
- Data validation and processing.
- Operational database management.
- Analytics dimensions and fact tables.
- Supplier and toy risk calculation.
- Backend API integration.
- React-based Analytics dashboard.

## 2. Technology Stack

| Area | Technology |
|---|---|
| Programming | Python |
| Data processing | Python, Pandas |
| Database | SQLite / SQLAlchemy |
| API integration | REST API |
| Data ingestion | CSV, JSON |
| Pipeline orchestration | Python, Makefile |
| Containerization | Docker, Docker Compose |
| Backend | Python |
| Frontend | React, TypeScript |
| Analytics storage | SQLite |

## 3. Project Architecture

The project follows a multi-stage data engineering architecture.

### Data Sources

1. Catalogue CSV files
2. Factory Labour API
3. Daily inspection CSV files
4. Supplier flags submitted through the application

### Data Processing

The pipeline ingests raw data, validates catalogue relationships, processes Labour API responses and prepares inspection records.

### Storage

The solution uses two separate database layers:

**Operational Database**

Stores catalogue information and supplier flag records.

**Analytics Database**

Stores analytical dimensions, labour and inspection facts, and supplier and toy risk assessments.

### Dashboard

The backend API retrieves analytical records and sends them to the React frontend as JSON. The frontend displays risk counts and historical assessments.

## 4. Project Structure

```text
FairToy/
│
├── backend/
│   └── src/fairtoy/
│       ├── ingestion/
│       │   ├── postgres.py
│       │   ├── labour_api.py
│       │   ├── labour_batch.py
│       │   ├── inspections.py
│       │   └── storage.py
│       │
│       ├── processing/
│       │   ├── catalogue.py
│       │   └── labour.py
│       │
│       ├── analytics/
│       │   ├── load_dimensions.py
│       │   ├── load_facts.py
│       │   └── calculate_risk.py
│       │
│       ├── domain/
│       │   └── exposure.py
│       │
│       ├── repositories/
│       ├── pipeline.py
│       ├── config.py
│       ├── db.py
│       ├── models.py
│       └── seed.py
│
├── data/
│   ├── drops/
│   ├── raw/
│   └── warehouse/
│       ├── raw/
│       │   ├── labour_api/
│       │   └── inspections/
│       └── processed/
│
├── web/
│   └── src/
│       └── pages/
│           └── AnalyticsPage.tsx
│
├── Makefile
├── README.md
└── docker-compose.yml
```

*Note: The structure above is representative. Check the actual repository before submission and adjust filenames if necessary.*

## 5. Pipeline Execution

The pipeline is executed using the Makefile.

The pipeline contains nine steps.

| Step | Pipeline task | Description |
|---|---|---|
| 1 | Inspection CSV ingestion | Reads inspection files, checks SHA-256 content hashes and stores new or changed files. |
| 2 | Labour API ingestion | Retrieves factory labour information and stores raw JSON responses. |
| 3 | Catalogue processing | Reads and validates catalogue CSV data and relationships. |
| 4 | Labour data processing | Normalizes API responses, matches factories and removes duplicates. |
| 5 | Inspection data processing | Processes inspection records into a consistent structure. |
| 6 | Operational database update | Loads catalogue information while preserving supplier flags. |
| 7 | Analytics dimension loading | Loads supplier, factory and toy dimensions. |
| 8 | Analytics fact loading | Loads factory labour and inspection facts. |
| 9 | Supplier and toy risk calculation | Calculates exposure and saves supplier and toy risk assessments. |

### Run the complete pipeline

From the project root directory:

```bash
make pipeline
```

This command executes the pipeline defined in:

```text
backend/src/fairtoy/pipeline.py
```

The pipeline processes the data in the defined order and reports its execution results.

## 6. Docker Setup

Docker is used to run the application services in containers.

### Prerequisites

Install:

- Docker Desktop
- Docker Compose
- Git

Check Docker installation:

```bash
docker --version
docker compose version
```

### Start the application

Navigate to the project root:

```bash
cd FairToy
```

Start the application:

```bash
docker compose up --build
```

Run in detached mode:

```bash
docker compose up --build -d
```

Check running containers:

```bash
docker compose ps
```

View container logs:

```bash
docker compose logs
```

Stop the application:

```bash
docker compose down
```

The Docker Compose configuration defines the application services and their runtime configuration.

**Note:** Run the pipeline using the environment and database configuration intended for your project. Make sure the pipeline and application use the same operational and Analytics database files when validating dashboard results.

## 7. Supplier Flagging Workflow

Finishers can report a supplier through the existing application.

For example:

```text
Supplier: Kalpa Works
Supplier ID: SUP-011
```

When a supplier is flagged:

1. The frontend sends the supplier ID to the backend.
2. The backend saves the supplier flag.
3. The associated factory IDs are captured at the time of reporting.
4. The supplier flag and factory snapshot are stored in the operational database.
5. The pipeline reads open flags during risk calculation.

The factory snapshot preserves the factories associated with the supplier when the flag was submitted.

## 8. Supplier and Toy Risk Calculation

Risk calculation is implemented using deterministic business rules.

It does not use a trained machine-learning model.

### Main functions

**line_status()**

Calculates the risk status of an individual part based on its known sources.

**compute_exposure()**

Calculates part exposure and rolls the highest part risk up to the corresponding toy using BOM relationships.

### Risk calculation logic

The calculation checks whether each source's supplier or factory is flagged.

| Condition | Risk status |
|---|---|
| No known sources flagged | CLEAR |
| Some known sources flagged | POSSIBLE |
| All known sources flagged | CONFIRMED |

The toy receives the highest risk status among its BOM parts.

For example:

| Toy | Part | Part risk |
|---|---|---|
| Amber Bear | PRT-001 | POSSIBLE |
| Amber Bear | PRT-002 | CONFIRMED |
| Amber Bear | PRT-003 | CLEAR |

Final toy risk:

```text
CONFIRMED
```

CONFIRMED means all known sources for that particular part are flagged. It does not prove that child labour has occurred.

## 9. Analytics Database

The Analytics database contains dimension and fact tables.

### Dimension tables

| Table | Description |
|---|---|
| dim_supplier | Supplier information |
| dim_factory | Factory information |
| dim_toy | Toy information |

### Fact tables

| Table | Description |
|---|---|
| fact_factory_labour | Factory labour prevalence information |
| fact_inspection | Factory inspection records |
| fact_supplier_risk | Supplier risk assessment snapshots |
| fact_toy_risk | Toy risk assessment snapshots |

The risk calculation writes to:

- `fact_supplier_risk`
- `fact_toy_risk`

Labour API and inspection records are stored separately and are not currently used by the exposure calculation.

### Historical assessments

Risk assessments are stored with an assessment date.

If a record already exists for the same business key and assessment date, it is updated. Otherwise, a new record is inserted.

This allows historical assessments to be retained across different dates.

## 10. Backend API and Analytics Dashboard

After risk calculations are saved:

1. The backend API queries the Analytics database.
2. It retrieves supplier and toy risk records.
3. It prepares the response as JSON.
4. React receives the response.
5. AnalyticsPage.tsx filters the latest assessment and calculates dashboard counts.
6. The dashboard displays supplier and toy risk information.

The dashboard includes:

- Total suppliers assessed.
- Active supplier flags.
- CLEAR toy count.
- POSSIBLE toy count.
- CONFIRMED toy count.
- Historical risk assessments.

### Observed assessment result

Example result from the latest assessment:

| Assessment date | Total toys | CLEAR | POSSIBLE | CONFIRMED | Active flags |
|---|---:|---:|---:|---:|---:|
| 2026-11-04 | 305 | 126 | 21 | 158 | 1 |

The total represents Finisher-toy assessment records, not necessarily unique toy designs.

## 11. Important Implementation Findings

- The risk calculation