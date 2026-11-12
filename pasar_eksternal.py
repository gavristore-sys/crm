"""Pengumpul data eksternal untuk analisa: harga minyak/bunker/bitumen, kurs, berita, indikator makro.

Termasuk postingan akun Instagram publik (lewat Business Discovery API; butuh IG_TOKEN & IG_USER_ID).
Dijalankan harian oleh GitHub Actions (atau tombol admin di aplikasi). Data ditulis ke schema `pasar` di database yang sama:
  pasar.harga   (tanggal, seri, nilai, satuan, sumber)   kunci: (tanggal, seri)   -> tiap hari ditimpa/ditambah
  pasar.berita  (tgl, judul, sumber, tautan, topik)       kunci: tautan
  pasar.status  (waktu, sumber, ok, baris, pesan)         satu baris per sumber per jalan
Tiap sumber berdiri sendiri: satu sumber gagal tidak menghentikan yang lain; hasilnya terlihat di pasar.status.

Pakai:  DATABASE_URL=postgresql://... python pasar_eksternal.py            semua sumber
        python pasar_eksternal.py --uji                                      ambil & tampilkan saja, tanpa menulis ke database
"""
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SKEMA = "pasar"
BULAN = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
HARI = {"M": 0, "T": None, "W": 2, "F": 4}   # T ambigu (Selasa/Kamis): dicocokkan lewat tanggal

TOPIK_BERITA = {
    "Aspal & infrastruktur": ["aspal Indonesia", "proyek jalan Kementerian PU infrastruktur jalan", "Pertamina aspal"],
    "Minyak & energi": ["harga minyak mentah Brent", "OPEC produksi minyak", "harga BBM Indonesia"],
    "Ekonomi": ["ekonomi Indonesia", "rupiah dolar AS kurs", "suku bunga Bank Indonesia"],
    "Politik & kebijakan": ["politik Indonesia kebijakan pemerintah", "anggaran infrastruktur APBN"],
    "CNN": ["site:cnn.com oil prices OPEC", "site:cnn.com Middle East oil supply geopolitics", "site:cnnindonesia.com minyak harga",
            "site:cnnindonesia.com ekonomi energi"],
    "Proyek PU Jawa Tengah": ["proyek jalan Jawa Tengah Kementerian PU BBPJN", "preservasi jalan nasional Jawa Tengah", "tender jalan Jawa Tengah pengaspalan",
                              "Bina Marga Jawa Tengah proyek jalan", "jalan Pantura Pantai Selatan Jawa Tengah perbaikan"],
    "Proyek PU Jawa Barat": ["proyek jalan Jawa Barat Kementerian PU BBPJN", "preservasi jalan nasional Jawa Barat", "tender jalan Jawa Barat pengaspalan",
                             "Bina Marga Jawa Barat proyek jalan", "jalan tol dan jalan nasional Jawa Barat pembangunan"],
    "Pergerakan harga minyak": ["harga minyak hari ini naik turun", "oil prices Brent WTI today", "harga minyak dunia turun", "harga minyak dunia naik",
                                "harga minyak mentah stok AS EIA", "forecast oil price outlook analis",
                                "permintaan minyak China perlambatan ekonomi", "The Fed suku bunga dolar harga minyak"],
    "Geopolitik & pasokan minyak": ["geopolitik harga minyak dunia", "Timur Tengah konflik pasokan minyak", "Selat Hormuz Laut Merah pengiriman minyak",
                                    "sanksi minyak Rusia Iran Venezuela", "OPEC+ pemangkasan produksi minyak",
                                    "perundingan AS Iran minyak Hormuz", "Houthi serangan kapal tanker Laut Merah",
                                    "serangan Ukraina kilang minyak Rusia ekspor", "blokade pelabuhan Iran ekspor minyak"],
}


_DSN = None   # diisi jalankan(); dipakai untuk membaca sumber tambahan dari menu Wawasan


def sumber_tambahan(jenis):
    """Sumber tambahan yang ditambah admin lewat menu Wawasan > Sumber data (pasar.sumber_tambahan). Gagal baca = daftar kosong."""
    if not _DSN:
        return []
    try:
        import psycopg2
        con = psycopg2.connect(_DSN, connect_timeout=15)
        try:
            cur = con.cursor()
            cur.execute(f"SELECT topik, kueri FROM {SKEMA}.sumber_tambahan WHERE aktif AND jenis = %s ORDER BY id", (jenis,))
            return cur.fetchall()
        finally:
            con.close()
    except Exception as e:   # noqa: BLE001
        print(f" sumber tambahan ({jenis}): {type(e).__name__}: {e}", file=sys.stderr)
        return []


def baca_rss(isi, topik, per=10):
    """RSS 2.0 (item) atau Atom (entry) -> [(tgl, judul, sumber, tautan, topik)]."""
    akar = ET.fromstring(isi)
    out = []
    ns = "{http://www.w3.org/2005/Atom}"
    butir = list(akar.iter("item")) or list(akar.iter(ns + "entry"))
    for it in butir[:per]:
        judul = unescape((it.findtext("title") or it.findtext(ns + "title") or "").strip())
        tautan = (it.findtext("link") or "").strip()
        if not tautan:
            el = it.find(ns + "link")
            tautan = (el.get("href") if el is not None else "") or ""
        sumber = unescape((it.findtext("source") or "").strip())
        raw = it.findtext("pubDate") or it.findtext(ns + "updated") or it.findtext(ns + "published")
        try:
            tgl = parsedate_to_datetime(raw).astimezone(timezone.utc)
        except Exception:   # noqa: BLE001
            try:
                tgl = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)
            except Exception:   # noqa: BLE001
                tgl = datetime.now(timezone.utc)
        if judul and tautan:
            out.append((tgl, judul, sumber, tautan, topik))
    return out


def ambil(url, tunggu=30, referer=None):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en,id;q=0.8"}
    if referer:
        h["Referer"] = referer
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=tunggu) as r:
        data = r.read()
        enc = r.headers.get_content_charset() or "utf-8"
    return data.decode(enc, errors="replace")


def angka(teks):
    t = str(teks).replace(",", "").replace("$", "").replace("+", "").strip()
    if t in ("", "-", "--", "n/a", "N/A"):
        return None
    try:
        return float(t)
    except ValueError:
        return None


# ---------------------------------------------------------------- Ship & Bunker (tabel harian per bahan bakar)
class _Tabel(HTMLParser):
    """Kumpulkan setiap <table>: (judul terdekat sebelum tabel, baris-baris teks sel)."""

    def __init__(self):
        super().__init__()
        self.hasil, self._judul, self._tulis_judul = [], "", False
        self._tabel = self._baris = self._sel = None

    def handle_starttag(self, tag, attrs):
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            self._tulis_judul, self._judul = True, ""
        elif tag == "table":
            self._tabel = {"judul": self._judul.strip(), "baris": []}
        elif tag == "tr" and self._tabel is not None:
            self._baris = []
        elif tag in ("td", "th") and self._baris is not None:
            self._sel = []

    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            self._tulis_judul = False
        elif tag in ("td", "th") and self._sel is not None and self._baris is not None:
            self._baris.append(" ".join("".join(self._sel).split()))
            self._sel = None
        elif tag == "tr" and self._baris is not None and self._tabel is not None:
            if self._baris:
                self._tabel["baris"].append(self._baris)
            self._baris = None
        elif tag == "table" and self._tabel is not None:
            self.hasil.append(self._tabel)
            self._tabel = None

    def handle_data(self, data):
        if self._tulis_judul:
            self._judul += data
        if self._sel is not None:
            self._sel.append(data)


