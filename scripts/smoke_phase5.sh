#!/usr/bin/env bash
set -euo pipefail

PY="$(command -v python3 || command -v python)"
BASE_URL="${1:-http://localhost:5173/api}"
ROOT_URL="${BASE_URL%/api}"
echo "=== SDIFE Phase 5 Smoke Test against ${BASE_URL} ==="

echo "1) GET /promo-events, POST /promo-events, DELETE /promo-events/{id}"
curl -fsS "${BASE_URL}/promo-events" | "$PY" -c "import sys,json; rows=json.load(sys.stdin); print('seeded promo events:', len(rows))"
EV_JSON=$(curl -fsS -X POST "${BASE_URL}/promo-events" -H "Content-Type: application/json" -d '{"name":"Smoke Promo","event_type":"PROMO","scope_type":"ALL","start_date":"2027-03-01","end_date":"2027-03-05","uplift_pct":20.0}')
EID=$(echo "${EV_JSON}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['event_id'])")
curl -fsS -X DELETE "${BASE_URL}/promo-events/${EID}" > /dev/null
echo "Promo CRUD verified (event_id=${EID})"

echo "2) GET /pipeline/scheduler/status & POST /pipeline/scheduler/digest"
curl -fsS "${BASE_URL}/pipeline/scheduler/status" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert 'enabled' in d; print('scheduler enabled:', d['enabled'])"
curl -fsS -X POST "${BASE_URL}/pipeline/scheduler/digest" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert 'sent' in d; print('digest:', d['detail'])"

echo "3) GET /reports/executive/summary & export (csv/html)"
curl -fsS "${BASE_URL}/reports/executive/summary" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert d['kpis']['total_skus']>=1; print('report SKUs:', d['kpis']['total_skus'])"
curl -fsS "${BASE_URL}/reports/executive/export?format=csv" | grep -q "CRITICAL_RESTOCK"
curl -fsS "${BASE_URL}/reports/executive/export?format=html" | grep -q "SDIFE Executive Inventory"

echo "4) Check X-Request-ID header & /metrics (via backend :8000 if local)"
HDR=$(curl -fsSD - -o /dev/null "${BASE_URL}/config/features" | tr -d '\r')
echo "${HDR}" | grep -iq "x-request-id:"
if curl -fsS "http://localhost:8000/metrics" >/dev/null 2>&1; then
  curl -fsS "http://localhost:8000/metrics" | grep -q "sdife_active_skus"
  echo "Prometheus /metrics verified"
fi

echo "=== Phase 5 Smoke Test PASSED ==="
