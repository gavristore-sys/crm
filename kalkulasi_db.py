"""Harga aspal, biaya per ton, dan kas jalan otomatis di database CRM (dipakai lewat kalkulasi.py, mis. klk.harga_dari_db)."""
import copy
import re
import time

from kalkulasi import _tanggal, _ws, baca, sekarang


# ---------- harga aspal & biaya per ton di database CRM (menggantikan sheet 'harga aspal' dan 'biaya') ----------
KOLOM_HARGA = ["tgl_masuk", "usd", "kurs", "dipakai", "stok_cabang", "keterangan"]
KOLOM_BIAYA = ["tahun", "sewa_terminal", "retribusi", "kendaraan", "bongkar_kapal", "karyawan", "operasional"]


def ws_harga(sh):
    return _ws(sh, "HargaAspal", KOLOM_HARGA, 500)


def ws_biaya(sh):
    return _ws(sh, "BiayaTon", KOLOM_BIAYA, 50)


def _num(v):
    try:
        t = str(v).strip().replace(",", ".")
        return float(t) if t else None
    except ValueError:
        return None


def harga_dari_db(sh):
    """Stok masuk dari tab HargaAspal, bentuk sama dengan parse_harga(); [] bila kosong."""
    hasil = []
    for r in baca(ws_harga(sh)):
        tgl, usd, kurs = _tanggal(r.get("tgl_masuk")), _num(r.get("usd")), _num(r.get("kurs"))
        if not tgl or usd is None or kurs is None:
            continue
        hasil.append({"tgl_masuk": tgl, "usd": usd, "kurs": kurs, "stok_cabang": str(r.get("stok_cabang") or "").strip(),
                      "keterangan": str(r.get("keterangan") or "").strip(), "dipakai": str(r.get("dipakai") or "").strip()})
    return hasil


def biaya_dari_db(sh):
    """Biaya per ton tahun terbaru dari tab BiayaTon, {kode: angka}; {} bila kosong."""
    baris = [r for r in baca(ws_biaya(sh)) if _num(r.get("tahun")) is not None]
    if not baris:
        return {}
    r = max(baris, key=lambda x: _num(x["tahun"]))
    return {k: _num(r.get(k)) for k in KOLOM_BIAYA[1:] if _num(r.get(k)) is not None}


def simpan_tabel(ws, kolom, baris):
    """Ganti seluruh isi tab kecil (header tetap) dengan baris (list of dict)."""
    _C.clear()
    isi = [["" if r.get(k) is None else r.get(k) for k in kolom] for r in baris]
    if hasattr(ws, "ganti_isi"):   # PostgreSQL: satu transaksi
        ws.ganti_isi(isi)
        return
    n = len(ws.get_all_values())
    if n > 1:
        ws.delete_rows(2, n)
    if baris:
        ws.append_rows([["" if r.get(k) is None else r.get(k) for k in kolom] for r in baris])


def simpan_biaya(ws, tahun, nilai):
    """Perbarui/tambah baris biaya untuk satu tahun; tahun lain tetap."""
    lain = [r for r in baca(ws) if _num(r.get("tahun")) is not None and int(_num(r["tahun"])) != int(tahun)]
    baru = {"tahun": int(tahun)}
    baru.update({k: nilai.get(k) for k in KOLOM_BIAYA[1:]})
    simpan_tabel(ws, KOLOM_BIAYA, lain + [baru])



# ---------- kas jalan otomatis: parameter rute + harga Dexlite Jawa Tengah awal bulan (rumus di kaskalk.py) ----------
KOLOM_RUTE = ["customer", "amp", "jarak_km", "waktu_bongkar", "waktu_khusus", "jam_seberang", "bi_bongkar", "bi_pos_pelabuhan",
              "bi_timbang_amp", "bi_tambal_ban", "bi_keamanan", "bi_tol", "bi_laborat", "bi_dllaj", "bi_mel", "bi_retribusi",
              "bi_penyeberangan", "bi_lain", "jtl_isi", "aktif"]
KOLOM_DEXLITE = ["bulan", "harga", "keterangan"]
KOLOM_KASPARAM = ["kode", "nilai", "keterangan"]
KASPARAM_BAWAAN = [("umk", 2773184, "UMK Kab. Cilacap (dasar komisi sopir/kernet)"), ("jtl_isi", 3, "Km per liter, muatan isi"),
                   ("jtl_kosong", 3.5, "Km per liter, kosong"), ("kecepatan", 40, "Kecepatan rata-rata (km/jam)"),
                   ("uang_makan", 12500, "Tarif uang makan sekali makan")]


