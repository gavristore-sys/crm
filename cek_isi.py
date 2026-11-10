"""Diagnosa pengambilan isi artikel: domain apa saja yang gagal, dan cara mana yang berhasil.
Pakai: python cek_isi.py [kata-kunci-domain]"""
import os
import re
import sys
from urllib.parse import urlparse

import psycopg2

SKEMA = "pasar"
TANDA = "[isi belum berhasil diambil]"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0.0.0 Safari/537.36")
saring = (sys.argv[1] if len(sys.argv) > 1 else "").lower()

con = psycopg2.connect(os.environ["PASAR_DATABASE_URL"])
cur = con.cursor()
cur.execute(f"SELECT judul, tautan, sumber, topik, length(isi) FROM {SKEMA}.dokumen "
            f"WHERE jenis = 'berita' AND tanggal >= current_date - 21 AND isi LIKE %s ORDER BY tanggal DESC", ("%" + TANDA + "%",))
baris = cur.fetchall()
if saring:   # semua berita yang cocok kata kunci, bukan hanya yang gagal
    cur.execute(f"SELECT tanggal, judul, tautan, sumber, topik, length(isi), isi LIKE %s FROM {SKEMA}.dokumen "
                f"WHERE jenis = 'berita' AND (lower(tautan) LIKE %s OR lower(judul) LIKE %s OR lower(sumber) LIKE %s) "
                f"ORDER BY tanggal DESC LIMIT 15", ("%" + TANDA + "%", f"%{saring}%", f"%{saring}%", f"%{saring}%"))
    print(f"\n== berita yang cocok '{saring}' (semua, 15 terbaru):")
    for tg, j, t, sm, tp, n, gagal in cur.fetchall():
        print(f"   {tg} | isi={n:5d} {'GAGAL' if gagal else '     '} | topik={tp} | sumber={sm}\n        {j[:95]}\n        {t[:120]}")
hitung = {}
for _j, t, _s, _tp, _n in baris:
    hitung[urlparse(t).netloc.replace("www.", "")] = hitung.get(urlparse(t).netloc.replace("www.", ""), 0) + 1
print("== domain gagal (21 hari):")
for d, n in sorted(hitung.items(), key=lambda x: -x[1]):
    print(f"   {n:3d}  {d}")

if saring:
    cur.execute(f"SELECT judul, tautan, sumber, topik, length(isi) FROM {SKEMA}.dokumen WHERE jenis = 'berita' "
                f"AND (lower(tautan) LIKE %s OR lower(sumber) LIKE %s) ORDER BY tanggal DESC LIMIT 3", (f"%{saring}%", f"%{saring}%"))
    uji = cur.fetchall()
else:
    uji = baris[:3]
print(f"\n== mencoba {len(uji)} artikel" + (f" domain '{saring}'" if saring else ""))
for judul, tautan, sumber, topik, n in uji:
    print(f"\n-- {judul[:80]}\n   {tautan}\n   sumber={sumber} topik={topik} panjang_isi={n}")
    try:
        import trafilatura
        html = trafilatura.fetch_url(tautan)
        print(f"   [1] trafilatura.fetch_url -> {len(html) if html else 0} byte")
        if html:
            teks = (trafilatura.extract(html, include_comments=False, include_tables=False) or "").strip()
            print(f"       extract -> {len(teks)} huruf: {teks[:150]!r}")
    except Exception as e:   # noqa: BLE001
        print(f"   [1] GAGAL {type(e).__name__}: {e}")
    try:
        import requests
        r = requests.get(tautan, timeout=25, headers={"User-Agent": UA, "Accept-Language": "id,en;q=0.8"})
        print(f"   [2] requests UA browser -> HTTP {r.status_code}, {len(r.text)} byte, akhir URL {r.url[:90]}")
        if r.ok:
            import trafilatura
            teks = (trafilatura.extract(r.text, include_comments=False, include_tables=False) or "").strip()
            print(f"       extract -> {len(teks)} huruf: {teks[:200]!r}")
            # halaman berita Indonesia sering memecah artikel jadi beberapa halaman
            hal = re.findall(r'href="([^"]*page=\d+[^"]*)"', r.text)[:3]
            print(f"       tautan halaman lain: {hal}")
            amp = re.findall(r'<link[^>]+rel="amphtml"[^>]+href="([^"]+)"', r.text)
            print(f"       versi AMP: {amp[:1]}")
            if amp:
                ra = requests.get(amp[0], timeout=25, headers={"User-Agent": UA})
                ta = (trafilatura.extract(ra.text, include_comments=False, include_tables=False) or "").strip()
                print(f"       AMP extract -> HTTP {ra.status_code}, {len(ta)} huruf: {ta[:200]!r}")
    except Exception as e:   # noqa: BLE001
        print(f"   [2] GAGAL {type(e).__name__}: {e}")
con.close()
