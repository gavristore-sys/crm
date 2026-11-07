"""Biaya kendaraan rinci (Laporan Rinci Biaya Kendaraan dari program kendaraan). Nomor transaksi berakhiran A = administrasi
(PKB, STNK, KEUR), P = pemeliharaan. Baris ditautkan ke Data Biaya (kas kecil) lewat nopol, jumlah, tanggal terdekat dan kategori."""
import datetime
import io
import json
import os
import re

from biaya_kas import norm_pol, kategori as _kat_kas

KOLOM = ["id", "trx", "jenis", "tgl", "no_pol", "kode", "nama", "qty", "harga", "total", "kategori", "bukti_kas", "sumber"]
JENIS_NAMA = {"A": "Administrasi", "P": "Pemeliharaan"}


def kategori(jenis, nama):
    if jenis == "A":
        return "Perizinan"
    return _kat_kas("5115003", nama)


def _tgl(s):
    s = str(s).strip()
    for f in ("%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s[:10], f).date().isoformat()
        except ValueError:
            pass
    return ""


def parse_xlsx(data):
    """Isi file Laporan Rinci (xlsx) -> daftar baris."""
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(data), data_only=True).active
    out, trx = [], ""
    for r in ws.iter_rows(values_only=True):
        a = r[0]
        if isinstance(a, str) and a.startswith("Nomor Transaksi"):
            trx = a.split(":", 1)[1].strip()
        elif isinstance(a, (int, float)) and trx and len(r) >= 8 and r[1]:
            jenis = trx[-1].upper() if trx[-1:].upper() in ("A", "P") else "P"
            nama = str(r[4] or "").strip()
            out.append({"trx": trx, "jenis": jenis, "tgl": _tgl(r[2]), "no_pol": str(r[1]).strip(), "kode": str(r[3] or "").strip(),
                        "nama": nama, "qty": str(r[5] or 0).rstrip("0").rstrip(".") if r[5] is not None else "0",
                        "harga": str(int(float(r[6] or 0))), "total": str(int(float(r[7] or 0))), "kategori": kategori(jenis, nama),
                        "bukti_kas": "", "sumber": ""})
    return out


def _kunci(r):
    return (str(r["trx"]), norm_pol(r["no_pol"]), str(r["kode"]), str(r["nama"]).strip().lower(), str(r["tgl"]), int(float(r["total"] or 0)))


def gabung(lama, baru, sumber=""):
    ada = {}
    for r in lama:
        ada[_kunci(r)] = ada.get(_kunci(r), 0) + 1
    pakai, hasil, n = {}, [dict(r) for r in lama], 0
    for r in baru:
        k = _kunci(r)
        pakai[k] = pakai.get(k, 0) + 1
        if pakai[k] <= ada.get(k, 0):
            continue
        d = {c: r.get(c, "") for c in KOLOM}
        d["sumber"] = d["sumber"] or sumber
        hasil.append(d)
        n += 1
    hasil.sort(key=lambda r: (str(r["tgl"]), str(r["trx"])))
    for i, r in enumerate(hasil, 1):
        r["id"] = str(i)
    return hasil, n


def hubungkan(baris, kas, maks_hari=7):
    """Isi bukti_kas tiap baris dengan No. Bukti kas kecil yang cocok: nopol sama, jumlah sama, kategori sama, tanggal terdekat
    (selisih paling banyak maks_hari hari); satu baris kas hanya dipakai sekali. Mengembalikan (baris_baru, jumlah_tertaut)."""
    idx = {}
    for i, k in enumerate(kas):
        try:
            j = int(float(k.get("jumlah") or 0))
            d = datetime.date.fromisoformat(str(k["tgl"])[:10])
        except (ValueError, KeyError):
            continue
        idx.setdefault((j, k.get("kategori", "")), []).append((i, norm_pol(str(k.get("no_pol", "")) + str(k.get("keterangan", ""))), d, k))
    pasangan = []
    for i, r in enumerate(baris):
        try:
            j = int(float(r["total"] or 0))
            d = datetime.date.fromisoformat(str(r["tgl"])[:10])
        except (ValueError, KeyError):
            continue
        pol = norm_pol(r["no_pol"])
        for ki, teks, kd, k in idx.get((j, r["kategori"]), []):
            sel = abs((kd - d).days)
            if pol in teks and sel <= maks_hari:
                pasangan.append((sel, i, ki, k["bukti"]))
    pasangan.sort()   # selisih tanggal terkecil didahulukan
    pakai, hasil, n, bukti, dipakai = set(), [], 0, {}, set()
    for sel, i, ki, bk in pasangan:
        if i in bukti or ki in pakai:
            continue
        bukti[i] = bk
        pakai.add(ki)
    for i, r in enumerate(baris):
        x = dict(r)
        x["bukti_kas"] = bukti.get(i, "")
        n += 1 if i in bukti else 0
        hasil.append(x)
    return hasil, n


