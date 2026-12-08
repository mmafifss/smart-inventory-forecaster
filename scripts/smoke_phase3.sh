#!/usr/bin/env bash
set -euo pipefail

PY="$(command -v python3 || command -v python)"
BASE_URL="${1:-http://localhost:5173/api}"
echo "=== SDIFE Phase 3 Smoke Test against ${BASE_URL} ==="

echo "1) GET /config/features & /settings"
curl -fsS "${BASE_URL}/config/features" | "$PY" -c "import sys,json; d=json.load(sys.stdin); print('features:', d['currency_code'], d['default_locale'], d['order_policy'])"
curl -fsS "${BASE_URL}/settings" | "$PY" -c "import sys,json; rows=json.load(sys.stdin); print('settings count:', len(rows))"

echo "2) POST /master/categories & /master/products"
CAT_JSON=$(curl -fsS -X POST "${BASE_URL}/master/categories" -H "Content-Type: application/json" -d '{"code":"SMKCAT","name":"Smoke Category","description":"Phase 3 smoke"}')
CID=$(echo "${CAT_JSON}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['category_id'])")
PROD_JSON=$(curl -fsS -X POST "${BASE_URL}/master/products" -H "Content-Type: application/json" -d "{\"sku_code\":\"SMK-SKU-1\",\"product_name\":\"Smoke Widget\",\"category_id\":${CID},\"unit_cost\":12.5,\"selling_price\":25.0,\"current_stock\":40,\"lead_time_days\":7,\"min_order_qty\":5}")
PID=$(echo "${PROD_JSON}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['product']['product_id'])")
echo "Created category_id=${CID}, product_id=${PID}"

echo "3) PUT /settings (currency_code=IDR, default_locale=id) & verify /config/features"
curl -fsS -X PUT "${BASE_URL}/settings" -H "Content-Type: application/json" -d '{"settings":{"currency_code":"IDR","default_locale":"id"}}' | "$PY" -c "import sys,json; print('stale:', json.load(sys.stdin)['analytics_stale'])"
curl -fsS "${BASE_URL}/config/features" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert d['currency_code']=='IDR' and d['default_locale']=='id'; print('verified IDR/id')"

echo "4) POST /imports/daily-sales (dry_run=true then real)"
TMP_CSV=$(mktemp)
cat << 'EOF' > "${TMP_CSV}"
sku_code,sale_date,quantity_sold,revenue,is_promo,end_stock
SMK-SKU-1,2026-12-06,8,,false,32
SMK-SKU-1,2026-12-07,10,,false,22
EOF
curl -fsS -F "file=@${TMP_CSV}" "${BASE_URL}/imports/daily-sales?dry_run=true" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert d['dry_run'] is True; print('dry_run upserted:', d['rows_inserted_or_updated'])"
curl -fsS -F "file=@${TMP_CSV}" "${BASE_URL}/imports/daily-sales?dry_run=false" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert d['rows_inserted_or_updated']==2; print('real import upserted:', d['rows_inserted_or_updated'])"
rm -f "${TMP_CSV}"

echo "5) Deactivate smoke SKU & category, reset settings, and verify /pipeline/runs"
curl -fsS -X PATCH "${BASE_URL}/master/products/${PID}/status" -H "Content-Type: application/json" -d '{"is_active":false}' > /dev/null
curl -fsS -X DELETE "${BASE_URL}/master/categories/${CID}" > /dev/null
curl -fsS -X POST "${BASE_URL}/settings/reset" > /dev/null
curl -fsS "${BASE_URL}/pipeline/runs?page=1&page_size=5" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert d['total']>=1; print('pipeline runs total:', d['total'])"

echo "=== Phase 3 Smoke Test PASSED ==="
