"""Pembelian ban per mobil (Vulkanisir dan Baru). Diisi dari Data Biaya (kas), jumlah ban bisa dikoreksi admin."""
import re

KOLOM = ["id", "tgl", "no_pol", "jenis", "jml_ban", "total", "keterangan", "bukti"]
JENIS = ["Vulkanisir", "Baru"]
BAN_PER_TRANSAKSI = 2   # aturan perusahaan: setiap transaksi pembelian ban selalu 2 pcs
HARGA_VULKANISIR = 3_400_000   # nilai satu transaksi vulkanisir (2 pcs); nota bernilai 2 kali lipatnya = 2 transaksi = 4 pcs


def jumlah_aturan(jenis, total):
    if jenis == "Vulkanisir":
        return BAN_PER_TRANSAKSI * max(1, round(float(total) / HARGA_VULKANISIR))
    return BAN_PER_TRANSAKSI


def dari_biaya(biaya):
    """Baris Data Biaya (kategori Ban) -> baris pembelian ban jenis Vulkanisir / Baru. Ban dalam, slendang, jasa pasang, tambal
    bukan pembelian ban utama dan dilewati."""
    out = []
    for r in biaya:
        if r.get("kategori") != "Ban":
            continue
        k = str(r.get("keterangan", "")).lower()
        try:
            tot = int(float(r.get("jumlah") or 0))
        except ValueError:
            continue
        if "vulkanisir" in k:
            jenis = "Vulkanisir"
            jml = jumlah_aturan("Vulkanisir", tot)
        elif tot >= 1_000_000 and (re.search(r"\bban luar\b", k) or re.match(r"^ban\b(?! dalam)", k.strip())):
            jenis, jml = "Baru", BAN_PER_TRANSAKSI
        else:
            continue
        out.append({"tgl": r["tgl"], "no_pol": r.get("no_pol", ""), "jenis": jenis, "jml_ban": str(jml), "total": str(tot),
                    "keterangan": r["keterangan"], "bukti": r.get("bukti", "")})
    return out


def dari_kendaraan(rows):
    """Baris Biaya kendaraan (Excel) kategori Ban -> pembelian ban, dengan jumlah ban dari Qty."""
    out = []
    for r in rows:
        if r.get("kategori") != "Ban":
            continue
        k = str(r.get("nama", "")).lower().strip()
        try:
            tot, qty = int(float(r.get("total") or 0)), int(round(float(r.get("qty") or 0)))
        except ValueError:
            continue
        if "vulkanisir" in k:
            jenis = "Vulkanisir"
        elif tot >= 1_000_000 and (re.search(r"\bban luar\b", k) or re.match(r"^ban\b(?! dalam)", k)):
            jenis = "Baru"
        else:
            continue
        out.append({"tgl": r["tgl"], "no_pol": r.get("no_pol", ""), "jenis": jenis, "jml_ban": str(qty or BAN_PER_TRANSAKSI), "total": str(tot),
                    "keterangan": r["nama"], "bukti": r.get("bukti_kas") or r.get("trx", ""), "tertaut": bool(r.get("bukti_kas"))})
    return out


def sinkron(lama, excel, maks_hari=7):
    """Samakan jumlah ban baris yang sudah ada dengan Qty dari Excel kendaraan (nopol, jenis, total sama, tanggal terdekat);
    hanya baris Excel yang tertaut ke kas yang dipakai (kas kecil adalah acuan, tidak ada baris ditambahkan). Mengembalikan (daftar, jumlah_diubah, jumlah_ditambah)."""
    import datetime
    hasil = [dict(r) for r in lama]
    pakai, diubah, tambah = set(), 0, 0
    for e in sorted((x for x in excel if x.get("tertaut")), key=lambda r: r["tgl"]):
        d = datetime.date.fromisoformat(e["tgl"][:10])
        best = None
        for i, r in enumerate(hasil):
            if i in pakai or r["no_pol"] != e["no_pol"] or r["jenis"] != e["jenis"] or str(int(float(r["total"] or 0))) != e["total"]:
                continue
            sel = abs((datetime.date.fromisoformat(r["tgl"][:10]) - d).days)
            if sel <= maks_hari and (best is None or sel < best[0]):
                best = (sel, i)
        if best:
            pakai.add(best[1])
            if hasil[best[1]]["jml_ban"] != e["jml_ban"]:
                hasil[best[1]]["jml_ban"] = e["jml_ban"]
                diubah += 1
    hasil.sort(key=lambda r: (str(r["tgl"]), str(r.get("no_pol", ""))))
    for i, r in enumerate(hasil, 1):
        r["id"] = str(i)
    return hasil, diubah, tambah


