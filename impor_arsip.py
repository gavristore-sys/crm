"""Impor awal data historis unit/produk lain dari arsip (.zip / .7z) ke database CRM.
Satu arsip = satu unit + satu produk + satu jenis (keuangan atau surat jalan), dikenali dari nama arsip, mis.
  'JTI Cirebon (BAG).zip'              -> unit JTI, produk BAG, keuangan
  'SJ JTI Emulsi (Drum Emulsi).7z'     -> unit JTE, produk DRUM_EMUL, surat jalan
Pemakaian (di komputer yang punya unggah_config.json berisi database_url, mis. cilacap2):
  python impor_arsip.py "C:\\temp\\data SJ Keuangan"              uji: baca arsip, tampilkan ringkasan, TIDAK menulis ke database
  python impor_arsip.py "C:\\temp\\data SJ Keuangan" --kirim      tulis ke database
  tambahan: --hanya "BAG"  (hanya arsip yang namanya memuat teks itu)   --tahun 2019  (data sebelum tahun ini dilewati)
Aturan sama dengan uploader: surat jalan = upsert per no_do; kwitansi/pembayaran/dll = baris sama diperbarui, baru ditambahkan;
master customer (limit) hanya dua folder bulan terakhir. Data tiap unit-produk disimpan di tab/tabel sendiri."""
import json
import os
import sys
import tempfile
import time

FOLDER_SKRIP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, FOLDER_SKRIP)


def ringkas_paket(jenis, recs):
    """Satu baris ringkasan isi untuk pemeriksaan sebelum dikirim."""
    if not recs:
        return f"{jenis}: 0 baris"
    if jenis == "SuratJalan":
        from suratjalan import kg_hitung
        tgl = sorted(r["tgl_do"][:10] for r in recs if r.get("tgl_do"))
        kg = sum(kg_hitung(r) for r in recs)
        return f"SuratJalan: {len(recs)} baris, tgl_do {tgl[0]}..{tgl[-1]}, total {kg / 1000:,.0f} ton"
    from penagihan import TABEL
    kol = TABEL[jenis]["tgl"]
    tgl = sorted(str(r.get(kol, ""))[:10] for r in recs if r.get(kol))
    ekstra = ""
    if jenis == "Kwitansi":
        ekstra = f", total nilai Rp {sum(float(r.get('nil_kwt') or 0) for r in recs):,.0f}"
    return f"{jenis}: {len(recs)} baris" + (f", {kol} {tgl[0]}..{tgl[-1]}" if tgl else "") + ekstra


def baca_arsip(path, jenis_sumber, tahun, cetak):
    """Arsip -> {jenis: recs} (sudah digabung antar folder bulan, folder terbaru menang)."""
    from impor_dbf import baca_berkas, gabung_folder, keluarkan_dbt
    with tempfile.TemporaryDirectory() as tmp:
        berkas = keluarkan_dbt(path, tmp)
        folder_limit = sorted({f for f, p in berkas if os.path.basename(p).lower() == "dbm001.dbf"})[-2:]
        hasil = []
        for folder, p in berkas:
            nama = os.path.basename(p).lower()
            if nama == "dbm001.dbf" and folder not in folder_limit:
                continue
            if jenis_sumber == "surat_jalan" and nama != "dbt002.dbf":
                continue
            try:
                with open(p, "rb") as f:
                    jenis, recs, _jml, _lewat = baca_berkas(f.read(), tahun, folder)
            except Exception as e:   # noqa: BLE001
                cetak(f"    {folder}/{nama}: dilewati ({type(e).__name__}: {e})")
                continue
            if (jenis_sumber == "surat_jalan") != (jenis == "SuratJalan"):
                continue   # surat jalan hanya dari arsip SJ, keuangan hanya dari arsip keuangan
            hasil.append((folder, nama, jenis, recs))
        return gabung_folder(sorted(hasil, key=lambda x: (x[0], x[1])))


def main(argv):
    folder = next((a for a in argv if not a.startswith("--")), None)
    if not folder or not os.path.isdir(folder):
        sys.exit("Pemakaian: python impor_arsip.py <folder arsip> [--kirim] [--hanya teks] [--tahun 2019]")
    kirim = "--kirim" in argv
    hanya = argv[argv.index("--hanya") + 1].lower() if "--hanya" in argv else ""
    from penagihan import TAHUN_AWAL
    tahun = int(argv[argv.index("--tahun") + 1]) if "--tahun" in argv else TAHUN_AWAL
    from sumber import kenali_arsip, nama_lengkap
    from unggah_dbf import buka_db, catat, simpan_ke_db
    arsip = sorted(n for n in os.listdir(folder) if n.lower().endswith((".zip", ".7z")) and hanya in n.lower())
    cetak = lambda t: catat(t, os.path.join(FOLDER_SKRIP, "impor_arsip_log.txt"))
    cetak(f"{'KIRIM' if kirim else 'UJI (tidak menulis ke database)'}: {len(arsip)} arsip di {folder}, data sejak tahun {tahun}")
    sh = None
    if kirim:
        cfg_path = os.path.join(FOLDER_SKRIP, "unggah_config.json")
        with open(cfg_path, encoding="utf-8") as f:
            sh = buka_db(json.load(f))
    gagal = 0
    for nama in arsip:
        try:
            unit, produk, jenis_sumber = kenali_arsip(nama)
        except ValueError as e:
            cetak(f"- {nama}: DILEWATI, {e}")
            gagal += 1
            continue
        t0 = time.time()
        cetak(f"- {nama}: {nama_lengkap(unit, produk)}, {'surat jalan' if jenis_sumber == 'surat_jalan' else 'keuangan'}")
        try:
            paket = baca_arsip(os.path.join(folder, nama), jenis_sumber, tahun, cetak)
        except Exception as e:   # noqa: BLE001
            cetak(f"    GAGAL membaca arsip: {type(e).__name__}: {e}")
            gagal += 1
            continue
        for jenis, recs in paket.items():
            cetak("    " + ringkas_paket(jenis, recs))
        if not paket:
            cetak("    tidak ada data yang cocok di arsip ini")
        if kirim and paket:
            ok, galat = simpan_ke_db(sh, paket, unit, produk)
            for msg in ok.values():
                cetak(f"    tersimpan -> {msg}")
            for j, msg in galat.items():
                cetak(f"    GAGAL menyimpan {j}: {msg}")
                gagal += 1
        cetak(f"    selesai dalam {time.time() - t0:.0f} dtk")
    cetak("SELESAI" + (f" dengan {gagal} masalah" if gagal else ""))
    return 1 if gagal else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
