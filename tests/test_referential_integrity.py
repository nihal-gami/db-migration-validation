"""
Referential Integrity Tests — Thin layer over utils.validators.integrity
"""

import pytest
import allure
from utils.reporters import MismatchRecord
from utils.validators.integrity import (
    compare_fk_definitions,
    get_pg_fk_definitions,
    count_orphaned_records,
)


@allure.epic("Database Migration Validation")
@allure.feature("Referential Integrity")
@allure.story("Foreign Key Validation")
class TestReferentialIntegrity:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, oracle_tables, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.tables = oracle_tables
        self.report = report

    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("All FK definitions migrated from Oracle to PostgreSQL")
    @allure.description("Compares FK (child_col, parent_table, parent_col) tuples between both databases.")
    def test_fk_definitions_migrated(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Compare FK definitions for table: {table}"):
                result = compare_fk_definitions(self.oracle_cfg, self.pg_cfg, table)

                for fk in result["missing"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="integrity.fk_definition", table_name=table, column_name=fk[0],
                        oracle_value=f"→ {fk[1]}.{fk[2]}", postgres_value="MISSING", severity="ERROR",
                    ))
                    errors.append(f"{table}.{fk[0]}")

                if not result["missing"]:
                    self.report.add_pass()

        assert not errors, f"Missing FK definitions in PG: {errors}"

    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("No orphaned records in PostgreSQL for FK relationships")
    @allure.description("LEFT JOINs child → parent for each FK; counts rows where parent key is NULL.")
    def test_no_orphaned_records(self):
        errors = []
        for table in self.tables:
            with allure.step(f"Check orphans for table: {table}"):
                fk_defs = get_pg_fk_definitions(self.pg_cfg, table)

                for constraint_name, cols in fk_defs.items():
                    child_col = cols[0][1]
                    parent_table = cols[0][2]
                    parent_col = cols[0][3]

                    with allure.step(f"FK {constraint_name}: {table}.{child_col} → {parent_table}.{parent_col}"):
                        orphan_count = count_orphaned_records(
                            self.pg_cfg, table, child_col, parent_table, parent_col,
                        )

                        if orphan_count > 0:
                            self.report.add_mismatch(MismatchRecord(
                                test_area="integrity.orphan_records", table_name=table, column_name=child_col,
                                oracle_value="0", postgres_value=str(orphan_count), severity="ERROR",
                                detail=f"FK {constraint_name}: {orphan_count} orphans → {parent_table}.{parent_col}",
                            ))
                            errors.append(f"{table}.{constraint_name}")
                        else:
                            self.report.add_pass()

        assert not errors, f"Orphaned records found: {errors}"
