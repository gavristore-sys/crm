"""Pemetaan nama marketing: nilai n_mkt di permohonan kwitansi (DBT002_mhn) -> nama marketing baku.
Bawaannya setiap n_mkt berdiri sendiri (tanpa digabung). Penggabungan hanya dilakukan admin lewat tabel 'MappingMarketing'
(kolom alias, nama). Kemiripan ejaan hanya petunjuk, tidak pernah diterapkan otomatis (mis. YESSI dan YOSIE orang berbeda)."""
import difflib

NAMA_TAB = "MappingMarketing"
KOLOM = ["alias", "nama"]


def kunci(n):
    """Nama marketing rapi: huruf besar, spasi ganda dibuang. Kosong / NULL -> ''."""
    s = " ".join(str("" if n is None else n).upper().split())
    return "" if s in ("NULL", "NONE", "-") else s


def ws_map(sh):
    import gspread
    from sheets_io import pastikan_kolom
    try:
        ws = sh.worksheet(NAMA_TAB)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(NAMA_TAB, rows=200, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca_peta(baris):
    """{kunci(alias): nama baku} dari baris tabel; baris tanpa alias atau tanpa nama dilewati."""
    peta = {}
    for r in baris:
        a, n = kunci(r.get("alias")), kunci(r.get("nama"))
        if a and n:
            peta[a] = n
    return peta


def baku(n_mkt, peta):
    """Nama marketing baku untuk nilai n_mkt; '' bila kosong."""
    k = kunci(n_mkt)
    return peta.get(k, k) if k else ""


def gabung_edit(peta, diedit):
    """Peta baru: peta lama + isian admin untuk alias yang ditampilkan ({alias: nama}). Nama kosong atau sama dengan alias
    (tidak digabung) dihapus dari peta. Alias yang tidak ditampilkan dibiarkan."""
    baru = dict(peta)
    for a, n in diedit.items():
        a, n = kunci(a), kunci(n)
        if not a:
            continue
        if not n or n == a:
            baru.pop(a, None)
        else:
            baru[a] = n
    return baru


def baris_tabel(peta):
    return [[a, n] for a, n in sorted(peta.items())]


def petunjuk_mirip(nama_list, batas=0.85):
    """Pasangan nama yang ejaannya mirip, [(a, b, rasio)]. HANYA petunjuk untuk admin; bisa orang berbeda."""
    ns = sorted({kunci(n) for n in nama_list if kunci(n)})
    hasil = []
    for i, a in enumerate(ns):
        for b in ns[i + 1:]:
            r = difflib.SequenceMatcher(None, a, b).ratio()
            if r >= batas:
                hasil.append((a, b, round(r, 2)))
    return sorted(hasil, key=lambda x: -x[2])
