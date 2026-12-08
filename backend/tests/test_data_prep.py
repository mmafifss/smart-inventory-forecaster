"""[P9-TEST-01] Worst-case dirty data tests for backend/data_prep.py."""

from __future__ import annotations

import datetime as dt
import io

import openpyxl

from backend.data_prep import (
    clean_and_normalize_rows,
    parse_messy_date,
    parse_messy_number,
    read_tabular_bytes,
    suggest_column_mapping,
)


def test_parse_messy_numbers_and_dates():
    assert parse_messy_number("Rp 15.000,00")[0] == 15000.0
    assert parse_messy_number("$1,250.50")[0] == 1250.5
    assert parse_messy_number("10 pcs")[0] == 10.0
    assert parse_messy_number("(25)")[0] == -25.0
    assert parse_messy_number("N/A")[0] is None
    assert parse_messy_number("-")[0] is None

    assert parse_messy_date("02/01/2026", date_order="DMY")[0] == dt.date(2026, 1, 2)
    assert parse_messy_date("12 Mei 2026")[0] == dt.date(2026, 5, 12)
    assert parse_messy_date("46054")[0] == dt.date(2026, 2, 1)


def test_semicolon_csv_with_preamble_footer_and_cp1252():
    raw_text = (
        "LAPORAN PENJUALAN HARIAN\n"
        "Periode: Desember 2026\n"
        "Kode Barang;Tanggal;Jml;Omzet;Status;Promo\n"
        " elc-001 ;01/12/2026;10 pcs;Rp 150.000,00;PAID;ya\n"
        "ELC-001;01/12/2026;-2;Rp -30.000,00;RETURN;tidak\n"
        "ELC-001;01/12/2026;5;Rp 75.000,00;CANCELLED;tidak\n"
        "ELC-002;01/12/2099;4;Rp 40.000;PAID;no\n"
        "ELC-003;02/12/2026;abc;Rp 10.000;PAID;no\n"
        "TOTAL;;17;Rp 235.000,00;;\n"
    )
    inspected = read_tabular_bytes(raw_text.encode("cp1252"), "pos_export.csv")
    assert inspected["delimiter"] == ";"
    assert inspected["detected_header_row"] == 2
    assert inspected["stripped_footer_rows"] == 1
    assert inspected["total_raw_rows"] == 5

    mapping = suggest_column_mapping(inspected["headers"], "daily_sales")
    assert mapping["sku_code"] == "Kode Barang"
    assert mapping["sale_date"] == "Tanggal"
    assert mapping["quantity_sold"] == "Jml"

    result = clean_and_normalize_rows(inspected["rows"], "daily_sales", mapping)
    assert result["summary"]["skipped_status_rows"] == 1
    assert result["summary"]["quarantined_rows"] == 2
    assert len(result["clean_rows"]) == 1
    row0 = result["clean_rows"][0]
    assert row0["sku_code"] == "ELC-001"
    assert row0["sale_date"] == "2026-12-01"
    assert row0["quantity_sold"] == 8  # 10 - 2 net-off; CANCELLED skipped
    assert row0["revenue"] == 120000.0
    assert row0["is_promo"] is True

    err_codes = {q["error_code"] for q in result["quarantine_rows"]}
    assert err_codes == {"INVALID_DATE", "INVALID_VALUE"}


def test_multisheet_xlsx_ingestion_and_products_cleaning():
    wb = openpyxl.Workbook()
    ws0 = wb.active
    ws0.title = "Cover"
    ws0.append(["Company Export"])
    ws1 = wb.create_sheet("MasterBarang")
    ws1.append(["Export Master Produk"])
    ws1.append(["SKU", "Nama Barang", "Kategori", "HPP", "Harga Jual", "Stok"])
    ws1.append([" fmc-77 ", "Susu Oat 1L", "", "Rp 18.500", "Rp 29.000", "45 pcs"])
    ws1.append(["", "Tanpa SKU", "FMCG", "1000", "2000", "5"])
    ws1.append(["GRAND TOTAL", "", "", "", "", "50"])

    buf = io.BytesIO()
    wb.save(buf)

    inspected = read_tabular_bytes(buf.getvalue(), "master.xlsx", sheet_name="MasterBarang")
    assert inspected["file_type"] == "xlsx"
    assert inspected["sheets"] == ["Cover", "MasterBarang"]
    assert inspected["selected_sheet"] == "MasterBarang"
    assert inspected["stripped_footer_rows"] == 1

    mapping = suggest_column_mapping(inspected["headers"], "products")
    res = clean_and_normalize_rows(inspected["rows"], "products", mapping)
    assert len(res["clean_rows"]) == 1
    assert res["clean_rows"][0]["sku_code"] == "FMC-77"
    assert res["clean_rows"][0]["category"] == "Uncategorized"
    assert res["clean_rows"][0]["unit_cost"] == 18500.0
    assert res["clean_rows"][0]["current_stock"] == 45
    assert len(res["quarantine_rows"]) == 1
    assert res["quarantine_rows"][0]["error_code"] == "MISSING_SKU"
