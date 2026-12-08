#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://localhost:5173/api}"
echo "=== SDIFE Phase 9 Smoke Test against ${BASE_URL} ==="

TMP_CSV="$(mktemp /tmp/dirty_sales_XXXXXX.csv)"
trap 'rm -f "$TMP_CSV"' EXIT

cat > "$TMP_CSV" <<'EOF'
LAPORAN PENJUALAN TOKO
Periode Desember 2026
Kode;Tanggal;Qty;Omzet;Status
ELC-001;05/12/2026;3 pcs;Rp 90.000,00;PAID
ELC-001;05/12/2026;99;Rp 999.000;CANCELLED
ELC-001;05/12/2099;2;Rp 50.000;PAID
TOTAL;;104;Rp 1.139.000,00;
EOF

echo "1) POST /data-prep/inspect (dirty semicolon CSV with preamble & footer)"
curl -fsS -F "file=@${TMP_CSV}" -F "target_kind=daily_sales" "${BASE_URL}/data-prep/inspect" \
  | python -c "import sys,json; d=json.load(sys.stdin); assert d['delimiter']==';' and d['stripped_footer_rows']==1, d; print('inspect OK:', d['total_raw_rows'], 'rows')"

echo "2) POST /data-prep/commit (partial import + quarantine)"
curl -fsS -F "file=@${TMP_CSV}" -F "target_kind=daily_sales" "${BASE_URL}/data-prep/commit" \
  | python -c "import sys,json; d=json.load(sys.stdin); assert d['status']=='PARTIAL' and d['summary']['clean_rows']==1 and d['quarantine_count']==1, d; print('commit OK: batch', d['batch_id'])"

echo "3) POST /ingest/sales with Idempotency-Key (replay check)"
IKEY="smoke-p9-$(date +%s)"
PAYLOAD='{"source_name":"smoke9","rows":[{"sku_code":"ELC-001","sale_date":"04/12/2026","quantity_sold":"2"}]}'
curl -fsS -X POST "${BASE_URL}/ingest/sales" -H "Content-Type: application/json" -H "Idempotency-Key: ${IKEY}" -d "$PAYLOAD" \
  | python -c "import sys,json; d=json.load(sys.stdin); assert d['replay'] is False; print('first push OK')"
curl -fsS -X POST "${BASE_URL}/ingest/sales" -H "Content-Type: application/json" -H "Idempotency-Key: ${IKEY}" -d "$PAYLOAD" \
  | python -c "import sys,json; d=json.load(sys.stdin); assert d['replay'] is True; print('idempotent replay OK')"

echo "4) GET /data-health/summary"
curl -fsS "${BASE_URL}/data-health/summary" \
  | python -c "import sys,json; d=json.load(sys.stdin); assert 'avg_score' in d and d['open_quarantine_count']>=1, d; print('data health avg_score:', d['avg_score'], 'open_quarantine:', d['open_quarantine_count'])"

echo "=== Phase 9 Smoke Test PASSED ==="
