"""Lokasi peta per customer (AMP, kantor, rumah, dst.), disimpan di tab 'Lokasi' (Sheet/PgSheet).
Tampilan peta memakai Google Maps (embed tanpa API key); titik diisi dari tautan Google Maps,
koordinat 'lat, lng', atau dicari dari alamat (OpenStreetMap Nominatim)."""
import re
from urllib.parse import quote
from crm_data import kunci_nama
from sheets_io import edit_kolom, pastikan_kolom
from tugas import sekarang

KOLOM = ["id", "nama_customer", "jenis", "nama", "nama_pic", "alamat", "lat", "lng", "link", "catatan",
         "aktif", "dibuat_oleh", "dibuat_pada", "diubah_oleh", "diubah_pada"]
JENIS = ["AMP", "Kantor", "Rumah", "Lainnya"]
IKON = {"AMP": "🏭", "Kantor": "🏢", "Rumah": "🏠", "Lainnya": "📍"}

_ANGKA = r"-?\d{1,3}(?:\.\d+)?"
_POLA = [
    re.compile(rf"!3d({_ANGKA})!4d({_ANGKA})"),                       # titik tepat pada tautan panjang
    re.compile(rf"@({_ANGKA}),({_ANGKA})"),                           # pusat peta
    re.compile(rf"[?&](?:q|ll|query|destination|center|viewpoint)=({_ANGKA}),\s*({_ANGKA})"),
    re.compile(rf"/place/({_ANGKA}),({_ANGKA})"),
    re.compile(rf"^\s*\(?({_ANGKA})\s*[,;\s]\s*({_ANGKA})\)?\s*$"),   # 'lat, lng' polos
]


def _rapi(x):
    return " ".join(str(x).split())


def _valid(lat, lng):
    return -90 <= lat <= 90 and -180 <= lng <= 180 and not (lat == 0 and lng == 0)


def koordinat_dari_teks(teks):
    """(lat, lng) dari tautan Google Maps panjang atau teks 'lat, lng'; None bila tidak ada."""
    from urllib.parse import unquote
    teks = str(teks or "").strip()
    for t in (teks, unquote(unquote(teks))):   # tautan 'consent' membungkus alamat aslinya dalam %-encoding
        for pola in _POLA:
            m = pola.search(t)
            if m:
                lat, lng = float(m.group(1)), float(m.group(2))
                if _valid(lat, lng):
                    return lat, lng
    return None


def _ambil_url(url, timeout=8):
    import requests
    return requests.get(url, timeout=timeout, allow_redirects=True,
                        cookies={"CONSENT": "YES+cb", "SOCS": "CAI"},   # lewati halaman persetujuan cookie Google
                        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                                               "Chrome/124.0 Safari/537.36", "Accept-Language": "id,en;q=0.8"})


def _nama_tempat(url):
    """Teks tempat dari tautan /maps/place/NAMA/... (bisa berisi Plus Code + alamat)."""
    from urllib.parse import unquote_plus
    m = re.search(r"/maps/place/([^/@?]+)", str(url))
    return _rapi(unquote_plus(m.group(1))) if m else ""


# ---- Open Location Code (Plus Code) ----
_OLC = "23456789CFGHJMPQRVWX"
_PLUS = re.compile(r"^([23456789CFGHJMPQRVWX]{2,8}\+[23456789CFGHJMPQRVWX]{2,3})\s*(.*)$", re.I)