def ws_rute(sh):
    return _ws(sh, "KasRute", KOLOM_RUTE, 200)


def ws_dexlite(sh):
    return _ws(sh, "HargaDexlite", KOLOM_DEXLITE, 200)


def ws_kasparam(sh):
    return _ws(sh, "KasParam", KOLOM_KASPARAM, 50)


def dexlite_dari_db(sh):
    """[{bulan 'TTTT-BB', harga, keterangan}] dari tab HargaDexlite, terbaru dulu."""
    hasil = []
    for r in baca(ws_dexlite(sh)):
        b, h = str(r.get("bulan") or "").strip()[:7], _num(r.get("harga"))
        if re.match(r"\d{4}-\d{2}$", b) and h:
            hasil.append({"bulan": b, "harga": h, "keterangan": str(r.get("keterangan") or "").strip()})
    return sorted(hasil, key=lambda x: x["bulan"], reverse=True)


def dexlite_berlaku(daftar, bulan=None):
    """Harga Dexlite untuk bulan ini: baris dengan bulan terbaru yang <= bulan ini. None bila belum ada."""
    bulan = bulan or sekarang().strftime("%Y-%m")
    return next((x for x in daftar if x["bulan"] <= bulan), None)


def kasparam_dari_db(sh):
    p = {k: v for k, v, _ in KASPARAM_BAWAAN}
    for r in baca(ws_kasparam(sh)):
        n = _num(r.get("nilai"))
        if str(r.get("kode") or "").strip() in p and n is not None:
            p[str(r["kode"]).strip()] = n
    return p


def rute_dari_db(sh):
    return [r for r in baca(ws_rute(sh)) if str(r.get("customer") or "").strip() and str(r.get("aktif") or "YA").strip().upper() != "TIDAK"]


def hitung_semua(rute, dexlite, param):
    """Hitung kas jalan tiap rute. Mengembalikan list dict {customer, amp, jarak_km, rit_1516, rit_1718, rit_1920, rinci...}."""
    import kaskalk
    p = {**param, "dexlite": dexlite}
    hasil = []
    for r in rute:
        h = kaskalk.hitung_rute(r, p)
        j = _num(r.get("jarak_km"))
        hasil.append({"customer": str(r["customer"]).strip(), "amp": str(r.get("amp") or "").strip(),
                      "jarak_km": j if j is not None else "", **h})
    return hasil


def ongkos_dari_db(sh, bulan=None):
    """(ongkos, judul) seperti parse_kas(), dihitung dari rute + Dexlite berlaku; ([], '') bila rute atau harga Dexlite belum ada."""
    rute, dex = rute_dari_db(sh), dexlite_berlaku(dexlite_dari_db(sh), bulan)
    if not rute or not dex:
        return [], ""
    hs = hitung_semua(rute, dex["harga"], kasparam_dari_db(sh))
    ongkos = [{k: x[k] for k in ("customer", "amp", "jarak_km", "rit_1516", "rit_1718", "rit_1920")} for x in hs]
    judul = f"RINCIAN KAS JALAN KE AMP (dihitung otomatis; Dexlite Rp {int(dex['harga']):,} berlaku sejak {dex['bulan']})".replace(",", ".")
    return ongkos, judul


# ---------- tembolok singkat (60 dtk): tab Kalkulasi Harga membaca banyak tabel di setiap klik; simpan_tabel membersihkannya ----------
_C = {}


def _tembolok(fn):
    def bungkus(sh, *a, **kw):
        k = (fn.__name__, a, tuple(sorted(kw.items())))
        t = _C.get(k)
        if t and time.time() - t[0] < 60:
            return copy.deepcopy(t[1])
        v = fn(sh, *a, **kw)
        _C[k] = (time.time(), copy.deepcopy(v))
        return v
    bungkus.__name__ = fn.__name__
    bungkus.__doc__ = fn.__doc__
    return bungkus


for _n in ("harga_dari_db", "biaya_dari_db", "dexlite_dari_db", "kasparam_dari_db", "rute_dari_db", "ongkos_dari_db"):
    globals()[_n] = _tembolok(globals()[_n])
