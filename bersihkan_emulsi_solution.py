"""Hapus surat jalan di tab Emulsi Solution yang IDENTIK dengan Curah Emulsi (yang di Curah Emulsi tidak disentuh).
Pakai (di PC yang punya unggah_config.json):
  python bersihkan_emulsi_solution.py            -> hanya menghitung (uji), tidak menghapus
  python bersihkan_emulsi_solution.py --hapus    -> menghapus baris kembar di Emulsi Solution
Berlaku untuk tabel gabungan (kolom unit/produk); jalankan SETELAH gabungkan_tabel.py --jalankan.
Baris dianggap kembar bila no_do sama dan seluruh kolom data yang sama-sama ada juga sama."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ABAIKAN = {"_baris", "po_id", "id_po", "tautan_po", "unit", "produk"}


def baris_kembar(a_rows, b_rows):
    """Nomor baris (mulai 2) di b_rows yang kembar dengan baris di a_rows."""
    a = {str(r.get("no_do", "")).strip(): r for r in a_rows if str(r.get("no_do", "")).strip()}
    hasil = []
    for i, r in enumerate(b_rows, start=2):
        no = str(r.get("no_do", "")).strip()
        if no and no in a:
            kom = [k for k in r if k in a[no] and k not in ABAIKAN]
            if all(str(r[k]).strip() == str(a[no][k]).strip() for k in kom):
                hasil.append(i)
    return hasil


def main(argv):
    from pgsheet import PgSheet, bersihkan_dsn
    cfg_path = next((a for a in argv if a.endswith(".json")), os.path.join(os.path.dirname(os.path.abspath(__file__)), "unggah_config.json"))
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    sh = PgSheet(bersihkan_dsn(cfg["database_url"]), schema=cfg.get("schema", "crm"))
    from suratjalan import ws_suratjalan
    t_a, t_b = "SuratJalan JTE/CURAH_EMUL", "SuratJalan JTE/EMUL_SOLUTION"
    ws_a, ws_b = ws_suratjalan(sh, "JTE", "CURAH_EMUL"), ws_suratjalan(sh, "JTE", "EMUL_SOLUTION")
    a_rows, b_rows = ws_a.get_all_records(), ws_b.get_all_records()
    kembar = baris_kembar(a_rows, b_rows)
    print(f"{t_a}: {len(a_rows)} baris | {t_b}: {len(b_rows)} baris | kembar di {t_b}: {len(kembar)}")
    if "--hapus" not in argv:
        print("Uji saja. Tambahkan --hapus untuk menghapus baris kembar di", t_b)
        return
    for i in sorted(kembar, reverse=True):
        ws_b.delete_rows(i)
    print(f"Selesai: {len(kembar)} baris dihapus dari {t_b}. Sisa: {len(ws_b.get_all_records())} baris.")


if __name__ == "__main__":
    main(sys.argv[1:])