def olc_decode(kode):
    """Titik tengah (lat, lng) dari Plus Code penuh (8 karakter sebelum '+')."""
    k = kode.upper().replace("+", "")
    lat, lng = -90.0, -180.0
    for i, res in enumerate([20.0, 1.0, 0.05, 0.0025, 0.000125]):
        if 2 * i + 1 >= len(k):
            break
        lat += _OLC.index(k[2 * i]) * res
        lng += _OLC.index(k[2 * i + 1]) * res
        tinggi = lebar = res
    if len(k) > 10:   # digit grid 4x5
        d = _OLC.index(k[10])
        tinggi, lebar = 0.000125 / 5, 0.000125 / 4
        lat += (d // 4) * tinggi
        lng += (d % 4) * lebar
    return lat + tinggi / 2, lng + lebar / 2


def olc_pulihkan(pendek, ref_lat, ref_lng):
    """Plus Code pendek (mis. '8JRR+V6C', 4 karakter sebelum '+') -> (lat, lng), memakai titik acuan terdekat."""
    k = pendek.upper()
    if "+" not in k or k.index("+") != 4:
        return None
    lat0, lng0 = ref_lat + 90, ref_lng + 180
    awalan = _OLC[int(lat0 // 20)] + _OLC[int(lng0 // 20)] + _OLC[int((lat0 % 20) // 1)] + _OLC[int((lng0 % 20) // 1)]
    lat, lng = olc_decode(awalan + k)
    if ref_lat + 0.5 < lat:
        lat -= 1
    elif ref_lat - 0.5 > lat:
        lat += 1
    if ref_lng + 0.5 < lng:
        lng -= 1
    elif ref_lng - 0.5 > lng:
        lng += 1
    return (lat, lng) if _valid(lat, lng) else None


MAKS_METER = 20   # titik yang ketepatannya tidak bisa dijamin <= 20 m ditolak


def jarak_m(a, b):
    """Jarak (meter) antara dua titik (lat, lng)."""
    from math import asin, cos, radians, sin, sqrt
    la1, lo1, la2, lo2 = map(radians, (a[0], a[1], b[0], b[1]))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * asin(sqrt(h))


def akurasi_plus(kode):
    """Perkiraan ketepatan (meter, jarak terjauh dari titik tengah) sebuah Plus Code."""
    n = len(kode.split("+", 1)[1]) if "+" in kode else 0
    return 3 if n >= 3 else 10 if n == 2 else 9999


def _titik_dari_nama(teks):
    """(lat, lng, alamat, akurasi_m) dari teks tempat Google: 'KODE+XX Nama, Desa, Kecamatan, Kab, Provinsi 12345'.
    akurasi_m None = hanya perkiraan dari nama tempat (ketepatan tidak diketahui)."""
    import time
    m = _PLUS.match(teks)
    kode, sisa = (m.group(1).upper(), m.group(2)) if m else ("", teks)
    sisa = _rapi(sisa)
    akurasi = akurasi_plus(kode) if kode else None
    if KUNCI["google"]:   # Google memahami Plus Code pendek + nama wilayah secara langsung
        g = google_geocode(address=teks)
        if not g:
            return None
        return g[0], g[1], sisa or g[2], (akurasi if kode else (5 if g[3] == "ROOFTOP" else None))
    bagian = [b.strip() for b in re.sub(r"\s+\d{5}$", "", sisa).split(",") if b.strip()]
    if kode and len(kode.split("+")[0]) == 8:
        lat, lng = olc_decode(kode)
        return lat, lng, sisa, akurasi
    if kode:
        # Plus Code pendek: butuh titik acuan wilayah (cukup dalam radius ~50 km). Dicek dengan dua acuan berbeda;
        # bila hasilnya tidak sama, nama wilayah ambigu dan titik tidak disimpan (lebih baik gagal daripada salah 100 km).
        hasil = []
        for n in (3, 2):
            if len(bagian) < n:
                continue
            ref = cari_alamat(", ".join(bagian[-n:]))
            time.sleep(1.1)   # batas Nominatim: 1 permintaan per detik
            k = olc_pulihkan(kode, *ref) if ref else None
            if k:
                hasil.append(k)
        if not hasil:
            return None
        if len(hasil) > 1 and jarak_m(hasil[0], hasil[1]) > MAKS_METER:
            raise ValueError("Wilayah pada tautan ambigu, titik bisa salah kabupaten. "
                             "Tempel koordinat angka dari Google Maps saja (tekan lama titiknya, salin angkanya).")
        return hasil[0][0], hasil[0][1], sisa, akurasi
    if bagian:
        k = cari_alamat(", ".join(bagian))
        time.sleep(1.1)
        if k:
            return k[0], k[1], sisa, None
    return None


# ---- ID tempat Google (ftid '0x<sel S2>:0x<id>') -> koordinat ----
_S2_IJ = [0] * (1 << 10)


def _s2_isi(level, i, j, oo, pos, o):
    if level == 4:
        _S2_IJ[(pos << 2) + oo] = (((i << 4) + j) << 2) + o
        return
    urut = [[0, 1, 3, 2], [0, 2, 3, 1], [3, 2, 0, 1], [3, 1, 0, 2]][o]
    for k in range(4):
        _s2_isi(level + 1, (i << 1) + (urut[k] >> 1), (j << 1) + (urut[k] & 1), oo, (pos << 2) + k,
                o ^ [1, 0, 0, 3][k])


for _o in range(4):
    _s2_isi(0, 0, 0, _o, 0, _o)


def s2_ke_latlng(cid):
    """Titik tengah sel S2 (CellId 64-bit) -> (lat, lng, level)."""
    import math
    face, bits, i, j = cid >> 61, (cid >> 61) & 1, 0, 0
    for k in range(7, -1, -1):
        nb = 4 if k < 7 else 2
        bits += ((cid >> (k * 8 + 1)) & ((1 << (2 * nb)) - 1)) << 2
        bits = _S2_IJ[bits]
        i += (bits >> 6) << (k * 4)
        j += ((bits >> 2) & 15) << (k * 4)
        bits &= 3
    level = 30 - ((cid & -cid).bit_length() - 1) // 2
    ukuran = 1 << (30 - level)
    ci, cj = (i & ~(ukuran - 1)) + ukuran / 2, (j & ~(ukuran - 1)) + ukuran / 2

    def uv(st_):
        return (4 * st_ * st_ - 1) / 3 if st_ >= 0.5 else (1 - 4 * (1 - st_) ** 2) / 3
    u, v = uv(ci / 2 ** 30), uv(cj / 2 ** 30)
    x, y, z = [(1, u, v), (-u, 1, v), (-u, -v, 1), (-1, -v, -u), (v, -1, -u), (v, u, -1)][face]
    return math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x)), level


def titik_ftid(url):
    """(lat, lng) dari ID tempat Google pada tautan ('!1s0x...:0x...' atau 'ftid=0x...:0x...'); None bila tidak ada."""
    from urllib.parse import unquote
    m = re.search(r"(?:!1s|ftid=)0x([0-9a-fA-F]{6,16}):0x[0-9a-fA-F]+", unquote(str(url)))
    if not m:
        return None
    try:
        lat, lng, level = s2_ke_latlng(int(m.group(1), 16))
    except Exception:   # noqa: BLE001
        return None
    return (lat, lng) if level >= 20 and _valid(lat, lng) else None   # level 20 ~ 10 m; ID tempat biasanya level 30


def _alamat_tempat(u):
    """Nama + alamat tempat dari tautan /maps/place/, tanpa Plus Code di depannya."""
    nama = _nama_tempat(u)
    m = _PLUS.match(nama)
    return _rapi(m.group(2)) if m else nama


def _analisa(urls):
    """Cari titik setepat mungkin dari daftar tautan Google: pin (!3d!4d) > ID tempat > Plus Code / nama > pusat peta."""
    for u in urls:
        if re.search(r"!3d-?\d", u):
            k = koordinat_dari_teks(u)
            if k:
                return {"lat": k[0], "lng": k[1], "alamat": _alamat_tempat(u), "akurasi": 1}
    for u in urls:
        k = titik_ftid(u)
        if k:
            return {"lat": k[0], "lng": k[1], "alamat": _alamat_tempat(u), "akurasi": 2}
    for u in reversed(urls):
        nama = _nama_tempat(u)
        if nama:
            hasil = _titik_dari_nama(nama)
            if hasil:
                return {"lat": hasil[0], "lng": hasil[1], "alamat": hasil[2], "akurasi": hasil[3]}
    for u in urls:
        k = koordinat_dari_teks(u)
        if k:   # '@lat,lng' / q= ... : pusat tampilan peta, bukan pin -> ketepatan tidak diketahui
            pusat = "@" in u
            return {"lat": k[0], "lng": k[1], "alamat": _alamat_tempat(u), "akurasi": None if pusat else 1}
    return None


def info_tautan(teks):
    """Dari tautan Google Maps (panjang atau pendek), atau koordinat 'lat, lng' -> {'lat','lng','alamat','akurasi'} atau None.
    Hanya alamat tautan yang dibaca, BUKAN isi halamannya: halaman Google berisi koordinat bawaan yang salah."""
    t = str(teks or "").strip()
    if not re.match(r"^https?://", t):
        k = koordinat_dari_teks(t)
        return {"lat": k[0], "lng": k[1], "alamat": "", "akurasi": 1} if k else None
    if not re.match(r"^https?://(maps\.app\.goo\.gl|goo\.gl/maps|g\.co/kgs|(www\.)?google\.[a-z.]+/maps|maps\.google\.[a-z.]+)", t):
        return None
    t = re.sub(r"[?&]g_st=[^&]*", "", t).rstrip("?&")   # parameter pelacak tidak diperlukan
    if "/maps/" in t and "goo.gl" not in t:   # tautan panjang: cukup dibaca, tanpa membuka
        hasil = _analisa([t])
        if hasil and hasil["akurasi"] is not None:
            return hasil
    try:
        r = _ambil_url(t)
    except Exception:   # noqa: BLE001
        return _analisa([t])
    return _analisa([t] + [h.headers.get("Location", "") for h in r.history] + [r.url])


def koordinat_dari_tautan(teks):
    i = info_tautan(teks)
    return (i["lat"], i["lng"]) if i else None


# Kunci Google untuk Geocoding API (diisi app.py dari Secrets). Ada kunci -> semua pencarian lewat Google Maps.
KUNCI = {"google": ""}
GALAT = {"google": ""}   # pesan galat Google terakhir (mis. REQUEST_DENIED) untuk ditampilkan


def pakai_kunci_google(kunci):
    KUNCI["google"] = str(kunci or "").strip()


def google_geocode(timeout=10, **params):
    """Google Geocoding API -> (lat, lng, alamat_lengkap) hasil pertama; None bila tidak ketemu / galat."""
    import requests
    GALAT["google"] = ""
    try:
        r = requests.get("https://maps.googleapis.com/maps/api/geocode/json", timeout=timeout,
                         params={**params, "key": KUNCI["google"], "language": "id", "region": "id"})
        data = r.json()
    except Exception as e:   # noqa: BLE001
        GALAT["google"] = f"Google Maps tidak bisa dihubungi: {e}"
        return None
    status = data.get("status", "")
    if status != "OK" or not data.get("results"):
        if status not in ("ZERO_RESULTS", "OK"):
            GALAT["google"] = f"Google Maps menolak permintaan ({status}): {data.get('error_message', '')}".strip()
        return None
    hasil = data["results"][0]
    loc = hasil["geometry"]["location"]
    lat, lng = float(loc["lat"]), float(loc["lng"])
    return ((lat, lng, _rapi(hasil.get("formatted_address", "")), hasil["geometry"].get("location_type", ""))
            if _valid(lat, lng) else None)


def cari_alamat(alamat, timeout=10):
    """(lat, lng) hasil pencarian alamat di Indonesia: Google Maps bila ada kunci, selain itu OpenStreetMap Nominatim."""
    import requests
    alamat = _rapi(alamat)
    if not alamat:
        return None
    if KUNCI["google"]:
        g = google_geocode(timeout, address=alamat, components="country:ID")
        return (g[0], g[1]) if g else None
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search", timeout=timeout,
                         params={"q": alamat, "format": "json", "limit": 1, "countrycodes": "id"},
                         headers={"User-Agent": "crm-cilacap/1.0 (jayatrade.com)"})
        data = r.json()
    except Exception:   # noqa: BLE001
        return None
    if not data:
        return None
    lat, lng = float(data[0]["lat"]), float(data[0]["lon"])
    return (lat, lng) if _valid(lat, lng) else None


