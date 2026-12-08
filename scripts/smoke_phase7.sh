#!/usr/bin/env bash
set -euo pipefail

PY="$(command -v python3 || command -v python)"
BASE_URL="${1:-http://localhost:5173/api}"
echo "=== SDIFE Phase 7 Smoke Test against ${BASE_URL} ==="

echo "1) GET /sourcing/products/1 (multi-supplier EOQ comparison)"
curl -fsS "${BASE_URL}/sourcing/products/1" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert len(d['offers'])>=1 and d['recommended_supplier_id'] is not None; print('sourcing offers:', len(d['offers']), 'best supplier:', d['recommended_supplier_id'])"

echo "2) POST /purchase-requisition/plan (strategy=VALUE_PER_DOLLAR)"
curl -fsS -X POST "${BASE_URL}/purchase-requisition/plan" -H "Content-Type: application/json" -d '{"budget":10000,"strategy":"VALUE_PER_DOLLAR"}' | "$PY" -c "import sys,json; d=json.load(sys.stdin); print('approved SKUs (VALUE_PER_DOLLAR):', len(d['approved']))"

echo "3) Verify po_approval_threshold setting"
curl -fsS "${BASE_URL}/settings" | "$PY" -c "import sys,json; keys={r['setting_key'] for r in json.load(sys.stdin)}; assert 'po_approval_threshold' in keys; print('po_approval_threshold present')"

echo "=== Phase 7 Smoke Test PASSED ==="
