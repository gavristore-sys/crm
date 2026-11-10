"""Laporan biaya armada per mobil: gabungan Data Biaya (kas), tabel Kendaraan, dan surat jalan (tonase qbersih_m, ritase, km)."""
import pandas as pd

from biaya_kas import KATEGORI, norm_pol

KAT_LANGSUNG = ["Kas jalan", "Tol", "Ban", "Sparepart", "Servis & jasa", "Perizinan", "Retribusi & pass pelabuhan", "Operasional lain", "Bongkar kapal"]


def _f(x):
    try:
        return float(str(x).strip().replace(",", "")) if str(x).strip() else 0.0
    except ValueError:
        return 0.0


def _nk(s):
    """Kunci nama customer untuk mencocokkan surat jalan dengan tabel rute (huruf besar, tanpa PT/CV dan tanda baca)."""
    import re
    t = re.sub(r"[^A-Z0-9 ]", " ", str(s).upper())
    t = re.sub(r"\b(PT|CV|UD|PD|TBK)\b", " ", t)
    return " ".join(t.split())


def muat_rute(sh):
    """Tabel rute (KasRute, menu Kalkulasi Harga): customer, amp, jarak_km."""
    try:
        import kalkulasi_db as kdb
        return kdb.rute_dari_db(sh)
    except Exception:   # noqa: BLE001
        return []


def _peta_rute(rute):
    peta = {}
    for r in rute or []:
        km = _f(r.get("jarak_km"))
        if km > 0:
            peta.setdefault(_nk(r.get("customer", "")), []).append((km, _nk(r.get("amp", ""))))
    return peta


def _km_rute(peta, cus, jobsite, asal):
    """Jarak dari tabel rute untuk satu surat jalan; None bila customer tidak ada di tabel."""
    c = peta.get(_nk(cus))
    if not c:
        return None
    if len(c) > 1:   # beberapa AMP: pilih yang namanya muncul di jobsite / asal barang, kalau tidak ketemu pakai rata-rata
        teks = _nk(str(jobsite) + " " + str(asal))
        cocok = [km for km, amp in c if amp and amp in teks]
        if cocok:
            return sum(cocok) / len(cocok)
    return sum(km for km, _ in c) / len(c)


def siapkan_sj(sj, rute=None, pp=False):
    """DataFrame surat jalan (semua kolom teks) -> baris tidak batal dengan kolom: tgl, bulan, pol, kg, km.
    km selalu diambil dari tabel rute (Ongkos angkut per rit, jarak sudah pulang-pergi); bila customer tidak ada di tabel rute dipakai
    jml_km surat jalan. Kolom km_rute menandai baris yang kmnya dari tabel rute."""
    kol = ["tgl", "bulan", "pol", "no_pol_asli", "kg", "km", "no_do", "cus", "km_rute"]
    if sj is None or len(sj) == 0:
        return pd.DataFrame(columns=kol)
    d = sj.copy()
    batal = d.get("tglbatal", pd.Series([""] * len(d), index=d.index)).astype(str).str.strip() != ""
    d = d[~batal]
    tgl = pd.to_datetime(d["tgl_do"].astype(str).str[:10], errors="coerce")
    z = pd.Series([""] * len(d), index=d.index)
    cus = d["n_cus"].astype(str).str.strip() if "n_cus" in d.columns else z
    out = pd.DataFrame({"tgl": tgl.dt.strftime("%Y-%m-%d"), "bulan": tgl.dt.strftime("%Y-%m"),
                        "pol": d["no_mobil"].map(norm_pol), "no_pol_asli": d["no_mobil"].astype(str).str.strip(),
                        "kg": d["qbersih_m"].map(_f), "km": d["jml_km"].map(_f), "no_do": d["no_do"].astype(str), "cus": cus})
    out["km_rute"] = False
    peta = _peta_rute(rute)
    if peta:
        jobs = d["njobsite"].astype(str) if "njobsite" in d.columns else z
        asal = d["asal_brg"].astype(str) if "asal_brg" in d.columns else z
        for i in out.index:
            km = _km_rute(peta, out.at[i, "cus"], jobs.get(i, ""), asal.get(i, ""))
            if km:
                out.at[i, "km"] = km * (2 if pp else 1)
                out.at[i, "km_rute"] = True
    return out[out["tgl"].notna() & (out["pol"] != "")]