def alamat_dari_titik(lat, lng, timeout=10):
    """Alamat teks untuk sebuah koordinat (Google Maps bila ada kunci, selain itu OpenStreetMap); '' bila gagal."""
    import requests
    if KUNCI["google"]:
        g = google_geocode(timeout, latlng=f"{lat},{lng}")
        return g[2] if g else ""
    try:
        r = requests.get("https://nominatim.openstreetmap.org/reverse", timeout=timeout,
                         params={"lat": lat, "lon": lng, "format": "json", "zoom": 18, "addressdetails": 0},
                         headers={"User-Agent": "crm-cilacap/1.0 (jayatrade.com)", "Accept-Language": "id,en;q=0.5"})
        return _rapi(r.json().get("display_name", ""))
    except Exception:   # noqa: BLE001
        return ""


def tautan_peta(lat, lng):
    return f"https://www.google.com/maps/search/?api=1&query={lat},{lng}"


def tautan_rute(lat, lng):
    return f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}"


def tautan_semua(titik):
    """Tautan Google Maps yang membuka beberapa titik sekaligus sebagai rute berurutan (maks. 10)."""
    titik = [(a, b) for a, b in titik][:10]
    return "https://www.google.com/maps/dir/" + "/".join(f"{a},{b}" for a, b in titik) + "/"


