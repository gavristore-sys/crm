"""Uji dua jalan agar isi artikel Kontan bisa dibaca: RSS langsung Kontan, dan pembukaan tautan Google News."""
import re
import xml.etree.ElementTree as ET

import requests
import trafilatura

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
H = {"User-Agent": UA, "Accept-Language": "id,en;q=0.8"}

print("=== 1. RSS langsung Kontan")
for u in ["https://www.kontan.co.id/rss", "https://investasi.kontan.co.id/rss", "https://industri.kontan.co.id/rss",
          "https://internasional.kontan.co.id/rss", "https://newssetup.kontan.co.id/rss"]:
    try:
        r = requests.get(u, timeout=25, headers=H)
        n = len(list(ET.fromstring(r.content).iter("item"))) if r.ok else 0
        contoh = ""
        if n:
            it = next(ET.fromstring(r.content).iter("item"))
            contoh = (it.findtext("link") or "").strip()
        print(f"  {u} -> HTTP {r.status_code}, {len(r.content)} byte, {n} item | {contoh[:90]}")
    except Exception as e:   # noqa: BLE001
        print(f"  {u} -> GAGAL {type(e).__name__}: {e}")

print("\n=== 2. ambil isi satu artikel Kontan langsung")
try:
    r = requests.get("https://www.kontan.co.id/rss", timeout=25, headers=H)
    tautan = [(it.findtext("title") or "").strip() for it in ET.fromstring(r.content).iter("item")][:1]
    link = [(it.findtext("link") or "").strip() for it in ET.fromstring(r.content).iter("item")][:1]
    for j, u in zip(tautan, link):
        print(f"  {j[:70]}\n  {u}")
        ra = requests.get(u, timeout=25, headers=H)
        teks = (trafilatura.extract(ra.text, include_comments=False, include_tables=False) or "").strip()
        print(f"  requests -> HTTP {ra.status_code} | extract {len(teks)} huruf: {teks[:200]!r}")
        html = trafilatura.fetch_url(u)
        t2 = (trafilatura.extract(html) or "").strip() if html else ""
        print(f"  trafilatura.fetch_url -> {len(html) if html else 0} byte | extract {len(t2)} huruf")
except Exception as e:   # noqa: BLE001
    print(f"  GAGAL {type(e).__name__}: {e}")

GN = ("https://news.google.com/rss/articles/CBMiqwFBVV95cUxPMDh3UWVrSVJvWG1yUjBIR2FpcjdDV292TVBycjM4WWd5SkF1amRvTmVpN2RP"
      "NFFJMG0")   # contoh dipotong; di bawah dipakai tautan nyata dari RSS Google News
print("\n=== 3. tautan Google News: ambil yang nyata dari RSS, lalu coba dibuka")
try:
    r = requests.get("https://news.google.com/rss/search?q=kontan+minyak&hl=id&gl=ID&ceid=ID:id", timeout=25, headers=H)
    items = list(ET.fromstring(r.content).iter("item"))[:2]
    print(f"  RSS Google News -> HTTP {r.status_code}, {len(items)} item")
    for it in items:
        gn = (it.findtext("link") or "").strip()
        print(f"\n  {(it.findtext('title') or '')[:70]}\n  {gn[:100]}")
        try:
            from googlenewsdecoder import gnewsdecoder
            d = gnewsdecoder(gn, interval=1)
            print(f"   [a] googlenewsdecoder -> {d.get('status')} | {str(d.get('decoded_url') or d.get('message'))[:110]}")
            asli = d.get("decoded_url") if d.get("status") else None
        except Exception as e:   # noqa: BLE001
            print(f"   [a] GAGAL {type(e).__name__}: {str(e)[:110]}")
            asli = None
        try:   # [b] ikuti pengalihan tautan Google News seperti browser
            rb = requests.get(gn, timeout=25, headers=H, allow_redirects=True)
            jejak = [h.headers.get("Location", "")[:80] for h in rb.history]
            m = re.search(r'data-n-au="([^"]+)"|<c-wiz[^>]*>.*?href="(https?://[^"]+)"', rb.text[:200000], re.S)
            print(f"   [b] requests -> HTTP {rb.status_code} | akhir {rb.url[:80]} | jejak {jejak}")
            print(f"       petunjuk di halaman: {(m.group(1) or m.group(2))[:110] if m else None}")
        except Exception as e:   # noqa: BLE001
            print(f"   [b] GAGAL {type(e).__name__}: {str(e)[:110]}")
        if asli:
            ra = requests.get(asli, timeout=25, headers=H)
            teks = (trafilatura.extract(ra.text) or "").strip()
            print(f"   [c] isi artikel asli -> HTTP {ra.status_code} | {len(teks)} huruf: {teks[:150]!r}")
except Exception as e:   # noqa: BLE001
    print(f"  GAGAL {type(e).__name__}: {e}")
