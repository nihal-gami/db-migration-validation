"""
Database connector utilities.
Provides context-managed connections for Oracle 11g and PostgreSQL Aurora.
"""

import contextlib
import logging
from typing import Any, Generator, List, Tuple

logger = logging.getLogger(__name__)


def get_oracle_connection(config):
    """Return a cx_Oracle connection using OracleConfig."""
    import cx_Oracle  # deferred import — not needed in PG-only envs

    conn = cx_Oracle.connect(
        user=config.user,
        password=config.password,
        dsn=config.dsn,
    )
    logger.info("Connected to Oracle @ %s", config.dsn)
    return conn


def get_pg_connection(config):
    """Return a psycopg2 connection using PostgresConfig."""
    import psycopg2  # deferred import

    conn = psycopg2.connect(config.connection_string)
    logger.info("Connected to PostgreSQL @ %s:%s/%s", config.host, config.port, config.database)
    return conn


@contextlib.contextmanager
def oracle_cursor(config) -> Generator:
    conn = get_oracle_connection(config)
    try:
        cur = conn.cursor()
        yield cur
    finally:
        conn.close()


@contextlib.contextmanager
def pg_cursor(config) -> Generator:
    conn = get_pg_connection(config)
    try:
        cur = conn.cursor()
        yield cur
    finally:
        conn.close()


def fetch_all(cursor, sql: str, params: tuple = ()) -> List[Tuple[Any, ...]]:
    """Execute SQL and return all rows."""
    cursor.execute(sql, params)
    return cursor.fetchall()


def fetch_scalar(cursor, sql: str, params: tuple = ()) -> Any:
    """Execute SQL and return a single scalar value."""
    cursor.execute(sql, params)
    row = cursor.fetchone()
    return row[0] if row else None