def url_embed(lat, lng, satelit=False, zoom=16):
    return f"https://www.google.com/maps?q={lat},{lng}&z={zoom}&t={'k' if satelit else 'm'}&hl=id&output=embed"


def html_peta(lat, lng, satelit=False, tinggi=430, zoom=16):
    return (f'<iframe src="{url_embed(lat, lng, satelit, zoom)}" width="100%" height="{tinggi}" '
            'style="border:0;border-radius:8px" loading="lazy" allowfullscreen '
            'referrerpolicy="no-referrer-when-downgrade"></iframe>')


def ws_lokasi(sh):
    try:
        ws = sh.worksheet("Lokasi")
    except Exception:   # noqa: BLE001  (WorksheetNotFound pada gspread / PgSheet)
        ws = sh.add_worksheet("Lokasi", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return [r for r in ws.get_all_records(numericise_ignore=["all"]) if str(r.get("id", "")).strip()]


def _angka(x):
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def titik_customer(baris, kunci_c):
    """Lokasi aktif milik customer ini yang koordinatnya valid."""
    hasil = []
    for r in baris:
        if kunci_nama(r.get("nama_customer", "")) != kunci_c:
            continue
        if str(r.get("aktif", "")).strip().lower() == "tidak":
            continue
        lat, lng = _angka(r.get("lat")), _angka(r.get("lng"))
        if lat is None or lng is None or not _valid(lat, lng):
            continue
        hasil.append({**r, "lat": lat, "lng": lng})
    return hasil


def _siap(rec):
    cust = _rapi(rec.get("nama_customer", ""))
    if not cust:
        raise ValueError("Nama customer wajib diisi.")
    jenis = _rapi(rec.get("jenis", ""))
    if jenis not in JENIS:
        raise ValueError("Jenis lokasi tidak valid.")
    lat, lng = _angka(rec.get("lat")), _angka(rec.get("lng"))
    if lat is None or lng is None or not _valid(lat, lng):
        raise ValueError("Koordinat belum valid. Tempel tautan Google Maps, atau isi 'lat, lng', atau isi alamat lengkap.")
    return {"nama_customer": cust, "jenis": jenis, "nama": _rapi(rec.get("nama", "")),
            "nama_pic": _rapi(rec.get("nama_pic") or ""), "alamat": _rapi(rec.get("alamat", "")),
            "lat": round(lat, 6), "lng": round(lng, 6), "link": str(rec.get("link", "")).strip(),
            "catatan": str(rec.get("catatan", "")).strip()}


def tambah_lokasi(ws, rec, oleh):
    isi = _siap(rec)
    pastikan_kolom(ws, KOLOM)
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    isi.update({"id": nomor, "aktif": "ya", "dibuat_oleh": oleh, "dibuat_pada": sekarang().isoformat(timespec="seconds")})
    ws.append_row([isi.get(k, "") for k in header], value_input_option="RAW")
    return nomor


def ubah_lokasi(ws, id_lokasi, rec, oleh, aktif=None):
    """Ubah isian lokasi; aktif='tidak' menyembunyikannya (tidak dihapus)."""
    nilai = {k: v for k, v in _siap(rec).items() if k != "nama_customer"}
    if aktif is not None:
        if aktif not in ("ya", "tidak"):
            raise ValueError("Nilai aktif harus 'ya' atau 'tidak'.")
        nilai["aktif"] = aktif
    nilai.update({"diubah_oleh": oleh, "diubah_pada": sekarang().isoformat(timespec="seconds")})
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_lokasi)], nilai)


