# Oracle 11g → PostgreSQL Aurora · Migration Validation Framework

## What We Did

Migrated our on-prem **Oracle 11g** database to **Amazon Aurora PostgreSQL** as part of a cloud modernization initiative. The migration covered **3,000+ tables across 2 schemas**, along with views, indexes, constraints, and all associated business data.

## What This Framework Does

This is an **automated validation framework** built with **pytest** and **Allure** to verify that the migration was complete and accurate. It compares the source (Oracle) and target (PostgreSQL) databases across five areas:

- **Schema** — Tables, columns, datatypes, nullability, defaults, primary keys, foreign keys
- **Data** — Row counts, numeric aggregates (SUM/MIN/MAX), sampled MD5 checksums, chunked large-table validation
- **Referential Integrity** — FK definitions preserved, no orphaned records introduced
- **Views** — View existence, column parity, row counts, definitions, queryability
- **Performance & Risk** — Index migration, query timing comparison, critical business table verification

All validations are **read-only** and run against replicas. Results are reported via **Allure dashboards** and exported as JSON/CSV/HTML.

---

## 1. Migration Context

| Attribute       | Source                  | Target                           |
|-----------------|-------------------------|----------------------------------|
| **Engine**      | Oracle 11g (On-Prem)    | PostgreSQL 14+ (Amazon Aurora)   |
| **Hosting**     | Corporate Data Center   | AWS (us-east-1)                  |
| **Access Mode** | Read-only replica       | Read-only Aurora replica         |
| **Schema Size** | 3,000+ tables (2 schemas) | Migrated 1:1                     |

---

## 2. Validation Strategy

### 2.1 Schema Validation

Compares Oracle `ALL_TAB_COLUMNS` / `ALL_CONSTRAINTS` against PostgreSQL `information_schema` to verify:

| Check                  | Oracle Source                        | PostgreSQL Target                              | Test File                      |
|------------------------|--------------------------------------|------------------------------------------------|--------------------------------|
| **Table existence**    | `ALL_TABLES`                         | `information_schema.tables`                    | `test_schema_validation.py`    |
| **Column names**       | `ALL_TAB_COLUMNS.column_name`        | `information_schema.columns.column_name`       | `test_schema_validation.py`    |
| **Datatype mapping**   | `NUMBER`, `VARCHAR2`, `DATE`, etc.   | `numeric`, `varchar`, `timestamp`, etc.        | `test_schema_validation.py`    |
| **Nullable**           | `NULLABLE = Y/N`                     | `IS_NULLABLE = YES/NO`                         | `test_schema_validation.py`    |
| **Default values**     | `DATA_DEFAULT`                       | `COLUMN_DEFAULT`                               | `test_schema_validation.py`    |
| **Primary keys**       | `ALL_CONSTRAINTS (type = 'P')`       | `table_constraints (type = 'PRIMARY KEY')`     | `test_schema_validation.py`    |
| **Foreign key count**  | `ALL_CONSTRAINTS (type = 'R')`       | `table_constraints (type = 'FOREIGN KEY')`     | `test_schema_validation.py`    |

**Datatype mapping** is enforced via a lookup table in `config/db_config.py → ORACLE_TO_PG_TYPE_MAP`. Example mappings:

```
Oracle NUMBER       →  numeric | integer | bigint | smallint
Oracle VARCHAR2     →  character varying | text
Oracle DATE         →  timestamp without time zone | date
Oracle CLOB         →  text
Oracle BLOB         →  bytea
Oracle TIMESTAMP    →  timestamp without time zone
```

### 2.2 Data Validation

| Check                      | Method                                                      | Test File                   |
|----------------------------|-------------------------------------------------------------|-----------------------------|
| **Row counts**             | `COUNT(*)` both sides, 0% tolerance (configurable)          | `test_data_validation.py`   |
| **Numeric aggregates**     | `SUM`, `MIN`, `MAX` per numeric column with float tolerance | `test_data_validation.py`   |
| **Sampled checksums**      | MD5 of first N rows (default 10k), column-concatenated      | `test_data_validation.py`   |
| **Large table chunks**     | PK-range partitioned `COUNT(*)` in 100k-row chunks          | `test_data_validation.py`   |

