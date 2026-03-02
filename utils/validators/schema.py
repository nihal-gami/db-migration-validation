"""
Schema Validators
-----------------
Pure comparison logic for schema migration validation.
Each method returns a list of error/warning dicts — no pytest, no allure, no side effects.
"""

from __future__ import annotations
from typing import Any

from config.db_config import ORACLE_TO_PG_TYPE_MAP
from utils.db_connector import oracle_cursor, pg_cursor, fetch_all, fetch_scalar


# ── SQL Constants ────────────────────────────────────────────────────

ORA_COLUMNS_SQL = """
    SELECT column_name, data_type, nullable, data_default, data_length, data_precision, data_scale
    FROM all_tab_columns
    WHERE owner = UPPER(:1) AND table_name = UPPER(:2)
    ORDER BY column_id
"""

PG_COLUMNS_SQL = """
    SELECT column_name, data_type, is_nullable, column_default,
           character_maximum_length, numeric_precision, numeric_scale
    FROM information_schema.columns
    WHERE table_schema = %s AND table_name = %s
    ORDER BY ordinal_position
"""

ORA_PK_SQL = """
    SELECT acc.constraint_name, acc.column_name
    FROM all_constraints ac
    JOIN all_cons_columns acc ON ac.constraint_name = acc.constraint_name AND ac.owner = acc.owner
    WHERE ac.owner = UPPER(:1) AND ac.table_name = UPPER(:2) AND ac.constraint_type = 'P'
    ORDER BY acc.position
"""

PG_PK_SQL = """
    SELECT kcu.constraint_name, kcu.column_name
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
        ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
    WHERE tc.table_schema = %s AND tc.table_name = %s AND tc.constraint_type = 'PRIMARY KEY'
    ORDER BY kcu.ordinal_position
"""


# ── Validators ───────────────────────────────────────────────────────

def find_missing_tables(oracle_tables: list[str], pg_tables: list[str]) -> list[str]:
    """Return Oracle table names not found in PG (case-insensitive)."""
    pg_lower = {t.lower() for t in pg_tables}
    return [t for t in oracle_tables if t.lower() not in pg_lower]


def compare_columns(oracle_cfg, pg_cfg, table: str) -> dict[str, Any]:
    """
    Return {ora_cols, pg_cols, missing, extra} for a single table.
    """
    with oracle_cursor(oracle_cfg) as oc:
        ora_rows = fetch_all(oc, ORA_COLUMNS_SQL, (oracle_cfg.schema, table))
    with pg_cursor(pg_cfg) as pc:
        pg_rows = fetch_all(pc, PG_COLUMNS_SQL, (pg_cfg.schema, table.lower()))

    ora_cols = {r[0].lower() for r in ora_rows}
    pg_cols = {r[0].lower() for r in pg_rows}
    return {
        "ora_rows": ora_rows,
        "pg_rows": pg_rows,
        "ora_cols": ora_cols,
        "pg_cols": pg_cols,
        "missing": ora_cols - pg_cols,
        "extra": pg_cols - ora_cols,
    }


def check_datatype_mapping(ora_rows, pg_rows) -> list[dict]:
    """
    Compare Oracle datatypes to PG datatypes using ORACLE_TO_PG_TYPE_MAP.
    Returns list of mismatch dicts: {col, ora_type, pg_type, allowed}.
    """
    pg_map = {r[0].lower(): r[1].lower() for r in pg_rows}
    mismatches = []
    for row in ora_rows:
        col = row[0].lower()
        ora_type = row[1].upper()
        pg_type = pg_map.get(col)
        if pg_type is None:
            continue
        allowed = ORACLE_TO_PG_TYPE_MAP.get(ora_type, [])
        if pg_type not in allowed:
            mismatches.append({"col": col, "ora_type": ora_type, "pg_type": pg_type, "allowed": allowed})
    return mismatches


def check_nullable(ora_rows, pg_rows) -> list[dict]:
    """
    Compare nullable attribute (Oracle Y/N → PG YES/NO).
    Returns list of mismatch dicts: {col, ora_nullable, pg_nullable}.
    """
    pg_nullable = {r[0].lower(): r[2].upper() for r in pg_rows}
    mismatches = []
    for row in ora_rows:
        col = row[0].lower()
        ora_null = "YES" if row[2] == "Y" else "NO"
        pg_null = pg_nullable.get(col)
        if pg_null and ora_null != pg_null:
            mismatches.append({"col": col, "ora_nullable": ora_null, "pg_nullable": pg_null})
    return mismatches


def check_defaults(ora_rows, pg_rows) -> list[dict]:
    """
    Compare default values. Returns list of warning dicts: {col, ora_default, pg_default}.
    """
    pg_defaults = {r[0].lower(): (r[3] or "").strip() for r in pg_rows}
    warnings = []
    for row in ora_rows:
        col = row[0].lower()
        ora_default = (row[3] or "").strip()
        pg_default = pg_defaults.get(col, "")
        if ora_default and not pg_default:
            warnings.append({"col": col, "ora_default": ora_default, "pg_default": pg_default})
    return warnings


def compare_primary_keys(oracle_cfg, pg_cfg, table: str) -> dict[str, Any]:
    """Return {ora_pk_cols, pg_pk_cols, match}."""
    with oracle_cursor(oracle_cfg) as oc:
        ora_pk = [r[1].lower() for r in fetch_all(oc, ORA_PK_SQL, (oracle_cfg.schema, table))]
    with pg_cursor(pg_cfg) as pc:
        pg_pk = [r[1].lower() for r in fetch_all(pc, PG_PK_SQL, (pg_cfg.schema, table.lower()))]
    return {"ora_pk_cols": ora_pk, "pg_pk_cols": pg_pk, "match": ora_pk == pg_pk}


def compare_fk_count(oracle_cfg, pg_cfg, table: str) -> dict[str, Any]:
    """Return {ora_count, pg_count, match}."""
    with oracle_cursor(oracle_cfg) as oc:
        ora_fk = fetch_scalar(
            oc,
            "SELECT COUNT(*) FROM all_constraints "
            "WHERE owner = UPPER(:1) AND table_name = UPPER(:2) AND constraint_type = 'R'",
            (oracle_cfg.schema, table),
        )
    with pg_cursor(pg_cfg) as pc:
        pg_fk = fetch_scalar(
            pc,
            "SELECT COUNT(*) FROM information_schema.table_constraints "
            "WHERE table_schema = %s AND table_name = %s AND constraint_type = 'FOREIGN KEY'",
            (pg_cfg.schema, table.lower()),
        )
    return {"ora_count": ora_fk, "pg_count": pg_fk, "match": ora_fk == pg_fk}
