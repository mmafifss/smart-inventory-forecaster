#!/usr/bin/env bash
set -euo pipefail

PY="$(command -v python3 || command -v python)"
BASE_URL="${1:-http://localhost:5173/api}"
echo "=== SDIFE Phase 4 Smoke Test against ${BASE_URL} ==="

echo "1) GET /config/features"
curl -fsS "${BASE_URL}/config/features" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert 'auth_enabled' in d; print('auth_enabled:', d['auth_enabled'])"

echo "2) POST /auth/login (admin) & GET /auth/me"
LOGIN_JSON=$(curl -fsS -X POST "${BASE_URL}/auth/login" -H "Content-Type: application/json" -d '{"username":"admin","password":"admin123"}')
TOKEN=$(echo "${LOGIN_JSON}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
curl -fsS "${BASE_URL}/auth/me" -H "Authorization: Bearer ${TOKEN}" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert d['role']=='ADMIN'; print('auth me:', d['username'], d['role'])"

echo "3) POST /master/suppliers, GET /suppliers/scorecard, DELETE /master/suppliers/{id}"
SUP_JSON=$(curl -fsS -X POST "${BASE_URL}/master/suppliers" -H "Authorization: Bearer ${TOKEN}" -H "Content-Type: application/json" -d '{"supplier_code":"SMK-SUP","supplier_name":"Smoke Supplier","default_lead_time_days":9}')
SID=$(echo "${SUP_JSON}" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['supplier_id'])")
curl -fsS "${BASE_URL}/suppliers/scorecard" -H "Authorization: Bearer ${TOKEN}" | "$PY" -c "import sys,json; rows=json.load(sys.stdin); assert len(rows)>=4; print('scorecard count:', len(rows))"
curl -fsS -X DELETE "${BASE_URL}/master/suppliers/${SID}" -H "Authorization: Bearer ${TOKEN}" > /dev/null

echo "4) GET /alerts & POST /alerts/ack-all"
curl -fsS "${BASE_URL}/alerts" -H "Authorization: Bearer ${TOKEN}" | "$PY" -c "import sys,json; d=json.load(sys.stdin); print('alerts total:', d['total'], 'unread:', d['unread_count'])"
curl -fsS -X POST "${BASE_URL}/alerts/ack-all" -H "Authorization: Bearer ${TOKEN}" | "$PY" -c "import sys,json; d=json.load(sys.stdin); print('ack_all count:', d['acknowledged_count'])"

echo "5) GET /audit-logs"
curl -fsS "${BASE_URL}/audit-logs?action=SUPPLIER_CREATE" -H "Authorization: Bearer ${TOKEN}" | "$PY" -c "import sys,json; d=json.load(sys.stdin); assert d['total']>=1; print('audit total:', d['total'])"

echo "=== Phase 4 Smoke Test PASSED ==="