def _nama_tampil(t):
    teks = f"{IKON.get(t['jenis'], '📍')} {t['jenis']}"
    if t.get("nama"):
        teks += f" — {t['nama']}"
    if t.get("nama_pic"):
        teks += f" ({t['nama_pic']})"
    return teks


PESAN_KURANG_TEPAT = ("Ketepatan titik ini tidak bisa dijamin {m} m ({sebab}). Supaya tepat: di Google Maps tekan lama "
                      "titik lokasinya, lalu salin tautan Bagikan dari pin itu, atau salin angka koordinatnya "
                      "(contoh -7.657812, 109.640516) dan tempel di sini.")


def _tentukan_titik(link, alamat):
    """(lat, lng, akurasi_m, alamat_dari_tautan). Titik yang ketepatannya > MAKS_METER atau tidak diketahui -> ValueError.
    Tautan/koordinat diutamakan; alamat saja hanya diterima bila Google memberi titik setepat gedung (ROOFTOP)."""
    if str(link).strip():
        i = info_tautan(link)
        if not i:
            if GALAT["google"]:
                raise ValueError(GALAT["google"])
            raise ValueError("Tautan itu tidak bisa dibaca otomatis. Di Google Maps tekan lama titiknya, salin angka "
                             "koordinat yang muncul (contoh -7.657812, 109.640516) dan tempel di sini.")
        if i["akurasi"] is None or i["akurasi"] > MAKS_METER:
            sebab = "tautan hanya berisi pusat tampilan peta atau nama tempat, bukan pin"
            raise ValueError(PESAN_KURANG_TEPAT.format(m=MAKS_METER, sebab=sebab))
        return i["lat"], i["lng"], i["akurasi"], i["alamat"]
    if _rapi(alamat):
        if KUNCI["google"]:
            g = google_geocode(address=_rapi(alamat), components="country:ID")
            if g and g[3] == "ROOFTOP":
                return g[0], g[1], 5, ""
            if GALAT["google"]:
                raise ValueError(GALAT["google"])
        raise ValueError(PESAN_KURANG_TEPAT.format(m=MAKS_METER, sebab="titik hanya dicari dari alamat"))
    raise ValueError("Isi tautan Google Maps atau koordinat lokasi.")


