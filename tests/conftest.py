"""
Shared fixtures for all migration validation tests.
Allure environment properties are written on session teardown.
"""

import logging
import os
import sys
import pytest
import allure

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from config.db_config import OracleConfig, PostgresConfig, ValidationConfig
from utils.reporters import ValidationReport

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
)


# ---------------------------------------------------------------------------
# Session-scoped fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def oracle_cfg():
    return OracleConfig()


@pytest.fixture(scope="session")
def pg_cfg():
    return PostgresConfig()


@pytest.fixture(scope="session")
def val_cfg():
    return ValidationConfig()


@pytest.fixture(scope="session")
def report():
    """Single report instance shared across the entire test session."""
    rpt = ValidationReport()
    yield rpt
    rpt.finalize()
    report_dir = os.getenv("REPORT_DIR", "reports")
    rpt.to_json(report_dir)
    rpt.to_csv(report_dir)
    rpt.to_html(report_dir)

    # Attach summary to Allure as JSON
    import json
    allure.attach(
        json.dumps(rpt.summary, indent=2),
        name="Validation Summary",
        attachment_type=allure.attachment_type.JSON,
    )


# ---------------------------------------------------------------------------
# Allure environment properties (written once per session)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def allure_environment(oracle_cfg, pg_cfg):
    """Write environment.properties into the allure-results directory."""
    yield
    allure_dir = os.getenv("ALLURE_RESULTS_DIR", "reports/allure-results")
    os.makedirs(allure_dir, exist_ok=True)
    props = {
        "Source.Engine": "Oracle 11g",
        "Source.Host": oracle_cfg.host,
        "Source.Schema": oracle_cfg.schema,
        "Target.Engine": "PostgreSQL Aurora",
        "Target.Host": pg_cfg.host,
        "Target.Schema": pg_cfg.schema,
        "Target.SSLMode": pg_cfg.sslmode,
    }
    with open(os.path.join(allure_dir, "environment.properties"), "w") as f:
        for k, v in props.items():
            f.write(f"{k}={v}\n")


# ---------------------------------------------------------------------------
# Helpers exposed as fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def oracle_tables(oracle_cfg):
    """Return list of table names in the Oracle source schema."""
    from utils.db_connector import oracle_cursor, fetch_all

    with oracle_cursor(oracle_cfg) as cur:
        rows = fetch_all(
            cur,
            "SELECT table_name FROM all_tables WHERE owner = UPPER(:1) ORDER BY table_name",
            (oracle_cfg.schema,),
        )
    return [r[0] for r in rows]


@pytest.fixture(scope="session")
def pg_tables(pg_cfg):
    """Return list of table names in the PostgreSQL target schema."""
    from utils.db_connector import pg_cursor, fetch_all

    with pg_cursor(pg_cfg) as cur:
        rows = fetch_all(
            cur,
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = %s AND table_type = 'BASE TABLE' ORDER BY table_name",
            (pg_cfg.schema,),
        )
    return [r[0] for r in rows]