def tanggal_dari_label(label, acuan=None):
    """'M Jan 26' / 'Mon Jan 26' / 'Jan 26' -> date terdekat (<= acuan) yang cocok dengan harinya."""
    acuan = acuan or date.today()
    m = re.search(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})\b", label)
    if not m or m.group(1).title() not in BULAN:
        return None
    bln, tgl = BULAN[m.group(1).title()], int(m.group(2))
    kode = re.match(r"\s*([MTWF]|Mon|Tue|Wed|Thu|Fri)\b", label)
    for tahun in (acuan.year, acuan.year - 1):
        try:
            d = date(tahun, bln, tgl)
        except ValueError:
            continue
        if d > acuan + timedelta(days=1):
            continue
        if kode:
            k = kode.group(1)
            if k in ("M", "Mon") and d.weekday() != 0:
                continue
            if k in ("W", "Wed") and d.weekday() != 2:
                continue
            if k in ("F", "Fri") and d.weekday() != 4:
                continue
            if k == "Tue" and d.weekday() != 1:
                continue
            if k == "Thu" and d.weekday() != 3:
                continue
            if k == "T" and d.weekday() not in (1, 3):
                continue
        return d
    return None


def sumber_shipandbunker(html=None, acuan=None):
    """Harga bunker Singapura (USD/mt): VLSFO, MGO, HSFO (IFO380)."""
    html = html if html is not None else ambil("https://shipandbunker.com/prices/apac/sea/sg-sin-singapore")
    p = _Tabel()
    p.feed(html)
    peta = {"vlsfo": "Bunker Singapura VLSFO", "ifo380": "Bunker Singapura HSFO (IFO380)", "hsfo": "Bunker Singapura HSFO (IFO380)",
            "mgo": "Bunker Singapura MGO"}
    out = []
    kol = {"vlsfo": "Bunker Singapura VLSFO", "hsfo": "Bunker Singapura HSFO (IFO380)", "ifo380": "Bunker Singapura HSFO (IFO380)",
           "mgo": "Bunker Singapura MGO"}
    for t in p.hasil:   # format baru: satu tabel gabungan, kolom = jenis bahan bakar
        kepala = next((b for b in t["baris"] if any(c.strip().lower() == "vlsfo" for c in b)), None)
        if kepala is None:
            continue
        idx = {i: kol[c.strip().lower()] for i, c in enumerate(kepala) if c.strip().lower() in kol}
        for b in t["baris"]:
            if b is kepala or not b:
                continue
            tgl = tanggal_dari_label(b[0], acuan)
            if not tgl:
                continue
            for i, nama in idx.items():
                if i < len(b):
                    m = re.search(r"\d[\d,]*\.\d+|\d{3,}", b[i])
                    nilai = angka(m.group(0)) if m else None
                    if nilai is not None:
                        out.append((tgl, nama, nilai, "USD/mt", "shipandbunker.com"))
    if out:
        return out
    for t in p.hasil:   # format lama: satu tabel per bahan bakar
        j = t["judul"].lower()
        nama = next((v for k, v in peta.items() if re.search(r"\b" + k + r"\b", j)), None)
        if nama is None or "lsmgo" in j or "bio" in j or "scrubber" in j:
            continue
        for b in t["baris"]:
            if len(b) < 2:
                continue
            tgl, nilai = tanggal_dari_label(b[0], acuan), angka(b[1])
            if tgl and nilai is not None:
                out.append((tgl, nama, nilai, "USD/mt", "shipandbunker.com"))
    if not out:
        raise ValueError("tabel harga tidak ditemukan (format halaman berubah?)")
    return out


# ---------------------------------------------------------------- Trading Economics (harga terbaru saja, tanpa riwayat gratis)
def sumber_tradingeconomics(html=None, hari=None):
    """Brent terbaru (CFD) dari deskripsi halaman: '... to 98.32 USD/Bbl on November 6, 2026 ...'."""
    html = html if html is not None else ambil("https://tradingeconomics.com/commodity/brent-crude-oil")
    teks = unescape(html) + " " + unescape(re.sub(r"<[^>]+>", " ", html))   # deskripsi meta (di atribut) + teks halaman
    m = re.search(r"(?:to|at)\s+(\d{2,3}(?:\.\d+)?)\s*USD/Bbl(?:\s+on\s+([A-Z][a-z]+ \d{1,2}(?:, \d{4})?))?", teks)
    if not m:
        raise ValueError("harga Brent tidak ditemukan di halaman")
    nilai = float(m.group(1))
    tgl = hari or date.today()
    if m.group(2):
        for fmt in ("%B %d, %Y", "%B %d"):
            try:
                d = datetime.strptime(m.group(2), fmt)
                tgl = d.date().replace(year=d.year if fmt.endswith("%Y") else (hari or date.today()).year)
                break
            except ValueError:
                pass
    return [(tgl, "Brent (Trading Economics)", nilai, "USD/bbl", "tradingeconomics.com")]


# ---------------------------------------------------------------- Yahoo Finance (riwayat harian: Brent, WTI, kurs)
YAHOO = {"BZ=F": ("Brent (futures)", "USD/bbl"), "CL=F": ("WTI (futures)", "USD/bbl"), "IDR=X": ("Kurs USD/IDR", "IDR per USD"),
         "NG=F": ("Gas alam (futures)", "USD/MMBtu")}