def untuk_laporan(baris):
    """Tidak dipakai laporan: yang diakui hanya data kas kecil. Fungsi ini hanya untuk pemeriksaan baris Excel yang belum ada di kas."""
    out = []
    for r in baris:
        if r.get("bukti_kas"):
            continue
        out.append({"tgl": r["tgl"], "bukti": r["trx"], "akun": "Biaya kendaraan " + JENIS_NAMA.get(r["jenis"], ""),
                    "keterangan": r["nama"], "jumlah": r["total"], "kategori": r["kategori"], "no_pol": r["no_pol"],
                    "sumber": "Biaya kendaraan"})
    return out


def data_awal():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "biaya_kendaraan_awal.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def ws_bk(sh):
    from kalkulasi import _ws
    return _ws(sh, "BiayaKendaraan", KOLOM, 1000)


def baca(sh):
    out = []
    for r in ws_bk(sh).get_all_records(numericise_ignore=["all"]):
        d = {k: ("" if r.get(k) is None else str(r.get(k))).strip() for k in KOLOM}
        if d["tgl"]:
            out.append(d)
    return out


def simpan(sh, baris):
    import kalkulasi_db as db
    db.simpan_tabel(ws_bk(sh), KOLOM, baris)


def _rp(v):
    return "-" if v is None else f"{float(v):,.0f}".replace(",", ".")


def _n(v):
    try:
        return float(str(v).replace(",", "") or 0)
    except ValueError:
        return 0.0