def tampil(st, sh, nama_customer, kunci_c, nama_pic_opsi, pengguna, boleh_ubah=True):
    """Bagian 'Lokasi' satu customer: peta Google, daftar titik, tambah dan ubah lokasi."""
    try:
        ws = ws_lokasi(sh)
        baris = baca(ws)
    except Exception as e:   # noqa: BLE001
        st.error(f"Gagal membuka data lokasi: {e}")
        return
    titik = titik_customer(baris, kunci_c)
    st.markdown(f"**Lokasi ({len(titik)})** · AMP, kantor, rumah")
    if not titik:
        st.caption("Belum ada lokasi tersimpan untuk customer ini. Tambahkan lewat 'Tambah lokasi' di bawah.")
    else:
        label = {str(t["id"]): _nama_tampil(t) for t in titik}
        c1, c2 = st.columns([3, 1])
        pilih = c1.selectbox("Lokasi yang ditampilkan", list(label), format_func=lambda i: label[i],
                             key=f"lok_pilih_{kunci_c}")
        sat = c2.toggle("Satelit", key=f"lok_sat_{kunci_c}", help="Citra satelit, berguna untuk melihat area AMP.")
        t = next(x for x in titik if str(x["id"]) == pilih)
        st.components.v1.html(html_peta(t["lat"], t["lng"], sat), height=440)
        if t.get("alamat"):
            st.caption(f"📍 {t['alamat']}")
        if t.get("catatan"):
            st.caption(t["catatan"])
        b1, b2, b3 = st.columns(3)
        b1.link_button("Buka di Google Maps", tautan_peta(t["lat"], t["lng"]), width="stretch")
        b2.link_button("Rute ke sini", tautan_rute(t["lat"], t["lng"]), width="stretch")
        if len(titik) > 1:
            b3.link_button("Semua titik (rute)", tautan_semua([(x["lat"], x["lng"]) for x in titik]),
                           width="stretch", help="Membuka semua lokasi customer ini di Google Maps (maksimal 10 titik).")
        st.dataframe([{"No": i + 1, "Jenis": x["jenis"], "Nama tempat": x["nama"], "PIC": x["nama_pic"], "Alamat": x["alamat"],
                       "Koordinat": f"{x['lat']:.6f}, {x['lng']:.6f}"} for i, x in enumerate(titik)],
                     hide_index=True, width="stretch")
    if not boleh_ubah:
        return
    pic = [""] + list(nama_pic_opsi)
    with st.expander("Tambah lokasi"):
        with st.form(f"lok_tambah_{kunci_c}", clear_on_submit=True):
            a, b = st.columns(2)
            jenis = a.selectbox("Jenis", JENIS)
            nama = b.text_input("Nama tempat (opsional)", placeholder="mis. AMP Cilacap, Rumah Pak Budi")
            p = st.selectbox("PIC terkait (opsional)", pic, accept_new_options=True,
                             help="Daftar kontak PIC customer ini dan customer lain dalam grupnya. Nama baru boleh diketik.")
            alamat = st.text_area("Alamat (opsional)", height=70)
            link = st.text_input("Tautan Google Maps atau koordinat",
                                 placeholder="Tempel tautan dari Google Maps, atau ketik: -7.7285, 109.0150",
                                 help="Di Google Maps: tekan lama titik lokasi → Bagikan → Salin tautan. "
                                      f"Titik harus tepat ≤ {MAKS_METER} m: pakai tautan dari pin atau koordinat angka.")
            cat = st.text_input("Catatan (opsional)")
            if st.form_submit_button("Simpan lokasi", type="primary"):
                try:
                    lat, lng, akurasi, alamat_tautan = _tentukan_titik(link, alamat)
                    if not _rapi(alamat):   # alamat kosong: ambil dari tautan, atau dari titik petanya
                        alamat = alamat_tautan or alamat_dari_titik(lat, lng)
                    tambah_lokasi(ws, {"nama_customer": nama_customer, "jenis": jenis, "nama": nama, "nama_pic": p,
                                       "alamat": alamat, "lat": lat, "lng": lng, "link": link, "catatan": cat},
                                  pengguna["username"])
                except ValueError as e:
                    st.error(str(e))
                except Exception as e:   # noqa: BLE001
                    st.error(f"Gagal menyimpan: {e}")
                else:
                    st.session_state["pesan"] = f"Lokasi disimpan (ketepatan sekitar ±{akurasi} m)."
                    st.rerun()
    if titik:
        with st.expander("Ubah / sembunyikan lokasi"):
            idl = st.selectbox("Pilih lokasi", list(label), format_func=lambda i: label[i], key=f"lok_ubah_{kunci_c}")
            e = next(x for x in titik if str(x["id"]) == idl)
            with st.form(f"lok_form_ubah_{kunci_c}_{idl}"):
                a, b = st.columns(2)
                jenis_e = a.selectbox("Jenis", JENIS, index=JENIS.index(e["jenis"]) if e["jenis"] in JENIS else 0)
                nama_e = b.text_input("Nama tempat", value=str(e.get("nama", "")))
                pic_e = pic + ([e["nama_pic"]] if e["nama_pic"] and e["nama_pic"] not in pic else [])
                p_e = st.selectbox("PIC terkait", pic_e, index=pic_e.index(e["nama_pic"]) if e["nama_pic"] in pic_e else 0,
                                   accept_new_options=True)
                alamat_e = st.text_area("Alamat", value=str(e.get("alamat", "")), height=70)
                link_e = st.text_input("Tautan Google Maps atau koordinat baru (kosongkan bila titik tidak berubah)")
                cat_e = st.text_input("Catatan", value=str(e.get("catatan", "")))
                sembunyi = st.checkbox("Sembunyikan lokasi ini (tidak dihapus)")
                if st.form_submit_button("Simpan perubahan"):
                    lat, lng = e["lat"], e["lng"]
                    try:
                        if str(link_e).strip():
                            lat, lng, _ak, alamat_t = _tentukan_titik(link_e, "")
                            if not _rapi(alamat_e):
                                alamat_e = alamat_t or alamat_dari_titik(lat, lng)
                        ubah_lokasi(ws, idl, {"nama_customer": nama_customer, "jenis": jenis_e, "nama": nama_e,
                                              "nama_pic": p_e, "alamat": alamat_e, "lat": lat, "lng": lng,
                                              "link": link_e or e.get("link", ""), "catatan": cat_e},
                                    pengguna["username"], aktif="tidak" if sembunyi else "ya")
                    except ValueError as err:
                        st.error(str(err))
                    except Exception as err:   # noqa: BLE001
                        st.error(f"Gagal menyimpan: {err}")
                    else:
                        st.session_state["pesan"] = "Lokasi diperbarui."
                        st.rerun()


