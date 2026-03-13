"""Mock SQL validation webhook server.

Simulates a SQL validation service that checks migration files
for common issues without actually executing SQL against a database.
"""

import json
import re
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="SQL Validation Mock Server", version="1.0.0")

RULES_PATH = Path(__file__).parent / "rules.json"


def load_rules() -> dict[str, Any]:
    """Load validation rules from rules.json."""
    if RULES_PATH.exists():
        with open(RULES_PATH) as f:
            return json.load(f)
    return {
        "require_primary_key": True,
        "require_if_exists_on_drop": True,
        "naming_convention": "snake_case",
        "max_columns_per_table": 30,
        "forbidden_types": ["FLOAT"],
        "require_not_null_columns": ["id", "created_at"],
    }


class ValidateRequest(BaseModel):
    sql: str
    migration_name: str = ""
    action: str = "validate"


class CheckResult(BaseModel):
    name: str
    status: str  # "pass" or "fail"
    message: str


class ValidateResponse(BaseModel):
    status: str  # "pass" or "fail"
    checks: list[CheckResult]
    execution_time_ms: int
    warnings: list[str]


VALID_KEYWORDS = [
    "CREATE", "ALTER", "INSERT", "UPDATE", "DELETE", "DROP",
    "SELECT", "WITH", "GRANT", "REVOKE", "TRUNCATE", "COMMENT",
]

VALID_STATEMENTS = [
    "CREATE TABLE", "CREATE INDEX", "CREATE UNIQUE INDEX",
    "ALTER TABLE", "DROP TABLE", "DROP INDEX",
    "INSERT INTO", "UPDATE", "DELETE FROM",
    "SELECT", "WITH", "GRANT", "REVOKE", "TRUNCATE",
    "COMMENT ON", "CREATE EXTENSION", "CREATE TYPE",
    "CREATE OR REPLACE", "CREATE SEQUENCE", "ALTER SEQUENCE",
]


def check_sql_syntax(sql: str) -> CheckResult:
    """Check that SQL contains valid statement keywords."""
    stripped = re.sub(r"--[^\n]*", "", sql)
    stripped = re.sub(r"/\*.*?\*/", "", stripped, flags=re.DOTALL)
    stripped = stripped.strip()

    if not stripped:
        return CheckResult(
            name="sql_syntax",
            status="fail",
            message="SQL file is empty or contains only comments",
        )

    statements = [s.strip() for s in stripped.split(";") if s.strip()]
    for stmt in statements:
        upper = stmt.upper().lstrip()
        if not any(upper.startswith(kw) for kw in VALID_STATEMENTS):
            return CheckResult(
                name="sql_syntax",
                status="fail",
                message=f"Unrecognized SQL statement: {stmt[:80]}...",
            )

    return CheckResult(
        name="sql_syntax",
        status="pass",
        message=f"All {len(statements)} statement(s) use valid SQL keywords",
    )


def check_naming_conventions(sql: str) -> CheckResult:
    """Check that table and column names use lowercase_with_underscores."""
    table_pattern = re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)", re.IGNORECASE
    )
    tables = table_pattern.findall(sql)

    snake_case = re.compile(r"^[a-z][a-z0-9_]*$")
    bad_names = [t for t in tables if not snake_case.match(t)]

    if bad_names:
        return CheckResult(
            name="naming_conventions",
            status="fail",
            message=f"Table names not in snake_case: {', '.join(bad_names)}",
        )

    # Check column names in CREATE TABLE blocks
    create_blocks = re.findall(
        r"CREATE\s+TABLE[^(]*\((.*?)\);", sql, re.IGNORECASE | re.DOTALL
    )
    bad_columns = []
    for block in create_blocks:
        lines = [line.strip() for line in block.split(",")]
        for line in lines:
            line = line.strip()
            if not line:
                continue
            # Skip constraints
            upper = line.upper()
            if any(
                upper.startswith(kw)
                for kw in [
                    "PRIMARY", "FOREIGN", "UNIQUE", "CHECK",
                    "CONSTRAINT", "INDEX", "EXCLUDE",
                ]
            ):
                continue
            # First word is column name
            col_match = re.match(r"(\w+)\s+", line)
            if col_match:
                col_name = col_match.group(1)
                if not snake_case.match(col_name):
                    bad_columns.append(col_name)

    if bad_columns:
        return CheckResult(
            name="naming_conventions",
            status="fail",
            message=f"Column names not in snake_case: {', '.join(bad_columns)}",
        )

    return CheckResult(
        name="naming_conventions",
        status="pass",
        message="All table and column names follow snake_case convention",
    )


def check_drop_table_safety(sql: str) -> CheckResult:
    """Check that DROP TABLE uses IF EXISTS."""
    drops = re.findall(r"DROP\s+TABLE\s+(?!IF\s+EXISTS)(\w+)", sql, re.IGNORECASE)
    if drops:
        return CheckResult(
            name="drop_table_safety",
            status="fail",
            message=f"DROP TABLE without IF EXISTS: {', '.join(drops)}",
        )

    return CheckResult(
        name="drop_table_safety",
        status="pass",
        message="All DROP TABLE statements use IF EXISTS (or none present)",
    )