def sumber_yahoo(contoh=None):
    out = []
    for simbol, (nama, sat) in YAHOO.items():
        try:
            isi = contoh[simbol] if contoh else ambil("https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(simbol) + "?range=1mo&interval=1d")
            r = json.loads(isi)["chart"]["result"][0]
            for ts, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
                if c is not None:
                    out.append((datetime.fromtimestamp(ts, timezone.utc).date(), nama, round(float(c), 4), sat, "finance.yahoo.com"))
        except Exception as e:   # noqa: BLE001  satu simbol gagal tidak menggagalkan yang lain
            print(f"  yahoo {simbol}: {type(e).__name__}: {e}", file=sys.stderr)
    if not out:
        raise ValueError("tidak ada data dari Yahoo Finance")
    return out


# ---------------------------------------------------------------- Kurs USD/IDR (ECB lewat frankfurter.dev; riwayat harian, tanpa kunci)
def sumber_kurs(contoh=None, hari=None):
    hari = hari or date.today()
    isi = contoh if contoh else ambil(f"https://api.frankfurter.dev/v1/{hari - timedelta(days=30)}..?base=USD&symbols=IDR")
    out = [(date.fromisoformat(d), "Kurs USD/IDR", float(v["IDR"]), "IDR per USD", "frankfurter.dev (ECB)")
           for d, v in json.loads(isi).get("rates", {}).items() if "IDR" in v]
    if not out:
        raise ValueError("tidak ada data kurs")
    return out


def sumber_te_komoditas(html_wti=None, html_gas=None, hari=None):
    """WTI dan gas alam terbaru dari deskripsi halaman Trading Economics (pola sama dengan Brent)."""
    out, salah = [], []
    for url, nama, sat, rx, html in (
            ("https://tradingeconomics.com/commodity/crude-oil", "WTI (Trading Economics)", "USD/bbl", "USD/Bbl", html_wti),
            ("https://tradingeconomics.com/commodity/natural-gas", "Gas alam (Trading Economics)", "USD/MMBtu", "USD/MMBtu", html_gas)):
        try:
            h = html if html is not None else ambil(url)
            teks = unescape(h) + " " + unescape(re.sub(r"<[^>]+>", " ", h))
            m = re.search(r"(?:to|at)\s+(\d{1,3}(?:\.\d+)?)\s*" + rx + r"(?:\s+on\s+([A-Z][a-z]+ \d{1,2}(?:, \d{4})?))?", teks)
            if not m:
                raise ValueError("harga tidak ditemukan")
            tgl = hari or date.today()
            if m.group(2):
                for fmt in ("%B %d, %Y", "%B %d"):
                    try:
                        d = datetime.strptime(m.group(2), fmt)
                        tgl = d.date().replace(year=d.year if fmt.endswith("%Y") else tgl.year)
                        break
                    except ValueError:
                        pass
            out.append((tgl, nama, float(m.group(1)), sat, "tradingeconomics.com"))
        except Exception as e:   # noqa: BLE001
            salah.append(f"{nama}: {type(e).__name__}: {e}")
    if not out:
        raise ValueError("; ".join(salah))
    for x in salah:
        print("  te:", x, file=sys.stderr)
    return out


# ---------------------------------------------------------------- SHFE (bitumen, penutupan/penyelesaian harian) — format perlu dicek saat pertama jalan
def sumber_shfe(contoh=None, hari=None):
    """Kontrak bitumen SHFE dengan open interest terbesar (CNY/ton). Data harian: shfe.cn/data/dailydata/kx/kxYYYYMMDD.dat."""
    hari = hari or date.today()
    out, salah = [], []
    d, n = hari, 0
    while n < 10 and len(out) < 5:
        if d.weekday() < 5:
            n += 1
            try:
                isi = contoh[d] if contoh is not None else ambil(f"https://www.shfe.cn/data/tradedata/future/dailydata/kx{d:%Y%m%d}.dat", referer="https://www.shfe.cn/")
                data = json.loads(isi).get("o_curinstrument", [])
                bu = [x for x in data if str(x.get("PRODUCTID", "")).strip().lower() in ("bu_f", "bu")]
                bu = [x for x in bu if angka(x.get("CLOSEPRICE")) or angka(x.get("SETTLEMENTPRICE"))]
                if bu:
                    utama = max(bu, key=lambda x: angka(x.get("OPENINTEREST")) or 0)
                    nilai = angka(utama.get("SETTLEMENTPRICE")) or angka(utama.get("CLOSEPRICE"))
                    out.append((d, "Bitumen SHFE (kontrak utama)", nilai, "CNY/ton", "shfe.cn"))
            except Exception as e:   # noqa: BLE001
                salah.append(f"{d}: {type(e).__name__}")
        d -= timedelta(days=1)
    if not out:
        raise ValueError("data bitumen SHFE tidak terbaca (" + "; ".join(salah[:3]) + ")")
    return out


# ---------------------------------------------------------------- World Bank (inflasi tahunan)
def sumber_worldbank(contoh=None):
    out = []
    for kode, nama, sat in (("FP.CPI.TOTL.ZG", "Inflasi Indonesia (tahunan)", "%"), ("NY.GDP.MKTP.KD.ZG", "Pertumbuhan PDB Indonesia (tahunan)", "%")):
        isi = contoh[kode] if contoh else ambil(f"https://api.worldbank.org/v2/country/ID/indicator/{kode}?format=json&per_page=8")
        for r in json.loads(isi)[1] or []:
            if r.get("value") is not None:
                out.append((date(int(r["date"]), 12, 31), nama, round(float(r["value"]), 3), sat, "worldbank.org"))
    if not out:
        raise ValueError("tidak ada data World Bank")
    return out


def sumber_mypertamina(contoh=None):
    """Harga resmi Dexlite per provinsi dari API publik MyPertamina (Pertamina Patra Niaga). Disimpan per hari untuk Jawa Tengah & Jawa Barat."""
    isi = contoh if contoh else ambil("https://api.web.mypertamina.id/price")
    data = json.loads(isi)["data"]["data"]
    out = []
    for prov, nama in (("Prov. Jawa Tengah", "Dexlite Jawa Tengah"), ("Prov. Jawa Barat", "Dexlite Jawa Barat")):
        p = next((x for x in data if x.get("province") == prov), None)
        d = next((x for x in (p or {}).get("list_price", []) if x.get("product") == "DEXLITE"), None)
        if d and float(d.get("price") or 0) > 0:
            out.append((date.today(), nama, float(d["price"]), "IDR/liter", "mypertamina.id"))
    if not out:
        raise ValueError("harga Dexlite tidak ditemukan di API MyPertamina")
    return out


# ---------------------------------------------------------------- Berita (Google News RSS, per topik)
def sumber_berita(contoh=None, per_kueri=8):
    out = []
    for topik, kueri in TOPIK_BERITA.items():
        for q in kueri:
            try:
                url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:7d") + "&hl=id&gl=ID&ceid=ID:id"
                isi = contoh[q] if contoh else ambil(url)
                for it in list(ET.fromstring(isi).iter("item"))[:per_kueri]:
                    judul = unescape((it.findtext("title") or "").strip())
                    tautan = (it.findtext("link") or "").strip()
                    sumber = unescape((it.findtext("source") or "").strip())
                    if sumber and judul.endswith(" - " + sumber):
                        judul = judul[: -len(sumber) - 3]
                    try:
                        tgl = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc)
                    except Exception:   # noqa: BLE001
                        tgl = datetime.now(timezone.utc)
                    if judul and tautan:
                        out.append((tgl, judul, sumber, tautan, topik))
            except Exception as e:   # noqa: BLE001
                print(f"  berita '{q}': {type(e).__name__}: {e}", file=sys.stderr)
    if contoh is None:   # sumber tambahan dari menu Wawasan: kata kunci Google News dan RSS
        for topik, q in sumber_tambahan("berita"):
            try:
                url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:7d") + "&hl=id&gl=ID&ceid=ID:id"
                out += baca_rss(ambil(url), topik, per_kueri)
            except Exception as e:   # noqa: BLE001
                print(f" berita tambahan '{q}': {type(e).__name__}: {e}", file=sys.stderr)
        for topik, url in sumber_tambahan("rss"):
            try:
                host = urllib.parse.urlparse(url).netloc
                out += [(t, j, s or host, l, tp) for t, j, s, l, tp in baca_rss(ambil(url), topik, per_kueri)]
            except Exception as e:   # noqa: BLE001
                print(f" rss '{url}': {type(e).__name__}: {e}", file=sys.stderr)
    if not out:
        raise ValueError("tidak ada berita terbaca")
    # hilangkan duplikat tautan (satu berita bisa muncul di beberapa kueri)
    unik = {}
    for o in out:
        unik.setdefault(o[3], o)
    return list(unik.values())


