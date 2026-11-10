"""Uji cara lain membaca isi artikel Kontan yang memblokir server."""
import json
import urllib.parse

import requests
import trafilatura

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
H = {"User-Agent": UA, "Accept-Language": "id,en;q=0.8"}
U = "https://investasi.kontan.co.id/news/harga-minyak-turun-selasa-1011-pagi-didukung-harapan-berakhirnya-konflik-as-iran"

print("== a. pembaca teks pihak ketiga (r.jina.ai)")
try:
    r = requests.get("https://r.jina.ai/" + U, timeout=40, headers={"User-Agent": UA})
    print(f"   HTTP {r.status_code} | {len(r.text)} huruf: {r.text[:400]!r}")
except Exception as e:   # noqa: BLE001
    print(f"   GAGAL {type(e).__name__}: {str(e)[:120]}")

print("\n== b. arsip web (Wayback Machine)")
try:
    r = requests.get("https://archive.org/wayback/available", params={"url": U}, timeout=30, headers=H)
    d = r.json().get("archived_snapshots", {}).get("closest", {})
    print(f"   {r.status_code} | {json.dumps(d)[:200]}")
    if d.get("url"):
        ra = requests.get(d["url"], timeout=40, headers=H)
        t = (trafilatura.extract(ra.text) or "").strip()
        print(f"   isi arsip -> HTTP {ra.status_code} | {len(t)} huruf: {t[:250]!r}")
except Exception as e:   # noqa: BLE001
    print(f"   GAGAL {type(e).__name__}: {str(e)[:120]}")

print("\n== c. cuplikan Bing News untuk judul yang sama")
try:
    q = urllib.parse.quote('"Harga Minyak Turun Selasa" kontan')
    r = requests.get(f"https://www.bing.com/news/search?q={q}&format=rss&mkt=id-ID", timeout=30, headers=H)
    import xml.etree.ElementTree as ET
    for it in list(ET.fromstring(r.content).iter("item"))[:3]:
        print(f"   {(it.findtext('title') or '')[:70]}\n      cuplikan: {(it.findtext('description') or '')[:220]!r}")
except Exception as e:   # noqa: BLE001
    print(f"   GAGAL {type(e).__name__}: {str(e)[:120]}")

print("\n== d. berita sama dari media lain (Google News, topik serupa)")
try:
    import xml.etree.ElementTree as ET
    r = requests.get("https://news.google.com/rss/search?q=harga+minyak+turun+konflik+AS+Iran&hl=id&gl=ID&ceid=ID:id", timeout=25, headers=H)
    from googlenewsdecoder import gnewsdecoder
    n = 0
    for it in list(ET.fromstring(r.content).iter("item"))[:6]:
        d = gnewsdecoder((it.findtext("link") or "").strip(), interval=1)
        u = d.get("decoded_url")
        if not u:
            continue
        try:
            ra = requests.get(u, timeout=20, headers=H)
            t = (trafilatura.extract(ra.text) or "").strip()
        except Exception:   # noqa: BLE001
            ra, t = None, ""
        print(f"   {urllib.parse.urlparse(u).netloc:28s} HTTP {ra.status_code if ra else '-'} | {len(t)} huruf")
        n += 1
        if n >= 5:
            break
except Exception as e:   # noqa: BLE001
    print(f"   GAGAL {type(e).__name__}: {str(e)[:120]}")
