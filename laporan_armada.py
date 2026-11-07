"""Laporan biaya armada per mobil: gabungan Data Biaya (kas), tabel Kendaraan, dan surat jalan (tonase qbersih_m, ritase, km)."""
import pandas as pd

from biaya_kas import KATEGORI, norm_pol

KAT_LANGSUNG = ["Kas jalan", "Tol", "Ban", "Sparepart", "Servis & jasa", "Perizinan", "Retribusi & pass pelabuhan", "Operasional lain", "Bongkar kapal"]


def _f(x):
    try:
        return float(str(x).strip().replace(",", "")) if str(x).strip() else 0.0
    except ValueError:
        return 0.0


def siapkan_sj(sj):
    """DataFrame surat jalan (semua kolom teks) -> baris tidak batal dengan kolom: tgl, bulan, pol, kg, km."""
    if sj is None or len(sj) == 0:
        return pd.DataFrame(columns=["tgl", "bulan", "pol", "no_pol_asli", "kg", "km", "no_do"])
    d = sj.copy()
    batal = d.get("tglbatal", pd.Series([""] * len(d), index=d.index)).astype(str).str.strip() != ""
    d = d[~batal]
    tgl = pd.to_datetime(d["tgl_do"].astype(str).str[:10], errors="coerce")
    out = pd.DataFrame({"tgl": tgl.dt.strftime("%Y-%m-%d"), "bulan": tgl.dt.strftime("%Y-%m"),
                        "pol": d["no_mobil"].map(norm_pol), "no_pol_asli": d["no_mobil"].astype(str).str.strip(),
                        "kg": d["qbersih_m"].map(_f), "km": d["jml_km"].map(_f), "no_do": d["no_do"].astype(str)})
    return out[out["tgl"].notna() & (out["pol"] != "")]


def hitung(biaya, kend, sj, bulan=None):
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
    s = siapkan_sj(sj)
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
    info = {"sj_periode": int(len(s)), "sj_cocok": int(len(s_k)), "sj_km": int((s_k["km"] > 0).sum()), "sj_kg": int((s_k["kg"] > 0).sum())}
    return {"mobil": m, "luar": luar, "overhead": overhead, "info": info, "total": tot, "biaya_k": b_k, "sj_k": s_k}


def _rp(v):
    return "-" if v is None or pd.isna(v) else f"{v:,.0f}".replace(",", ".")


def panel_laporan(sh, sj_df, unit="", admin=False):
    import streamlit as st
    import biaya_kas as B
    import kendaraan as KD
    import biaya_kendaraan as BK
    biaya = B.baca(sh)
    try:
        tambahan = BK.untuk_laporan(BK.baca(sh))   # perizinan (STNK/KEUR) dan biaya Excel kendaraan yang belum ada di kas
    except Exception:   # noqa: BLE001
        tambahan = []
    biaya = biaya + tambahan
    if not biaya:
        st.info("Data biaya masih kosong. Isi dulu lewat tab Data biaya.")
        return
    kend = KD.baca(sh)
    if not kend:
        st.info("Data kendaraan masih kosong. Isi dulu di menu Kendaraan & Supir - Kernet.")
        return
    bulan_b = {r["tgl"][:7] for r in biaya if r["tgl"]}
    s0 = siapkan_sj(sj_df)
    semua = sorted(bulan_b | set(s0["bulan"].dropna().unique()))
    bln = st.multiselect("Periode (bulan)", semua, default=[b for b in semua if b >= "2026-01"], key="lap_bln")
    h = hitung(biaya, kend, sj_df, bln or None)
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
    if tambahan:
        st.caption(f"Biaya dari tab Biaya kendaraan yang belum ada di kas ikut dihitung: {len(tambahan)} baris, Rp {_rp(sum(float(x['jumlah']) for x in tambahan))} "
                   "(terutama perizinan: PKB, STNK, KEUR).")
    st.caption(f"Surat jalan{(' unit ' + unit) if unit else ''} pada periode: {i['sj_periode']}; cocok dengan kendaraan: {i['sj_cocok']}; "
               f"terisi tonase (qbersih_m): {i['sj_kg']}; terisi km: {i['sj_km']}. Ritase = jumlah surat jalan tidak batal; "
               f"volume = qbersih_m; km = jml_km. Overhead tanpa nopol (Rp {_rp(h['overhead'])}: retribusi pelabuhan, bongkar kapal, dll.) "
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
        sd = sk[sk["pol"] == pol][["tgl", "no_do", "kg", "km"]].sort_values("tgl")
        st.write(f"Surat jalan {pil} ({len(sd)} ritase)")
        st.dataframe(sd.rename(columns={"tgl": "Tanggal", "no_do": "No. SJ", "kg": "Volume (kg)", "km": "Jarak (km)"}).style.format(
            {"Volume (kg)": _rp, "Jarak (km)": _rp}), use_container_width=True, hide_index=True)
    luar = h["luar"]
    if len(luar):
        st.markdown("**Di luar data kendaraan** (tidak ikut hitungan per mobil)")
        fm = {c: _rp for c in luar.columns if c != "Nopol"}
        st.dataframe(luar.sort_values(luar.columns[1], ascending=False).style.format(fm), use_container_width=True, hide_index=True)
