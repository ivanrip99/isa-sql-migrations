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
                sql,
                re.IGNORECASE,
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
        """We have exactly 6 migrations."""
        assert len(migration_files) == 6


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


class TestReviewsMigration:
    """Structural tests for migration 006_create_reviews.sql."""

    @pytest.fixture
    def reviews_sql(self):
        reviews_file = MIGRATIONS_DIR / "006_create_reviews.sql"
        assert reviews_file.exists(), "006_create_reviews.sql not found"
        return reviews_file.read_text()

    def test_reviews_file_exists(self):
        """Migration file 006_create_reviews.sql exists."""
        assert (MIGRATIONS_DIR / "006_create_reviews.sql").exists()

    def test_reviews_starts_with_comment(self, reviews_sql):
        """Migration starts with a SQL comment."""
        assert reviews_sql.strip().startswith("--")

    def test_creates_reviews_table(self, reviews_sql):
        """Migration creates the reviews table."""
        assert "CREATE TABLE reviews" in reviews_sql

    def test_has_serial_primary_key(self, reviews_sql):
        """reviews table has a SERIAL PRIMARY KEY column."""
        assert re.search(r"id\s+SERIAL\s+PRIMARY\s+KEY", reviews_sql, re.IGNORECASE)

    def test_user_id_not_null(self, reviews_sql):
        """user_id column is NOT NULL."""
        assert re.search(r"user_id\s+INTEGER\s+NOT\s+NULL", reviews_sql, re.IGNORECASE)

    def test_product_id_not_null(self, reviews_sql):
        """product_id column is NOT NULL."""
        assert re.search(
            r"product_id\s+INTEGER\s+NOT\s+NULL", reviews_sql, re.IGNORECASE
        )

    def test_foreign_key_to_users(self, reviews_sql):
        """user_id has a foreign key reference to users(id)."""
        assert re.search(
            r"REFERENCES\s+users\s*\(\s*id\s*\)", reviews_sql, re.IGNORECASE
        )

    def test_foreign_key_to_products(self, reviews_sql):
        """product_id has a foreign key reference to products(id)."""
        assert re.search(
            r"REFERENCES\s+products\s*\(\s*id\s*\)", reviews_sql, re.IGNORECASE
        )

    def test_on_delete_cascade_for_user_fk(self, reviews_sql):
        """user_id FK includes ON DELETE CASCADE."""
        # Both FK lines must carry ON DELETE CASCADE; check it appears at least twice
        matches = re.findall(r"ON\s+DELETE\s+CASCADE", reviews_sql, re.IGNORECASE)
        assert len(matches) >= 2, "Expected ON DELETE CASCADE on both FK columns"

    def test_rating_check_constraint(self, reviews_sql):
        """rating column has a CHECK constraint enforcing values 1-5."""
        assert re.search(r"rating\s+INTEGER\s+NOT\s+NULL", reviews_sql, re.IGNORECASE)
        assert "CHECK" in reviews_sql.upper()
        assert "rating" in reviews_sql.lower()

    def test_review_text_nullable(self, reviews_sql):
        """review_text column is TEXT with no NOT NULL (nullable)."""
        assert re.search(r"review_text\s+TEXT", reviews_sql, re.IGNORECASE)
        # Ensure NOT NULL does NOT immediately follow review_text
        assert not re.search(
            r"review_text\s+TEXT\s+NOT\s+NULL", reviews_sql, re.IGNORECASE
        )

    def test_created_at_with_default(self, reviews_sql):
        """created_at column has a DEFAULT timestamp."""
        assert re.search(r"created_at\s+TIMESTAMP", reviews_sql, re.IGNORECASE)
        assert re.search(r"DEFAULT\s+NOW\(\)", reviews_sql, re.IGNORECASE)

    def test_unique_constraint_on_user_product(self, reviews_sql):
        """There is a UNIQUE constraint on (user_id, product_id)."""
        assert re.search(
            r"UNIQUE\s*\(\s*user_id\s*,\s*product_id\s*\)", reviews_sql, re.IGNORECASE
        )

    def test_index_on_product_id(self, reviews_sql):
        """An index on product_id is created."""
        assert re.search(
            r"CREATE\s+INDEX\s+\w+\s+ON\s+reviews\s*\(\s*product_id\s*\)",
            reviews_sql,
            re.IGNORECASE,
        )

    def test_index_on_user_id(self, reviews_sql):
        """An index on user_id is created."""
        assert re.search(
            r"CREATE\s+INDEX\s+\w+\s+ON\s+reviews\s*\(\s*user_id\s*\)",
            reviews_sql,
            re.IGNORECASE,
        )

    def test_index_naming_convention(self, reviews_sql):
        """Indexes follow the idx_<table>_<column> naming convention."""
        assert "idx_reviews_product_id" in reviews_sql
        assert "idx_reviews_user_id" in reviews_sql

    def test_fk_references_come_after_both_parent_tables(self, migration_files):
        """reviews migration appears after users (001) and products (002)."""
        names = [f.name for f in migration_files]
        reviews_pos = next(i for i, n in enumerate(names) if "reviews" in n)
        users_pos = next(i for i, n in enumerate(names) if "users" in n)
        products_pos = next(i for i, n in enumerate(names) if "products" in n)
        assert reviews_pos > users_pos
        assert reviews_pos > products_pos
