"""Tests for migration file ordering and structure."""

import re
from pathlib import Path

import pytest

MIGRATIONS_DIR = Path(__file__).parent.parent / "migrations"


@pytest.fixture
def migration_files():
    """Get sorted list of migration SQL files."""
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    assert len(files) > 0, "No migration files found"
    return files


class TestMigrationOrder:
    def test_files_exist(self, migration_files):
        """At least one migration file exists."""
        assert len(migration_files) > 0

    def test_sequential_numbering(self, migration_files):
        """Migration files are numbered sequentially starting at 001."""
        for i, f in enumerate(migration_files, start=1):
            match = re.match(r"^(\d+)_", f.name)
            assert match, f"{f.name} does not start with a number"
            num = int(match.group(1))
            assert num == i, f"Expected {i:03d}, got {num:03d} in {f.name}"

    def test_filenames_are_descriptive(self, migration_files):
        """Migration filenames contain a description after the number."""
        for f in migration_files:
            match = re.match(r"^\d+_(.+)\.sql$", f.name)
            assert match, f"{f.name} has no description after the number"
            desc = match.group(1)
            assert len(desc) >= 3, f"{f.name} description too short"

    def test_all_files_have_content(self, migration_files):
        """No empty migration files."""
        for f in migration_files:
            content = f.read_text().strip()
            assert len(content) > 0, f"{f.name} is empty"

    def test_all_files_have_comments(self, migration_files):
        """Each migration file starts with a comment."""
        for f in migration_files:
            first_line = f.read_text().strip().split("\n")[0]
            assert first_line.startswith("--"), (
                f"{f.name} does not start with a SQL comment"
            )


class TestMigrationContent:
    def test_users_table_created_first(self, migration_files):
        """The users table is created in the first migration."""
        sql = migration_files[0].read_text()
        assert "CREATE TABLE users" in sql

    def test_foreign_keys_reference_earlier_tables(self, migration_files):
        """Foreign keys only reference tables from earlier migrations."""
        created_tables: set[str] = set()

        for f in migration_files:
            sql = f.read_text()

            # Check references before adding new tables
            refs = re.findall(r"REFERENCES\s+(\w+)", sql, re.IGNORECASE)
            for ref in refs:
                assert ref.lower() in created_tables, (
                    f"{f.name}: REFERENCES '{ref}' but table not yet created. "
                    f"Known tables: {created_tables}"
                )

            # Add tables created in this file
            new_tables = re.findall(
                r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)",
                sql, re.IGNORECASE,
            )
            created_tables.update(t.lower() for t in new_tables)

    def test_orders_references_users(self, migration_files):
        """The orders table has a foreign key to users."""
        orders_file = None
        for f in migration_files:
            if "orders" in f.name and "order_items" not in f.name:
                orders_file = f
                break
        assert orders_file is not None, "No orders migration found"
        sql = orders_file.read_text()
        assert "REFERENCES users" in sql

    def test_order_items_references_both(self, migration_files):
        """The order_items table references both orders and products."""
        items_file = None
        for f in migration_files:
            if "order_items" in f.name:
                items_file = f
                break
        assert items_file is not None, "No order_items migration found"
        sql = items_file.read_text()
        assert "REFERENCES orders" in sql
        assert "REFERENCES products" in sql

    def test_indexes_migration_exists(self, migration_files):
        """An indexes migration exists."""
        index_files = [f for f in migration_files if "index" in f.name.lower()]
        assert len(index_files) > 0, "No index migration found"
        sql = index_files[0].read_text()
        assert "CREATE INDEX" in sql

    def test_total_migration_count(self, migration_files):
        """We have exactly 5 migrations."""
        assert len(migration_files) == 5


class TestSeedFiles:
    def test_seed_files_exist(self):
        """Seed files exist in seeds directory."""
        seeds_dir = Path(__file__).parent.parent / "seeds"
        seed_files = list(seeds_dir.glob("*.sql"))
        assert len(seed_files) >= 2

    def test_seed_users_has_inserts(self):
        """seed_users.sql contains INSERT statements."""
        seed_file = Path(__file__).parent.parent / "seeds" / "seed_users.sql"
        assert seed_file.exists()
        sql = seed_file.read_text()
        assert "INSERT INTO users" in sql

    def test_seed_products_has_inserts(self):
        """seed_products.sql contains INSERT statements."""
        seed_file = Path(__file__).parent.parent / "seeds" / "seed_products.sql"
        assert seed_file.exists()
        sql = seed_file.read_text()
        assert "INSERT INTO products" in sql

    def test_seed_products_has_zero_price(self):
        """seed_products.sql includes a product with price 0 (edge case)."""
        seed_file = Path(__file__).parent.parent / "seeds" / "seed_products.sql"
        sql = seed_file.read_text()
        assert "0.00" in sql or "0," in sql
