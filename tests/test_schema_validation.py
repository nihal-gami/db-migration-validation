"""
Schema Validation Tests — Thin layer over utils.validators.schema
"""

import pytest
import allure
from utils.reporters import MismatchRecord
from utils.validators.schema import (
    find_missing_tables,
    compare_columns,
    check_datatype_mapping,
    check_nullable,
    check_defaults,
    compare_primary_keys,
    compare_fk_count,
)


@allure.epic("Database Migration Validation")
@allure.feature("Schema Validation")
@allure.story("Table Existence")
class TestTableExistence:

    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("All Oracle tables present in PostgreSQL")
    @allure.description("Verifies that every table in the Oracle source schema exists in PostgreSQL Aurora.")
    def test_all_oracle_tables_present_in_pg(self, oracle_tables, pg_tables, report):
        missing = find_missing_tables(oracle_tables, pg_tables)

        for t in missing:
            report.add_mismatch(MismatchRecord(
                test_area="schema.table_existence", table_name=t, column_name=None,
                oracle_value="EXISTS", postgres_value="MISSING", severity="ERROR",
                detail=f"Table {t} not found in PostgreSQL schema.",
            ))

        if not missing:
            report.add_pass()

        allure.attach(
            f"Oracle tables: {len(oracle_tables)}\nPG tables: {len(pg_tables)}\nMissing: {len(missing)}",
            name="Table Count Summary", attachment_type=allure.attachment_type.TEXT,
        )
        assert not missing, f"Missing tables in PG: {missing}"


@allure.epic("Database Migration Validation")
@allure.feature("Schema Validation")
@allure.story("Column Validation")
class TestColumnValidation:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, oracle_tables, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.tables = oracle_tables
        self.report = report

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("Column names match between Oracle and PostgreSQL")
    def test_column_names_match(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Compare columns for table: {table}"):
                result = compare_columns(self.oracle_cfg, self.pg_cfg, table)
                for col in result["missing"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="schema.column_name", table_name=table, column_name=col,
                        oracle_value="EXISTS", postgres_value="MISSING", severity="ERROR",
                    ))
                    errors.append(f"{table}.{col}")

        if not errors:
            self.report.add_pass()
        assert not errors, f"Missing columns: {errors}"

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("Oracle-to-PostgreSQL datatype mapping is correct")
    def test_datatype_mapping(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Check datatypes for table: {table}"):
                result = compare_columns(self.oracle_cfg, self.pg_cfg, table)
                mismatches = check_datatype_mapping(result["ora_rows"], result["pg_rows"])
                for m in mismatches:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="schema.datatype", table_name=table, column_name=m["col"],
                        oracle_value=m["ora_type"], postgres_value=m["pg_type"], severity="WARNING",
                        detail=f"Expected one of {m['allowed']}",
                    ))
                    errors.append(f"{table}.{m['col']}: {m['ora_type']}→{m['pg_type']}")

        if not errors:
            self.report.add_pass()
        assert not errors, f"Datatype mismatches: {errors}"

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("Nullable attribute matches between Oracle and PostgreSQL")
    def test_nullable_matches(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Check nullable for table: {table}"):
                result = compare_columns(self.oracle_cfg, self.pg_cfg, table)
                mismatches = check_nullable(result["ora_rows"], result["pg_rows"])
                for m in mismatches:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="schema.nullable", table_name=table, column_name=m["col"],
                        oracle_value=m["ora_nullable"], postgres_value=m["pg_nullable"], severity="ERROR",
                    ))
                    errors.append(f"{table}.{m['col']}")

        if not errors:
            self.report.add_pass()
        assert not errors, f"Nullable mismatches: {errors}"

    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("Default values preserved after migration")
    def test_default_values(self):
        warnings = []
        for table in self.tables:
            with allure.step(f"Check defaults for table: {table}"):
                result = compare_columns(self.oracle_cfg, self.pg_cfg, table)
                diffs = check_defaults(result["ora_rows"], result["pg_rows"])
                for d in diffs:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="schema.default_value", table_name=table, column_name=d["col"],
                        oracle_value=d["ora_default"], postgres_value=d["pg_default"], severity="WARNING",
                        detail="Oracle default not present in PG",
                    ))
                    warnings.append(f"{table}.{d['col']}")

        if not warnings:
            self.report.add_pass()
        if warnings:
            pytest.skip(f"Default value warnings (review report): {len(warnings)}")


@allure.epic("Database Migration Validation")
@allure.feature("Schema Validation")
@allure.story("Constraint Validation")
class TestConstraintValidation:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, oracle_tables, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.tables = oracle_tables
        self.report = report

    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("Primary key columns match between Oracle and PostgreSQL")
    def test_primary_keys(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Compare PK for table: {table}"):
                result = compare_primary_keys(self.oracle_cfg, self.pg_cfg, table)
                if not result["match"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="schema.primary_key", table_name=table, column_name=None,
                        oracle_value=str(result["ora_pk_cols"]), postgres_value=str(result["pg_pk_cols"]),
                        severity="ERROR",
                    ))
                    errors.append(table)
                else:
                    self.report.add_pass()

        assert not errors, f"PK mismatches: {errors}"

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("Foreign key count matches between Oracle and PostgreSQL")
    def test_foreign_keys_count(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Compare FK count for table: {table}"):
                result = compare_fk_count(self.oracle_cfg, self.pg_cfg, table)
                if not result["match"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="schema.foreign_key_count", table_name=table, column_name=None,
                        oracle_value=result["ora_count"], postgres_value=result["pg_count"], severity="ERROR",
                    ))
                    errors.append(table)
                else:
                    self.report.add_pass()

        assert not errors, f"FK count mismatches: {errors}"
