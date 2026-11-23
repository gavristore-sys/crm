"""Rekap volume dan penjualan: tunai vs kredit.
Tunai = kwitansi yang pembayaran pertamanya paling lama 1 hari setelah tanggal kwitansi (sama dengan aturan di Rencana vs realisasi).
Kredit = selain itu (termasuk yang belum ada pembayarannya). Volume dari surat jalan (tanggal DO), nilai dari kwitansi."""
import datetime

from suratjalan import angka

BATAS_TUNAI_HARI = 1
TUNAI, KREDIT, BELUM_KWT, TANPA_KWT = "Tunai", "Kredit", "Belum dikwitansi", "Tanpa kwitansi"


def _tgl(x):
    try:
        return datetime.date.fromisoformat(str(x or "").strip()[:10])
    except ValueError:
        return None


def kategori_kwitansi(kwt, byr, batas=BATAS_TUNAI_HARI):
    """{no_kwt: (kategori, sudah_ada_pembayaran)}"""
    tgl_kwt = {str(k.get("no_kwt", "")).strip(): _tgl(k.get("tgl_kwt")) for k in kwt}
    paling_awal = {}
    for b in byr:
        if str(b.get("btl_byr") or "").strip():
            continue
        n = str(b.get("no_kwt", "")).strip()
        t = _tgl(b.get("tgl_bayar")) or _tgl(b.get("tgl_rk"))
        dk = tgl_kwt.get(n)
        if not t or not dk:
            continue
        sel = (t - dk).days
        paling_awal[n] = min(paling_awal.get(n, sel), sel)
    hasil = {}
    for n in tgl_kwt:
        if n in paling_awal:
            hasil[n] = (TUNAI if paling_awal[n] <= batas else KREDIT, True)
        else:
            hasil[n] = (KREDIT, False)
    return hasil


def rekap(siklus, sj_list, kwt, byr):
    """Baris dasar: [{bulan, tgl, customer, kategori, kg, nilai, belum_bayar}] (gabungkan sendiri dengan pandas).
    tgl = tanggal surat jalan (YYYY-MM-DD), dipakai untuk saringan periode."""
    kat = kategori_kwitansi(kwt, byr)
    harga = {str(s.get("no_do", "")).strip(): angka(s.get("harga_po")) for s in sj_list}
    dihitung, baris = set(), []
    for r in siklus:
        bulan = str(r.get("tgl_do", ""))[:7]
        if len(bulan) != 7 or not bulan[:4].isdigit():
            continue
        cust = r.get("n_cus", "")
        tgl = str(r.get("tgl_do", ""))[:10]
        rinci = r.get("kwt_rinci") or []
        if r.get("menunggu") == "Tanpa kwitansi":
            baris.append({"bulan": bulan, "tgl": tgl, "customer": cust, "kategori": TANPA_KWT, "kg": r["kg"], "nilai": 0.0, "marketing": r.get("n_mkt", ""), "belum_bayar": False})
            continue
        if not rinci:
            est = r["kg"] * harga.get(r["no_do"], 0.0)
            baris.append({"bulan": bulan, "tgl": tgl, "customer": cust, "kategori": BELUM_KWT, "kg": r["kg"], "nilai": est, "marketing": r.get("n_mkt", ""), "belum_bayar": False})
            continue
        kats = [kat.get(n, (KREDIT, False))[0] for n, _, _ in rinci]
        k_sj = TUNAI if all(k == TUNAI for k in kats) else KREDIT
        baris.append({"bulan": bulan, "tgl": tgl, "customer": cust, "kategori": k_sj, "kg": r["kg"], "nilai": 0.0,
                      "marketing": r.get("n_mkt", ""), "belum_bayar": any(not kat.get(n, (KREDIT, False))[1] for n, _, _ in rinci)})
        for n, nilai, _ in rinci:
            if n in dihitung:
                continue
            dihitung.add(n)
            k_, ada = kat.get(n, (KREDIT, False))
            baris.append({"bulan": bulan, "tgl": tgl, "customer": cust, "kategori": k_, "kg": 0.0, "nilai": nilai, "marketing": r.get("n_mkt", ""), "belum_bayar": not ada})
    return baris