def check_primary_keys(sql: str, rules: dict) -> CheckResult:
    """Check that every CREATE TABLE has a PRIMARY KEY."""
    if not rules.get("require_primary_key", True):
        return CheckResult(
            name="primary_key",
            status="pass",
            message="Primary key check disabled",
        )

    table_pattern = re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*\((.*?)\);",
        re.IGNORECASE | re.DOTALL,
    )
    tables = table_pattern.findall(sql)

    missing_pk = []
    for table_name, body in tables:
        if "PRIMARY KEY" not in body.upper() and "SERIAL PRIMARY" not in body.upper():
            missing_pk.append(table_name)

    if missing_pk:
        return CheckResult(
            name="primary_key",
            status="fail",
            message=f"Tables missing PRIMARY KEY: {', '.join(missing_pk)}",
        )

    return CheckResult(
        name="primary_key",
        status="pass",
        message="All tables have a PRIMARY KEY",
    )


def check_foreign_key_references(sql: str) -> CheckResult:
    """Check that REFERENCES targets exist (within the same file)."""
    # Find all tables created in this file
    created = re.findall(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)",
        sql, re.IGNORECASE,
    )
    created_set = {t.lower() for t in created}

    # Find all REFERENCES
    refs = re.findall(r"REFERENCES\s+(\w+)", sql, re.IGNORECASE)
    missing = [r for r in refs if r.lower() not in created_set]

    if missing:
        return CheckResult(
            name="foreign_key_references",
            status="pass",
            message=(
                f"Foreign keys reference external tables (assumed from prior migrations): "
                f"{', '.join(set(missing))}"
            ),
        )

    return CheckResult(
        name="foreign_key_references",
        status="pass",
        message="All foreign key references resolved within this file",
    )


def check_not_null_columns(sql: str, rules: dict) -> CheckResult:
    """Check that important columns have NOT NULL."""
    required = rules.get("require_not_null_columns", [])
    if not required:
        return CheckResult(
            name="not_null_check",
            status="pass",
            message="No required NOT NULL columns configured",
        )

    warnings = []
    create_blocks = re.findall(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*\((.*?)\);",
        sql, re.IGNORECASE | re.DOTALL,
    )
    for table_name, body in create_blocks:
        for col in required:
            col_pattern = re.compile(
                rf"\b{re.escape(col)}\b\s+\w+", re.IGNORECASE
            )
            col_match = col_pattern.search(body)
            if col_match:
                line = col_match.group(0)
                full_line_match = re.search(
                    rf"\b{re.escape(col)}\b[^,\n]*", body, re.IGNORECASE
                )
                if full_line_match:
                    full_line = full_line_match.group(0)
                    has_not_null = "NOT NULL" in full_line.upper()
                    has_serial = "SERIAL" in full_line.upper()
                    if not has_not_null and not has_serial:
                        warnings.append(f"{table_name}.{col}")

    if warnings:
        return CheckResult(
            name="not_null_check",
            status="fail",
            message=f"Columns missing NOT NULL: {', '.join(warnings)}",
        )

    return CheckResult(
        name="not_null_check",
        status="pass",
        message="All required columns have NOT NULL constraint",
    )


@app.post("/api/validate-sql", response_model=ValidateResponse)
async def validate_sql(request: ValidateRequest):
    """Validate a SQL migration file."""
    if request.action != "validate":
        raise HTTPException(
            status_code=400,
            detail=f"Unknown action: {request.action}. Use 'validate'.",
        )

    if not request.sql.strip():
        raise HTTPException(status_code=400, detail="SQL content is empty")

    start = time.monotonic()
    rules = load_rules()

    checks = [
        check_sql_syntax(request.sql),
        check_naming_conventions(request.sql),
        check_drop_table_safety(request.sql),
        check_primary_keys(request.sql, rules),
        check_foreign_key_references(request.sql),
        check_not_null_columns(request.sql, rules),
    ]

    elapsed_ms = int((time.monotonic() - start) * 1000)

    warnings: list[str] = []
    # Generate warnings for common issues
    if "FLOAT" in request.sql.upper():
        warnings.append("Consider using DECIMAL instead of FLOAT for monetary values")
    if "VARCHAR" in request.sql.upper() and "255" not in request.sql:
        pass  # fine
    if re.search(r"DEFAULT\s+NOW\(\)", request.sql, re.IGNORECASE):
        warnings.append("NOW() default is server-dependent; consider CURRENT_TIMESTAMP")

    overall = "pass" if all(c.status == "pass" for c in checks) else "fail"

    return ValidateResponse(
        status=overall,
        checks=checks,
        execution_time_ms=elapsed_ms,
        warnings=warnings,
    )


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok"}