**Precision handling:**
- Numeric comparison uses a configurable tolerance (`1e-6` default) to account for `NUMBER` → `numeric`/`double precision` rounding.
- Date/timestamp comparisons rely on aggregate checks; timezone-aware columns are mapped to `timestamptz`.

### 2.3 Referential Integrity

| Check                    | Method                                                       | Test File                        |
|--------------------------|--------------------------------------------------------------|----------------------------------|
| **FK definitions**       | Compare `(child_col, parent_table, parent_col)` tuples       | `test_referential_integrity.py`  |
| **Orphaned records**     | `LEFT JOIN` child → parent, count where parent key is NULL   | `test_referential_integrity.py`  |

### 2.4 Views Validation

| Check                      | Method                                                        | Test File                    |
|----------------------------|---------------------------------------------------------------|------------------------------|
| **View existence**         | Compare `ALL_VIEWS` vs `information_schema.views`             | `test_views_validation.py`   |
| **Extra views in PG**      | Detect PG views with no Oracle counterpart                    | `test_views_validation.py`   |
| **Column names**           | Column-level name comparison per view                         | `test_views_validation.py`   |
| **Column order**           | Ordinal position parity (matters for `SELECT *`)              | `test_views_validation.py`   |
| **Column count**           | Verify same number of columns                                 | `test_views_validation.py`   |
| **Row counts**             | `COUNT(*)` on each view, with error handling for broken views | `test_views_validation.py`   |
| **Definition exists**      | Non-empty `view_definition` in PG                             | `test_views_validation.py`   |
| **Queryable**              | `SELECT 1 … LIMIT 1` smoke test on each PG view              | `test_views_validation.py`   |

### 2.5 Performance & Risk

| Check                        | Method                                                | Test File                          |
|------------------------------|-------------------------------------------------------|------------------------------------|
| **Index count parity**       | Compare index counts per table                        | `test_performance_validation.py`   |
| **Indexed column coverage**  | Verify Oracle-indexed columns are indexed in PG       | `test_performance_validation.py`   |
| **Query performance**        | Time `COUNT(*)` on critical tables, flag > 20% slower | `test_performance_validation.py`   |
| **Critical table existence** | Smoke test on business-critical tables                | `test_performance_validation.py`   |
| **Critical table row count** | Exact match required (zero tolerance)                 | `test_performance_validation.py`   |

---

## 3. Allure Reporting

Tests are annotated with Allure's full hierarchy for rich, interactive reporting:

### Allure Hierarchy

```
Epic: Database Migration Validation
├── Feature: Schema Validation
│   ├── Story: Table Existence
│   ├── Story: Column Validation
│   └── Story: Constraint Validation
├── Feature: Data Validation
│   ├── Story: Row Counts
│   ├── Story: Aggregate Checks
│   ├── Story: Checksum Validation
│   └── Story: Large Table Chunked Validation
├── Feature: Referential Integrity
│   └── Story: Foreign Key Validation
├── Feature: Views Validation
│   ├── Story: View Existence
│   ├── Story: View Column Validation
│   ├── Story: View Data Validation
│   └── Story: View Definition
└── Feature: Performance & Risk
    ├── Story: Index Validation
    ├── Story: Query Performance
    └── Story: Critical Business Tables
```

### Allure Annotations Used

| Annotation              | Purpose                                                  |
|-------------------------|----------------------------------------------------------|
| `@allure.epic`          | Top-level grouping: "Database Migration Validation"      |
| `@allure.feature`       | Validation area: Schema, Data, Integrity, Performance    |
| `@allure.story`         | Specific check category within each feature              |
| `@allure.severity`      | BLOCKER / CRITICAL / NORMAL per test                     |
| `@allure.title`         | Human-readable test name in the report                   |
| `@allure.description`   | Detailed test purpose                                    |
| `@allure.step`          | Sub-steps inside tests (per-table, per-chunk iterations) |
| `allure.attach`         | Inline data: timing results, row counts, summaries       |

