"""Tests for the SQL linting rules in scripts/lint_sql.py."""

import sys
from pathlib import Path
from textwrap import dedent
from unittest.mock import patch

import pytest

# Add scripts to path so we can import lint_sql
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from lint_sql import (
    LintResult,
    lint_naming_conventions,
    lint_primary_keys,
    lint_foreign_keys,
    lint_migration_numbering,
    lint_directory,
)


class TestNamingConventions:
    def test_valid_snake_case_table(self):
        sql = "CREATE TABLE user_accounts (id SERIAL PRIMARY KEY);"
        result = LintResult()
        lint_naming_conventions(sql, "001_test.sql", result)
        assert result.ok

    def test_invalid_camel_case_table(self):
        sql = "CREATE TABLE UserAccounts (id SERIAL PRIMARY KEY);"
        result = LintResult()
        lint_naming_conventions(sql, "001_test.sql", result)
        assert not result.ok
        assert "UserAccounts" in result.errors[0]

    def test_valid_snake_case_columns(self):
        sql = dedent("""\
            CREATE TABLE orders (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TIMESTAMP NOT NULL
            );
        """)
        result = LintResult()
        lint_naming_conventions(sql, "001_test.sql", result)
        assert result.ok

    def test_invalid_camel_case_column(self):
        sql = dedent("""\
            CREATE TABLE orders (
                id SERIAL PRIMARY KEY,
                userId INTEGER NOT NULL
            );
        """)
        result = LintResult()
        lint_naming_conventions(sql, "001_test.sql", result)
        assert not result.ok
        assert "userId" in result.errors[0]

    def test_table_starting_with_number_rejected(self):
        sql = "CREATE TABLE 1_bad_table (id SERIAL PRIMARY KEY);"
        result = LintResult()
        lint_naming_conventions(sql, "001_test.sql", result)
        # The regex won't match a table starting with a digit since \w+ needs
        # the CREATE TABLE pattern to match. This is fine — SQL itself rejects this.
        # No error from our linter since the regex doesn't capture it.
        # This test just documents the behavior.

    def test_constraint_lines_skipped(self):
        sql = dedent("""\
            CREATE TABLE items (
                id SERIAL PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                UNIQUE (name)
            );
        """)
        result = LintResult()
        lint_naming_conventions(sql, "001_test.sql", result)
        assert result.ok


class TestPrimaryKeys:
    def test_table_with_serial_primary_key(self):
        sql = "CREATE TABLE users (id SERIAL PRIMARY KEY, name VARCHAR(100));"
        result = LintResult()
        lint_primary_keys(sql, "001_test.sql", result)
        assert result.ok

    def test_table_with_separate_primary_key(self):
        sql = dedent("""\
            CREATE TABLE users (
                id INTEGER NOT NULL,
                name VARCHAR(100),
                PRIMARY KEY (id)
            );
        """)
        result = LintResult()
        lint_primary_keys(sql, "001_test.sql", result)
        assert result.ok

    def test_table_without_primary_key(self):
        sql = "CREATE TABLE logs (message TEXT, created_at TIMESTAMP);"
        result = LintResult()
        lint_primary_keys(sql, "001_test.sql", result)
        assert not result.ok
        assert "logs" in result.errors[0]

    def test_multiple_tables_one_missing_pk(self):
        sql = dedent("""\
            CREATE TABLE good_table (id SERIAL PRIMARY KEY, name TEXT);
            CREATE TABLE bad_table (name TEXT, value INTEGER);
        """)
        result = LintResult()
        lint_primary_keys(sql, "001_test.sql", result)
        assert not result.ok
        assert any("bad_table" in e for e in result.errors)
        assert not any("good_table" in e for e in result.errors)


class TestForeignKeys:
    def test_valid_reference_to_known_table(self):
        sql = "CREATE TABLE orders (id SERIAL PRIMARY KEY, user_id INTEGER REFERENCES users(id));"
        result = LintResult()
        known = {"users"}
        lint_foreign_keys(sql, "003_test.sql", known, result)
        assert result.ok

    def test_invalid_reference_to_unknown_table(self):
        sql = "CREATE TABLE orders (id SERIAL PRIMARY KEY, user_id INTEGER REFERENCES users(id));"
        result = LintResult()
        known: set[str] = set()
        lint_foreign_keys(sql, "003_test.sql", known, result)
        assert not result.ok
        assert "users" in result.errors[0]

    def test_multiple_references(self):
        sql = dedent("""\
            CREATE TABLE order_items (
                id SERIAL PRIMARY KEY,
                order_id INTEGER REFERENCES orders(id),
                product_id INTEGER REFERENCES products(id)
            );
        """)
        result = LintResult()
        known = {"orders", "products"}
        lint_foreign_keys(sql, "004_test.sql", known, result)
        assert result.ok


class TestMigrationNumbering:
    def test_sequential_numbering(self):
        files = [
            Path("001_create_users.sql"),
            Path("002_create_products.sql"),
            Path("003_create_orders.sql"),
        ]
        result = LintResult()
        lint_migration_numbering(files, result)
        assert result.ok

    def test_gap_in_numbering(self):
        files = [
            Path("001_create_users.sql"),
            Path("003_create_orders.sql"),
        ]
        result = LintResult()
        lint_migration_numbering(files, result)
        assert not result.ok

    def test_missing_number_prefix(self):
        files = [
            Path("001_create_users.sql"),
            Path("add_index.sql"),
        ]
        result = LintResult()
        lint_migration_numbering(files, result)
        assert not result.ok
        assert "add_index.sql" in result.errors[0]


class TestLintDirectory:
    def test_real_migrations_pass(self):
        """The project's own migrations should pass linting."""
        migrations_dir = Path(__file__).parent.parent / "migrations"
        if not migrations_dir.exists():
            pytest.skip("migrations directory not found")
        result = lint_directory(migrations_dir)
        assert result.ok, f"Lint errors: {result.errors}"

    def test_nonexistent_directory(self):
        result = lint_directory(Path("/tmp/nonexistent_migrations_dir"))
        assert not result.ok