def hitung(biaya, kend, sj, bulan=None, rute=None, pp=False):
    """biaya: list dict BiayaKas; kend: list dict Kendaraan; sj: DataFrame surat jalan; bulan: daftar 'YYYY-MM' (None = semua).
    Mengembalikan dict: mobil (DataFrame per mobil), luar (biaya & ritase nopol di luar data kendaraan), overhead (Rp),
    info (cakupan data), total (ringkasan seluruh armada)."""
    b = pd.DataFrame(biaya)
    if len(b) == 0:
        b = pd.DataFrame(columns=["tgl", "kategori", "no_pol", "jumlah"])
    b["jumlah"] = pd.to_numeric(b["jumlah"], errors="coerce").fillna(0)
    b["bulan"] = b["tgl"].astype(str).str[:7]
    b["pol"] = b["no_pol"].map(norm_pol)
    b = b[b["kategori"] != "Umum"]   # biaya umum kantor bukan biaya armada
    s = siapkan_sj(sj, rute, pp)
    if bulan:
        b = b[b["bulan"].isin(bulan)]
        s = s[s["bulan"].isin(bulan)]
    k = pd.DataFrame(kend)
    k = k[k["aktif"].str.upper() == "YA"] if len(k) else k
    pol_k = {norm_pol(r["no_pol"]): r for r in k.to_dict("records")}
    # biaya
    b_k = b[b["pol"].isin(pol_k)]
    b_luar = b[(b["pol"] != "") & ~b["pol"].isin(pol_k)]
    b_tanpa = b[b["pol"] == ""]
    pv = b_k.pivot_table(index="pol", columns="kategori", values="jumlah", aggfunc="sum", fill_value=0)
    for c in KAT_LANGSUNG:
        if c not in pv.columns:
            pv[c] = 0
    # surat jalan
    s_k = s[s["pol"].isin(pol_k)]
    sg = s_k.groupby("pol").agg(ritase=("no_do", "count"), kg=("kg", "sum"), km=("km", "sum"))
    baris = []
    for pol, r in pol_k.items():
        x = {"Nopol": r["no_pol"], "Jenis": r["jenis"], "Kapasitas (kg)": r.get("kapasitas_kg", "")}
        x["Ritase"] = int(sg["ritase"].get(pol, 0))
        x["Volume (kg)"] = float(sg["kg"].get(pol, 0))
        x["Jarak (km)"] = float(sg["km"].get(pol, 0))
        for c in KAT_LANGSUNG:
            x[c] = float(pv[c].get(pol, 0)) if pol in pv.index else 0.0
        baris.append(x)
    m = pd.DataFrame(baris)
    if len(m) == 0:
        return {"mobil": m, "luar": pd.DataFrame(), "overhead": 0.0, "info": {}, "total": {}}
    m["Biaya langsung"] = m[KAT_LANGSUNG].sum(axis=1)
    overhead = float(b_tanpa["jumlah"].sum())
    rit_total = m["Ritase"].sum()
    m["Overhead terbagi"] = (m["Ritase"] / rit_total * overhead) if rit_total else 0.0
    m["Total biaya"] = m["Biaya langsung"] + m["Overhead terbagi"]

    def bagi(a, c):
        return a / c if c else None
    m["Rp/kg"] = [bagi(a, c) for a, c in zip(m["Total biaya"], m["Volume (kg)"])]
    m["Rp/rit"] = [bagi(a, c) for a, c in zip(m["Total biaya"], m["Ritase"])]
    m["Rp/km"] = [bagi(a, c) for a, c in zip(m["Total biaya"], m["Jarak (km)"])]
    # nopol di luar data kendaraan: biaya tercatat + ritase surat jalan
    lb = b_luar.groupby("no_pol")["jumlah"].sum().rename("Biaya tercatat (Rp)")
    s_l = s[~s["pol"].isin(pol_k)]
    lr = s_l.groupby("no_pol_asli").agg(Ritase=("no_do", "count"), kg=("kg", "sum"))
    luar = pd.concat([lb, lr], axis=1).fillna(0).reset_index().rename(columns={"index": "Nopol", "no_pol": "Nopol", "no_pol_asli": "Nopol", "kg": "Volume (kg)"})
    if "Nopol" not in luar.columns:
        luar = luar.rename(columns={luar.columns[0]: "Nopol"})
    tot = {"Total biaya": float(m["Total biaya"].sum()), "Volume (kg)": float(m["Volume (kg)"].sum()), "Ritase": int(rit_total),
           "Jarak (km)": float(m["Jarak (km)"].sum())}
    tot["Rp/kg"] = bagi(tot["Total biaya"], tot["Volume (kg)"])
    tot["Rp/rit"] = bagi(tot["Total biaya"], tot["Ritase"])
    tot["Rp/km"] = bagi(tot["Total biaya"], tot["Jarak (km)"])
    info = {"sj_periode": int(len(s)), "sj_cocok": int(len(s_k)), "sj_km": int((s_k["km"] > 0).sum()), "sj_km_rute": int(s_k["km_rute"].sum()), "sj_kg": int((s_k["kg"] > 0).sum())}
    return {"mobil": m, "luar": luar, "overhead": overhead, "info": info, "total": tot, "biaya_k": b_k, "sj_k": s_k,
            "biaya_tanpa": b_tanpa}


