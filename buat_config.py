"""Membuat unggah_config.json untuk satu PC dari daftar sumber (sumber.SUMBER).
  python buat_config.py keuangan     (PC keuangan: semua folder piutang + surat jalan Emulsi/Latex di \\\\serverjaya)
  python buat_config.py sj_cirebon   (PC surat jalan JTI Cirebon)
  python buat_config.py sj_gbu       (PC surat jalan GBU Cirebon)
  python buat_config.py sj_cilacap   (PC surat jalan JTI Cilacap)
Alamat database dibaca dari config lama:  --dari "C:\\unggah_dbf\\unggah_config.json"
atau diketik sendiri saat diminta (tidak ditampilkan di layar). Hasil: unggah_config.json di folder ini."""
import getpass
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sumber import SUMBER  # noqa: E402
from unit import NAMA_PRODUK, NAMA_UNIT  # noqa: E402

KEUANGAN_BERKAS = ["dbt002.dbf", "dbt003.dbf", "dbt004.dbf", "dbt005.dbf", "dbm001.dbf", "tb_po.dbf", "tb_do.dbf"]
# Surat jalan Emulsi Solution sementara tidak diunggah: arsipnya sama persis dengan Curah Emulsi.
LEWATI = {("JTE", "EMUL_SOLUTION", "surat_jalan")}

PROFIL = {
    "keuangan": ("KEUANGAN", lambda u, p, j, path: path.startswith("\\\\serverjaya")),
    "sj_cirebon": ("SURAT JALAN JTI CIREBON", lambda u, p, j, path: path.startswith("D:\\PROGRAM\\stok") and j == "surat_jalan"),
    "sj_gbu": ("SURAT JALAN GBU CIREBON", lambda u, p, j, path: u == "GBU" and j == "surat_jalan"),
    "sj_cilacap": ("SURAT JALAN JTI CILACAP", lambda u, p, j, path: u == "JTC" and j == "surat_jalan"),
}


def lokasi_dari(unit, produk, jenis, path):
    nama = f"{NAMA_UNIT[unit]} {NAMA_PRODUK[produk]} ({'keuangan' if jenis == 'keuangan' else 'surat jalan'})"
    berkas = KEUANGAN_BERKAS if jenis == "keuangan" else ["dbt002.dbf"]
    return {"nama": nama, "unit": unit, "produk": produk, "jenis": jenis, "folder_induk": path,
            "berkas_langsung": berkas, "berkas_bulanan": berkas, "ganti_nama": {},
            "bulan_dari": {"berkas": "dbt002.dbf", "kolom": "tgl_do"}}


def susun(profil, database_url, nama_pc=None):
    label, cocok = PROFIL[profil]
    lokasi = [lokasi_dari(u, p, j, path) for (u, p, j, path) in SUMBER if cocok(u, p, j, path) and (u, p, j) not in LEWATI]
    return {"database_url": database_url, "schema": "crm", "nama_komputer": nama_pc or f"{label} ({os.environ.get('COMPUTERNAME', 'pc')})",
            "lokasi": lokasi, "folder_bulan_terakhir": 1}


def main(argv):
    if not argv or argv[0] not in PROFIL:
        sys.exit(__doc__)
    url = ""
    if "--dari" in argv:
        with open(argv[argv.index("--dari") + 1], encoding="utf-8") as f:
            url = json.load(f)["database_url"]
    else:
        url = getpass.getpass("Alamat database (tidak tampil saat diketik/ditempel): ").strip()
    cfg = susun(argv[0], url)
    tujuan = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unggah_config.json")
    if os.path.exists(tujuan):
        os.replace(tujuan, tujuan + ".lama")
        print("Config lama disimpan sebagai unggah_config.json.lama")
    with open(tujuan, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print(f"Dibuat {tujuan}: {len(cfg['lokasi'])} lokasi")
    for l in cfg["lokasi"]:
        print("  -", l["nama"], "<-", l["folder_induk"])


if __name__ == "__main__":
    main(sys.argv[1:])