### Severity Mapping (Per Test)

| Severity | Test Module | Test | Rationale |
|----------|-------------|------|-----------|
| **BLOCKER** | `test_schema_validation` | `test_all_oracle_tables_present_in_pg` | Missing tables = data loss |
| **BLOCKER** | | `test_primary_keys` | PK mismatch = integrity failure |
| **BLOCKER** | `test_data_validation` | `test_row_counts_match` | Row count delta = data loss |
| **BLOCKER** | `test_referential_integrity` | `test_fk_definitions_migrated` | Missing FKs = broken relationships |
| **BLOCKER** | | `test_no_orphaned_records` | Orphans = referential violation |
| **BLOCKER** | `test_views_validation` | `test_all_oracle_views_present_in_pg` | Missing views = broken consumers |
| **BLOCKER** | `test_performance_validation` | `test_critical_tables_exist` | Critical table missing = showstopper |
| **BLOCKER** | | `test_critical_tables_row_count` | Critical data loss |
| **CRITICAL** | `test_schema_validation` | `test_column_names_match` | Missing columns = query failures |
| **CRITICAL** | | `test_datatype_mapping` | Wrong types = silent data corruption |
| **CRITICAL** | | `test_nullable_matches` | Nullable mismatch = insert failures |
| **CRITICAL** | | `test_foreign_keys_count` | FK count delta = partial migration |
| **CRITICAL** | `test_data_validation` | `test_numeric_aggregates` | Aggregate mismatch = data corruption |
| **CRITICAL** | | `test_sampled_checksum` | Checksum delta = row-level corruption |
| **CRITICAL** | | `test_large_table_chunked_counts` | Chunk mismatch = partial data loss |
| **CRITICAL** | `test_views_validation` | `test_view_column_names_match` | View columns missing = broken queries |
| **CRITICAL** | | `test_view_column_order` | Order matters for `SELECT *` consumers |
| **CRITICAL** | | `test_view_row_counts` | View data diverged |
| **NORMAL** | `test_schema_validation` | `test_default_values` | Defaults may intentionally differ |
| **NORMAL** | `test_views_validation` | `test_no_unexpected_views_in_pg` | Informational — extra PG views |
| **NORMAL** | | `test_view_column_count` | Supplementary to column name check |
| **NORMAL** | | `test_view_definitions_exist` | Definition presence sanity check |
| **NORMAL** | | `test_views_are_queryable` | Smoke test — view not broken |
| **NORMAL** | `test_performance_validation` | `test_index_count_parity` | Index delta = performance risk, not data loss |
| **NORMAL** | | `test_indexed_columns_covered` | Missing index = slower queries |
| **NORMAL** | | `test_count_query_performance` | Performance degradation warning |

### Environment Panel

On session teardown, `conftest.py` writes `environment.properties` into the allure-results directory:

```properties
Source.Engine=Oracle 11g
Source.Host=oracle-host.corp.internal
Source.Schema=APP_OWNER
Target.Engine=PostgreSQL Aurora
Target.Host=my-aurora-cluster.cluster-xxxxx.us-east-1.rds.amazonaws.com
Target.Schema=public
Target.SSLMode=require
```

This populates the **Environment** widget in the Allure dashboard.

---

## 4. Project Structure

