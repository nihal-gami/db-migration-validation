"""
Referential Integrity Validators
---------------------------------
FK definition comparison and orphan record detection.
"""

from __future__ import annotations
from typing import Any

from utils.db_connector import oracle_cursor, pg_cursor, fetch_all, fetch_scalar


# ── SQL Constants ────────────────────────────────────────────────────

ORA_FK_SQL = """
    SELECT
        ac.constraint_name,
        acc.column_name,
        ac_r.table_name  AS ref_table,
        acc_r.column_name AS ref_column
    FROM all_constraints ac
    JOIN all_cons_columns acc
        ON ac.constraint_name = acc.constraint_name AND ac.owner = acc.owner
    JOIN all_constraints ac_r
        ON ac.r_constraint_name = ac_r.constraint_name AND ac.r_owner = ac_r.owner
    JOIN all_cons_columns acc_r
        ON ac_r.constraint_name = acc_r.constraint_name AND ac_r.owner = acc_r.owner
        AND acc.position = acc_r.position
    WHERE ac.owner = UPPER(:1)
      AND ac.table_name = UPPER(:2)
      AND ac.constraint_type = 'R'
    ORDER BY ac.constraint_name, acc.position
"""

PG_FK_SQL = """
    SELECT
        tc.constraint_name,
        kcu.column_name,
        ccu.table_name  AS ref_table,
        ccu.column_name AS ref_column
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
        ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
    JOIN information_schema.constraint_column_usage ccu
        ON tc.constraint_name = ccu.constraint_name AND tc.table_schema = ccu.table_schema
    WHERE tc.table_schema = %s
      AND tc.table_name = %s
      AND tc.constraint_type = 'FOREIGN KEY'
    ORDER BY tc.constraint_name, kcu.ordinal_position
"""


# ── Validators ───────────────────────────────────────────────────────

def compare_fk_definitions(oracle_cfg, pg_cfg, table: str) -> dict[str, Any]:
    """
    Compare FK (child_col, parent_table, parent_col) tuples.
    Returns {ora_set, pg_set, missing}.
    """
    with oracle_cursor(oracle_cfg) as oc:
        ora_fks = fetch_all(oc, ORA_FK_SQL, (oracle_cfg.schema, table))
    with pg_cursor(pg_cfg) as pc:
        pg_fks = fetch_all(pc, PG_FK_SQL, (pg_cfg.schema, table.lower()))

    ora_set = {(r[1].lower(), r[2].lower(), r[3].lower()) for r in ora_fks}
    pg_set = {(r[1].lower(), r[2].lower(), r[3].lower()) for r in pg_fks}
    return {"ora_set": ora_set, "pg_set": pg_set, "missing": ora_set - pg_set}


def get_pg_fk_definitions(pg_cfg, table: str) -> dict[str, list]:
    """
    Return PG FK definitions grouped by constraint name.
    {constraint_name: [(constraint_name, child_col, parent_table, parent_col), ...]}
    """
    with pg_cursor(pg_cfg) as pc:
        rows = fetch_all(pc, PG_FK_SQL, (pg_cfg.schema, table.lower()))
    grouped: dict[str, list] = {}
    for row in rows:
        grouped.setdefault(row[0], []).append(row)
    return grouped


def count_orphaned_records(pg_cfg, table: str, child_col: str, parent_table: str, parent_col: str) -> int:
    """
    LEFT JOIN child → parent, count rows where parent key is NULL.
    Returns orphan count.
    """
    sql = (
        f'SELECT COUNT(*) FROM "{pg_cfg.schema}"."{table.lower()}" c '
        f'LEFT JOIN "{pg_cfg.schema}"."{parent_table}" p '
        f'  ON c."{child_col}" = p."{parent_col}" '
        f'WHERE c."{child_col}" IS NOT NULL AND p."{parent_col}" IS NULL'
    )
    with pg_cursor(pg_cfg) as pc:
        result = fetch_scalar(pc, sql)
    return result or 0
