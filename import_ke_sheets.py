"""Unggah data bersih ke Google Sheets (tab 'Pelanggan').

Pakai:  python import_ke_sheets.py cust.xls <SHEET_ID> kunci.json
"""
import sys
import gspread
from crm_data import baca_mentah, bersihkan

src, sheet_id, kunci = sys.argv[1], sys.argv[2], sys.argv[3]
df = bersihkan(baca_mentah(src))

sh = gspread.service_account(filename=kunci).open_by_key(sheet_id)
try:
    ws = sh.worksheet("Pelanggan")
    ws.clear()
except gspread.WorksheetNotFound:
    ws = sh.add_worksheet("Pelanggan", rows=len(df) + 10, cols=len(df.columns))

# RAW agar kode seperti 0000010117 tetap teks (nol di depan tidak hilang)
ws.update(range_name="A1", values=[df.columns.tolist()] + df.values.tolist(),
          value_input_option="RAW")
print(f"{len(df)} baris diunggah ke tab 'Pelanggan'")