# ---------------------------------------------------------------- Instagram (akun publik, Business Discovery)
def sumber_instagram(per_akun=12):
    """Postingan terbaru akun Instagram publik yang didaftarkan admin lewat menu Wawasan > Sumber data
    (pasar.sumber_tambahan, jenis='instagram'). Pakai Graph API Business Discovery: butuh IG_TOKEN (token akses panjang)
    dan IG_USER_ID (akun Instagram Business milik sendiri yang tertaut token itu) di environment. Tanpa keduanya, dilewati."""
    token = (os.environ.get("IG_TOKEN") or "").strip().strip("'\"")
    ig_id = (os.environ.get("IG_USER_ID") or "").strip().strip("'\"")
    out = []
    if not token or not ig_id:
        return out
    for topik, username in sumber_tambahan("instagram"):
        username = (username or "").strip().lstrip("@")
        if not username:
            continue
        try:
            fields = (f"business_discovery.username({username}){{media.limit({per_akun})"
                      f"{{caption,timestamp,permalink,media_type,like_count,comments_count}}}}")
            url = (f"https://graph.facebook.com/v21.0/{urllib.parse.quote(ig_id)}?fields={urllib.parse.quote(fields)}"
                   f"&access_token={urllib.parse.quote(token)}")
            try:
                isi = ambil(url, tunggu=25)
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                raise ValueError(f"HTTP {e.code}: {detail}") from None
            data = json.loads(isi)
            if "error" in data:
                raise ValueError(str(data["error"])[:300])
            media = (((data.get("business_discovery") or {}).get("media") or {}).get("data") or [])
            for m in media:
                tautan = m.get("permalink")
                if not tautan:
                    continue
                cap = " ".join((m.get("caption") or "(tanpa keterangan)").split())[:400]
                suka, kom = m.get("like_count"), m.get("comments_count")
                judul = cap + (f" ({suka} suka, {kom} komentar)" if suka is not None else "")
                try:
                    tgl = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
                except Exception:   # noqa: BLE001
                    tgl = datetime.now(timezone.utc)
                out.append((tgl, judul, f"Instagram @{username}", tautan, topik or f"Instagram @{username}"))
        except Exception as e:   # noqa: BLE001
            print(f" instagram '@{username}': {type(e).__name__}: {e}", file=sys.stderr)
    return out


# ---------------------------------------------------------------- database
# Bing News RSS: tautan menuju artikel asli + cuplikan isi. Dipakai untuk situs yang memblokir server (Cloudflare),
# misalnya Arab News dan Bisnis.com, serta pencarian proyek jalan daerah. (kueri, pasar bahasa)
KUERI_BING = {
    "Pergerakan harga minyak": [("site:arabnews.com oil prices", "en-US"), ("site:bisnis.com harga minyak", "id-ID")],
    "Geopolitik & pasokan minyak": [("site:arabnews.com OPEC oil supply", "en-US"), ("site:arabnews.com Iran Hormuz oil", "en-US"),
                                    ("site:bisnis.com geopolitik minyak", "id-ID")],
    "Proyek PU Jawa Tengah": [("site:bisnis.com jalan Jawa Tengah", "id-ID"), ("proyek jalan Jawa Tengah BBPJN", "id-ID"),
                              ("preservasi jalan Jawa Tengah", "id-ID")],
    "Proyek PU Jawa Barat": [("site:bisnis.com jalan Jawa Barat", "id-ID"), ("proyek jalan Jawa Barat BBPJN", "id-ID"),
                             ("preservasi jalan Jawa Barat", "id-ID")],
    "Aspal & infrastruktur": [("site:bisnis.com aspal", "id-ID"), ("site:bisnis.com Kementerian PU jalan", "id-ID")],
}
CUPLIKAN = {}   # tautan -> cuplikan isi dari RSS (dipakai saat membuat pasar.dokumen)
DOMAIN_TERTUTUP = ("arabnews.com", "bisnis.com")   # isi artikel tidak bisa diambil dari server (tantangan Cloudflare)


def _url_bing(link):
    """Tautan Bing (apiclick.aspx?...&url=...) -> alamat artikel asli."""
    if "bing.com" in link and "url=" in link:
        u = urllib.parse.parse_qs(urllib.parse.urlparse(link).query).get("url")
        if u:
            return u[0]
    return link


def sumber_bing(contoh=None, per_kueri=10, hari=10):
    batas = datetime.now(timezone.utc) - timedelta(days=hari)
    out, ok_kueri = {}, 0
    for topik, daftar in KUERI_BING.items():
        for q, mkt in daftar:
            try:
                url = "https://www.bing.com/news/search?q=" + urllib.parse.quote_plus(q) + "&format=rss&mkt=" + mkt
                isi = contoh[q] if contoh else ambil(url, tunggu=20)
                n = 0
                for it in list(ET.fromstring(isi).iter("item"))[:per_kueri]:
                    judul = unescape((it.findtext("title") or "").strip())
                    tautan = _url_bing((it.findtext("link") or "").strip())
                    cup = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(it.findtext("description") or ""))).strip()
                    sumber = ""
                    for anak in it:
                        if anak.tag.endswith("}Source") or anak.tag == "Source":
                            sumber = (anak.text or "").strip()
                    if not sumber:
                        sumber = urllib.parse.urlparse(tautan).netloc.replace("www.", "")
                    try:
                        tgl = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc)
                    except Exception:   # noqa: BLE001
                        tgl = datetime.now(timezone.utc)
                    if judul and tautan.startswith("http") and tgl >= batas and tautan not in out:
                        out[tautan] = (tgl, judul, sumber, tautan, topik)
                        if cup:
                            CUPLIKAN[tautan] = cup[:700]
                        n += 1
                ok_kueri += 1
                print(f"  bing '{q}': {n} berita", file=sys.stderr)
            except Exception as e:   # noqa: BLE001
                print(f"  bing '{q}': {type(e).__name__}: {e}", file=sys.stderr)
    if not ok_kueri:
        raise ValueError("semua pencarian Bing gagal")
    return list(out.values())