# ---------------- Peta gabungan semua customer ----------------
WARNA = {"AMP": "#d93025", "Kantor": "#1a73e8", "Rumah": "#188038", "Lainnya": "#f29900"}


def semua_titik(baris):
    """Semua lokasi aktif dengan koordinat valid, lintas customer."""
    hasil = []
    for r in baris:
        if str(r.get("aktif", "")).strip().lower() == "tidak":
            continue
        lat, lng = _angka(r.get("lat")), _angka(r.get("lng"))
        if lat is None or lng is None or not _valid(lat, lng):
            continue
        hasil.append({**r, "lat": lat, "lng": lng})
    return hasil


def _data_js(titik):
    import json
    data = [{"lat": t["lat"], "lng": t["lng"], "jenis": t["jenis"], "customer": t["nama_customer"],
             "nama": t.get("nama", ""), "pic": t.get("nama_pic", ""), "alamat": t.get("alamat", ""),
             "warna": WARNA.get(t["jenis"], WARNA["Lainnya"])} for t in titik]
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


_ISI_POPUP = """function isi(t){var e=function(s){var d=document.createElement('div');d.textContent=s||'';return d.innerHTML};
 var h='<b>'+e(t.customer)+'</b><br>'+e(t.jenis)+(t.nama?' — '+e(t.nama):'')+(t.pic?'<br>PIC: '+e(t.pic):'')+(t.alamat?'<br>'+e(t.alamat):'');
 return h+'<br><a target="_blank" href="https://www.google.com/maps/search/?api=1&query='+t.lat+','+t.lng+'">Buka di Google Maps</a> · <a target="_blank" href="https://www.google.com/maps/dir/?api=1&destination='+t.lat+','+t.lng+'">Rute</a>'}"""


def html_peta_gabungan(titik, api_key="", tinggi=560, pilih=None):
    """Peta semua titik. Dengan API key Google Maps -> peta Google; tanpa key -> Leaflet dengan peta OpenStreetMap.
    pilih = indeks titik yang disorot: titiknya menyala (berdenyut), peta fokus ke sana dan keterangannya terbuka."""
    data = _data_js(titik)
    pilih = pilih if isinstance(pilih, int) and 0 <= pilih < len(titik) else -1
    legenda = "".join(f'<span style="margin-right:12px"><i style="display:inline-block;width:11px;height:11px;border-radius:50%;'
                      f'background:{w};margin-right:4px"></i>{j}</span>' for j, w in WARNA.items())
    kepala = ('<style>html,body{margin:0;font:13px sans-serif}#p{height:%dpx;border-radius:8px}'
              '#l{padding:4px 2px}'
              '.nyala{width:22px;height:22px;border-radius:50%%;background:#ffeb3b;border:3px solid #fff;'
              'box-shadow:0 0 0 0 rgba(255,193,7,.9);animation:dn 1.4s infinite}'
              '@keyframes dn{0%%{box-shadow:0 0 0 0 rgba(255,193,7,.9)}70%%{box-shadow:0 0 0 22px rgba(255,193,7,0)}'
              '100%%{box-shadow:0 0 0 0 rgba(255,193,7,0)}}</style><div id="l">%s</div><div id="p"></div>' % (tinggi - 24, legenda))
    if api_key:
        skrip = f"""<script>{_ISI_POPUP}
var D={data};
function init(){{var m=new google.maps.Map(document.getElementById('p'),{{mapTypeControl:true,streetViewControl:false,center:{{lat:-7.2,lng:109.5}},zoom:8}});
var b=new google.maps.LatLngBounds(),w=new google.maps.InfoWindow();
D.forEach(function(t){{var k=new google.maps.Marker({{position:{{lat:t.lat,lng:t.lng}},map:m,title:t.customer+' — '+t.jenis,
icon:{{path:google.maps.SymbolPath.CIRCLE,scale:9,fillColor:t.warna,fillOpacity:1,strokeColor:'#fff',strokeWeight:2}}}});
k.addListener('click',function(){{w.setContent(isi(t));w.open(m,k)}});b.extend(k.getPosition());t.k=k}});
var P={pilih};
if(P>=0){{var t=D[P];t.k.setIcon({{path:google.maps.SymbolPath.CIRCLE,scale:14,fillColor:'#ffeb3b',fillOpacity:1,strokeColor:t.warna,strokeWeight:4}});
t.k.setZIndex(9999);t.k.setAnimation(google.maps.Animation.BOUNCE);m.setCenter(t.k.getPosition());m.setZoom(16);
w.setContent(isi(t));w.open(m,t.k)}}
else if(D.length>1)m.fitBounds(b,40);else if(D.length==1){{m.setCenter(b.getCenter());m.setZoom(15)}}}}
</script><script async src="https://maps.googleapis.com/maps/api/js?key={quote(api_key)}&callback=init"></script>"""
    else:
        skrip = f"""<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<script>{_ISI_POPUP}
var D={data};var m=L.map('p').setView([-7.2,109.5],8);
L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',{{maxZoom:19,attribution:'&copy; OpenStreetMap'}}).addTo(m);
var g=[];D.forEach(function(t){{var k=L.circleMarker([t.lat,t.lng],{{radius:9,color:'#fff',weight:2,fillColor:t.warna,fillOpacity:1}}).addTo(m);
k.bindPopup(isi(t));g.push([t.lat,t.lng])}});
var P={pilih};
if(P>=0){{var t=D[P];var n=L.marker([t.lat,t.lng],{{zIndexOffset:1000,icon:L.divIcon({{className:'',html:'<div class="nyala"></div>',iconSize:[28,28],iconAnchor:[14,14],popupAnchor:[0,-12]}})}}).addTo(m);
n.bindPopup(isi(t));m.setView([t.lat,t.lng],16);n.openPopup()}}
else if(g.length>1)m.fitBounds(g,{{padding:[40,40]}});else if(g.length==1)m.setView(g[0],15);</script>"""
    return kepala + skrip


