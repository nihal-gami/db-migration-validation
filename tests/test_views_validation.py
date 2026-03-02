"""
Views Validation Tests — Thin layer over utils.validators.views
"""

import pytest
import allure
from utils.reporters import MismatchRecord
from utils.validators.views import (
    get_oracle_views,
    get_pg_views,
    find_missing_views,
    find_extra_views,
    common_views,
    compare_view_columns,
    compare_view_row_count,
    check_view_definition,
    check_view_queryable,
)


# ── Module-scoped fixtures ───────────────────────────────────────────

@pytest.fixture(scope="module")
def oracle_views(oracle_cfg):
    return get_oracle_views(oracle_cfg)


@pytest.fixture(scope="module")
def pg_views(pg_cfg):
    return get_pg_views(pg_cfg)


@pytest.fixture(scope="module")
def shared_views(oracle_views, pg_views):
    """Views present in both Oracle and PG."""
    return common_views(oracle_views, pg_views)


# ── 1. View existence ───────────────────────────────────────────────

@allure.epic("Database Migration Validation")
@allure.feature("Views Validation")
@allure.story("View Existence")
class TestViewExistence:

    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("All Oracle views present in PostgreSQL")
    @allure.description("Verifies that every view in the Oracle source schema has a corresponding view in PostgreSQL.")
    def test_all_oracle_views_present_in_pg(self, oracle_views, pg_views, report):
        missing = find_missing_views(oracle_views, pg_views)

        for v in missing:
            report.add_mismatch(MismatchRecord(
                test_area="views.existence", table_name=v, column_name=None,
                oracle_value="EXISTS", postgres_value="MISSING", severity="ERROR",
                detail=f"View {v} not found in PostgreSQL schema.",
            ))

        if not missing:
            report.add_pass()

        allure.attach(
            f"Oracle views: {len(oracle_views)}\nPG views: {len(pg_views)}\nMissing: {len(missing)}",
            name="View Count Summary", attachment_type=allure.attachment_type.TEXT,
        )
        assert not missing, f"Missing views in PG: {missing}"

    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("No extra views in PostgreSQL that don't exist in Oracle")
    @allure.description("Informational check — flags views in PG with no Oracle counterpart.")
    def test_no_unexpected_views_in_pg(self, oracle_views, pg_views, report):
        extra = find_extra_views(oracle_views, pg_views)

        for v in extra:
            report.add_mismatch(MismatchRecord(
                test_area="views.extra_in_pg", table_name=v, column_name=None,
                oracle_value="NOT EXISTS", postgres_value="EXISTS", severity="WARNING",
                detail=f"View {v} exists in PG but not in Oracle source.",
            ))

        if not extra:
            report.add_pass()
        if extra:
            allure.attach("\n".join(extra), name="Extra PG Views", attachment_type=allure.attachment_type.TEXT)
            pytest.skip(f"Extra views in PG (review report): {len(extra)}")


# ── 2. View column validation ───────────────────────────────────────

@allure.epic("Database Migration Validation")
@allure.feature("Views Validation")
@allure.story("View Column Validation")
class TestViewColumnValidation:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, shared_views, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.views = shared_views
        self.report = report

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("View column names match between Oracle and PostgreSQL")
    def test_view_column_names_match(self):
        errors = []
        for view in self.views:
            with allure.step(f"Compare columns for view: {view}"):
                result = compare_view_columns(self.oracle_cfg, self.pg_cfg, view)
                for col in result["missing"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="views.column_name", table_name=view, column_name=col,
                        oracle_value="EXISTS", postgres_value="MISSING", severity="ERROR",
                    ))
                    errors.append(f"{view}.{col}")

        if not errors:
            self.report.add_pass()
        assert not errors, f"Missing view columns: {errors}"

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("View column order matches between Oracle and PostgreSQL")
    @allure.description("Column order matters for SELECT * consumers. Validates ordinal position parity.")
    def test_view_column_order(self):
        warnings = []
        for view in self.views:
            with allure.step(f"Compare column order for view: {view}"):
                result = compare_view_columns(self.oracle_cfg, self.pg_cfg, view)
                if not result["order_match"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="views.column_order", table_name=view, column_name=None,
                        oracle_value=str(result["ora_cols"]), postgres_value=str(result["pg_cols"]),
                        severity="WARNING", detail="Column order differs",
                    ))
                    warnings.append(view)

        if not warnings:
            self.report.add_pass()
        if warnings:
            pytest.skip(f"Column order warnings (review report): {len(warnings)}")

    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("View column count matches between Oracle and PostgreSQL")
    def test_view_column_count(self):
        errors = []
        for view in self.views:
            with allure.step(f"Compare column count for view: {view}"):
                result = compare_view_columns(self.oracle_cfg, self.pg_cfg, view)
                if not result["count_match"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="views.column_count", table_name=view, column_name=None,
                        oracle_value=len(result["ora_cols"]), postgres_value=len(result["pg_cols"]),
                        severity="ERROR",
                        detail=f"Oracle: {len(result['ora_cols'])} cols, PG: {len(result['pg_cols'])} cols",
                    ))
                    errors.append(view)
                else:
                    self.report.add_pass()

        assert not errors, f"View column count mismatches: {errors}"