FEED_MEDIA = [
    "https://www.antaranews.com/rss/ekonomi.xml", "https://www.antaranews.com/rss/terkini.xml",
    "https://jateng.antaranews.com/rss/terkini.xml", "https://jabar.antaranews.com/rss/terkini.xml",
    "https://www.cnbcindonesia.com/news/rss", "https://www.cnbcindonesia.com/market/rss",
    "https://www.cnnindonesia.com/ekonomi/rss", "https://www.cnnindonesia.com/internasional/rss", "https://www.cnnindonesia.com/nasional/rss",
    "https://finance.detik.com/rss", "https://news.detik.com/berita/rss",
    "http://rss.cnn.com/rss/edition_world.rss", "http://rss.cnn.com/rss/money_news_international.rss",
    "https://rss.tempo.co/bisnis", "https://www.bisnis.com/rss",
    # media luar negeri (energi, minyak, geopolitik)
    "https://feeds.bbci.co.uk/news/business/rss.xml", "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://www.aljazeera.com/xml/rss/all.xml", "https://www.theguardian.com/business/rss", "https://www.theguardian.com/world/rss",
    "https://oilprice.com/rss/main", "https://www.rigzone.com/news/rss/rigzone_latest.aspx",
    "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19836768",
    "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664",
    "https://www.straitstimes.com/news/business/rss.xml", "https://www.channelnewsasia.com/rssfeeds/8395986",
    "https://asia.nikkei.com/rss/feed/nar", "https://rss.dw.com/rdf/rss-en-all",
    "https://www.hellenicshippingnews.com/feed/", "https://www.arabnews.com/rss.xml",
]
_RE_JALAN = r"\b(jalan|jembatan|preservasi|aspal|hotmix|bina marga|bbpjn|pekerjaan umum|kementerian pu|tol|flyover|underpass|pantura|pansela|tender)\b"
_RE_JATENG = r"jawa tengah|jateng|semarang|cilacap|surakarta|solo\b|purwokerto|banyumas|tegal|brebes|pekalongan|kudus|pati\b|demak|kebumen|purworejo|magelang|klaten|temanggung|wonosobo|sragen|boyolali|rembang|blora|pantura|pansela"
_RE_JABAR = r"jawa barat|jabar|bandung|bekasi|bogor|cirebon|karawang|depok|sukabumi|indramayu|subang|purwakarta|garut|tasikmalaya|ciamis|cianjur|kuningan|majalengka|sumedang|banjar\b"
_RE_OLIE = r"minyak|\boil\b|crude|brent|\bwti\b|opec|migas"


def topik_media(judul, ringkas, host):
    """Tentukan topik berita dari kata kunci; None bila tidak relevan. Satu berita satu topik."""
    t = f"{judul} {ringkas}".lower()
    if re.search(_RE_OLIE, t):
        if re.search(r"harga|naik|turun|anjlok|melonjak|menguat|melemah|price|prices|rally|fall|rise|forecast|prakiraan", t):
            return "CNN" if "cnn.com" in host else "Pergerakan harga minyak"
        if re.search(r"opec|hormuz|laut merah|red sea|iran|rusia|russia|ukraina|ukraine|venezuela|timur tengah|middle east|israel|sanksi|sanction|suez|houthi|pasokan|supply", t):
            return "CNN" if "cnn.com" in host else "Geopolitik & pasokan minyak"
    if re.search(r"asphalt|bitumen", t):
        return "Aspal & infrastruktur"
    if re.search(_RE_JALAN, t):
        if re.search(_RE_JATENG, t):
            return "Proyek PU Jawa Tengah"
        if re.search(_RE_JABAR, t):
            return "Proyek PU Jawa Barat"
        if re.search(r"aspal|bitumen|hotmix|bina marga|kementerian pu|pekerjaan umum", t):
            return "Aspal & infrastruktur"
    return None


def sumber_media(contoh=None, hari=7):
    """RSS langsung situs media (tautan menuju artikel asli, bisa dibaca isinya). Disaring per topik dengan kata kunci."""
    batas = datetime.now(timezone.utc) - timedelta(days=hari)
    out, ok_feed = {}, 0
    for url in (contoh or FEED_MEDIA):
        try:
            isi = contoh[url] if contoh else ambil(url, tunggu=20)
            host = urllib.parse.urlparse(url).netloc
            n = 0
            for it in ET.fromstring(isi).iter("item"):
                judul = unescape((it.findtext("title") or "").strip())
                tautan = (it.findtext("link") or "").strip()
                ringkas = re.sub(r"<[^>]+>", " ", unescape(it.findtext("description") or ""))[:400]
                try:
                    tgl = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc)
                except Exception:   # noqa: BLE001
                    tgl = datetime.now(timezone.utc)
                topik = topik_media(judul, ringkas, host)
                if judul and tautan and topik and tgl >= batas and tautan not in out:
                    out[tautan] = (tgl, judul, host.replace("www.", "").replace("rss.", ""), tautan, topik)
                    n += 1
            ok_feed += 1
            print(f"  media {host}: {n} berita relevan", file=sys.stderr)
        except Exception as e:   # noqa: BLE001
            print(f"  media {url}: {type(e).__name__}: {e}", file=sys.stderr)
    if not ok_feed:
        raise ValueError("semua RSS media gagal dibaca")
    return list(out.values())


DDL = f"""
CREATE SCHEMA IF NOT EXISTS {SKEMA};
CREATE TABLE IF NOT EXISTS {SKEMA}.harga (
    tanggal date NOT NULL, seri text NOT NULL, nilai numeric, satuan text, sumber text,
    diambil timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tanggal, seri));
CREATE TABLE IF NOT EXISTS {SKEMA}.berita (
    id bigserial PRIMARY KEY, tgl timestamptz, judul text, sumber text, tautan text UNIQUE, topik text,
    diambil timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS {SKEMA}.status (
    id bigserial PRIMARY KEY, waktu timestamptz NOT NULL DEFAULT now(), sumber text, ok boolean, baris int, pesan text);
CREATE INDEX IF NOT EXISTS pasar_berita_tgl ON {SKEMA}.berita (tgl DESC);
-- Arsip mentah (tidak diubah): bisa diproses ulang kalau cara membacanya diperbaiki. Satu baris per sumber per hari.
CREATE TABLE IF NOT EXISTS {SKEMA}.mentah (
    id bigserial PRIMARY KEY, tanggal date NOT NULL, sumber text NOT NULL, jenis text, isi text, hash text,
    diambil timestamptz NOT NULL DEFAULT now(), UNIQUE (tanggal, sumber));
-- Katalog seri harga: apa arti tiap seri, satuan, sumber, frekuensi (dibaca manusia dan chatbot).
CREATE TABLE IF NOT EXISTS {SKEMA}.seri (
    seri text PRIMARY KEY, deskripsi text, satuan text, sumber text, frekuensi text, kelompok text);
-- Memori teks untuk chatbot: satu baris per berita dan per ringkasan harga harian; siap dicari (full-text) dan diberi embedding.
CREATE TABLE IF NOT EXISTS {SKEMA}.dokumen (
    id bigserial PRIMARY KEY, kunci text UNIQUE NOT NULL, jenis text NOT NULL, tanggal date NOT NULL, judul text,
    isi text NOT NULL, topik text, sumber text, tautan text, meta jsonb DEFAULT '{{}}'::jsonb,
    dibuat timestamptz NOT NULL DEFAULT now(),
    cari tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(judul,'') || ' ' || isi)) STORED);
CREATE INDEX IF NOT EXISTS pasar_dokumen_tgl ON {SKEMA}.dokumen (tanggal DESC, jenis);
-- Sumber tambahan yang diisi admin lewat menu Wawasan > Sumber data (kata kunci berita Google News atau alamat RSS).
CREATE TABLE IF NOT EXISTS {SKEMA}.sumber_tambahan (
    id bigserial PRIMARY KEY, jenis text NOT NULL, topik text NOT NULL, kueri text NOT NULL, aktif boolean NOT NULL DEFAULT true,
    dibuat_oleh text, dibuat timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS pasar_dokumen_cari ON {SKEMA}.dokumen USING gin (cari);
"""

