#!/usr/bin/env bash
set -euo pipefail

PY="$(command -v python3 || command -v python)"
BASE_URL="${1:-http://localhost:5173/api}"
echo "=== SDIFE Phase 2 Smoke Test against ${BASE_URL} ==="

echo "1) GET /dashboard/summary"
curl -fsS "${BASE_URL}/dashboard/summary" | "$PY" -c "import sys,json; d=json.load(sys.stdin); print('total_skus:', d['total_skus'], 'open_po_count:', d['open_po_count'], 'proj_savings:', d['projected_annual_savings'])"

echo "2) POST /purchase-requisition/plan (budget=50000)"
PLAN_JSON=$(curl -fsS -X POST "${BASE_URL}/purchase-requisition/plan" -H "Content-Type: application/json" -d '{"budget": 50000}')
FIRST_ITEM=$(echo "${PLAN_JSON}" | "$PY" -c "import sys,json; d=json.load(sys.stdin); a=d['approved'][0]; print(json.dumps({'product_id': a['product_id'], 'quantity': a['approved_qty']}))")
PID=$(echo "${FIRST_ITEM}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['product_id'])")
QTY=$(echo "${FIRST_ITEM}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['quantity'])")
echo "Approved first item: product_id=${PID}, qty=${QTY}"

LT_BEFORE=$(curl -fsS "${BASE_URL}/products/${PID}/lead-time" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['observations'])")
echo "Lead-time observations before: ${LT_BEFORE}"

echo "3) POST /purchase-orders"
CREATED_PO=$(curl -fsS -X POST "${BASE_URL}/purchase-orders" -H "Content-Type: application/json" -d "{\"items\":[${FIRST_ITEM}]}")
PO_ID=$(echo "${CREATED_PO}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)[0]['po_id'])")
ORDER_DATE=$(echo "${CREATED_PO}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)[0]['order_date'])")
RECV_DATE=$("$PY" -c "import datetime as dt; d=dt.date.fromisoformat('${ORDER_DATE}'); print((d+dt.timedelta(days=5)).isoformat())")
echo "Created PO #${PO_ID} (order_date=${ORDER_DATE}, receive_date=${RECV_DATE})"

echo "4) POST /purchase-orders/${PO_ID}/receive"
curl -fsS -X POST "${BASE_URL}/purchase-orders/${PO_ID}/receive" -H "Content-Type: application/json" -d "{\"quantity_received\": ${QTY}, \"received_date\": \"${RECV_DATE}\"}" | "$PY" -c "import sys,json; d=json.load(sys.stdin); print('status:', d['status'], 'analytics_stale:', d['analytics_stale'])"

echo "5) POST /pipeline/run & poll"
RUN_ID=$(curl -fsS -X POST "${BASE_URL}/pipeline/run" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['run_id'])")
while true; do
  STATUS=$(curl -fsS "${BASE_URL}/pipeline/runs/${RUN_ID}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['status'])")
  echo "  run_id=${RUN_ID} status=${STATUS}"
  if [ "${STATUS}" = "SUCCESS" ]; then break; fi
  if [ "${STATUS}" = "FAILED" ]; then exit 1; fi
  sleep 2
done

echo "6) Confirm received PO appears in /products/${PID}/lead-time"
LT_AFTER=$(curl -fsS "${BASE_URL}/products/${PID}/lead-time")
echo "${LT_AFTER}" | "$PY" -c "import sys,json; d=json.load(sys.stdin); obs=d['observations']; ids=[h['po_id'] for h in d['history']]; assert ${PO_ID} in ids, 'PO not in history'; print('observations after:', obs, 'latest po_ids:', ids[:3])"

echo "=== Smoke Test PASSED ==="
