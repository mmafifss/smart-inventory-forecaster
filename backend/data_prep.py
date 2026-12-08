"""[P9-PREP-01] Universal dirty-data sniffer, normalizer, daily aggregator, and quarantine builder."""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
from collections import defaultdict
from typing import Any, Literal

import openpyxl

TargetKind = Literal["products", "daily_sales"]

FOOTER_KEYWORDS = {"total", "grand total", "subtotal", "sub total", "jumlah", "summary"}
NULL_TOKENS = {"", "-", "--", "n/a", "na", "null", "none", "nan", "nil", "#n/a"}
DEFAULT_EXCLUDED_STATUSES = {"CANCELLED", "CANCELED", "VOID", "VOIDED", "REJECTED", "FAILED", "BATAL"}

CURRENCY_RE = re.compile(r"(?:rp\.?|idr|usd|\$|€|£)", re.IGNORECASE)
UNIT_SUFFIX_RE = re.compile(r"\s*(?:pcs|pc|unit|units|box|boxes|kg|gr|g|ea|pack|packs|btl|lusin)\.?$", re.IGNORECASE)
INT_THOUSAND_DOT_RE = re.compile(r"^-?\d{1,3}(?:\.\d{3})+$")
INT_THOUSAND_COMMA_RE = re.compile(r"^-?\d{1,3}(?:,\d{3})+$")

ID_TO_EN_MONTHS = {
    "januari": "jan",
    "februari": "feb",
    "pebruari": "feb",
    "maret": "mar",
    "april": "apr",
    "mei": "may",
    "juni": "jun",
    "juli": "jul",
    "agustus": "aug",
    "agu": "aug",
    "agt": "aug",
    "september": "sep",
    "oktober": "oct",
    "okt": "oct",
    "november": "nov",
    "nop": "nov",
    "nopember": "nov",
    "desember": "dec",
    "des": "dec",
}

COLUMN_SYNONYMS: dict[str, set[str]] = {
    "sku_code": {"sku", "sku_code", "kode", "kode_barang", "kode_produk", "item_code", "product_code", "barcode", "part_no"},
    "product_name": {"product_name", "nama", "nama_barang", "nama_produk", "item_name", "description", "deskripsi", "produk"},
    "category": {"category", "kategori", "kat", "group", "grup", "dept"},
    "unit_cost": {"unit_cost", "cost", "hpp", "harga_beli", "harga_pokok", "modal", "cogs"},
    "selling_price": {"selling_price", "price", "harga", "harga_jual", "retail_price", "unit_price"},
    "current_stock": {"current_stock", "stock", "stok", "qty_on_hand", "on_hand", "saldo", "stok_awal"},
    "lead_time_days": {"lead_time_days", "lead_time", "lt", "lama_kirim"},
    "min_order_qty": {"min_order_qty", "moq", "min_qty", "minimal_order"},
    "ordering_cost": {"ordering_cost", "biaya_pesan"},
    "holding_cost_rate": {"holding_cost_rate", "holding_rate", "biaya_simpan"},
    "order_multiple": {"order_multiple", "kelipatan_order", "pack_size"},
    "sale_date": {"sale_date", "date", "tanggal", "tgl", "tgl_transaksi", "order_date", "trx_date", "waktu"},
    "quantity_sold": {"quantity_sold", "qty", "quantity", "jumlah", "jml", "terjual", "qty_sold", "units"},
    "revenue": {"revenue", "total", "omzet", "sales", "amount", "subtotal", "nilai", "total_harga"},
    "is_promo": {"is_promo", "promo", "promotion", "diskon", "is_discount"},
    "end_stock": {"end_stock", "sisa_stok", "closing_stock", "stok_akhir"},
    "status": {"status", "order_status", "trx_status", "status_pesanan"},
}


