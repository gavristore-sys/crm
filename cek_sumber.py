"""Diagnosa akses sumber berita dari server GitHub: status HTTP, header penting, awal isi.
Pakai: python cek_sumber.py URL [URL ...]"""
import gzip
import sys
import urllib.request
import urllib.error

PROFIL = {
    "browser": {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                "Accept": "*/*", "Accept-Language": "en,id;q=0.8"},
    "pembaca-rss": {"User-Agent": "CRM-Cilacap-FeedReader/1.0 (+https://crm-cilacap.streamlit.app; pembaca RSS internal)",
                    "Accept": "application/rss+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5",
                    "Accept-Encoding": "gzip", "Accept-Language": "id,en;q=0.8"},
}
PENTING = ("server", "cf-ray", "cf-mitigated", "x-cache", "x-akamai-transformed", "x-sucuri-id", "x-amz-cf-id", "via",
           "content-type", "location", "retry-after", "x-datadome", "set-cookie")

for url in sys.argv[1:]:
    for nama, h in PROFIL.items():
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=25) as r:
                kode, hdr, data = r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            kode, hdr, data = e.code, e.headers, e.read()
        except Exception as e:   # noqa: BLE001
            print(f"== {url} [{nama}] GAGAL {type(e).__name__}: {e}")
            continue
        if hdr.get("Content-Encoding") == "gzip":
            try:
                data = gzip.decompress(data)
            except Exception:   # noqa: BLE001
                pass
        info = "; ".join(f"{k}={hdr.get(k)[:60]}" for k in PENTING if hdr.get(k))
        awal = data[:220].decode("utf-8", "replace").replace("\n", " ")
        print(f"== {url} [{nama}] HTTP {kode} | {len(data)} byte | {info}\n   {awal}")
