"""
Performance & Index Validation Tests — Thin layer over utils.validators.performance
"""

import pytest
import allure
from utils.reporters import MismatchRecord
from utils.validators.performance import (
    compare_index_count,
    find_missing_indexed_columns,
    benchmark_count,
    check_table_exists_pg,
    compare_critical_row_count,
)


@allure.epic("Database Migration Validation")
@allure.feature("Performance & Risk")
@allure.story("Index Validation")
class TestIndexValidation:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, oracle_tables, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.tables = oracle_tables
        self.report = report

    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("Index count parity between Oracle and PostgreSQL")
    @allure.description("Warns if Oracle has more indexes than PostgreSQL per table.")
    def test_index_count_parity(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Compare index count for table: {table}"):
                result = compare_index_count(self.oracle_cfg, self.pg_cfg, table)
                if result["deficit"] > 0:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="performance.index_count", table_name=table, column_name=None,
                        oracle_value=result["ora_count"], postgres_value=result["pg_count"], severity="WARNING",
                        detail=f"Oracle has {result['deficit']} more indexes",
                    ))
                    errors.append(table)
                else:
                    self.report.add_pass()

        if errors:
            pytest.skip(f"Index count warnings (review report): {len(errors)}")

    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("All Oracle-indexed columns are indexed in PostgreSQL")
    @allure.description("Validates that columns indexed in Oracle are also indexed in PG.")
    def test_indexed_columns_covered(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Check indexed columns for table: {table}"):
                missing = find_missing_indexed_columns(self.oracle_cfg, self.pg_cfg, table)
                for col in missing:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="performance.missing_index_col", table_name=table, column_name=col,
                        oracle_value="INDEXED", postgres_value="NOT INDEXED", severity="WARNING",
                    ))
                    errors.append(f"{table}.{col}")

        if not errors:
            self.report.add_pass()
        if errors:
            pytest.skip(f"Missing indexed columns (review report): {len(errors)}")


@allure.epic("Database Migration Validation")
@allure.feature("Performance & Risk")
@allure.story("Query Performance")
class TestQueryPerformance:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, val_cfg, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.val_cfg = val_cfg
        self.report = report

    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("COUNT(*) query performance within degradation threshold")
    @allure.description("Flags critical tables where PG COUNT(*) is >20% slower than Oracle.")
    def test_count_query_performance(self):
        degradation_pct = self.val_cfg.query_perf_degradation_pct
        warnings = []

        for table in self.val_cfg.critical_tables:
            if not table:
                continue
            with allure.step(f"Benchmark COUNT(*) for critical table: {table}"):
                result = benchmark_count(self.oracle_cfg, self.pg_cfg, table)

                allure.attach(
                    f"Oracle: {result['ora_time']:.3f}s\nPostgreSQL: {result['pg_time']:.3f}s",
                    name=f"Timing – {table}", attachment_type=allure.attachment_type.TEXT,
                )

                if result["degradation_pct"] > degradation_pct:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="performance.query_time", table_name=table, column_name=None,
                        oracle_value=f"{result['ora_time']:.3f}s",
                        postgres_value=f"{result['pg_time']:.3f}s", severity="WARNING",
                        detail=f"Degradation: {result['degradation_pct']:.1f}% (threshold: {degradation_pct}%)",
                    ))
                    warnings.append(table)
                else:
                    self.report.add_pass()

        if warnings:
            pytest.skip(f"Performance warnings on {len(warnings)} tables (review report)")


@allure.epic("Database Migration Validation")
@allure.feature("Performance & Risk")
@allure.story("Critical Business Tables")
class TestCriticalTables:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, val_cfg, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.val_cfg = val_cfg
        self.report = report

    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("All critical business tables exist in PostgreSQL")
    def test_critical_tables_exist(self):
        missing = []
        for table in self.val_cfg.critical_tables:
            if not table:
                continue
            with allure.step(f"Check existence of critical table: {table}"):
                if not check_table_exists_pg(self.pg_cfg, table):
                    self.report.add_mismatch(MismatchRecord(
                        test_area="critical.existence", table_name=table, column_name=None,
                        oracle_value="EXISTS", postgres_value="MISSING", severity="ERROR",
                    ))
                    missing.append(table)
                else:
                    self.report.add_pass()

        assert not missing, f"Critical tables missing: {missing}"

    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("Critical table row counts match exactly")
    @allure.description("Zero-tolerance row count comparison for business-critical tables.")
    def test_critical_tables_row_count(self):
        errors = []
        for table in self.val_cfg.critical_tables:
            if not table:
                continue
            with allure.step(f"Compare row count for critical table: {table}"):
                result = compare_critical_row_count(self.oracle_cfg, self.pg_cfg, table)

                allure.attach(
                    f"Oracle: {result['ora']}\nPostgreSQL: {result['pg']}",
                    name=f"Row Count – {table}", attachment_type=allure.attachment_type.TEXT,
                )

                if not result["match"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="critical.row_count", table_name=table, column_name=None,
                        oracle_value=result["ora"], postgres_value=result["pg"], severity="ERROR",
                    ))
                    errors.append(table)
                else:
                    self.report.add_pass()

        assert not errors, f"Critical table row count mismatches: {errors}"