def _norm_col(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def suggest_column_mapping(headers: list[str], target_kind: TargetKind) -> dict[str, str]:
    allowed = (
        {
            "sku_code",
            "product_name",
            "category",
            "unit_cost",
            "selling_price",
            "current_stock",
            "lead_time_days",
            "min_order_qty",
            "ordering_cost",
            "holding_cost_rate",
            "order_multiple",
        }
        if target_kind == "products"
        else {"sku_code", "sale_date", "quantity_sold", "revenue", "is_promo", "end_stock", "status"}
    )
    mapping: dict[str, str] = {}
    used_headers: set[str] = set()
    for field in allowed:
        syns = COLUMN_SYNONYMS.get(field, set())
        for h in headers:
            if h in used_headers:
                continue
            if _norm_col(h) in syns:
                mapping[field] = h
                used_headers.add(h)
                break
    return mapping


def _decode_text_bytes(raw_bytes: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace"), "utf-8-replace"


def _detect_delimiter(lines: list[str]) -> str:
    sample_lines = [ln for ln in lines[:25] if ln.strip()]
    if not sample_lines:
        return ","
    candidates = [",", ";", "\t", "|"]
    best_delim = ","
    best_score = -1.0
    for delim in candidates:
        counts = [ln.count(delim) for ln in sample_lines]
        nonzero = [c for c in counts if c > 0]
        if not nonzero:
            continue
        # Reward high consistency and presence across lines
        freq_ratio = len(nonzero) / len(sample_lines)
        avg_count = sum(nonzero) / len(nonzero)
        variance = sum((c - avg_count) ** 2 for c in nonzero) / len(nonzero)
        score = freq_ratio * min(avg_count, 20) - 0.1 * variance
        if score > best_score:
            best_score = score
            best_delim = delim
    return best_delim


def _is_footer_row(cells: list[str]) -> bool:
    non_empty = [c.strip().lower() for c in cells if c and c.strip()]
    if not non_empty:
        return True
    first = re.sub(r"[:\s]+$", "", non_empty[0])
    if first in FOOTER_KEYWORDS:
        return True
    if any(first.startswith(kw + " ") for kw in FOOTER_KEYWORDS) and len(non_empty) <= 4:
        return True
    return False


def _detect_header_row(grid: list[list[str]]) -> int:
    max_width = max((sum(1 for c in row if c.strip()) for row in grid[:25]), default=0)
    if max_width == 0:
        return 0
    best_idx = 0
    best_score = -1.0
    for idx, row in enumerate(grid[:25]):
        non_empty = [c.strip() for c in row if c.strip()]
        if len(non_empty) < max(2, int(max_width * 0.6)):
            continue
        text_like = sum(1 for c in non_empty if not re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?", c))
        synonym_hits = sum(
            1 for c in non_empty if any(_norm_col(c) in syns for syns in COLUMN_SYNONYMS.values())
        )
        score = synonym_hits * 5.0 + text_like * 1.0 - idx * 0.1
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def _cell_to_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, dt.datetime):
        return val.date().isoformat()
    if isinstance(val, dt.date):
        return val.isoformat()
    return str(val).strip()


def read_tabular_bytes(
    raw_bytes: bytes,
    filename: str = "upload.csv",
    *,
    sheet_name: str | None = None,
    header_row: int | None = None,
) -> dict[str, Any]:
    """Read CSV, TSV, or XLSX bytes, auto-detect structure, and return clean row dicts + metadata."""
    is_xlsx = filename.lower().endswith((".xlsx", ".xlsm")) or raw_bytes[:4] == b"PK\x03\x04"

    sheets: list[str] = []
    selected_sheet: str | None = None
    encoding = "binary-xlsx"
    delimiter = ""
    raw_grid: list[list[str]] = []

    if is_xlsx:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        sheets = list(wb.sheetnames)
        if not sheets:
            wb.close()
            raise ValueError("Workbook contains no sheets")
        selected_sheet = sheet_name if sheet_name in sheets else sheets[0]
        ws = wb[selected_sheet]
        for row in ws.iter_rows(values_only=True):
            raw_grid.append([_cell_to_str(cell) for cell in row])
        wb.close()
        file_type = "xlsx"
    else:
        text_data, encoding = _decode_text_bytes(raw_bytes)
        lines = text_data.splitlines()
        delimiter = _detect_delimiter(lines)
        reader = csv.reader(io.StringIO(text_data), delimiter=delimiter)
        for row in reader:
            raw_grid.append([c.strip() for c in row])
        file_type = "tsv" if delimiter == "\t" else "csv"

    if not raw_grid:
        raise ValueError("Uploaded file is empty")

    detected_hdr = _detect_header_row(raw_grid) if header_row is None else max(0, header_row)
    if detected_hdr >= len(raw_grid):
        raise ValueError("Header row index exceeds file length")

    raw_headers = raw_grid[detected_hdr]
    # Deduplicate empty or repeated header names cleanly
    headers: list[str] = []
    seen_hdrs: dict[str, int] = {}
    for col_idx, h in enumerate(raw_headers):
        base = h.strip() or f"col_{col_idx + 1}"
        cnt = seen_hdrs.get(base, 0) + 1
        seen_hdrs[base] = cnt
        headers.append(base if cnt == 1 else f"{base}_{cnt}")

    data_rows: list[dict[str, str]] = []
    stripped_footer_rows = 0
    for row in raw_grid[detected_hdr + 1 :]:
        if not any(c.strip() for c in row):
            continue
        if _is_footer_row(row):
            stripped_footer_rows += 1
            continue
        padded = row + [""] * max(0, len(headers) - len(row))
        data_rows.append({headers[i]: padded[i] for i in range(len(headers))})

    return {
        "file_type": file_type,
        "encoding": encoding,
        "delimiter": delimiter or None,
        "sheets": sheets,
        "selected_sheet": selected_sheet,
        "detected_header_row": detected_hdr,
        "headers": headers,
        "rows": data_rows,
        "total_raw_rows": len(data_rows),
        "stripped_footer_rows": stripped_footer_rows,
    }


def normalize_sku(raw: Any) -> tuple[str, bool]:
    if raw is None:
        return "", False
    s = str(raw)
    cleaned = re.sub(r"\s+", "", s.strip()).upper()
    return cleaned, cleaned != s


def parse_messy_number(raw: Any, decimal_mode: Literal["AUTO", "ID_EU", "US"] = "AUTO") -> tuple[float | None, bool]:
    """Parse currency/locale/unit-polluted numbers into float. Returns (value, was_auto_fixed)."""
    if raw is None:
        return None, False
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw), False

    orig = str(raw).strip()
    if orig.lower() in NULL_TOKENS:
        return None, False

    s = orig
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()

    s = CURRENCY_RE.sub("", s)
    s = UNIT_SUFFIX_RE.sub("", s).strip()
    s = s.replace(" ", "")

    if not s or s.lower() in NULL_TOKENS:
        return None, False

    if s.startswith("-"):
        negative = not negative
        s = s[1:]
    elif s.startswith("+"):
        s = s[1:]

    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            # 15.000,50 -> 15000.50
            s = s.replace(".", "").replace(",", ".")
        else:
            # 1,250.50 -> 1250.50
            s = s.replace(",", "")
    elif "." in s:
        if decimal_mode in ("AUTO", "ID_EU") and INT_THOUSAND_DOT_RE.match(s):
            s = s.replace(".", "")
        elif decimal_mode == "ID_EU" and s.count(".") > 1:
            s = s.replace(".", "")
    elif "," in s:
        if decimal_mode in ("AUTO", "US") and INT_THOUSAND_COMMA_RE.match(s):
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")

    val = float(s)
    if negative:
        val = -abs(val)
    was_fixed = orig != str(val) and orig != s
    return val, was_fixed


def parse_messy_date(
    raw: Any,
    date_order: Literal["DMY", "MDY", "ISO"] = "DMY",
    *,
    min_year: int = 2000,
    max_year: int | None = None,
) -> tuple[dt.date | None, bool]:
    """Parse ISO, DMY, MDY, month-name (EN/ID), or Excel serial dates with sanity year bounds."""
    if raw is None:
        return None, False
    max_yr = max_year if max_year is not None else dt.date.today().year + 2

    if isinstance(raw, dt.datetime):
        d = raw.date()
        if not (min_year <= d.year <= max_yr):
            raise ValueError(f"Date year {d.year} out of valid range [{min_year}, {max_yr}]")
        return d, False
    if isinstance(raw, dt.date):
        if not (min_year <= raw.year <= max_yr):
            raise ValueError(f"Date year {raw.year} out of valid range [{min_year}, {max_yr}]")
        return raw, False

    orig = str(raw).strip()
    if orig.lower() in NULL_TOKENS:
        return None, False

    # Excel serial date (e.g. 46054)
    if re.fullmatch(r"\d{5}(?:\.0+)?", orig):
        serial = int(float(orig))
        if 20000 <= serial <= 70000:
            d = dt.date(1899, 12, 30) + dt.timedelta(days=serial)
            if not (min_year <= d.year <= max_yr):
                raise ValueError(f"Date year {d.year} out of valid range [{min_year}, {max_yr}]")
            return d, True

    # Strip trailing time component if ISO-like
    s = re.sub(r"[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?Z?$", "", orig).strip()

    # Translate Indonesian month names
    s_norm = s
    for id_m, en_m in ID_TO_EN_MONTHS.items():
        s_norm = re.sub(rf"\b{id_m}\b", en_m, s_norm, flags=re.IGNORECASE)

    iso_formats = ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"]
    dmy_formats = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y"]
    mdy_formats = ["%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%m-%d-%y"]
    text_formats = ["%d %b %Y", "%d-%b-%Y", "%d %B %Y", "%b %d, %Y", "%b %d %Y"]

    if date_order == "ISO":
        formats = iso_formats + dmy_formats + mdy_formats + text_formats
    elif date_order == "MDY":
        formats = iso_formats + mdy_formats + dmy_formats + text_formats
    else:
        formats = iso_formats + dmy_formats + mdy_formats + text_formats

    for fmt in formats:
        try:
            d = dt.datetime.strptime(s_norm, fmt).date()
            if not (min_year <= d.year <= max_yr):
                raise ValueError(f"Date year {d.year} out of valid range [{min_year}, {max_yr}]")
            return d, d.isoformat() != orig
        except ValueError as exc:
            if "out of valid range" in str(exc):
                raise
            continue

    raise ValueError(f"Unrecognized date '{orig}'")


def parse_messy_bool(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    if raw is None:
        return False
    val = str(raw).strip().lower()
    if val in ("", "false", "0", "no", "tidak", "n", "-"):
        return False
    if val in ("true", "1", "yes", "ya", "y", "promo"):
        return True
    raise ValueError(f"Invalid boolean '{raw}'")


def clean_and_normalize_rows(
    rows: list[dict[str, Any]],
    target_kind: TargetKind,
    column_mapping: dict[str, str],
    cleaning_rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply deterministic cleaning, status filtering, return policy, and daily aggregation."""
    rules = cleaning_rules or {}
    decimal_mode = rules.get("decimal_mode", "AUTO")
    date_order = rules.get("date_order", "DMY")
    excluded_statuses = {s.strip().upper() for s in rules.get("excluded_statuses", DEFAULT_EXCLUDED_STATUSES)}
    negative_qty_policy = rules.get("negative_qty_policy", "NET_OFF")
    aggregate_daily = bool(rules.get("aggregate_daily", True))
    default_category = str(rules.get("default_category") or "Uncategorized")
    default_lead_time = int(rules.get("default_lead_time") or 7)
    default_moq = int(rules.get("default_moq") or 1)

    quarantine_rows: list[dict[str, Any]] = []
    auto_fixed_rows = 0
    skipped_status_rows = 0
    negative_adjusted_rows = 0

    def _get(raw_row: dict[str, Any], field: str) -> Any:
        src_col = column_mapping.get(field) or field
        return raw_row.get(src_col)

    if target_kind == "products":
        clean_map: dict[str, dict[str, Any]] = {}
        for idx, raw in enumerate(rows, start=1):
            row_fixed = False
            sku, sku_fixed = normalize_sku(_get(raw, "sku_code"))
            row_fixed = row_fixed or sku_fixed
            if not sku:
                quarantine_rows.append(
                    {
                        "row_number": idx,
                        "raw_payload": raw,
                        "error_code": "MISSING_SKU",
                        "error_message": "sku_code is required",
                    }
                )
                continue

            name = str(_get(raw, "product_name") or "").strip()
            if not name:
                quarantine_rows.append(
                    {
                        "row_number": idx,
                        "raw_payload": raw,
                        "error_code": "MISSING_NAME",
                        "error_message": "product_name is required",
                    }
                )
                continue

            category = str(_get(raw, "category") or "").strip() or default_category

            try:
                unit_cost, f1 = parse_messy_number(_get(raw, "unit_cost"), decimal_mode)
                selling_price, f2 = parse_messy_number(_get(raw, "selling_price"), decimal_mode)
                stock_val, f3 = parse_messy_number(_get(raw, "current_stock"), decimal_mode)
                lt_val, f4 = parse_messy_number(_get(raw, "lead_time_days"), decimal_mode)
                moq_val, f5 = parse_messy_number(_get(raw, "min_order_qty"), decimal_mode)
                ord_cost, f6 = parse_messy_number(_get(raw, "ordering_cost"), decimal_mode)
                hold_rate, f7 = parse_messy_number(_get(raw, "holding_cost_rate"), decimal_mode)
                ord_mult, f8 = parse_messy_number(_get(raw, "order_multiple"), decimal_mode)
                row_fixed = row_fixed or any([f1, f2, f3, f4, f5, f6, f7, f8])
            except Exception as exc:
                quarantine_rows.append(
                    {
                        "row_number": idx,
                        "raw_payload": raw,
                        "error_code": "INVALID_NUMBER",
                        "error_message": str(exc),
                    }
                )
                continue

            if unit_cost is None or unit_cost < 0:
                quarantine_rows.append(
                    {
                        "row_number": idx,
                        "raw_payload": raw,
                        "error_code": "INVALID_COST",
                        "error_message": "unit_cost must be >= 0",
                    }
                )
                continue
            if selling_price is None or selling_price < 0:
                quarantine_rows.append(
                    {
                        "row_number": idx,
                        "raw_payload": raw,
                        "error_code": "INVALID_PRICE",
                        "error_message": "selling_price must be >= 0",
                    }
                )
                continue

            current_stock = max(0, int(round(stock_val or 0)))
            lead_time_days = min(45, max(1, int(round(lt_val if lt_val is not None else default_lead_time))))
            min_order_qty = max(1, int(round(moq_val if moq_val is not None else default_moq)))
            ordering_cost = max(0.0, float(ord_cost if ord_cost is not None else 25.0))
            holding_cost_rate = min(1.0, max(0.0, float(hold_rate if hold_rate is not None else 0.20)))
            order_multiple = max(1, int(round(ord_mult if ord_mult is not None else 1)))

            if row_fixed:
                auto_fixed_rows += 1

            clean_map[sku] = {
                "sku_code": sku,
                "product_name": name,
                "category": category,
                "unit_cost": round(unit_cost, 2),
                "selling_price": round(selling_price, 2),
                "current_stock": current_stock,
                "lead_time_days": lead_time_days,
                "min_order_qty": min_order_qty,
                "ordering_cost": round(ordering_cost, 2),
                "holding_cost_rate": round(holding_cost_rate, 4),
                "order_multiple": order_multiple,
            }

        clean_rows = list(clean_map.values())
        return {
            "clean_rows": clean_rows,
            "quarantine_rows": quarantine_rows,
            "summary": {
                "total_rows": len(rows),
                "clean_rows": len(clean_rows),
                "skipped_status_rows": 0,
                "auto_fixed_rows": auto_fixed_rows,
                "aggregated_from_rows": len(rows) - len(quarantine_rows),
                "negative_adjusted_rows": 0,
                "quarantined_rows": len(quarantine_rows),
            },
        }

    # daily_sales pipeline
    parsed_sales: list[dict[str, Any]] = []
    for idx, raw in enumerate(rows, start=1):
        status_raw = str(_get(raw, "status") or "").strip().upper()
        if status_raw and status_raw in excluded_statuses:
            skipped_status_rows += 1
            continue

        row_fixed = False
        sku, sku_fixed = normalize_sku(_get(raw, "sku_code"))
        row_fixed = row_fixed or sku_fixed
        if not sku:
            quarantine_rows.append(
                {
                    "row_number": idx,
                    "raw_payload": raw,
                    "error_code": "MISSING_SKU",
                    "error_message": "sku_code is required",
                }
            )
            continue

        try:
            sale_date, d_fixed = parse_messy_date(_get(raw, "sale_date"), date_order=date_order)
            row_fixed = row_fixed or d_fixed
            if sale_date is None:
                raise ValueError("sale_date is required")
        except Exception as exc:
            quarantine_rows.append(
                {
                    "row_number": idx,
                    "raw_payload": raw,
                    "error_code": "INVALID_DATE",
                    "error_message": str(exc),
                }
            )
            continue

        try:
            qty_val, q_fixed = parse_messy_number(_get(raw, "quantity_sold"), decimal_mode)
            rev_val, r_fixed = parse_messy_number(_get(raw, "revenue"), decimal_mode)
            end_stk_val, s_fixed = parse_messy_number(_get(raw, "end_stock"), decimal_mode)
            is_promo = parse_messy_bool(_get(raw, "is_promo"))
            row_fixed = row_fixed or q_fixed or r_fixed or s_fixed
        except Exception as exc:
            quarantine_rows.append(
                {
                    "row_number": idx,
                    "raw_payload": raw,
                    "error_code": "INVALID_VALUE",
                    "error_message": str(exc),
                }
            )
            continue

        if qty_val is None:
            quarantine_rows.append(
                {
                    "row_number": idx,
                    "raw_payload": raw,
                    "error_code": "MISSING_QUANTITY",
                    "error_message": "quantity_sold is required",
                }
            )
            continue

        qty_int = int(round(qty_val))
        if qty_int < 0:
            if negative_qty_policy == "EXCLUDE":
                negative_adjusted_rows += 1
                continue
            if negative_qty_policy == "CLAMP_ZERO":
                qty_int = 0
                rev_val = 0.0 if rev_val is not None and rev_val < 0 else rev_val
                negative_adjusted_rows += 1
                row_fixed = True

        end_stock = max(0, int(round(end_stk_val))) if end_stk_val is not None else None
        if row_fixed:
            auto_fixed_rows += 1

        parsed_sales.append(
            {
                "sku_code": sku,
                "sale_date": sale_date,
                "quantity_sold": qty_int,
                "revenue": round(float(rev_val), 2) if rev_val is not None else None,
                "is_promo": is_promo,
                "end_stock": end_stock,
            }
        )

    if aggregate_daily:
        grouped: dict[tuple[str, dt.date], dict[str, Any]] = defaultdict(
            lambda: {
                "quantity_sold": 0,
                "revenue": 0.0,
                "has_revenue": False,
                "is_promo": False,
                "end_stock": None,
            }
        )
        for item in parsed_sales:
            key = (item["sku_code"], item["sale_date"])
            bucket = grouped[key]
            bucket["quantity_sold"] += item["quantity_sold"]
            if item["revenue"] is not None:
                bucket["revenue"] += item["revenue"]
                bucket["has_revenue"] = True
            bucket["is_promo"] = bucket["is_promo"] or item["is_promo"]
            if item["end_stock"] is not None:
                bucket["end_stock"] = item["end_stock"]

        clean_rows: list[dict[str, Any]] = []
        for (sku, sdate), bucket in sorted(grouped.items()):
            qty_final = bucket["quantity_sold"]
            if qty_final < 0:
                qty_final = 0
                negative_adjusted_rows += 1
            clean_rows.append(
                {
                    "sku_code": sku,
                    "sale_date": sdate.isoformat(),
                    "quantity_sold": qty_final,
                    "revenue": round(max(0.0, bucket["revenue"]), 2) if bucket["has_revenue"] else None,
                    "is_promo": bucket["is_promo"],
                    "end_stock": bucket["end_stock"],
                }
            )
    else:
        clean_rows = [
            {
                **item,
                "sale_date": item["sale_date"].isoformat(),
                "quantity_sold": max(0, item["quantity_sold"]),
            }
            for item in parsed_sales
        ]

    return {
        "clean_rows": clean_rows,
        "quarantine_rows": quarantine_rows,
        "summary": {
            "total_rows": len(rows),
            "clean_rows": len(clean_rows),
            "skipped_status_rows": skipped_status_rows,
            "auto_fixed_rows": auto_fixed_rows,
            "aggregated_from_rows": len(parsed_sales),
            "negative_adjusted_rows": negative_adjusted_rows,
            "quarantined_rows": len(quarantine_rows),
        },
    }
