# isa-sql-migrations

SQL database migrations project with mock webhook-based validation. Designed for testing ISA workflow builder step configurations.

## Structure

- `migrations/` - Sequential SQL migration files (PostgreSQL)
- `seeds/` - Sample data for development/testing
- `validation/` - Mock FastAPI server that simulates a SQL validation webhook
- `scripts/` - Validation and linting scripts
- `tests/` - Python tests for linting rules and migration ordering

## Quick Start

### Run the mock validation server

```bash
cd validation
pip install -r requirements.txt
uvicorn mock_server:app --port 8090
```

### Validate migrations via webhook

```bash
./scripts/validate.sh
```

### Lint SQL files

```bash
python scripts/lint_sql.py migrations/
```

### Run tests

```bash
python -m pytest tests/ -v
```

## Migration Conventions

- Files named `NNN_description.sql` with sequential numbering
- Table and column names use `lowercase_with_underscores`
- Every `CREATE TABLE` must include a primary key
- Foreign keys must reference tables defined in earlier migrations
- Use `IF EXISTS` with `DROP TABLE` statements