def _kunci(r):
    return (str(r["tgl"]), str(r.get("no_pol", "")), str(r["jenis"]), str(int(float(r["total"] or 0))), str(r.get("bukti", "")))


def gabung(lama, baru):
    ada = {_kunci(r) for r in lama}
    hasil, n = [dict(r) for r in lama], 0
    for r in baru:
        if _kunci(r) in ada:
            continue
        ada.add(_kunci(r))
        hasil.append({c: r.get(c, "") for c in KOLOM})
        n += 1
    hasil.sort(key=lambda r: (str(r["tgl"]), str(r.get("no_pol", ""))))
    for i, r in enumerate(hasil, 1):
        r["id"] = str(i)
    return hasil, n


def ws_ban(sh):
    from kalkulasi import _ws
    return _ws(sh, "PembelianBan", KOLOM, 500)


def baca(sh):
    out = []
    for r in ws_ban(sh).get_all_records(numericise_ignore=["all"]):
        d = {k: ("" if r.get(k) is None else str(r.get(k))).strip() for k in KOLOM}
        if d["tgl"]:
            out.append(d)
    return out


def simpan(sh, baris):
    import kalkulasi_db as db
    db.simpan_tabel(ws_ban(sh), KOLOM, baris)


def _n(v):
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def _rp(v):
    return "-" if v is None or v != v else f"{v:,.0f}".replace(",", ".")


def ringkas(baris, pol_kendaraan=None, bulan=None, sj=None, kendaraan=None):
    """DataFrame per mobil: jumlah ban dan Rp Vulkanisir / Baru, tanggal terakhir beli, serta volume (qbersih_m), ritase, dan km
    dari surat jalan (sj = hasil laporan_armada.siapkan_sj). Kendaraan aktif tanpa pembelian ikut tampil dengan nilai 0."""
    import pandas as pd
    from biaya_kas import norm_pol
    d = pd.DataFrame(baris)
    if len(d) == 0:
        d = pd.DataFrame(columns=["tgl", "no_pol", "jenis", "jml_ban", "total"])
    d["jml"] = d["jml_ban"].map(_n)
    d["rp"] = d["total"].map(_n)
    d["bulan"] = d["tgl"].astype(str).str[:7]
    if bulan:
        d = d[d["bulan"].isin(bulan)]
    d["Nopol"] = d["no_pol"].map(lambda p: p or "(tanpa nopol)")
    out = []
    for nopol, g in d.groupby("Nopol", sort=False):
        x = {"Nopol": nopol}
        for j in JENIS:
            gj = g[g["jenis"] == j]
            x[f"{j} (ban)"] = gj["jml"].sum()
            x[f"{j} (Rp)"] = gj["rp"].sum()
            x[f"Terakhir {j.lower()}"] = gj["tgl"].max() if len(gj) else "-"
        x["Total (Rp)"] = g["rp"].sum()
        x["Armada"] = "-" if nopol == "(tanpa nopol)" else ("Data kendaraan" if pol_kendaraan is None or norm_pol(nopol) in pol_kendaraan else "Di luar data kendaraan")
        out.append(x)
    ada = {norm_pol(x["Nopol"]) for x in out}
    for k in kendaraan or []:
        if str(k.get("aktif", "YA")).upper() == "YA" and norm_pol(k["no_pol"]) not in ada:
            x = {"Nopol": k["no_pol"]}
            for j in JENIS:
                x[f"{j} (ban)"], x[f"{j} (Rp)"], x[f"Terakhir {j.lower()}"] = 0.0, 0.0, "-"
            x["Total (Rp)"], x["Armada"] = 0.0, "Data kendaraan"
            out.append(x)
    r = pd.DataFrame(out)
    if len(r) == 0:
        return r
    vol, rit, km = {}, {}, {}
    if sj is not None and len(sj):
        s = sj[sj["bulan"].isin(bulan)] if bulan else sj
        gs = s.groupby("pol").agg(rit=("no_do", "count"), kg=("kg", "sum"), km=("km", "sum"))
        vol, rit, km = gs["kg"].to_dict(), gs["rit"].to_dict(), gs["km"].to_dict()
    pol = r["Nopol"].map(norm_pol)
    r["Volume (kg)"] = pol.map(lambda p: float(vol.get(p, 0)))
    r["Ritase"] = pol.map(lambda p: float(rit.get(p, 0)))
    r["Jarak (km)"] = pol.map(lambda p: float(km.get(p, 0)))
    return r.sort_values("Total (Rp)", ascending=False)