def _rp(v):
    return "-" if v is None or pd.isna(v) else f"{v:,.0f}".replace(",", ".")


def panel_laporan(sh, sj_df, unit="", admin=False):
    import streamlit as st
    import biaya_kas as B
    import kendaraan as KD
    biaya = B.baca(sh)   # data kas kecil adalah acuan; Biaya kendaraan (Excel) hanya pembanding dan tidak dihitung
    if not biaya:
        st.info("Data biaya masih kosong. Isi dulu lewat tab Data biaya.")
        return
    kend = KD.baca(sh)
    if not kend:
        st.info("Data kendaraan masih kosong. Isi dulu di menu Kendaraan & Supir - Kernet.")
        return
    bulan_b = {r["tgl"][:7] for r in biaya if r["tgl"]}
    s0 = siapkan_sj(sj_df)
    rute = muat_rute(sh)
    semua = sorted(bulan_b | set(s0["bulan"].dropna().unique()))
    bln = st.multiselect("Periode (bulan)", semua, default=[b for b in semua if b >= "2026-01"], key="lap_bln")
    h = hitung(biaya, kend, sj_df, bln or None, rute)
    m = h["mobil"]
    if len(m) == 0:
        st.info("Tidak ada kendaraan aktif.")
        return
    t = h["total"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total biaya armada", "Rp " + _rp(t["Total biaya"]))
    c2.metric("Rata-rata per kg", "Rp " + _rp(t["Rp/kg"]))
    c3.metric("Rata-rata per ritase", "Rp " + _rp(t["Rp/rit"]))
    c4.metric("Rata-rata per km", "Rp " + _rp(t["Rp/km"]))
    i = h["info"]
    st.caption(f"Surat jalan{(' unit ' + unit) if unit else ''} pada periode: {i['sj_periode']}; cocok dengan kendaraan: {i['sj_cocok']}; "
               f"terisi tonase (qbersih_m): {i['sj_kg']}; terisi km: {i['sj_km']} (dari tabel rute Ongkos angkut per rit: {i['sj_km_rute']}, sisanya dari jml_km surat jalan). Ritase = jumlah surat jalan tidak batal; "
               f"volume = qbersih_m; km = jarak tabel rute Ongkos angkut per rit. Overhead tanpa nopol (Rp {_rp(h['overhead'])}: retribusi pelabuhan, bongkar kapal, dll.) "
               f"dibagi sesuai ritase dan ditampilkan di kolom terpisah.")
    if i["sj_cocok"] and i["sj_km"] < i["sj_cocok"] * 0.5:
        st.warning("Kurang dari separuh surat jalan terisi km, jadi biaya per km kurang akurat.")
    ringkas = ["Nopol", "Jenis", "Kapasitas (kg)", "Ritase", "Volume (kg)", "Jarak (km)", "Biaya langsung", "Overhead terbagi", "Total biaya", "Rp/kg", "Rp/rit", "Rp/km"]
    angka = [c for c in ringkas if c not in ("Nopol", "Jenis", "Kapasitas (kg)")]
    t1, t2, t3 = st.tabs(["Ringkasan per mobil", "Rincian per kategori", "Detail satu mobil"])
    with t1:
        tm = m[ringkas].copy()
        tot_b = {c: float(m[c].sum()) for c in ("Ritase", "Volume (kg)", "Jarak (km)", "Biaya langsung", "Overhead terbagi", "Total biaya")}
        baris_t = {"Nopol": "GRAND TOTAL", "Jenis": "", "Kapasitas (kg)": "", **tot_b,
                   "Rp/kg": t["Rp/kg"], "Rp/rit": t["Rp/rit"], "Rp/km": t["Rp/km"]}
        tm = pd.concat([tm, pd.DataFrame([baris_t])], ignore_index=True)
        st.dataframe(tm.style.format({c: _rp for c in angka}), use_container_width=True, hide_index=True)
    with t2:
        kol = ["Nopol"] + KAT_LANGSUNG + ["Biaya langsung", "Overhead terbagi", "Total biaya"]
        tabel = m[kol].copy()
        jum = tabel.drop(columns=["Nopol"]).sum()
        tabel.loc[len(tabel)] = ["TOTAL"] + jum.tolist()
        st.dataframe(tabel.style.format({c: _rp for c in kol[1:]}), use_container_width=True, hide_index=True)
    with t3:
        pil = st.selectbox("Mobil", m["Nopol"].tolist(), key="lap_mobil")
        pol = norm_pol(pil)
        bk = h["biaya_k"]
        rincian = bk[bk["pol"] == pol][["tgl", "bukti", "kategori", "keterangan", "jumlah"]].sort_values("tgl")
        st.write(f"Rincian biaya {pil} ({len(rincian)} baris)")
        st.dataframe(rincian.rename(columns={"tgl": "Tanggal", "bukti": "No. bukti", "kategori": "Kategori", "keterangan": "Keterangan",
                                             "jumlah": "Jumlah (Rp)"}).style.format({"Jumlah (Rp)": _rp}), use_container_width=True, hide_index=True)
        sk = h["sj_k"]
        sd = sk[sk["pol"] == pol][["tgl", "no_do", "cus", "kg", "km"]].sort_values("tgl")
        st.write(f"Surat jalan {pil} ({len(sd)} ritase)")
        st.dataframe(sd.rename(columns={"tgl": "Tanggal", "no_do": "No. SJ", "cus": "Customer", "kg": "Volume (kg)", "km": "Jarak (km)"}).style.format(
            {"Volume (kg)": _rp, "Jarak (km)": _rp}), use_container_width=True, hide_index=True)
    sk0 = h["sj_k"]
    tanpa = sk0[sk0["km"] <= 0]
    if len(tanpa):
        with st.expander(f"Surat jalan tanpa jarak: {len(tanpa)} (customer belum ada di tabel rute Ongkos angkut per rit)"):
            st.caption("Tambahkan customer ini ke tabel rute di Kalkulasi Harga, atau samakan penulisan namanya, supaya jaraknya terhitung.")
            g = tanpa.groupby("cus").agg(Ritase=("no_do", "count"), Mobil=("no_pol_asli", lambda x: ", ".join(sorted(set(x))))).reset_index()
            g = g.rename(columns={"cus": "Customer (di surat jalan)"}).sort_values("Ritase", ascending=False)
            st.dataframe(g, use_container_width=True, hide_index=True)
    bt = h.get("biaya_tanpa")
    if bt is not None and len(bt):
        with st.expander(f"Rincian overhead tanpa nopol: Rp {_rp(h['overhead'])} ({len(bt)} transaksi)"):
            st.caption("Biaya kas kecil yang tidak tercatat atas nomor polisi mana pun, misalnya retribusi pelabuhan dan bongkar kapal. "
                       "Jumlah ini dibagi ke tiap mobil menurut ritasenya dan muncul di kolom 'Overhead terbagi'. Kategori Umum "
                       "(biaya kantor) tidak termasuk di sini.")
            kg_ = bt.groupby("kategori")["jumlah"].agg(["sum", "count"]).reset_index()
            kg_.columns = ["Kategori", "Jumlah (Rp)", "Transaksi"]
            kg_["Porsi (%)"] = kg_["Jumlah (Rp)"] / h["overhead"] * 100 if h["overhead"] else 0
            st.dataframe(kg_.sort_values("Jumlah (Rp)", ascending=False).style.format(
                {"Jumlah (Rp)": _rp, "Porsi (%)": "{:.1f}%".format}), use_container_width=True, hide_index=True)
            kol_d = [c for c in ("tgl", "bukti", "akun", "keterangan", "kategori", "jumlah") if c in bt.columns]
            d_ = bt[kol_d].rename(columns={"tgl": "Tanggal", "bukti": "Bukti", "akun": "Akun", "keterangan": "Keterangan",
                                           "kategori": "Kategori", "jumlah": "Jumlah (Rp)"})
            st.markdown("**Daftar transaksi**")
            st.dataframe(d_.sort_values("Jumlah (Rp)", ascending=False).style.format({"Jumlah (Rp)": _rp}),
                         use_container_width=True, hide_index=True)
            st.download_button("Unduh rincian (CSV)", d_.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"overhead-tanpa-nopol-{'-'.join(bln) if bln else 'semua'}.csv", mime="text/csv")
    luar = h["luar"]
    if len(luar):
        st.markdown("**Di luar data kendaraan** (tidak ikut hitungan per mobil)")
        fm = {c: _rp for c in luar.columns if c != "Nopol"}
        st.dataframe(luar.sort_values(luar.columns[1], ascending=False).style.format(fm), use_container_width=True, hide_index=True)