BULAN_ICP = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7, "agustus": 8,
             "september": 9, "oktober": 10, "november": 11, "desember": 12}


def _icp_dari_judul(judul, tgl_terbit):
    """(tanggal_akhir_bulan, nilai) dari judul pengumuman ICP, atau None.
    Contoh judul: 'ICP Oktober 2026 ... USD117,24 per Barel', 'US$63,62', 'US 112 81 per Barel'."""
    t = unescape(judul)
    m = re.search(r"ICP(?:\s+\w+){0,4}?\s+(Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember)(?:\s+(\d{4}))?", t, re.I)
    v = re.search(r"US[\s$D\-]{0,3}(\d{2,3})[.,\s\-](\d{1,2})\s*per\s*barel", t, re.I)
    if not m or not v:
        return None
    bln = BULAN_ICP[m.group(1).lower()]
    # tanpa tahun di judul: pengumuman selalu terbit setelah bulannya berakhir
    thn = int(m.group(2)) if m.group(2) else (tgl_terbit.year - 1 if bln > tgl_terbit.month else tgl_terbit.year)
    nilai = int(v.group(1)) + int(v.group(2)) / (100 if len(v.group(2)) == 2 else 10)
    akhir = date(thn + (1 if bln == 12 else 0), 1 if bln == 12 else bln + 1, 1) - timedelta(days=1)
    return akhir, round(nilai, 2)


def sumber_icp(contoh=None):
    """ICP (Indonesian Crude Price): rata-rata bulanan resmi Kepmen ESDM. Diambil dari judul pengumuman
    esdm.go.id / migas.esdm.go.id lewat Google News RSS (situs ESDM tidak punya API/RSS)."""
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote('ICP "per barel" when:1y') + "&hl=id&gl=ID&ceid=ID:id"
    isi = contoh if contoh else ambil(url)
    per_bulan = {}
    for it in ET.fromstring(isi).iter("item"):
        judul = unescape((it.findtext("title") or "").strip())
        sumber = unescape((it.findtext("source") or "").strip())
        try:
            tgl_terbit = parsedate_to_datetime(it.findtext("pubDate")).date()
        except Exception:   # noqa: BLE001
            tgl_terbit = date.today()
        resmi = "esdm" in (sumber + (it.findtext("link") or "")).lower()
        hasil = _icp_dari_judul(judul, tgl_terbit)
        if hasil:
            tgl, nilai = hasil
            lama = per_bulan.get(tgl)
            if lama is None or (resmi and not lama[2]):   # utamakan judul dari situs ESDM
                per_bulan[tgl] = (nilai, sumber or "Google News", resmi)
    out = [(tgl, "ICP (minyak mentah Indonesia)", nilai, "USD/bbl", ("esdm.go.id (Kepmen)" if resmi else f"{sbr} (via Google News)"))
           for tgl, (nilai, sbr, resmi) in sorted(per_bulan.items())]
    if not out:
        raise ValueError("pengumuman ICP tidak ditemukan")
    return out


SUMBER = [
    ("Kurs USD/IDR (ECB/frankfurter)", sumber_kurs, "harga"),
    ("Trading Economics (WTI, gas alam)", sumber_te_komoditas, "harga"),
    ("Trading Economics (Brent)", sumber_tradingeconomics, "harga"),
    ("Ship & Bunker (bunker Singapura)", sumber_shipandbunker, "harga"),
    ("SHFE (bitumen China)", sumber_shfe, "harga"),
    ("World Bank (makro Indonesia)", sumber_worldbank, "harga"),
    ("MyPertamina (Dexlite resmi)", sumber_mypertamina, "harga"),
    ("ICP Kemen ESDM (minyak mentah Indonesia)", sumber_icp, "harga"),
    ("Google News (berita)", sumber_berita, "berita"),
    ("Berita media (RSS langsung)", sumber_media, "berita"),
    ("Bing News (tautan asli + cuplikan)", sumber_bing, "berita"),
    ("Instagram (akun publik)", sumber_instagram, "berita"),
]


KATALOG = {
    "Brent (futures)": ("Minyak mentah Brent, kontrak berjangka terdekat", "USD/bbl", "finance.yahoo.com", "harian", "energi"),
    "WTI (futures)": ("Minyak mentah WTI, kontrak berjangka terdekat", "USD/bbl", "finance.yahoo.com", "harian", "energi"),
    "Gas alam (futures)": ("Gas alam Henry Hub", "USD/MMBtu", "finance.yahoo.com", "harian", "energi"),
    "Kurs USD/IDR": ("Nilai tukar rupiah per 1 dolar AS (kurs referensi ECB)", "IDR per USD", "frankfurter.dev", "hari kerja", "kurs"),
    "WTI (Trading Economics)": ("Minyak mentah WTI, harga terbaru saat pengambilan", "USD/bbl", "tradingeconomics.com", "harian", "energi"),
    "Gas alam (Trading Economics)": ("Gas alam Henry Hub, harga terbaru saat pengambilan", "USD/MMBtu", "tradingeconomics.com", "harian", "energi"),
    "Brent (Trading Economics)": ("Brent CFD, harga terbaru saat pengambilan", "USD/bbl", "tradingeconomics.com", "harian", "energi"),
    "Bunker Singapura VLSFO": ("Bahan bakar kapal VLSFO di Singapura", "USD/mt", "shipandbunker.com", "hari kerja", "bunker"),
    "Bunker Singapura MGO": ("Bahan bakar kapal MGO di Singapura", "USD/mt", "shipandbunker.com", "hari kerja", "bunker"),
    "Bunker Singapura HSFO (IFO380)": ("Bahan bakar kapal HSFO IFO380 di Singapura", "USD/mt", "shipandbunker.com", "hari kerja", "bunker"),
    "Bitumen SHFE (kontrak utama)": ("Bitumen (aspal) Shanghai Futures Exchange, kontrak dengan open interest terbesar", "CNY/ton", "shfe.cn", "hari kerja", "aspal"),
    "Dexlite Jawa Tengah": ("Harga resmi BBM Dexlite per liter di Jawa Tengah (Pertamina Patra Niaga)", "IDR/liter", "mypertamina.id", "harian (berubah tiap penyesuaian)", "bbm"),
    "Dexlite Jawa Barat": ("Harga resmi BBM Dexlite per liter di Jawa Barat (Pertamina Patra Niaga)", "IDR/liter", "mypertamina.id", "harian (berubah tiap penyesuaian)", "bbm"),
    "ICP (minyak mentah Indonesia)": ("Rata-rata bulanan harga minyak mentah Indonesia, penetapan resmi Kepmen ESDM (diumumkan sekitar tanggal 10-15 bulan berikutnya)", "USD/bbl", "migas.esdm.go.id", "bulanan", "energi"),
    "Inflasi Indonesia (tahunan)": ("Inflasi harga konsumen Indonesia", "%", "worldbank.org", "tahunan", "makro"),
    "Pertumbuhan PDB Indonesia (tahunan)": ("Pertumbuhan PDB riil Indonesia", "%", "worldbank.org", "tahunan", "makro"),
}