def panel_biaya_kendaraan(sh, admin=False):
    import pandas as pd
    import streamlit as st
    import biaya_kas as B
    baris = baca(sh)
    kas = B.baca(sh)
    if not baris:
        st.info("Biaya kendaraan rinci masih kosong.")
        if admin:
            if st.button("Isi data awal (Laporan Rinci 1 Jan - 7 Nov 2026, 450 baris)", key="bk_awal"):
                gab = gabung([], data_awal(), "Laporan Rinci 07-11-2026")[0]
                simpan(sh, hubungkan(gab, kas)[0])
                st.rerun()
            _unggah(sh, [], kas)
        return
    df = pd.DataFrame(baris)
    df["total"] = df["total"].map(_n)
    df["bulan"] = df["tgl"].str[:7]
    df["Jenis"] = df["jenis"].map(JENIS_NAMA)
    df["Tertaut kas"] = df["bukti_kas"].map(lambda x: "Ya" if x else "Belum")
    f1, f2, f3, f4 = st.columns(4)
    bln = f1.multiselect("Bulan", sorted(df["bulan"].unique()), key="bk_bln")
    jn = f2.multiselect("Jenis", ["Administrasi", "Pemeliharaan"], key="bk_jenis")
    pol = f3.multiselect("Nopol", sorted(df["no_pol"].unique()), key="bk_pol")
    tk = f4.selectbox("Tertaut ke kas", ["Semua", "Ya", "Belum"], key="bk_tk")
    cari = st.text_input("Cari nama biaya atau nomor transaksi", key="bk_cari")
    d = df
    if bln:
        d = d[d["bulan"].isin(bln)]
    if jn:
        d = d[d["Jenis"].isin(jn)]
    if pol:
        d = d[d["no_pol"].isin(pol)]
    if tk != "Semua":
        d = d[d["Tertaut kas"] == tk]
    if cari:
        d = d[d["nama"].str.contains(cari, case=False, regex=False) | d["trx"].str.contains(cari, case=False, regex=False)]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total", "Rp " + _rp(d["total"].sum()))
    c2.metric("Administrasi (A)", "Rp " + _rp(d.loc[d["jenis"] == "A", "total"].sum()))
    c3.metric("Pemeliharaan (P)", "Rp " + _rp(d.loc[d["jenis"] == "P", "total"].sum()))
    c4.metric("Belum ada di kas (tidak diakui)", "Rp " + _rp(d.loc[d["bukti_kas"] == "", "total"].sum()))
    st.caption("Nomor transaksi berakhiran A = administrasi (PKB, STNK, KEUR); P = pemeliharaan. Tertaut kas = ada baris kas kecil dengan nopol, jumlah "
               "dan kategori sama (tanggal selisih paling banyak 7 hari); nomor buktinya ditampilkan. Yang diakui adalah data kas kecil: baris yang belum ada di kas tidak dihitung di Laporan armada dan Pembelian ban (bisa jadi sudah dibatalkan di kas tetapi lupa dibatalkan di program kendaraan).")
    tamp = st.radio("Tampilan ringkasan", ["Per kategori", "Per kendaraan"], horizontal=True, key="bk_tampil")
    if len(d) and tamp == "Per kendaraan":
        pvk = d.pivot_table(index=["no_pol", "kategori"], columns="bulan", values="total", aggfunc="sum", fill_value=0)
        pvk["Total"] = pvk.sum(axis=1)
        bagian_ = []
        for pol_, g_ in pvk.groupby(level=0, sort=True):
            bagian_.append(g_)
            sub_ = g_.sum().to_frame().T
            sub_.index = pd.MultiIndex.from_tuples([(pol_, "TOTAL " + str(pol_))])
            bagian_.append(sub_)
        semua_ = pvk.sum().to_frame().T
        semua_.index = pd.MultiIndex.from_tuples([("SEMUA KENDARAAN", "TOTAL")])
        tb_ = pd.concat(bagian_ + [semua_])
        tb_.index.names = ["Nopol", "Kategori"]
        tb_ = tb_.reset_index()
        for c_ in tb_.columns[2:]:
            tb_[c_] = tb_[c_].map(_rp)
        st.dataframe(tb_, use_container_width=True, hide_index=True, height=min(640, 38 + 35 * len(tb_)))
    elif len(d):
        pv = d.pivot_table(index="kategori", columns="bulan", values="total", aggfunc="sum", fill_value=0, margins=True, margins_name="Total")
        st.dataframe(pv.map(_rp) if hasattr(pv, "map") else pv.applymap(_rp), use_container_width=True)
    tampil = d[["tgl", "trx", "Jenis", "no_pol", "nama", "qty", "harga", "total", "kategori", "bukti_kas"]].rename(columns={
        "tgl": "Tanggal", "trx": "No. transaksi", "no_pol": "Nopol", "nama": "Nama biaya", "qty": "Qty", "harga": "Harga satuan",
        "total": "Total (Rp)", "kategori": "Kategori", "bukti_kas": "No. bukti kas"})
    tampil["Harga satuan"] = tampil["Harga satuan"].map(_n)
    st.dataframe(tampil.style.format({"Harga satuan": _rp, "Total (Rp)": _rp}), use_container_width=True, hide_index=True, height=420)
    if not admin:
        return
    _unggah(sh, baris, kas)
    if st.button("Tautkan ulang dengan Data Biaya (kas kecil)", key="bk_taut"):
        baru, n = hubungkan(baris, kas)
        simpan(sh, baru)
        st.success(f"{n} dari {len(baru)} baris tertaut ke kas.")
        st.rerun()


def _unggah(sh, lama, kas):
    import streamlit as st
    with st.expander("Unggah Laporan Rinci Biaya Kendaraan (Excel) berikutnya"):
        f = st.file_uploader("Laporan Rinci dari program kendaraan (xlsx)", type=["xlsx"], key="bk_xlsx")
        if f is None:
            st.caption("Baris yang sudah ada (nomor transaksi, nopol, kode, jumlah sama) dilewati, jadi aman mengunggah periode yang tumpang tindih.")
            return
        try:
            baru = parse_xlsx(f.getvalue())
        except Exception as e:   # noqa: BLE001
            st.error(f"Excel tidak bisa dibaca: {e}")
            return
        gab, n = gabung(lama, baru, f.name)
        st.write(f"Terbaca {len(baru)} baris; {n} baris baru, {len(baru) - n} sudah ada.")
        if n and st.button(f"Simpan {n} baris baru", type="primary", key="bk_xlsx_simpan"):
            simpan(sh, hubungkan(gab, kas)[0])
            st.rerun()