```
db-migration/
├── config/
│   ├── __init__.py
│   └── db_config.py            # Connection configs, type map, thresholds
├── utils/
│   ├── __init__.py
│   ├── db_connector.py         # Context-managed Oracle/PG connections
│   ├── reporters.py            # Mismatch recording, JSON/CSV/HTML reports
│   └── validators/             # Pure comparison logic (no pytest/allure)
│       ├── __init__.py
│       ├── schema.py           # Table, column, type, nullable, PK/FK checks
│       ├── data.py             # Row counts, aggregates, checksums, chunks
│       ├── integrity.py        # FK definitions, orphan record detection
│       ├── views.py            # View existence, columns, row counts, defs
│       └── performance.py      # Index parity, query timing, critical tables
├── tests/
│   ├── __init__.py
│   ├── conftest.py             # Shared fixtures, Allure env, auto-report export
│   ├── test_schema_validation.py      # Thin: calls validators, asserts, reports
│   ├── test_data_validation.py
│   ├── test_referential_integrity.py
│   ├── test_views_validation.py
│   └── test_performance_validation.py
├── .env.example                # Template — never commit .env
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## 5. Setup & Execution

### Prerequisites

```bash
pip install -r requirements.txt
```

Oracle Instant Client must be installed and on `LD_LIBRARY_PATH` / `DYLD_LIBRARY_PATH` for `cx_Oracle`.

Allure CLI must be installed to serve reports:

```bash
# macOS
brew install allure

# Linux / CI
curl -o allure.tgz -Ls https://github.com/allure-framework/allure2/releases/latest/download/allure-2.27.0.tgz
tar -xzf allure.tgz && export PATH=$PWD/allure-2.27.0/bin:$PATH
```

### Configure

```bash
cp .env.example .env
# Edit .env with actual read-only credentials
```

### Run All Validations

```bash
pytest
```

Allure results are auto-written to `reports/allure-results/` (configured in `pytest.ini`).

### Run by Category

```bash
pytest tests/test_schema_validation.py          # schema only
pytest tests/test_data_validation.py             # data only
pytest tests/test_referential_integrity.py       # FK & orphan checks
pytest tests/test_views_validation.py            # views validation
pytest tests/test_performance_validation.py      # indexes & perf
```

### Generate & View Allure Report

```bash
# Generate static HTML report
allure generate reports/allure-results -o reports/allure-report --clean

# Serve interactively (opens browser)
allure serve reports/allure-results
```

### Custom Allure Results Directory

```bash
pytest --alluredir=/custom/path/allure-results
```

Additional reports are also auto-generated in `reports/` at end of each session:
- `validation_<run_id>.json` — full structured results
- `mismatches_<run_id>.csv` — flat mismatch export
- `report_<run_id>.html` — standalone visual dashboard

---

## 6. Sample Validation Queries

These are representative of what the framework executes under the hood.

### Row Count

```sql
-- Oracle
SELECT COUNT(*) FROM APP_OWNER.ORDERS;

-- PostgreSQL
SELECT COUNT(*) FROM public.orders;
```

### Aggregate Checksum

```sql
-- Oracle
SELECT SUM("AMOUNT"), MIN("AMOUNT"), MAX("AMOUNT") FROM APP_OWNER.TRANSACTIONS;

-- PostgreSQL
SELECT SUM("amount"), MIN("amount"), MAX("amount") FROM public.transactions;
```

### FK Orphan Check (PostgreSQL)

```sql
SELECT COUNT(*)
FROM public.order_items oi
LEFT JOIN public.orders o ON oi.order_id = o.id
WHERE oi.order_id IS NOT NULL AND o.id IS NULL;
```

### Index Coverage (PostgreSQL)

```sql
SELECT i.relname, a.attname
FROM pg_class t
JOIN pg_index ix ON t.oid = ix.indrelid
JOIN pg_class i ON i.oid = ix.indexrelid
JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(ix.indkey)
JOIN pg_namespace n ON t.relnamespace = n.oid
WHERE n.nspname = 'public' AND t.relname = 'orders';
```

### View Existence

```sql
-- Oracle
SELECT view_name FROM all_views WHERE owner = 'APP_OWNER' ORDER BY view_name;

-- PostgreSQL
SELECT table_name FROM information_schema.views WHERE table_schema = 'public' ORDER BY table_name;
```

### View Column Comparison

```sql
-- Oracle
SELECT column_name, data_type FROM all_tab_columns
WHERE owner = 'APP_OWNER' AND table_name = 'V_ACTIVE_ORDERS' ORDER BY column_id;