def dokumen_harga(cur, rows_harga):
    """Ringkasan teks per tanggal ('Harga 6 Nov 2026: Brent 98.3 USD/bbl; ...') untuk dicari chatbot. Tanpa LLM: murni dari angka."""
    per = {}
    for tgl, seri, nilai, sat, _ in rows_harga:
        per.setdefault(tgl, []).append((seri, nilai, sat))
    docs = []
    for tgl, isi in per.items():
        if tgl.month == 12 and tgl.day == 31 and all(x[2] == "%" for x in isi):
            continue   # indikator tahunan tidak dibuat dokumen harian
        teks = "; ".join(f"{a}: {n:g} {u}" for a, n, u in sorted(isi))
        docs.append((f"harga:{tgl}", "harga", tgl, f"Harga pasar {tgl:%d %b %Y}", teks, "Harga & pasar", "ringkasan otomatis", None, "{}"))
    return docs


def dokumen_berita(rows_berita):
    docs = []
    for tgl, judul, sumber, tautan, topik in rows_berita:
        cup = CUPLIKAN.get(tautan, "")
        isi = f"{judul}. {cup} Sumber: {sumber or 'tidak diketahui'}." if cup else f"{judul}. Sumber: {sumber or 'tidak diketahui'}."
        docs.append((f"berita:{tautan}", "berita", tgl.date(), judul, isi, topik, sumber, tautan, "{}"))
    return docs


def tulis_dokumen(cur, docs):
    if docs:
        cur.executemany(f"INSERT INTO {SKEMA}.dokumen (kunci, jenis, tanggal, judul, isi, topik, sumber, tautan, meta) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                        f"ON CONFLICT (kunci) DO UPDATE SET isi = CASE WHEN {SKEMA}.dokumen.jenis = 'berita' AND length({SKEMA}.dokumen.isi) > length(EXCLUDED.isi) + 30 "
                        f"THEN {SKEMA}.dokumen.isi ELSE EXCLUDED.isi END, judul = EXCLUDED.judul, topik = EXCLUDED.topik", docs)


def tulis(cur, jenis, rows):
    if jenis == "harga":
        cur.executemany(f"INSERT INTO {SKEMA}.harga (tanggal, seri, nilai, satuan, sumber) VALUES (%s,%s,%s,%s,%s) "
                        f"ON CONFLICT (tanggal, seri) DO UPDATE SET nilai = EXCLUDED.nilai, satuan = EXCLUDED.satuan, sumber = EXCLUDED.sumber, diambil = now()", rows)
    else:
        cur.executemany(f"INSERT INTO {SKEMA}.berita (tgl, judul, sumber, tautan, topik) VALUES (%s,%s,%s,%s,%s) "
                        f"ON CONFLICT (tautan) DO NOTHING", rows)

TOPIK_ISI = ("Proyek PU Jawa Tengah", "Proyek PU Jawa Barat", "Geopolitik & pasokan minyak", "Pergerakan harga minyak", "Minyak & energi",
             "Aspal & infrastruktur", "CNN")
TANDA_GAGAL = "[isi belum berhasil diambil]"


UA_BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0.0.0 Safari/537.36")


def buka_google_news(tautan):
    """Tautan Google News -> alamat asli artikel. ('', alasan) bila gagal."""
    from googlenewsdecoder import gnewsdecoder
    d = gnewsdecoder(tautan, interval=1)
    u = (d.get("decoded_url") or "").strip()   # versi pustaka sekarang memakai kunci 'success', bukan 'status'
    if not u:
        return "", "tautan Google tidak bisa dibuka: " + str(d.get("message", ""))[:120]
    return u, ""


def _cuplikan_bing(judul, maks=1200):
    """Cuplikan awal artikel dari Bing News untuk judul ini; '' bila tidak ketemu.
    Dipakai bila situsnya memblokir server, supaya setidaknya paragraf pertama tersimpan."""
    import urllib.parse
    import xml.etree.ElementTree as ET
    from html import unescape
    kunci_j = " ".join(str(judul or "").split())[:90]
    if len(kunci_j) < 15:
        return ""
    try:
        isi = ambil(f"https://www.bing.com/news/search?q={urllib.parse.quote(kunci_j)}&format=rss&mkt=id-ID", tunggu=20)
        for it in ET.fromstring(isi).iter("item"):
            jd = " ".join(unescape(it.findtext("title") or "").split()).lower()
            if jd[:40] and jd[:40] in kunci_j.lower() or kunci_j.lower()[:40] in jd:
                return " ".join(unescape(it.findtext("description") or "").split())[:maks]
    except Exception:   # noqa: BLE001
        return ""
    return ""