def tambah_total(r):
    """Tambahkan baris GRAND TOTAL di bawah tabel (kolom angka dijumlahkan)."""
    import pandas as pd
    if len(r) == 0:
        return r
    t = {c: "" for c in r.columns}
    t["Nopol"] = "GRAND TOTAL"
    for c in r.columns:
        if c.endswith("(ban)") or c.endswith("(Rp)") or c in ("Volume (kg)", "Ritase", "Jarak (km)"):
            t[c] = float(r[c].sum())
    return pd.concat([r, pd.DataFrame([t])], ignore_index=True)


def panel_ban(sh, admin=False, sj_df=None):
    import pandas as pd
    import streamlit as st
    import biaya_kas as B
    import kendaraan as KD
    baris = baca(sh)
    biaya = B.baca(sh)
    baru = dari_biaya(biaya)
    if not baris:
        st.info("Data pembelian ban masih kosong.")
        if admin and baru and st.button(f"Isi dari Data Biaya ({len(baru)} pembelian ban vulkanisir dan baru)", key="ban_awal"):
            simpan(sh, gabung([], baru)[0])
            st.rerun()
        if not baru:
            st.caption("Isi dulu Data Biaya (tab Data biaya) agar pembelian ban bisa diambil otomatis.")
        return
    pol_k = {B.norm_pol(r["no_pol"]) for r in KD.baca(sh)}
    df = pd.DataFrame(baris)
    bulan_semua = sorted(df["tgl"].str[:7].unique())
    bln = st.multiselect("Periode (bulan)", bulan_semua, key="ban_bln")
    from laporan_armada import siapkan_sj, muat_rute
    sj = siapkan_sj(sj_df, muat_rute(sh)) if sj_df is not None else None
    rk = tambah_total(ringkas(baris, pol_k, bln or None, sj, KD.baca(sh)))
    urut = ["Nopol", "Volume (kg)", "Jarak (km)", "Ritase", "Vulkanisir (ban)", "Vulkanisir (Rp)", "Baru (ban)", "Baru (Rp)", "Total (Rp)"]
    urut = [c for c in urut if c in rk.columns]
    rk = rk[urut + [c for c in rk.columns if c not in urut]]
    d = df[df["tgl"].str[:7].isin(bln)] if bln else df
    jml = d["jml_ban"].map(_n)
    rp = d["total"].map(_n)
    c = st.columns(4)
    for i, j in enumerate(JENIS):
        m = d["jenis"] == j
        c[i * 2].metric(f"{j}: jumlah ban", f"{jml[m].sum():,.0f}".replace(",", "."))
        c[i * 2 + 1].metric(f"{j}: total", "Rp " + _rp(rp[m].sum()))
    st.caption("Setiap transaksi pembelian ban dihitung 2 pcs (nota bernilai dua transaksi, mis. Rp 6,8 juta vulkanisir, dihitung 4 pcs; harga per ban = total dibagi jumlah ban). Jumlah bisa dikoreksi lewat editor (admin). "
               "Ban dalam, slendang, jasa pasang, dan tambal tidak termasuk, tetap tercatat di Data Biaya kategori Ban.")
    fm = {c: _rp for c in rk.columns if c.endswith("(Rp)") or c.endswith("(ban)") or c in ("Volume (kg)", "Ritase", "Jarak (km)")}
    st.dataframe(rk.style.format(fm), use_container_width=True, hide_index=True)
    st.markdown("**Rincian pembelian**")
    det = d[["tgl", "no_pol", "jenis", "jml_ban", "total", "keterangan", "bukti"]].copy()
    det["Harga/ban"] = [(_n(t) / _n(j)) if _n(j) else None for t, j in zip(det["total"], det["jml_ban"])]
    det["total"] = det["total"].map(_n)
    det["jml_ban"] = det["jml_ban"].map(_n)
    det = det.rename(columns={"tgl": "Tanggal", "no_pol": "Nopol", "jenis": "Jenis", "jml_ban": "Jumlah ban", "total": "Total (Rp)",
                              "keterangan": "Keterangan", "bukti": "No. bukti"})
    st.dataframe(det.sort_values("Tanggal", ascending=False).style.format({"Total (Rp)": _rp, "Harga/ban": _rp, "Jumlah ban": _rp}),
                 use_container_width=True, hide_index=True)
    if not admin:
        return
    salah = [r for r in baris if _n(r["jml_ban"]) != jumlah_aturan(r["jenis"], _n(r["total"]))]
    if salah and st.button(f"Hitung ulang jumlah ban sesuai aturan (2 pcs per transaksi) pada {len(salah)} baris", key="ban_setel"):
        simpan(sh, [dict(r, jml_ban=str(jumlah_aturan(r["jenis"], _n(r["total"])))) for r in baris])
        st.rerun()
    try:
        import biaya_kendaraan as BK
        ex = dari_kendaraan(BK.baca(sh))
    except Exception:   # noqa: BLE001
        ex = []
    if ex:
        sk, n_ub, n_tb = sinkron(baris, ex)
        if n_ub and st.button(f"Samakan jumlah ban dengan Qty di Biaya kendaraan (Excel): {n_ub} baris diubah (hanya yang sudah tertaut ke kas)", key="ban_sinkron"):
            simpan(sh, sk)
            st.rerun()
    tambah = gabung(baris, baru)
    if tambah[1] and st.button(f"Ambil {tambah[1]} pembelian ban baru dari Data Biaya", key="ban_ambil"):
        simpan(sh, tambah[0])
        st.rerun()
    with st.expander("Ubah / tambah pembelian ban (admin)"):
        ed = st.data_editor(pd.DataFrame(baris)[KOLOM[1:]], num_rows="dynamic", use_container_width=True, hide_index=True, key="ban_editor",
                            column_config={"jenis": st.column_config.SelectboxColumn("jenis", options=JENIS)})
        if st.button("Simpan pembelian ban", type="primary", key="ban_simpan"):
            hasil = []
            for rr in ed.to_dict("records"):
                x = {k: ("" if rr.get(k) is None or str(rr.get(k)) == "nan" else str(rr.get(k)).strip()) for k in KOLOM[1:]}
                if not x["tgl"] or x["jenis"] not in JENIS:
                    continue
                hasil.append(x)
            hasil.sort(key=lambda r: (r["tgl"], r["no_pol"]))
            for i, r in enumerate(hasil, 1):
                r["id"] = str(i)
            simpan(sh, hasil)
            st.success(f"Tersimpan: {len(hasil)} pembelian ban.")
            st.rerun()