-- PostgreSQL
SELECT column_name, data_type FROM information_schema.columns
WHERE table_schema = 'public' AND table_name = 'v_active_orders' ORDER BY ordinal_position;
```

### View Queryability Smoke Test (PostgreSQL)

```sql
SELECT 1 FROM public.v_active_orders LIMIT 1;
```

---

## 7. Error Logging & Mismatch Reporting

Every test records results via `utils/reporters.py`:

- **`MismatchRecord`** — captures `test_area`, `table_name`, `column_name`, `oracle_value`, `postgres_value`, `severity`, and `detail`.
- On session teardown, the shared `ValidationReport` fixture auto-exports:
  - **Allure JSON attachment** — validation summary attached directly to the Allure report
  - **JSON** — machine-readable, suitable for CI pipelines
  - **CSV** — flat export for spreadsheet review
  - **HTML** — color-coded standalone dashboard (red = ERROR, yellow = WARNING)

Severity levels:
| Level     | Meaning                                            |
|-----------|----------------------------------------------------|
| `ERROR`   | Hard failure — data loss or structural mismatch    |
| `WARNING` | Acceptable variance — review recommended           |
| `INFO`    | Informational — no action required                 |

---

## 8. Configuration Reference

All thresholds are in `config/db_config.py → ValidationConfig`:

| Parameter                    | Default       | Purpose                                           |
|------------------------------|---------------|---------------------------------------------------|
| `row_count_tolerance_pct`    | `0.0`         | % variance allowed in row counts                  |
| `checksum_sample_size`       | `10,000`      | Rows sampled for MD5 checksum                     |
| `large_table_threshold`      | `1,000,000`   | Tables above this use chunked validation          |
| `chunk_size`                 | `100,000`     | Rows per chunk for large-table range scans        |
| `numeric_precision_tolerance`| `1e-6`        | Float comparison tolerance                        |
| `query_perf_degradation_pct` | `20.0`        | Alert if PG query is > 20% slower than Oracle     |
| `critical_tables`            | env-driven    | Comma-separated list of business-critical tables  |

---

## 9. Tools & Environment

| Tool / Technology       | Role                                     |
|-------------------------|------------------------------------------|
| **Oracle SQL**          | Source queries via `cx_Oracle`            |
| **PostgreSQL SQL**      | Target queries via `psycopg2`            |
| **AWS Aurora**          | Managed PostgreSQL target                |
| **Python 3.10+**        | Runtime                                  |
| **pytest**              | Test orchestration, markers, fixtures    |
| **Allure**              | Rich interactive reporting (epics, features, stories, steps) |
| **allure-pytest**       | Pytest plugin for Allure integration     |
| **python-dotenv**       | Environment variable management          |

---

## 10. Key Design Decisions

1. **Read-only access** — Both source and target connections are read-only. No writes, no schema modifications.
2. **Session-scoped fixtures** — Table lists and DB configs are fetched once per run, not per test.
3. **Deferred imports** — `cx_Oracle` and `psycopg2` are imported inside functions so the framework loads even if one driver is missing.
4. **Allure-first reporting** — Every test is annotated with `@allure.epic`, `@allure.feature`, `@allure.story`, `@allure.severity`, and `@allure.title`. Sub-iterations use `@allure.step` for drill-down transparency. Performance timings and row counts are attached inline via `allure.attach`.
5. **Mismatch-first reporting** — Tests don't just pass/fail; every delta is recorded with context for post-run triage (both in Allure and in standalone JSON/CSV/HTML).
6. **Chunked large-table validation** — Tables over 1M rows are validated in PK-range partitions to avoid memory pressure and query timeouts.
7. **Configurable tolerance** — Numeric precision, row-count variance, and performance degradation thresholds are all tunable via env vars or `ValidationConfig`.
8. **Environment properties** — `conftest.py` auto-writes `environment.properties` so the Allure dashboard surfaces source/target engine, host, and schema info in the Environment widget.
9. **Validators layer** — All SQL queries and comparison logic live in `utils/validators/` (pure functions, no pytest/allure deps). Test files are thin orchestrators: call a validator, record mismatches, assert. This keeps tests readable and validators independently testable.

