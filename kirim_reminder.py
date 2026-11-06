"""Kirim pengingat tugas lewat WhatsApp (Fonnte). Dijalankan terjadwal oleh GitHub Actions.

Variabel lingkungan: FONNTE_TOKEN, SHEET_ID, GCP_SERVICE_ACCOUNT (isi file kunci JSON), APP_URL (opsional).
Pakai:  python kirim_reminder.py          kirim sungguhan
        python kirim_reminder.py --uji    tampilkan pesan saja, tanpa mengirim
        python kirim_reminder.py --paksa  kirim ulang walau hari ini sudah terkirim
"""
import argparse
import json
import os
import sys
import time

import gspread
from tugas import hari_ini, sekarang
from wa import kirim_fonnte, pilih_tugas, samarkan, susun_pesan

KOLOM_LOG = ["tanggal", "username", "jumlah_tugas", "status", "keterangan", "waktu"]


def _log_ws(sh):
    try:
        return sh.worksheet("LogReminder")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("LogReminder", rows=1000, cols=len(KOLOM_LOG))
        ws.update(range_name="A1", values=[KOLOM_LOG], value_input_option="RAW")
        return ws


def jalankan(sh, kirim, hari, url="", uji=False, paksa=False, jeda=2.0, cetak=print):
    """Mengembalikan {'terkirim': n, 'gagal': n, 'dilewati': n}."""
    pengguna = sh.worksheet("Pengguna").get_all_records(numericise_ignore=["all"])
    tugas = sh.worksheet("Tugas").get_all_records(numericise_ignore=["all"])
    log = _log_ws(sh)
    sudah = {(str(r["tanggal"]), str(r["username"])) for r in log.get_all_records(numericise_ignore=["all"])
             if str(r["status"]) == "terkirim"}
    hasil = {"terkirim": 0, "gagal": 0, "dilewati": 0}
    penerima = [u for u in pengguna if str(u.get("aktif", "")).strip().lower() == "ya"
                and str(u.get("no_wa", "")).strip()]
    if not penerima:
        cetak("Belum ada pengguna aktif dengan nomor WhatsApp. Tidak ada yang dikirim.")
    for u in penerima:
        nama, username, nomor = (str(u.get("nama", "")) or str(u["username"])), str(u["username"]), str(u["no_wa"]).strip()
        kelompok = pilih_tugas(tugas, username, hari)
        jumlah = sum(len(v) for v in kelompok.values())
        if not jumlah:
            hasil["dilewati"] += 1
            continue
        if not paksa and (hari.isoformat(), username) in sudah:
            cetak(f"{username}: sudah dikirim hari ini, dilewati.")
            hasil["dilewati"] += 1
            continue
        pesan = susun_pesan(nama, kelompok, hari, url)
        if uji:
            cetak(f"--- [UJI] untuk {username} ({samarkan(nomor)}), {jumlah} tugas ---\n{pesan}\n")
            hasil["dilewati"] += 1
            continue
        ok, ket = kirim(nomor, pesan)
        log.append_row([hari.isoformat(), username, jumlah, "terkirim" if ok else "gagal", ket,
                        sekarang().isoformat(timespec="seconds")], value_input_option="RAW")
        cetak(f"{username} ({samarkan(nomor)}): {'terkirim' if ok else 'GAGAL - ' + ket} ({jumlah} tugas)")
        hasil["terkirim" if ok else "gagal"] += 1
        time.sleep(jeda)
    return hasil


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--uji", action="store_true")
    p.add_argument("--paksa", action="store_true")
    a = p.parse_args()
    token = os.environ.get("FONNTE_TOKEN", "")
    if not token and not a.uji:
        sys.exit("FONNTE_TOKEN belum diisi (GitHub > Settings > Secrets and variables > Actions).")
    if os.environ.get("DATABASE_URL"):
        from pgsheet import PgSheet
        sh = PgSheet(os.environ["DATABASE_URL"])
    else:
        gc = gspread.service_account_from_dict(json.loads(os.environ["GCP_SERVICE_ACCOUNT"]))
        sh = gc.open_by_key(os.environ["SHEET_ID"])
    hasil = jalankan(sh, lambda nomor, pesan: kirim_fonnte(token, nomor, pesan), hari_ini(),
                     os.environ.get("APP_URL", ""), a.uji, a.paksa)
    print(f"Selesai: {hasil['terkirim']} terkirim, {hasil['gagal']} gagal, {hasil['dilewati']} dilewati.")
    if hasil["gagal"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