def interval_pembelian(baris, sj_km, bulan=None, nopol=None):
    """Ritase, volume, dan km tiap mobil di antara dua pembelian ban berurutan.
    baris = hasil baca(); sj_km = DataFrame surat jalan dengan kolom tgl, pol, kg, km, km_dari_rute (bool).
    Pembelian pertama dihitung sejak awal data surat jalan; baris 'sampai kini' = sejak pembelian terakhir.
    Satu baris per tanggal beli per mobil (jumlah ban dan Rp dijumlah)."""
    import pandas as pd
    from datetime import date
    from biaya_kas import norm_pol
    if sj_km is None or len(sj_km) == 0 or not baris:
        return []
    d = pd.DataFrame(baris)
    d["jml"] = d["jml_ban"].map(_n)
    d["rp"] = d["total"].map(_n)
    d["tgl"] = d["tgl"].astype(str).str[:10]
    d["pol"] = d["no_pol"].map(norm_pol)
    d = d[d["pol"] != ""]
    if nopol:
        d = d[d["pol"].str.contains(norm_pol(nopol), regex=False)]
    hasil = []
    for pol, g in d.groupby("pol", sort=True):
        s = sj_km[sj_km["pol"] == pol]
        tiap = g.groupby("tgl").agg(jml=("jml", "sum"), rp=("rp", "sum"), jenis=("jenis", lambda x: "/".join(sorted(set(map(str, x)))))).reset_index().sort_values("tgl")
        awal = None
        for _, t in tiap.iterrows():
            sel = s[(s["tgl"] <= t["tgl"]) & ((s["tgl"] > awal) if awal else True)]
            hasil.append({"nopol": g["no_pol"].iloc[0], "tgl_beli": t["tgl"], "jenis": t["jenis"], "jml_ban": round(t["jml"]), "total_rp": round(t["rp"]),
                          "sejak": awal or "awal data surat jalan", "ritase": int(len(sel)), "volume_kg": round(float(sel["kg"].sum())),
                          "km": round(float(sel["km"].sum())), "sj_km_dari_kas_jalan": int(sel["km_dari_rute"].sum())})
            awal = t["tgl"]
        sel = s[s["tgl"] > awal] if awal else s
        hasil.append({"nopol": g["no_pol"].iloc[0], "tgl_beli": "(sampai kini)", "jenis": "-", "jml_ban": 0, "total_rp": 0, "sejak": awal,
                      "ritase": int(len(sel)), "volume_kg": round(float(sel["kg"].sum())), "km": round(float(sel["km"].sum())),
                      "sj_km_dari_kas_jalan": int(sel["km_dari_rute"].sum())})
    if bulan:
        hasil = [h for h in hasil if h["tgl_beli"] == "(sampai kini)" or h["tgl_beli"][:7] in bulan]
    return hasil
