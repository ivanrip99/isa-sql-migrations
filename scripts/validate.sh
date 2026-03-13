#!/bin/bash
# Validate SQL migrations by sending each file to the validation webhook.
# Usage: ./scripts/validate.sh [migrations_dir]
#
# Environment:
#   WEBHOOK_URL - validation endpoint (default: http://localhost:8090/api/validate-sql)

set -euo pipefail

WEBHOOK_URL="${WEBHOOK_URL:-http://localhost:8090/api/validate-sql}"
MIGRATIONS_DIR="${1:-migrations}"
FAILED=0
PASSED=0

if [ ! -d "$MIGRATIONS_DIR" ]; then
    echo "Error: migrations directory '$MIGRATIONS_DIR' not found"
    exit 1
fi

echo "Validating migrations in $MIGRATIONS_DIR"
echo "Webhook URL: $WEBHOOK_URL"
echo "---"

for sql_file in "$MIGRATIONS_DIR"/*.sql; do
    if [ ! -f "$sql_file" ]; then
        echo "No .sql files found in $MIGRATIONS_DIR"
        exit 1
    fi

    filename=$(basename "$sql_file")
    sql_content=$(cat "$sql_file")

    # Escape the SQL for JSON
    json_sql=$(python3 -c "import json,sys; print(json.dumps(sys.stdin.read()))" < "$sql_file")

    response=$(curl -s -w "\n%{http_code}" -X POST "$WEBHOOK_URL" \
        -H "Content-Type: application/json" \
        -d "{\"sql\": ${json_sql}, \"migration_name\": \"${filename}\", \"action\": \"validate\"}")

    http_code=$(echo "$response" | tail -1)
    body=$(echo "$response" | sed '$d')

    if [ "$http_code" -ne 200 ]; then
        echo "FAIL  $filename  (HTTP $http_code)"
        echo "  $body"
        FAILED=$((FAILED + 1))
        continue
    fi

    status=$(echo "$body" | python3 -c "import json,sys; print(json.load(sys.stdin)['status'])")

    if [ "$status" = "pass" ]; then
        echo "PASS  $filename"
        PASSED=$((PASSED + 1))
    else
        echo "FAIL  $filename"
        echo "$body" | python3 -c "
import json, sys
data = json.load(sys.stdin)
for check in data.get('checks', []):
    if check['status'] == 'fail':
        print(f\"  - {check['name']}: {check['message']}\")
for w in data.get('warnings', []):
    print(f\"  WARN: {w}\")
"
        FAILED=$((FAILED + 1))
    fi
done

echo "---"
echo "Results: $PASSED passed, $FAILED failed"

if [ "$FAILED" -gt 0 ]; then
    exit 1
fi
