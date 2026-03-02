"""
Views Validators
----------------
View existence, column comparison, row counts, and definition checks.
"""

from __future__ import annotations
from typing import Any

from utils.db_connector import oracle_cursor, pg_cursor, fetch_all, fetch_scalar


# ── SQL Constants ────────────────────────────────────────────────────

ORA_VIEWS_SQL = """
    SELECT view_name FROM all_views
    WHERE owner = UPPER(:1)
    ORDER BY view_name
"""

PG_VIEWS_SQL = """
    SELECT table_name FROM information_schema.views
    WHERE table_schema = %s
    ORDER BY table_name
"""

ORA_VIEW_COLS_SQL = """
    SELECT column_name, data_type
    FROM all_tab_columns
    WHERE owner = UPPER(:1) AND table_name = UPPER(:2)
    ORDER BY column_id
"""

PG_VIEW_COLS_SQL = """
    SELECT column_name, data_type
    FROM information_schema.columns
    WHERE table_schema = %s AND table_name = %s
    ORDER BY ordinal_position
"""

PG_VIEW_DEF_SQL = """
    SELECT view_definition FROM information_schema.views
    WHERE table_schema = %s AND table_name = %s
"""


# ── Validators ───────────────────────────────────────────────────────

def get_oracle_views(oracle_cfg) -> list[str]:
    """Return list of view names from Oracle."""
    with oracle_cursor(oracle_cfg) as cur:
        return [r[0] for r in fetch_all(cur, ORA_VIEWS_SQL, (oracle_cfg.schema,))]


def get_pg_views(pg_cfg) -> list[str]:
    """Return list of view names from PostgreSQL."""
    with pg_cursor(pg_cfg) as cur:
        return [r[0] for r in fetch_all(cur, PG_VIEWS_SQL, (pg_cfg.schema,))]


def find_missing_views(oracle_views: list[str], pg_views: list[str]) -> list[str]:
    """Return Oracle view names not found in PG."""
    pg_lower = {v.lower() for v in pg_views}
    return [v for v in oracle_views if v.lower() not in pg_lower]


def find_extra_views(oracle_views: list[str], pg_views: list[str]) -> list[str]:
    """Return PG view names not found in Oracle."""
    ora_lower = {v.lower() for v in oracle_views}
    return [v for v in pg_views if v.lower() not in ora_lower]


def common_views(oracle_views: list[str], pg_views: list[str]) -> list[str]:
    """Return Oracle views that also exist in PG."""
    pg_lower = {v.lower() for v in pg_views}
    return [v for v in oracle_views if v.lower() in pg_lower]


def compare_view_columns(oracle_cfg, pg_cfg, view: str) -> dict[str, Any]:
    """
    Return {ora_cols, pg_cols, missing, extra, order_match, count_match}.
    """
    with oracle_cursor(oracle_cfg) as oc:
        ora_cols = [r[0].lower() for r in fetch_all(oc, ORA_VIEW_COLS_SQL, (oracle_cfg.schema, view))]
    with pg_cursor(pg_cfg) as pc:
        pg_cols = [r[0].lower() for r in fetch_all(pc, PG_VIEW_COLS_SQL, (pg_cfg.schema, view.lower()))]

    ora_set = set(ora_cols)
    pg_set = set(pg_cols)
    return {
        "ora_cols": ora_cols,
        "pg_cols": pg_cols,
        "missing": ora_set - pg_set,
        "extra": pg_set - ora_set,
        "order_match": ora_cols == pg_cols,
        "count_match": len(ora_cols) == len(pg_cols),
    }


def compare_view_row_count(oracle_cfg, pg_cfg, view: str) -> dict[str, Any]:
    """
    Compare COUNT(*) for a view. Handles query errors gracefully.
    Returns {ora_count, pg_count, match, ora_error, pg_error}.
    """
    ora_count = None
    pg_count = None
    ora_error = None
    pg_error = None

    try:
        with oracle_cursor(oracle_cfg) as oc:
            ora_count = fetch_scalar(oc, f'SELECT COUNT(*) FROM "{oracle_cfg.schema}"."{view}"')
    except Exception as exc:
        ora_error = str(exc)

    try:
        with pg_cursor(pg_cfg) as pc:
            pg_count = fetch_scalar(pc, f'SELECT COUNT(*) FROM "{pg_cfg.schema}"."{view.lower()}"')
    except Exception as exc:
        pg_error = str(exc)

    match = ora_count == pg_count and ora_error is None and pg_error is None
    return {
        "ora_count": ora_count, "pg_count": pg_count,
        "match": match, "ora_error": ora_error, "pg_error": pg_error,
    }


def check_view_definition(pg_cfg, view: str) -> dict[str, Any]:
    """Check if PG view definition is non-empty. Returns {definition, exists}."""
    with pg_cursor(pg_cfg) as pc:
        pg_def = fetch_scalar(pc, PG_VIEW_DEF_SQL, (pg_cfg.schema, view.lower()))
    has_def = bool(pg_def and pg_def.strip())
    return {"definition": pg_def, "exists": has_def}


def check_view_queryable(pg_cfg, view: str) -> dict[str, Any]:
    """Run SELECT 1 LIMIT 1 on the PG view. Returns {queryable, error}."""
    try:
        with pg_cursor(pg_cfg) as pc:
            pc.execute(f'SELECT 1 FROM "{pg_cfg.schema}"."{view.lower()}" LIMIT 1')
        return {"queryable": True, "error": None}
    except Exception as exc:
        return {"queryable": False, "error": str(exc)}
