#!/usr/bin/env bash
set -euo pipefail

PY="$(command -v python3 || command -v python)"
BASE_URL="${1:-http://localhost:5173/api}"
echo "=== SDIFE Phase 6 Smoke Test against ${BASE_URL} ==="

echo "1) GET /master/warehouses & /warehouses/stock"
curl -fsS "${BASE_URL}/master/warehouses" | "$PY" -c "import sys,json; rows=json.load(sys.stdin); assert len(rows)>=3; print('warehouses:', len(rows))"
curl -fsS "${BASE_URL}/warehouses/stock" | "$PY" -c "import sys,json; rows=json.load(sys.stdin); assert len(rows)>=3; print('warehouse_stock rows:', len(rows))"

echo "2) GET /transfers/recommendations & /transfers"
curl -fsS "${BASE_URL}/transfers/recommendations" | "$PY" -c "import sys,json; rows=json.load(sys.stdin); print('transfer recommendations:', len(rows))"
curl -fsS "${BASE_URL}/transfers" | "$PY" -c "import sys,json; d=json.load(sys.stdin); print('transfers total:', d['total'])"

echo "3) GET /batches & /batches/summary"
curl -fsS "${BASE_URL}/batches/summary" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert 'capital_at_expiry_risk' in d; print('active batches:', d['total_active_batches'], 'expiring_soon:', d['expiring_soon_batches'])"
curl -fsS "${BASE_URL}/batches" | "$PY" -c "import sys,json; rows=json.load(sys.stdin); dates=[r['expiry_date'] for r in rows]; assert dates==sorted(dates); print('FEFO batch ordering verified:', len(rows))"

echo "=== Phase 6 Smoke Test PASSED ==="
