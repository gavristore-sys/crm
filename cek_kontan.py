"""Uji pengambilan isi artikel Kontan setelah tautan Google News dibuka."""
import re
import xml.etree.ElementTree as ET

import requests
import trafilatura
from googlenewsdecoder import gnewsdecoder

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
H = {"User-Agent": UA, "Accept-Language": "id,en;q=0.8"}

r = requests.get("https://news.google.com/rss/search?q=kontan+minyak&hl=id&gl=ID&ceid=ID:id", timeout=25, headers=H)
items = list(ET.fromstring(r.content).iter("item"))[:2]
for it in items:
    gn = (it.findtext("link") or "").strip()
    d = gnewsdecoder(gn, interval=1)
    print(f"\n== {(it.findtext('title') or '')[:70]}")
    print(f"   hasil decoder: keys={list(d)} status={d.get('status')!r}")
    u = d.get("decoded_url")
    print(f"   url asli: {u}")
    if not u:
        continue
    for nama, kw in [("requests biasa", {}),
                     ("requests + referer google", {"headers": {**H, "Referer": "https://news.google.com/"}}),
                     ("tanpa www/subdomain amp", None)]:
        try:
            if kw is None:
                ua = re.sub(r"https://([a-z]+)\.kontan", r"https://amp.kontan", u)
                ra = requests.get(ua, timeout=25, headers=H)
            else:
                ra = requests.get(u, timeout=25, headers=kw.get("headers", H))
            teks = (trafilatura.extract(ra.text, include_comments=False, include_tables=False) or "").strip()
            print(f"   [{nama}] HTTP {ra.status_code} | {len(ra.text)} byte | extract {len(teks)} huruf: {teks[:160]!r}")
        except Exception as e:   # noqa: BLE001
            print(f"   [{nama}] GAGAL {type(e).__name__}: {str(e)[:100]}")
    html = trafilatura.fetch_url(u)
    t2 = (trafilatura.extract(html) or "").strip() if html else ""
    print(f"   [trafilatura.fetch_url] {len(html) if html else 0} byte | extract {len(t2)} huruf: {t2[:160]!r}")
