"""Migrasi: tabel per unit/produk (SuratJalan_JTI, Kwitansi_JTE_COLDMIX, ...) -> SATU tabel per jenis data untuk semua unit
(SuratJalan, Permohonan, Kwitansi, Pembayaran, TandaTerima, LimitCus), dengan kolom 'unit' dan 'produk'.
  python gabungkan_tabel.py             -> hanya menampilkan rencana (tidak mengubah apa pun)
  python gabungkan_tabel.py --jalankan  -> mengerjakan
Yang dikerjakan per jenis: (1) tabel utama diberi kolom unit/produk, baris lama diisi JTC / CURAH; (2) baris tiap tabel per unit/produk
disalin ke tabel utama dengan unit/produk-nya; (3) tabel lama TIDAK dihapus, hanya dinamai ulang '_arsip_<nama>' (hapus sendiri
setelah yakin). Aman diulang: tabel yang sudah diarsipkan tidak diproses lagi.
Jalankan di PC yang punya unggah_config.json (alamat database dibaca dari sana). Matikan jadwal uploader sebentar selama migrasi."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from unit import NAMA_PRODUK, NAMA_UNIT  # noqa: E402

JENIS = ["SuratJalan", "Permohonan", "Kwitansi", "Pembayaran", "TandaTerima", "LimitCus"]


def kenali_tab(judul, jenis):
    """'Kwitansi_JTE_CURAH_EMUL' -> ('JTE', 'CURAH_EMUL'); 'SuratJalan_JTI' -> ('JTI', 'CURAH'); bukan tab per unit -> None."""
    m = re.fullmatch(re.escape(jenis) + r"_([A-Z0-9]+)(?:_([A-Z0-9_]+))?", judul)
    if not m:
        return None
    unit, produk = m.group(1), m.group(2) or "CURAH"
    return (unit, produk) if unit in NAMA_UNIT and produk in NAMA_PRODUK else None


def main(argv):
    from psycopg2 import sql
    from pgsheet import PgSheet, PgWorksheet, bersihkan_dsn
    from penagihan import ws_tabel
    from suratjalan import pastikan_unik, ws_suratjalan
    jalan = "--jalankan" in argv
    cfg_path = next((a for a in argv if a.endswith(".json")), os.path.join(os.path.dirname(os.path.abspath(__file__)), "unggah_config.json"))
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    sh = PgSheet(bersihkan_dsn(cfg["database_url"]), schema=cfg.get("schema", "crm"))
    print("MODE:", "JALANKAN (mengubah database)" if jalan else "RENCANA saja (tidak mengubah apa pun)")
    for jenis in JENIS:
        with sh._tx() as cur:
            cur.execute(sql.SQL("SELECT tabel, judul FROM {} ORDER BY judul").format(sh._t("_tab")))
            semua = cur.fetchall()
        lama = [(t, j, kenali_tab(j, jenis)) for t, j in semua]
        lama = [(t, j, k) for t, j, k in lama if k]
        utama = next((t for t, j in semua if j == jenis), None)
        print(f"\n== {jenis}: tabel utama {'ada' if utama else 'BELUM ada'}; tabel per unit/produk: {len(lama)}")
        for t, j, (u, p) in lama:
            with sh._tx() as cur:
                cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sh._t(t)))
                n = cur.fetchone()[0]
            print(f"   {j}: {n} baris -> unit {u}, produk {p}")
        if not jalan:
            continue
        ws = ws_suratjalan(sh, "JTC", "CURAH") if jenis == "SuratJalan" else ws_tabel(sh, jenis, "JTC", "CURAH")
        utama = ws.tabel
        with sh._tx() as cur:
            sh._kotor = True
            kb = {h: (k, tp) for h, k, tp in ws._kolom(cur)}
            for h, nilai in (("unit", "JTC"), ("produk", "CURAH")):
                c = sql.Identifier(kb[h][0])
                cur.execute(sql.SQL("UPDATE {} SET {} = %s WHERE {} IS NULL OR btrim({}) = ''").format(sh._t(utama), c, c, c), (nilai,))
                print(f"   baris lama diberi {h} = {nilai}: {cur.rowcount}")
        if jenis == "SuratJalan":
            pastikan_unik(ws)   # buang indeks lama (hanya no_do) yang akan bentrok antar unit
        for t, j, (u, p) in lama:
            with sh._tx() as cur:
                sh._kotor = True
                ks = {h: (k, tp) for h, k, tp in PgWorksheet(sh, t, j)._kolom(cur)}
                kb = {h: (k, tp) for h, k, tp in ws._kolom(cur)}
                umum = [h for h in ks if h.strip() and h in kb and h not in ("unit", "produk")]
                dst, src = [], []
                for h in umum:
                    (ck, tk), (cb, tb) = ks[h], kb[h]
                    if tk != tb and tb == "numeric":
                        ws._jadikan_teks(cur, cb)
                        tb = "text"
                    dst.append(sql.Identifier(cb))
                    src.append(sql.SQL("trim_scale({})::text").format(sql.Identifier(ck)) if (tk == "numeric" and tb == "text") else sql.Identifier(ck))
                dst += [sql.Identifier(kb["unit"][0]), sql.Identifier(kb["produk"][0])]
                cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sh._t(t)))
                n_src = cur.fetchone()[0]
                cur.execute(sql.SQL("INSERT INTO {} ({}) SELECT {}, %s, %s FROM {} ORDER BY _baris").format(
                    sh._t(utama), sql.SQL(", ").join(dst), sql.SQL(", ").join(src), sh._t(t)), (u, p))
                assert cur.rowcount == n_src, f"jumlah salinan tidak sama untuk {j}: {cur.rowcount} <> {n_src}"
                cur.execute(sql.SQL("UPDATE {} SET judul = %s WHERE tabel = %s").format(sh._t("_tab")), ("_arsip_" + j, t))
                print(f"   disalin {n_src} baris dari {j}; tabel lama diarsipkan sebagai _arsip_{j}")
        sh._buang_cache()
        if jenis == "SuratJalan" and not pastikan_unik(ws):
            print("   PERINGATAN: ada nomor SJ ganda dalam satu unit+produk; indeks unik belum terpasang (rapikan dulu lewat aplikasi)")
        if ws.pastikan_indeks():
            print("   indeks (unit, produk, _baris) terpasang")
        with sh._tx() as cur:
            ku = {h: k for h, k, _ in ws._kolom(cur)}
            cur.execute(sql.SQL("SELECT {}, {}, count(*) FROM {} GROUP BY 1, 2 ORDER BY 1, 2").format(
                sql.Identifier(ku["unit"]), sql.Identifier(ku["produk"]), sh._t(utama)))
            print("   isi tabel utama sekarang:", ", ".join(f"{u}/{p}={n}" for u, p, n in cur.fetchall()))
    print("\nSelesai." if jalan else "\nUntuk mengerjakan: python gabungkan_tabel.py --jalankan")


if __name__ == "__main__":
    main(sys.argv[1:])
