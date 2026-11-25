"""Unggah otomatis berkas DBF dari komputer sistem internal LANGSUNG ke database CRM (Supabase/PostgreSQL), tanpa Google Drive.

Dijalankan terjadwal tiap jam 08.00-20.00 oleh Windows Task Scheduler (jadwalkan_unggah.bat, senyap lewat jalan_senyap.vbs).
Sumber (tiap 'lokasi' di unggah_config.json, format sama seperti versi Drive):
  - folder bulan (202609, 202610, ...) = hasil tutup bulan; folder bulan terakhir ikut dibaca ('folder_bulan_terakhir');
  - berkas yang sedang berjalan di folder induk = data bulan aktif ('berkas_langsung').
Tiap jalan: berkas disalin dulu ke folder sementara (aman bila dipakai sistem), hanya yang isinya berubah (MD5, dicatat di
unggah_state.json) yang dibaca, lalu disimpan ke database dengan aturan yang sama seperti menu Impor di aplikasi:
  surat jalan = upsert berdasar no_do (tautan PO tidak disentuh); kwitansi/pembayaran/dll = baris sama diperbarui, baru ditambahkan.
Hasil dicatat di unggah_log.txt dan di tabel crm._unggah_log (dibaca aplikasi untuk 'terakhir sinkron')."""
import hashlib
import json
import os
import shutil
import socket
import sys
import tempfile
import time
from datetime import date, datetime

FOLDER_SKRIP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, FOLDER_SKRIP)

NAMA_DEFAULT = ["dbt002.dbf", "dbt002_mhn.dbf", "dbt003.dbf", "dbt004.dbf", "dbt005.dbf", "dbm001.dbf", "tb_po.dbf", "tb_do.dbf"]
BERKAS_STATE = os.path.join(FOLDER_SKRIP, "unggah_state.json")
VERSI_SKEMA = "6"   # 6 = tb_po/tb_do masuk daftar berkas; 5 = berkas PO (tb_po) dan SPM (tb_do), kolom id_do di surat jalan; 4 = LimitCus menyimpan u_muka; 3 = kcus_jti (penulisan menurut nama kolom)
BULAN_TERAKHIR = 3   # isi tabel yang diunggah dibatasi ke bulan ini + 2 bulan sebelumnya; ubah lewat "bulan_terakhir" di unggah_config.json (0 = semua)
BERKAS_KUNCI = os.path.join(FOLDER_SKRIP, "unggah_lock.txt")


