#!/usr/bin/env python3
"""Basic SQL linting script.

Checks SQL migration files for common issues:
- Table names are lowercase_with_underscores
- Column names are lowercase_with_underscores
- Every CREATE TABLE has a primary key
- Foreign keys reference valid tables
- Migrations are numbered sequentially

Usage:
    python scripts/lint_sql.py [migrations_dir]
"""

import re
import sys
from pathlib import Path


class LintResult:
    def __init__(self):
        self.errors: list[str] = []
        self.warnings: list[str] = []

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


SNAKE_CASE = re.compile(r"^[a-z][a-z0-9_]*$")


def lint_naming_conventions(sql: str, filename: str, result: LintResult) -> None:
    """Check table and column naming conventions."""
    tables = re.findall(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)",
        sql, re.IGNORECASE,
    )
    for table in tables:
        if not SNAKE_CASE.match(table):
            result.errors.append(
                f"{filename}: table '{table}' does not follow snake_case"
            )

    # Check column names in CREATE TABLE bodies
    create_blocks = re.findall(
        r"CREATE\s+TABLE[^(]*\((.*?)\);", sql, re.IGNORECASE | re.DOTALL
    )
    for block in create_blocks:
        for line in block.split(","):
            line = line.strip()
            if not line:
                continue
            upper = line.upper()
            if any(
                upper.startswith(kw)
                for kw in [
                    "PRIMARY", "FOREIGN", "UNIQUE", "CHECK",
                    "CONSTRAINT", "INDEX", "EXCLUDE",
                ]
            ):
                continue
            col_match = re.match(r"(\w+)\s+", line)
            if col_match:
                col = col_match.group(1)
                if not SNAKE_CASE.match(col):
                    result.errors.append(
                        f"{filename}: column '{col}' does not follow snake_case"
                    )


def lint_primary_keys(sql: str, filename: str, result: LintResult) -> None:
    """Check that every CREATE TABLE has a PRIMARY KEY."""
    table_pattern = re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*\((.*?)\);",
        re.IGNORECASE | re.DOTALL,
    )
    for table_name, body in table_pattern.findall(sql):
        if "PRIMARY KEY" not in body.upper() and "SERIAL PRIMARY" not in body.upper():
            result.errors.append(
                f"{filename}: table '{table_name}' has no PRIMARY KEY"
            )


def lint_foreign_keys(
    sql: str, filename: str, known_tables: set[str], result: LintResult
) -> None:
    """Check that foreign key references point to known tables."""
    refs = re.findall(r"REFERENCES\s+(\w+)", sql, re.IGNORECASE)
    for ref in refs:
        if ref.lower() not in known_tables:
            result.errors.append(
                f"{filename}: REFERENCES '{ref}' but table not found in "
                f"prior migrations"
            )


def lint_migration_numbering(files: list[Path], result: LintResult) -> None:
    """Check that migration files are numbered sequentially."""
    numbers: list[tuple[int, str]] = []
    for f in files:
        match = re.match(r"^(\d+)_", f.name)
        if not match:
            result.errors.append(
                f"{f.name}: migration filename must start with a number "
                f"(e.g., 001_description.sql)"
            )
            continue
        numbers.append((int(match.group(1)), f.name))

    numbers.sort()
    for i, (num, name) in enumerate(numbers):
        expected = i + 1
        if num != expected:
            result.errors.append(
                f"{name}: expected migration number {expected:03d}, got {num:03d}"
            )


def lint_file(
    filepath: Path, known_tables: set[str], result: LintResult
) -> set[str]:
    """Lint a single SQL file and return tables it creates."""
    sql = filepath.read_text()
    filename = filepath.name

    lint_naming_conventions(sql, filename, result)
    lint_primary_keys(sql, filename, result)
    lint_foreign_keys(sql, filename, known_tables, result)

    # Collect tables created in this file
    new_tables = re.findall(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)",
        sql, re.IGNORECASE,
    )
    return {t.lower() for t in new_tables}


def lint_directory(migrations_dir: Path) -> LintResult:
    """Lint all SQL files in a migrations directory."""
    result = LintResult()

    sql_files = sorted(migrations_dir.glob("*.sql"))
    if not sql_files:
        result.errors.append(f"No .sql files found in {migrations_dir}")
        return result

    lint_migration_numbering(sql_files, result)

    known_tables: set[str] = set()
    for filepath in sql_files:
        new_tables = lint_file(filepath, known_tables, result)
        known_tables.update(new_tables)

    return result


def main() -> int:
    migrations_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("migrations")

    if not migrations_dir.is_dir():
        print(f"Error: '{migrations_dir}' is not a directory")
        return 1

    result = lint_directory(migrations_dir)

    for error in result.errors:
        print(f"ERROR: {error}")
    for warning in result.warnings:
        print(f"WARN:  {warning}")

    if result.ok:
        print(f"All checks passed ({len(list(migrations_dir.glob('*.sql')))} files)")
        return 0
    else:
        print(f"\n{len(result.errors)} error(s) found")
        return 1


if __name__ == "__main__":
    sys.exit(main())
