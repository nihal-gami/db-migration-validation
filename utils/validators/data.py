"""
Data Validators
---------------
Pure comparison logic for data migration validation.
Row counts, aggregates, checksums, chunked validation.
"""

from __future__ import annotations
import hashlib
from typing import Any

from utils.db_connector import oracle_cursor, pg_cursor, fetch_all, fetch_scalar


# ── SQL Constants ────────────────────────────────────────────────────

ORA_NUMERIC_COLS_SQL = """
    SELECT column_name FROM all_tab_columns
    WHERE owner = UPPER(:1) AND table_name = UPPER(:2)
      AND data_type IN ('NUMBER','FLOAT','BINARY_FLOAT','BINARY_DOUBLE')
    ORDER BY column_id
"""


# ── Validators ───────────────────────────────────────────────────────

def compare_row_count(oracle_cfg, pg_cfg, table: str) -> dict[str, Any]:
    """Return {ora_count, pg_count, diff_pct}."""
    with oracle_cursor(oracle_cfg) as oc:
        ora = fetch_scalar(oc, f'SELECT COUNT(*) FROM "{oracle_cfg.schema}"."{table}"')
    with pg_cursor(pg_cfg) as pc:
        pg = fetch_scalar(pc, f'SELECT COUNT(*) FROM "{pg_cfg.schema}"."{table.lower()}"')
    diff_pct = abs(ora - pg) / max(ora, 1) * 100 if (ora or pg) else 0.0
    return {"ora_count": ora, "pg_count": pg, "diff_pct": diff_pct}


def get_numeric_columns(oracle_cfg, table: str) -> list[str]:
    """Return lowercase numeric column names from Oracle."""
    with oracle_cursor(oracle_cfg) as oc:
        rows = fetch_all(oc, ORA_NUMERIC_COLS_SQL, (oracle_cfg.schema, table))
    return [r[0].lower() for r in rows]


def compare_aggregate(oracle_cfg, pg_cfg, table: str, col: str, agg: str) -> dict[str, Any]:
    """
    Compare a single aggregate (SUM/MIN/MAX) for a numeric column.
    Returns {ora_val, pg_val, diff, match} where match uses the given tolerance.
    """
    with oracle_cursor(oracle_cfg) as oc:
        ora_val = fetch_scalar(oc, f'SELECT {agg}("{col.upper()}") FROM "{oracle_cfg.schema}"."{table}"')
    with pg_cursor(pg_cfg) as pc:
        pg_val = fetch_scalar(pc, f'SELECT {agg}("{col}") FROM "{pg_cfg.schema}"."{table.lower()}"')

    if ora_val is None and pg_val is None:
        return {"ora_val": None, "pg_val": None, "diff": 0.0, "both_null": True}

    try:
        ora_f = float(ora_val) if ora_val is not None else 0.0
        pg_f = float(pg_val) if pg_val is not None else 0.0
    except (TypeError, ValueError):
        ora_f, pg_f = 0.0, 0.0

    diff = abs(ora_f - pg_f)
    return {"ora_val": ora_val, "pg_val": pg_val, "diff": diff, "both_null": False}


def hash_rows(rows) -> str:
    """Compute MD5 of pipe-delimited row values."""
    h = hashlib.md5()
    for row in rows:
        h.update("|".join(str(c) for c in row).encode())
    return h.hexdigest()


def compare_checksum(oracle_cfg, pg_cfg, table: str, sample: int) -> dict[str, Any]:
    """
    Fetch first `sample` rows from both databases (ordered by col 1), hash and compare.
    Returns {ora_hash, pg_hash, match, cols}.
    """
    with oracle_cursor(oracle_cfg) as oc:
        cols_rows = fetch_all(
            oc,
            "SELECT column_name FROM all_tab_columns "
            "WHERE owner = UPPER(:1) AND table_name = UPPER(:2) ORDER BY column_id",
            (oracle_cfg.schema, table),
        )
        cols = [r[0] for r in cols_rows]
        if not cols:
            return {"ora_hash": None, "pg_hash": None, "match": True, "cols": []}

        col_list = ", ".join(f'"{c}"' for c in cols)
        ora_rows = fetch_all(
            oc,
            f'SELECT * FROM (SELECT {col_list} FROM "{oracle_cfg.schema}"."{table}" '
            f'ORDER BY 1) WHERE ROWNUM <= {sample}',
        )

    with pg_cursor(pg_cfg) as pc:
        col_list_pg = ", ".join(f'"{c.lower()}"' for c in cols)
        pg_rows = fetch_all(
            pc,
            f'SELECT {col_list_pg} FROM "{pg_cfg.schema}"."{table.lower()}" '
            f"ORDER BY 1 LIMIT {sample}",
        )

    ora_hash = hash_rows(ora_rows)
    pg_hash = hash_rows(pg_rows)
    return {"ora_hash": ora_hash, "pg_hash": pg_hash, "match": ora_hash == pg_hash, "cols": cols}


def get_pk_column(oracle_cfg, table: str) -> str | None:
    """Return the first PK column name for a table, or None."""
    with oracle_cursor(oracle_cfg) as oc:
        return fetch_scalar(
            oc,
            "SELECT acc.column_name FROM all_constraints ac "
            "JOIN all_cons_columns acc ON ac.constraint_name = acc.constraint_name AND ac.owner = acc.owner "
            "WHERE ac.owner = UPPER(:1) AND ac.table_name = UPPER(:2) AND ac.constraint_type = 'P' "
            "AND acc.position = 1",
            (oracle_cfg.schema, table),
        )


def get_pk_range(oracle_cfg, table: str, pk_col: str) -> tuple:
    """Return (min_pk, max_pk) for the given PK column."""
    with oracle_cursor(oracle_cfg) as oc:
        min_pk = fetch_scalar(oc, f'SELECT MIN("{pk_col}") FROM "{oracle_cfg.schema}"."{table}"')
        max_pk = fetch_scalar(oc, f'SELECT MAX("{pk_col}") FROM "{oracle_cfg.schema}"."{table}"')
    return min_pk, max_pk


def compare_chunk_count(oracle_cfg, pg_cfg, table: str, pk_col: str, lower: int, upper: int) -> dict[str, Any]:
    """Compare COUNT(*) for a PK-range chunk. Returns {ora_count, pg_count, match}."""
    with oracle_cursor(oracle_cfg) as oc:
        ora_cnt = fetch_scalar(
            oc,
            f'SELECT COUNT(*) FROM "{oracle_cfg.schema}"."{table}" '
            f'WHERE "{pk_col}" >= :1 AND "{pk_col}" < :2',
            (lower, upper),
        )
    with pg_cursor(pg_cfg) as pc:
        pg_cnt = fetch_scalar(
            pc,
            f'SELECT COUNT(*) FROM "{pg_cfg.schema}"."{table.lower()}" '
            f'WHERE "{pk_col.lower()}" >= %s AND "{pk_col.lower()}" < %s',
            (lower, upper),
        )
    return {"ora_count": ora_cnt, "pg_count": pg_cnt, "match": ora_cnt == pg_cnt}