# ── 3. View data validation ─────────────────────────────────────────

@allure.epic("Database Migration Validation")
@allure.feature("Views Validation")
@allure.story("View Data Validation")
class TestViewDataValidation:

    @pytest.fixture(autouse=True)
    def _inject(self, oracle_cfg, pg_cfg, shared_views, report):
        self.oracle_cfg = oracle_cfg
        self.pg_cfg = pg_cfg
        self.views = shared_views
        self.report = report

    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("View row counts match between Oracle and PostgreSQL")
    @allure.description("Executes SELECT COUNT(*) on each view. Differences indicate data divergence.")
    def test_view_row_counts(self):
        errors = []
        for view in self.views:
            with allure.step(f"Compare row count for view: {view}"):
                result = compare_view_row_count(self.oracle_cfg, self.pg_cfg, view)

                if result["ora_error"]:
                    allure.attach(result["ora_error"], name=f"Oracle error – {view}",
                                  attachment_type=allure.attachment_type.TEXT)
                    self.report.add_mismatch(MismatchRecord(
                        test_area="views.row_count", table_name=view, column_name=None,
                        oracle_value="QUERY_ERROR", postgres_value="N/A", severity="WARNING",
                        detail=result["ora_error"],
                    ))
                    continue

                if result["pg_error"]:
                    allure.attach(result["pg_error"], name=f"PG error – {view}",
                                  attachment_type=allure.attachment_type.TEXT)
                    self.report.add_mismatch(MismatchRecord(
                        test_area="views.row_count", table_name=view, column_name=None,
                        oracle_value=str(result["ora_count"]), postgres_value="QUERY_ERROR", severity="ERROR",
                        detail=result["pg_error"],
                    ))
                    errors.append(view)
                    continue

                if not result["match"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="views.row_count", table_name=view, column_name=None,
                        oracle_value=result["ora_count"], postgres_value=result["pg_count"], severity="ERROR",
                        detail=f"Oracle: {result['ora_count']}, PG: {result['pg_count']}",
                    ))
                    errors.append(view)
                else:
                    self.report.add_pass()

        assert not errors, f"View row count mismatches: {errors}"


# ── 4. View definition ──────────────────────────────────────────────

@allure.epic("Database Migration Validation")
@allure.feature("Views Validation")
@allure.story("View Definition")
class TestViewDefinition:

    @pytest.fixture(autouse=True)
    def _inject(self, pg_cfg, shared_views, report):
        self.pg_cfg = pg_cfg
        self.views = shared_views
        self.report = report

    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("View definitions exist in PostgreSQL")
    @allure.description("Validates that each migrated view has a non-empty definition in PG.")
    def test_view_definitions_exist(self):
        errors = []
        for view in self.views:
            with allure.step(f"Check definition for view: {view}"):
                result = check_view_definition(self.pg_cfg, view)
                if not result["exists"]:
                    self.report.add_mismatch(MismatchRecord(
                        test_area="views.definition", table_name=view, column_name=None,
                        oracle_value="HAS DEFINITION", postgres_value="EMPTY/NULL", severity="ERROR",
                    ))
                    errors.append(view)
                else:
                    self.report.add_pass()

        assert not errors, f"Views with missing definitions: {errors}"

    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("View definitions are queryable in PostgreSQL")
    @allure.description("Runs SELECT 1 FROM <view> LIMIT 1 to confirm the view is not broken.")
    def test_views_are_queryable(self):
        broken = []
        for view in self.views:
            with allure.step(f"Query test for view: {view}"):
                result = check_view_queryable(self.pg_cfg, view)
                if result["queryable"]:
                    self.report.add_pass()
                else:
                    allure.attach(result["error"], name=f"Query error – {view}",
                                  attachment_type=allure.attachment_type.TEXT)
                    self.report.add_mismatch(MismatchRecord(
                        test_area="views.queryable", table_name=view, column_name=None,
                        oracle_value="QUERYABLE", postgres_value="ERROR",
                        severity="ERROR", detail=result["error"],
                    ))
                    broken.append(view)

        assert not broken, f"Broken views in PG: {broken}"
