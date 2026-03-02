"""
Database connection configuration for Oracle 11g (source) and PostgreSQL Aurora (target).

All credentials are loaded from environment variables or .env file.
No production credentials are stored in code.
"""

import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class OracleConfig:
    host: str = field(default_factory=lambda: os.getenv("ORACLE_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(os.getenv("ORACLE_PORT", "1521")))
    service_name: str = field(default_factory=lambda: os.getenv("ORACLE_SERVICE", "ORCL"))
    user: str = field(default_factory=lambda: os.getenv("ORACLE_USER", ""))
    password: str = field(default_factory=lambda: os.getenv("ORACLE_PASSWORD", ""))
    schema: str = field(default_factory=lambda: os.getenv("ORACLE_SCHEMA", ""))

    @property
    def dsn(self) -> str:
        return f"{self.host}:{self.port}/{self.service_name}"


@dataclass
class PostgresConfig:
    host: str = field(default_factory=lambda: os.getenv("PG_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(os.getenv("PG_PORT", "5432")))
    database: str = field(default_factory=lambda: os.getenv("PG_DATABASE", ""))
    user: str = field(default_factory=lambda: os.getenv("PG_USER", ""))
    password: str = field(default_factory=lambda: os.getenv("PG_PASSWORD", ""))
    schema: str = field(default_factory=lambda: os.getenv("PG_SCHEMA", "public"))
    sslmode: str = field(default_factory=lambda: os.getenv("PG_SSLMODE", "require"))

    @property
    def connection_string(self) -> str:
        return (
            f"host={self.host} port={self.port} dbname={self.database} "
            f"user={self.user} password={self.password} sslmode={self.sslmode}"
        )


@dataclass
class ValidationConfig:
    """Thresholds and settings for validation tests."""
    row_count_tolerance_pct: float = 0.0          # 0% tolerance by default (exact match)
    checksum_sample_size: int = 10000              # rows to sample for checksum
    large_table_threshold: int = 1_000_000         # tables above this use chunked validation
    chunk_size: int = 100_000                      # rows per chunk for large tables
    numeric_precision_tolerance: float = 1e-6      # floating-point comparison tolerance
    query_perf_degradation_pct: float = 20.0       # alert if PG query > 20% slower
    critical_tables: list = field(default_factory=lambda: os.getenv(
        "CRITICAL_TABLES", ""
    ).split(",") if os.getenv("CRITICAL_TABLES") else [])
    report_dir: str = field(default_factory=lambda: os.getenv("REPORT_DIR", "reports"))


# --- Datatype mapping: Oracle 11g → PostgreSQL Aurora ---
ORACLE_TO_PG_TYPE_MAP = {
    "NUMBER":           ["numeric", "integer", "bigint", "smallint", "double precision", "real"],
    "VARCHAR2":         ["character varying", "varchar", "text"],
    "NVARCHAR2":        ["character varying", "varchar", "text"],
    "CHAR":             ["character", "char", "bpchar"],
    "NCHAR":            ["character", "char", "bpchar"],
    "CLOB":             ["text"],
    "NCLOB":            ["text"],
    "BLOB":             ["bytea"],
    "RAW":              ["bytea"],
    "LONG RAW":         ["bytea"],
    "DATE":             ["timestamp without time zone", "timestamp", "date"],
    "TIMESTAMP":        ["timestamp without time zone", "timestamp"],
    "TIMESTAMP WITH TIME ZONE":       ["timestamp with time zone", "timestamptz"],
    "TIMESTAMP WITH LOCAL TIME ZONE": ["timestamp with time zone", "timestamptz"],
    "INTERVAL YEAR TO MONTH":         ["interval"],
    "INTERVAL DAY TO SECOND":         ["interval"],
    "FLOAT":            ["double precision", "real", "numeric"],
    "BINARY_FLOAT":     ["real"],
    "BINARY_DOUBLE":    ["double precision"],
    "XMLTYPE":          ["xml", "text"],
    "LONG":             ["text"],
    "ROWID":            ["character varying", "text"],
}