def ambil_kunci(batas_menit=30):
    """Kunci agar dua unggahan tidak jalan bersamaan (penyebab surat jalan dobel). True bila boleh lanjut.
    Kunci basi (> batas_menit, proses lama mati tanpa bersih-bersih) dibuang."""
    try:
        if os.path.exists(BERKAS_KUNCI) and time.time() - os.path.getmtime(BERKAS_KUNCI) > batas_menit * 60:
            os.remove(BERKAS_KUNCI)
        fd = os.open(BERKAS_KUNCI, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w") as f:
            f.write(f"{os.getpid()} {datetime.now():%Y-%m-%d %H:%M:%S}")
        return True
    except FileExistsError:
        return False
    except OSError:
        return True   # sistem berkas bermasalah: jangan sampai menghalangi unggahan


def lepas_kunci():
    try:
        os.remove(BERKAS_KUNCI)
    except OSError:
        pass


def catat(pesan, berkas_log=None):
    baris = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {pesan}"
    try:
        print(baris, flush=True)
    except Exception:   # noqa: BLE001  (tanpa konsol saat jalan senyap)
        pass
    try:
        with open(berkas_log or os.path.join(FOLDER_SKRIP, "unggah_log.txt"), "a", encoding="utf-8") as f:
            f.write(baris + "\n")
    except OSError:
        pass


def md5_berkas(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for bagian in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(bagian)
    return h.hexdigest()


def folder_bulan_lokal(induk):
    if not os.path.isdir(induk):
        return []
    return sorted(n for n in os.listdir(induk) if len(n) == 6 and n.isdigit() and n[:2] == "20" and 1 <= int(n[4:]) <= 12
                  and os.path.isdir(os.path.join(induk, n)))


def bulan_berikutnya(bulan):
    t, b = int(bulan[:4]), int(bulan[4:])
    return f"{t + (b == 12):04d}{(b % 12) + 1:02d}"


def bulan_data(path_dbf, hari, kolom="tgl_do"):
    try:
        from dbf import baca_dbf
        with open(path_dbf, "rb") as f:
            baris, _ = baca_dbf(f.read(), kolom=[kolom])
        tgl = [b[kolom] for b in baris if isinstance(b.get(kolom), date)]
        if tgl:
            t = max(tgl)
            return f"{t.year:04d}{t.month:02d}"
    except Exception:   # noqa: BLE001
        pass
    return f"{hari.year:04d}{hari.month:02d}"


def tambah_po_spm(daftar):
    """Lokasi keuangan (ada dbm001.dbf) juga membaca tb_po dan tb_do, walau config lama belum mencantumkannya."""
    daftar = list(daftar)
    if "dbm001.dbf" in [n.lower() for n in daftar]:
        for n in ("tb_po.dbf", "tb_do.dbf"):
            if n not in [x.lower() for x in daftar]:
                daftar.append(n)
    return daftar


def cari_berkas_lokal(folder, nama_dicari):
    ada = {}
    if not os.path.isdir(folder):
        return ada
    cari = {n.lower() for n in nama_dicari}
    for n in os.listdir(folder):
        if n.lower() in cari and os.path.isfile(os.path.join(folder, n)):
            ada[n.lower()] = os.path.join(folder, n)
    return ada


def baca_state():
    try:
        with open(BERKAS_STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def simpan_state(state):
    tmp = BERKAS_STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    os.replace(tmp, BERKAS_STATE)


def daftar_lokasi(config):
    if config.get("lokasi"):
        return config["lokasi"]
    return [{"nama": "utama", "folder_induk": config["folder_induk"], "berkas_langsung": config.get("berkas_langsung") or ["dbt002.dbf"],
             "berkas_bulanan": tambah_po_spm(config.get("berkas_bulanan") or NAMA_DEFAULT)}]


def rencana(lok, config, hari):
    """Daftar (bulan, folder_lokal, [nama berkas]) yang harus dibaca untuk satu lokasi."""
    induk = lok["folder_induk"]
    if not os.path.isdir(induk):
        raise OSError(f"folder tidak bisa dibuka: {induk}")
    bulan_ada = folder_bulan_lokal(induk)
    hasil = []
    for bulan in bulan_ada[-int(config.get("folder_bulan_terakhir", 1)):]:
        hasil.append((bulan, os.path.join(induk, bulan), tambah_po_spm(lok.get("berkas_bulanan") or NAMA_DEFAULT)))
    langsung = tambah_po_spm(lok.get("berkas_langsung") or [])
    if langsung:
        acuan = lok.get("bulan_dari") or {"berkas": "dbt002.dbf", "kolom": "tgl_do"}
        acuan_berkas = acuan.get("berkas", "dbt002.dbf")
        p_acuan = cari_berkas_lokal(induk, [acuan_berkas]).get(acuan_berkas.lower())
        if acuan.get("mode") == "setelah_folder_terakhir" and bulan_ada:
            bulan_l = bulan_berikutnya(bulan_ada[-1])
        else:
            bulan_l = bulan_data(p_acuan, hari, acuan.get("kolom", "tgl_do")) if p_acuan else f"{hari.year:04d}{hari.month:02d}"
        if bulan_l in bulan_ada:
            catat(f"[{lok.get('nama', induk)}] berkas berjalan: bulan {bulan_l} sudah punya folder tutup bulan, memakai salinan itu")
        else:
            hasil.append((bulan_l, induk, langsung))
    return hasil


def buka_db(config):
    from pgsheet import PgSheet, bersihkan_dsn
    return PgSheet(bersihkan_dsn(config["database_url"]), schema=config.get("schema", "crm"))


def tulis_log(config, komputer, lokasi, status, pesan):
    """Satu baris ke crm._unggah_log (tabel dibuat admin lewat buat_akun_unggah.sql); gagal menulis log tidak menggagalkan unggahan."""
    try:
        import psycopg2
        from pgsheet import bersihkan_dsn
        con = psycopg2.connect(bersihkan_dsn(config["database_url"]), connect_timeout=15)
        try:
            with con, con.cursor() as cur:
                cur.execute(f"INSERT INTO {config.get('schema', 'crm')}._unggah_log (komputer, lokasi, status, pesan) VALUES (%s, %s, %s, %s)",
                            (komputer, lokasi, status, str(pesan)[:1000]))
        finally:
            con.close()
    except Exception as e:   # noqa: BLE001
        catat(f"(log ke database gagal: {type(e).__name__}: {e})")


def simpan_ke_db(sh, paket, unit="JTC", produk="CURAH"):
    """paket {jenis: recs} -> database, ke tab milik `unit` dan `produk` (JTC/CURAH = tab lama tanpa akhiran).
    Mengembalikan ({jenis: ringkasan}, {jenis: galat})."""
    from penagihan import gabung_isi, ws_tabel
    from suratjalan import impor as impor_sj, ws_suratjalan
    ok, galat = {}, {}
    for jenis, recs in paket.items():
        if not recs:
            continue
        try:
            if jenis == "SuratJalan":
                b, u, s = impor_sj(ws_suratjalan(sh, unit, produk), recs)
                ok[jenis] = f"surat jalan {b} baru, {u} diperbarui"
            else:
                b, u, s, t = gabung_isi(ws_tabel(sh, jenis, unit, produk), jenis, recs)
                ok[jenis] = f"{jenis}: {b} baru, {u} diperbarui"
        except Exception as e:   # noqa: BLE001
            galat[jenis] = f"{type(e).__name__}: {e}"
    return ok, galat


def jalankan(config, hari=None, sh=None):
    from impor_dbf import baca_berkas, gabung_folder, saring_bulan_terakhir
    from penagihan import TAHUN_AWAL
    from unit import produk_dari, unit_dari
    hari = hari or date.today()
    komputer = config.get("nama_komputer") or socket.gethostname()
    state = baca_state()
    ringkas, gagal, total_berkas = [], [], 0
    with tempfile.TemporaryDirectory() as tmp:
        for lok in daftar_lokasi(config):
            nama = lok.get("nama", lok["folder_induk"])
            unit, produk = unit_dari(lok.get("unit")), produk_dari(lok.get("produk"))   # tanpa isian = JTC / CURAH (tab lama)
            jenis_lok = str(lok.get("jenis") or "").lower()   # 'keuangan' | 'surat_jalan' | kosong = semua
            try:
                tugas = rencana(lok, config, hari)
            except Exception as e:   # noqa: BLE001
                gagal.append(nama)
                catat(f"[{nama}] GAGAL: {type(e).__name__}: {e}")
                continue
            hasil_baca, kunci_berkas = [], []   # kunci_berkas: (jenis, kunci_state, md5)
            for bulan, folder, daftar in tugas:
                ada = cari_berkas_lokal(folder, daftar)
                if not ada:
                    catat(f"[{nama}] {bulan}: tidak ada berkas DBF di {folder}")
                    continue
                for kunci, path in sorted(ada.items()):
                    salinan = os.path.join(tmp, f"{bulan}_{kunci}")
                    try:
                        shutil.copy2(path, salinan)
                        md5 = md5_berkas(salinan)
                        kst = f"{nama}|{bulan}|{kunci}"
                        md5 = f"{md5}:{VERSI_SKEMA}"   # ganti VERSI_SKEMA bila kolom yang disimpan bertambah: semua berkas dibaca ulang sekali
                        if state.get(kst) == md5:
                            continue
                        with open(salinan, "rb") as f:
                            raw = f.read()
                        jenis, recs, jml, lewat = baca_berkas(raw, TAHUN_AWAL, bulan)
                        if (jenis_lok == "surat_jalan" and jenis != "SuratJalan") or (jenis_lok == "keuangan" and jenis == "SuratJalan"):
                            continue   # berkas bukan jenis yang diminta untuk lokasi ini
                        hasil_baca.append((bulan, kunci, jenis, recs))
                        kunci_berkas.append((jenis, kst, md5))
                        catat(f"[{nama}] {bulan}/{kunci}: terbaca {jenis} {len(recs)} baris (dilewati {lewat})")
                    except Exception as e:   # noqa: BLE001
                        gagal.append(f"{nama}/{bulan}/{kunci}")
                        catat(f"[{nama}] {bulan}/{kunci}: GAGAL dibaca: {type(e).__name__}: {e}")
                    finally:
                        if os.path.exists(salinan):
                            os.remove(salinan)
            if not hasil_baca:
                catat(f"[{nama}] tidak ada berkas yang berubah")
                continue
            paket = gabung_folder(sorted(hasil_baca, key=lambda x: (x[0], x[1])))
            n_bulan = int(config.get("bulan_terakhir", BULAN_TERAKHIR) or 0)   # 0 = tanpa batas
            paket, dibuang = saring_bulan_terakhir(paket, hari, n_bulan)
            if dibuang:
                catat(f"[{nama}] hanya {n_bulan} bulan terakhir diunggah ({dibuang} baris lebih lama dilewati; data lama di database tetap)")
            try:
                sh = sh or buka_db(config)
                ok, galat = simpan_ke_db(sh, paket, unit, produk)
            except Exception as e:   # noqa: BLE001
                gagal.append(nama)
                catat(f"[{nama}] GAGAL menyimpan ke database: {type(e).__name__}: {e}")
                continue
            for jenis, msg in ok.items():
                catat(f"[{nama}] {msg}")
                ringkas.append(f"[{nama}] {msg}")
            for jenis, msg in galat.items():
                gagal.append(f"{nama}/{jenis}")
                catat(f"[{nama}] {jenis}: GAGAL disimpan: {msg}")
            for jenis, kst, md5 in kunci_berkas:
                if jenis not in galat:
                    state[kst] = md5   # hanya yang sukses; yang gagal dicoba lagi jam berikutnya
                    total_berkas += 1
            simpan_state(state)
    status = "gagal" if gagal else ("ok" if ringkas else "tanpa_perubahan")
    pesan = "; ".join(ringkas) if ringkas else ("gagal: " + ", ".join(gagal) if gagal else "tidak ada berkas berubah")
    if gagal and ringkas:
        pesan += " | gagal: " + ", ".join(gagal)
    if config.get("database_url"):
        tulis_log(config, komputer, ", ".join(l.get("nama", "") for l in daftar_lokasi(config)), status, pesan)
    if gagal:
        raise RuntimeError("ada yang gagal: " + ", ".join(gagal))
    return total_berkas


if __name__ == "__main__":
    lokasi_config = sys.argv[1] if len(sys.argv) > 1 else os.path.join(FOLDER_SKRIP, "unggah_config.json")
    try:
        with open(lokasi_config, encoding="utf-8") as f:
            cfg = json.load(f)
        if not ambil_kunci():
            catat("dilewati: unggahan lain masih berjalan (unggah_lock.txt)")
            sys.exit(0)
        try:
            jalankan(cfg)
        finally:
            lepas_kunci()
    except Exception as e:   # noqa: BLE001
        catat(f"GAGAL: {type(e).__name__}: {e}")
        sys.exit(1)
