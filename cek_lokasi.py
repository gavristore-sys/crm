"""Diagnosa: ikuti tautan Google Maps pendek dan tampilkan tempat koordinat bisa ditemukan."""
import re
import sys
from urllib.parse import unquote

import requests

url = sys.argv[1]
r = requests.get(url, timeout=20, cookies={"CONSENT": "YES+cb", "SOCS": "CAI"},
                 headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                          "Accept-Language": "id,en;q=0.8"})
for h in r.history:
    print("REDIR", h.status_code, h.headers.get("Location", "")[:300])
print("FINAL", r.status_code, r.url[:400])
t = r.text
print("PANJANG", len(t))
pola = [r"@-?\d+\.\d+,-?\d+\.\d+", r"!3d-?\d+\.\d+!4d-?\d+\.\d+", r"center=-?\d+\.?\d*(?:%2C|,)-?\d+\.?\d*",
        r"\[null,null,-?\d+\.\d+,-?\d+\.\d+\]", r"APP_INITIALIZATION_STATE=\[\[\[[\d.]+,-?\d+\.\d+,-?\d+\.\d+\]",
        r"-?\d{1,2}\.\d{4,},\s?1[0-4]\d\.\d{4,}"]
for p in pola:
    m = re.findall(p, unquote(t))
    print("POLA", p[:40], len(m), m[:3])
for m in re.finditer(r'<meta[^>]+(?:og:title|og:image|og:description|description)[^>]*>', t):
    print("META", unquote(m.group(0))[:300])
print("TITLE", re.findall(r"<title>(.*?)</title>", t)[:1])