def _teks_artikel(tautan):
    """Buka tautan (Google News -> alamat asli) lalu ambil teks artikel.
    Mengembalikan (teks, alasan_gagal, alamat_asli). Situs yang menolak sesekali dicoba ulang beberapa kali."""
    import time
    import trafilatura
    u = tautan
    if "news.google.com" in tautan:
        u, alasan = buka_google_news(tautan)
        if not u:
            return None, alasan, ""
    alasan = ""
    jeda = [0, 5, 12, 25]   # sebagian situs (mis. Kontan) menolak sesekali karena pembatasan laju: tunggu lalu coba lagi
    for ke, tunggu in enumerate(jeda):
        if tunggu:
            time.sleep(tunggu)
        try:
            import requests
            r = requests.get(u, timeout=25, allow_redirects=True,
                             headers={"User-Agent": UA_BROWSER, "Accept-Language": "id,en;q=0.8",
                                      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"})
        except Exception as e:   # noqa: BLE001
            alasan = f"{type(e).__name__}: {e}"[:110]
            continue
        if not r.ok:
            alasan = f"situs menolak server (HTTP {r.status_code})"
            if r.status_code not in (403, 429, 503) and ke:
                break   # penolakan tetap (mis. 404): tidak ada gunanya diulang
            continue
        teks = (trafilatura.extract(r.text, include_comments=False, include_tables=False) or "").strip()
        if len(teks) >= 200:
            return teks[:6000], "", u
        alasan = f"teks artikel kosong/pendek ({len(teks)} huruf)"
    html = trafilatura.fetch_url(u)   # cadangan terakhir: pengunduh bawaan trafilatura
    if html:
        teks = (trafilatura.extract(html, include_comments=False, include_tables=False) or "").strip()
        if len(teks) >= 200:
            return teks[:6000], "", u
    return None, f"{alasan} ({u[:70]})", u


def perkaya_berita(con, cetak=print, maks=60):
    """Isi lengkap berita topik penting (14 hari terakhir) disimpan di pasar.dokumen.isi; yang belum terisi diambil bertahap, terbaru dulu.
    Tautan Google News dibuka dulu ke alamat aslinya, lalu alamat itu ikut disimpan supaya bisa diklik."""
    import time
    cur = con.cursor()
    # berita Google News dulu ditandai gagal karena pembuka tautannya salah baca; tanda itu dilepas supaya dicoba lagi
    cur.execute(f"UPDATE {SKEMA}.dokumen SET isi = replace(isi, ' ' || %s, '') WHERE jenis = 'berita' "
                f"AND isi LIKE %s AND tautan LIKE '%%news.google.com%%'", (TANDA_GAGAL, "%" + TANDA_GAGAL + "%"))
    con.commit()
    cur.execute(f"SELECT kunci, judul, tautan, sumber FROM {SKEMA}.dokumen WHERE jenis = 'berita' AND topik = ANY(%s) "
                f"AND tanggal >= current_date - 14 AND length(isi) < 900 AND isi NOT LIKE %s ORDER BY tanggal DESC LIMIT %s",
                (list(TOPIK_ISI), "%" + TANDA_GAGAL + "%", maks))
    antre = cur.fetchall()
    ok = sebagian = 0
    mulai = time.time()
    for kunci, judul, tautan, sumber in antre:
        if time.time() - mulai > 900:   # paling lama 15 menit per jalan
            break
        asli = ""
        if any(d in tautan for d in DOMAIN_TERTUTUP):
            teks, alasan = None, "situs memblokir server (Cloudflare)"
        else:
            try:
                teks, alasan, asli = _teks_artikel(tautan)
            except Exception as e:   # noqa: BLE001
                teks, alasan = None, f"{type(e).__name__}: {e}"[:150]
        kepala = f"{judul}. Sumber: {sumber or 'tidak diketahui'}."
        if asli and asli != tautan:   # simpan alamat asli artikel, bukan tautan Google News
            cur.execute(f"UPDATE {SKEMA}.dokumen SET tautan = %s WHERE kunci = %s", (asli, kunci))
        if teks:
            cur.execute(f"UPDATE {SKEMA}.dokumen SET isi = %s WHERE kunci = %s", (f"{kepala}\n\n{teks}", kunci))
            ok += 1
        else:
            cuplik = _cuplikan_bing(judul)   # situs menolak: setidaknya simpan paragraf pembuka dari Bing News
            if len(cuplik) > 120:
                cur.execute(f"UPDATE {SKEMA}.dokumen SET isi = %s WHERE kunci = %s",
                            (f"{kepala}\n\n{cuplik}\n\n[cuplikan awal; isi lengkap di tautan — {alasan}]", kunci))
                sebagian += 1
            else:
                cetak(f"[isi gagal] {judul[:50]} | {alasan}")
                cur.execute(f"UPDATE {SKEMA}.dokumen SET isi = isi || ' ' || %s WHERE kunci = %s", (TANDA_GAGAL, kunci))
        con.commit()
    cetak(f"[isi berita] {ok} dari {len(antre)} berita terisi lengkap, {sebagian} terisi cuplikan awal")


def jalankan(dsn=None, uji=False, cetak=print):
    """Ambil semua sumber; tulis ke database (kecuali uji). Mengembalikan daftar (nama, ok, baris, pesan)."""
    global _DSN
    _DSN = dsn
    hasil, paket, arsip = [], [], []
    for nama, fn, jenis in SUMBER:
        try:
            rows = fn()
            hasil.append((nama, True, len(rows), "ok"))
            paket.append((jenis, rows))
            arsip.append((nama, jenis, rows))
            cetak(f"[ok]    {nama}: {len(rows)} baris")
        except Exception as e:   # noqa: BLE001
            hasil.append((nama, False, 0, f"{type(e).__name__}: {e}"[:300]))
            cetak(f"[GAGAL] {nama}: {type(e).__name__}: {e}")
    if uji:
        return hasil
    import psycopg2
    con = psycopg2.connect(dsn, connect_timeout=20)
    try:
        cur = con.cursor()
        try:   # tabel biasanya sudah dibuat admin (buat_akun_pasar.sql); akun terbatas boleh gagal di sini
            cur.execute(DDL)
            con.commit()
        except Exception:   # noqa: BLE001
            con.rollback()
            cur = con.cursor()
        for jenis, rows in paket:
            tulis(cur, jenis, rows)
            if jenis == "harga":
                tulis_dokumen(cur, dokumen_harga(cur, rows))
            else:
                tulis_dokumen(cur, dokumen_berita(rows))
        cur.executemany(f"INSERT INTO {SKEMA}.seri (seri, deskripsi, satuan, sumber, frekuensi, kelompok) VALUES (%s,%s,%s,%s,%s,%s) "
                        f"ON CONFLICT (seri) DO UPDATE SET deskripsi = EXCLUDED.deskripsi", [(k,) + v for k, v in KATALOG.items()])
        for nama_, jenis_, rows_ in arsip:
            isi_ = json.dumps(rows_, default=str, ensure_ascii=False)[:500000]
            cur.execute(f"INSERT INTO {SKEMA}.mentah (tanggal, sumber, jenis, isi, hash) VALUES (%s,%s,%s,%s,%s) "
                        f"ON CONFLICT (tanggal, sumber) DO UPDATE SET isi = EXCLUDED.isi, hash = EXCLUDED.hash, diambil = now()",
                        (date.today(), nama_, jenis_, isi_, hashlib.md5(isi_.encode()).hexdigest()))
        cur.executemany(f"INSERT INTO {SKEMA}.status (sumber, ok, baris, pesan) VALUES (%s,%s,%s,%s)", hasil)
        cur.execute(f"DELETE FROM {SKEMA}.status WHERE waktu < now() - interval '60 days'")
        con.commit()
        try:   # isi lengkap berita: kegagalan di sini tidak boleh membatalkan data yang sudah masuk
            perkaya_berita(con, cetak)
        except Exception as e:   # noqa: BLE001
            con.rollback()
            cetak(f"[isi berita] dilewati: {type(e).__name__}: {e}")
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    return hasil


if __name__ == "__main__":
    uji_ = "--uji" in sys.argv
    dsn_ = os.environ.get("DATABASE_URL") or os.environ.get("PASAR_DATABASE_URL")
    if not uji_ and not dsn_:
        sys.exit("DATABASE_URL belum diisi.")
    h = jalankan(dsn_, uji=uji_)
    gagal = [x for x in h if not x[1]]
    # sebagian sumber gagal tetap dianggap berhasil selama ada yang masuk; semua gagal = error supaya terlihat di GitHub
    if len(gagal) == len(h):
        sys.exit("semua sumber gagal")
