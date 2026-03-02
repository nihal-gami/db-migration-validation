"""
Performance Validators
-----------------------
Index comparison, query timing, and critical table checks.
"""

from __future__ import annotations
import time
from typing import Any

from utils.db_connector import oracle_cursor, pg_cursor, fetch_all, fetch_scalar


# ── SQL Constants ────────────────────────────────────────────────────

ORA_INDEX_SQL = """
    SELECT index_name, column_name, column_position
    FROM all_ind_columns
    WHERE table_owner = UPPER(:1) AND table_name = UPPER(:2)
    ORDER BY index_name, column_position
"""

PG_INDEX_SQL = """
    SELECT
        i.relname AS index_name,
        a.attname AS column_name,
        array_position(ix.indkey, a.attnum) AS column_position
    FROM pg_class t
    JOIN pg_index ix ON t.oid = ix.indrelid
    JOIN pg_class i ON i.oid = ix.indexrelid
    JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(ix.indkey)
    JOIN pg_namespace n ON t.relnamespace = n.oid
    WHERE n.nspname = %s AND t.relname = %s
    ORDER BY i.relname, array_position(ix.indkey, a.attnum)
"""


# ── Validators ───────────────────────────────────────────────────────

def compare_index_count(oracle_cfg, pg_cfg, table: str) -> dict[str, Any]:
    """Return {ora_count, pg_count, deficit} — deficit > 0 means PG has fewer."""
    with oracle_cursor(oracle_cfg) as oc:
        ora_names = {r[0].lower() for r in fetch_all(oc, ORA_INDEX_SQL, (oracle_cfg.schema, table))}
    with pg_cursor(pg_cfg) as pc:
        pg_names = {r[0].lower() for r in fetch_all(pc, PG_INDEX_SQL, (pg_cfg.schema, table.lower()))}
    return {"ora_count": len(ora_names), "pg_count": len(pg_names), "deficit": len(ora_names) - len(pg_names)}


def find_missing_indexed_columns(oracle_cfg, pg_cfg, table: str) -> list[str]:
    """Return Oracle-indexed columns not indexed in PG."""
    with oracle_cursor(oracle_cfg) as oc:
        ora_cols = {r[1].lower() for r in fetch_all(oc, ORA_INDEX_SQL, (oracle_cfg.schema, table))}
    with pg_cursor(pg_cfg) as pc:
        pg_cols = {r[1].lower() for r in fetch_all(pc, PG_INDEX_SQL, (pg_cfg.schema, table.lower()))}
    return list(ora_cols - pg_cols)


def time_query(cfg, sql: str, engine: str = "oracle") -> float:
    """Execute a query and return elapsed seconds."""
    ctx = oracle_cursor if engine == "oracle" else pg_cursor
    with ctx(cfg) as cur:
        t0 = time.perf_counter()
        cur.execute(sql)
        cur.fetchall()
        return time.perf_counter() - t0


def benchmark_count(oracle_cfg, pg_cfg, table: str) -> dict[str, Any]:
    """
    Time SELECT COUNT(*) on both databases.
    Returns {ora_time, pg_time, degradation_pct}.
    """
    ora_sql = f'SELECT COUNT(*) FROM "{oracle_cfg.schema}"."{table}"'
    pg_sql = f'SELECT COUNT(*) FROM "{pg_cfg.schema}"."{table.lower()}"'

    ora_t = time_query(oracle_cfg, ora_sql, engine="oracle")
    pg_t = time_query(pg_cfg, pg_sql, engine="pg")

    degradation = ((pg_t - ora_t) / ora_t * 100) if ora_t > 0 else 0.0
    return {"ora_time": ora_t, "pg_time": pg_t, "degradation_pct": degradation}


def check_table_exists_pg(pg_cfg, table: str) -> bool:
    """Return True if the table exists in PG."""
    with pg_cursor(pg_cfg) as pc:
        count = fetch_scalar(
            pc,
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema = %s AND table_name = %s",
            (pg_cfg.schema, table.lower()),
        )
    return bool(count)


def compare_critical_row_count(oracle_cfg, pg_cfg, table: str) -> dict[str, Any]:
    """Exact row count comparison for critical tables. Returns {ora, pg, match}."""
    with oracle_cursor(oracle_cfg) as oc:
        ora = fetch_scalar(oc, f'SELECT COUNT(*) FROM "{oracle_cfg.schema}"."{table}"')
    with pg_cursor(pg_cfg) as pc:
        pg = fetch_scalar(pc, f'SELECT COUNT(*) FROM "{pg_cfg.schema}"."{table.lower()}"')
    return {"ora": ora, "pg": pg, "match": ora == pg}
