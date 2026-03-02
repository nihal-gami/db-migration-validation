"""
Data Validation Tests — Thin layer over utils.validators.data
"""

import pytest
import allure
from utils.reporters import MismatchRecord
from utils.validators.data import (
    compare_row_count,
    get_numeric_columns,
    compare_aggregate,
    compare_checksum,
    get_pk_column,
    get_pk_range,
    compare_chunk_count,
)


@allure.epic("Database Migration Validation")
@allure.feature("Data Validation")
@allure.story("Row Counts")
class TestRowCounts:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, oracle_tables, val_cfg, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.tables = oracle_tables
        self.val_cfg = val_cfg
        self.report = report

    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("Row counts match between Oracle and PostgreSQL")
    @allure.description("Compares COUNT(*) on every table; tolerance is configurable (default 0%).")
    def test_row_counts_match(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Compare row count for table: {table}"):
                result = compare_row_count(self.oracle_cfg, self.pg_cfg, table)

                if result["ora_count"] == 0 and result["pg_count"] == 0:
                    self.report.add_pass()
                    continue

                if result["diff_pct"] > self.val_cfg.row_count_tolerance_pct:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="data.row_count", table_name=table, column_name=None,
                        oracle_value=result["ora_count"], postgres_value=result["pg_count"], severity="ERROR",
                        detail=f"Diff: {result['diff_pct']:.2f}% (tolerance: {self.val_cfg.row_count_tolerance_pct}%)",
                    ))
                    errors.append(table)
                else:
                    self.report.add_pass()

        assert not errors, f"Row count mismatches: {errors}"


@allure.epic("Database Migration Validation")
@allure.feature("Data Validation")
@allure.story("Aggregate Checks")
class TestAggregateChecks:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, oracle_tables, val_cfg, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.tables = oracle_tables
        self.val_cfg = val_cfg
        self.report = report

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("Numeric aggregates (SUM, MIN, MAX) match across databases")
    @allure.description("Compares SUM, MIN, MAX for every numeric column with configurable float tolerance.")
    def test_numeric_aggregates(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Get numeric columns for table: {table}"):
                num_cols = get_numeric_columns(self.oracle_cfg, table)
            if not num_cols:
                continue

            for col in num_cols:
                for agg in ("SUM", "MIN", "MAX"):
                    with allure.step(f"{agg}({table}.{col})"):
                        result = compare_aggregate(self.oracle_cfg, self.pg_cfg, table, col, agg)

                        if result["both_null"]:
                            self.report.add_pass()
                            continue

                        if result["diff"] > self.val_cfg.numeric_precision_tolerance:
                            self.report.add_mismatch(MismatchRecord(
                                test_area=f"data.aggregate.{agg.lower()}", table_name=table, column_name=col,
                                oracle_value=result["ora_val"], postgres_value=result["pg_val"], severity="ERROR",
                                detail=f"Difference: {result['diff']}  tolerance: {self.val_cfg.numeric_precision_tolerance}",
                            ))
                            errors.append(f"{table}.{col}.{agg}")
                        else:
                            self.report.add_pass()

        assert not errors, f"Aggregate mismatches: {errors}"


@allure.epic("Database Migration Validation")
@allure.feature("Data Validation")
@allure.story("Checksum Validation")
class TestChecksumValidation:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, oracle_tables, val_cfg, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.tables = oracle_tables
        self.val_cfg = val_cfg
        self.report = report

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("Sampled MD5 checksum matches between Oracle and PostgreSQL")
    @allure.description("Hashes first N rows (default 10k) per table and compares digests.")
    def test_sampled_checksum(self):
        errors = []
        sample = self.val_cfg.checksum_sample_size

        for table in self.tables:
            with allure.step(f"Checksum validation for table: {table} (sample={sample})"):
                result = compare_checksum(self.oracle_cfg, self.pg_cfg, table, sample)

                if not result["cols"]:
                    continue

                if not result["match"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="data.checksum", table_name=table, column_name=None,
                        oracle_value=result["ora_hash"], postgres_value=result["pg_hash"], severity="ERROR",
                        detail=f"Sample {sample} rows",
                    ))
                    errors.append(table)
                else:
                    self.report.add_pass()

        assert not errors, f"Checksum mismatches: {errors}"


@allure.epic("Database Migration Validation")
@allure.feature("Data Validation")
@allure.story("Large Table Chunked Validation")
class TestLargeTableValidation:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, oracle_tables, val_cfg, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.tables = oracle_tables
        self.val_cfg = val_cfg
        self.report = report

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("Large table chunked row count comparison")
    @allure.description("Tables over 1M rows are validated in PK-range chunks (100k default) to avoid timeouts.")
    def test_large_table_chunked_counts(self):
        errors = []
        chunk = self.val_cfg.chunk_size

        for table in self.tables:
            rc = compare_row_count(self.oracle_cfg, self.pg_cfg, table)
            if rc["ora_count"] < self.val_cfg.large_table_threshold:
                continue

            pk_col = get_pk_column(self.oracle_cfg, table)
            if not pk_col:
                continue

            with allure.step(f"Chunked validation for large table: {table} ({rc['ora_count']:,} rows)"):
                min_pk, max_pk = get_pk_range(self.oracle_cfg, table, pk_col)
                if min_pk is None:
                    continue

                offset = min_pk
                while offset <= max_pk:
                    upper = offset + chunk
                    with allure.step(f"Chunk [{offset}, {upper})"):
                        result = compare_chunk_count(self.oracle_cfg, self.pg_cfg, table, pk_col, offset, upper)
                        if not result["match"]:
                            self.report.add_mismatch(MismatchRecord(
                                test_area="data.large_table_chunk", table_name=table, column_name=pk_col,
                                oracle_value=result["ora_count"], postgres_value=result["pg_count"],
                                severity="ERROR", detail=f"Range [{offset}, {upper})",
                            ))
                            errors.append(f"{table}[{offset}:{upper}]")
                        else:
                            self.report.add_pass()
                    offset = upper

        assert not errors, f"Large table chunk mismatches: {errors}"