def tampil_gabungan(st, sh, api_key=""):
    """Menu 'Peta lokasi': semua AMP, kantor, rumah dari semua customer dalam satu peta."""
    try:
        titik = semua_titik(baca(ws_lokasi(sh)))
    except Exception as e:   # noqa: BLE001
        st.error(f"Gagal membuka data lokasi: {e}")
        return
    if not titik:
        st.info("Belum ada lokasi tersimpan. Tambahkan dari Aktivitas → Per customer → Lokasi.")
        return
    jenis = st.multiselect("Jenis lokasi", JENIS, default=JENIS, key="pg_jenis")
    # kotak pencarian ada tepat di atas tabel; nilainya dibaca di sini supaya peta ikut tersaring
    cari = str(st.session_state.get("pg_cari", "")).strip().lower()
    kata = cari.split()

    def cocok(t):
        teks = " ".join(str(t.get(k, "")) for k in ("nama_customer", "jenis", "nama", "nama_pic", "alamat", "catatan")).lower()
        return all(k in teks for k in kata)   # semua kata harus ada, urutan bebas
    tampil = [t for t in titik if t["jenis"] in jenis and cocok(t)]
    st.caption(f"{len(tampil)} dari {len(titik)} lokasi · {len({kunci_nama(t['nama_customer']) for t in tampil})} customer"
               + (f" · pencarian: “{cari}”" if cari else ""))
    if not tampil:
        st.warning("Tidak ada lokasi yang cocok. Ubah kata pencarian atau jenis lokasi.")
        st.text_input("🔍 Cari customer, nama tempat, PIC, atau alamat", key="pg_cari")
        return
    # kunci tabel ikut filter, supaya pilihan baris lama tidak menunjuk titik yang salah setelah filter berubah
    import hashlib
    kunci_tbl = "pg_tabel_" + hashlib.md5(f"{sorted(jenis)}|{cari}|{len(tampil)}".encode()).hexdigest()[:10]
    pilih = None
    try:
        baris = st.session_state.get(kunci_tbl, {}).get("selection", {}).get("rows", [])
        pilih = int(baris[0]) if baris else None
    except Exception:   # noqa: BLE001
        pilih = None
    if pilih is None and cari and len(tampil) == 1:   # hasil pencarian tinggal satu -> langsung disorot
        pilih = 0
    st.components.v1.html(html_peta_gabungan(tampil, api_key, pilih=pilih), height=570)
    if not api_key:
        st.caption("Peta ini memakai OpenStreetMap. Untuk tampilan Google Maps penuh, isi `google_maps_api_key` di Secrets.")
    st.text_input("🔍 Cari customer, nama tempat, PIC, atau alamat", key="pg_cari",
                  placeholder="mis. panca, AMP cilacap, pak agus", help="Peta dan tabel ikut tersaring. Beberapa kata boleh, urutan bebas.")
    st.caption("Klik satu baris di tabel untuk menyorot titiknya di peta; klik lagi untuk melepas.")
    st.dataframe([{"No": i + 1, "Customer": t["nama_customer"], "Jenis": t["jenis"], "Nama tempat": t.get("nama", ""),
                   "PIC": t.get("nama_pic", ""), "Alamat": t.get("alamat", ""),
                   "Google Maps": tautan_peta(t["lat"], t["lng"])} for i, t in enumerate(tampil)],
                 hide_index=True, width="stretch", key=kunci_tbl, on_select="rerun", selection_mode="single-row",
                 column_config={"Google Maps": st.column_config.LinkColumn("Google Maps", display_text="Buka")})
