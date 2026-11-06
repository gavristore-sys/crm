"""Tampilan menu Kalkulasi Harga > Harga aspal dan Kas jalan (data di database CRM). Dipanggil dari app.py."""
import re
from datetime import date

import pandas as pd
import streamlit as st


def _teks_sel(v):
    return "" if v is None or (isinstance(v, float) and v != v) or str(v) == "<NA>" else str(v).strip()


def _angka_sel(v):
    try:
        t = _teks_sel(v).replace(",", ".")
        return float(t) if t else None
    except ValueError:
        return None


def panel_harga_aspal(sh, klk, hapus_cache, src, admin):
    """Tab 'Harga aspal': lihat dan (admin) ubah harga aspal per kedatangan dan biaya per ton di database CRM."""
    if sh is None or not admin:
        return
    if "pesan_kalk" in st.session_state:
        st.success(st.session_state.pop("pesan_kalk"))
    ws_h, ws_b = klk.ws_harga(sh), klk.ws_biaya(sh)
    ada_h, ada_b = klk.harga_dari_db(sh), klk.biaya_dari_db(sh)
    if not ada_h or not ada_b:
        st.info("Harga aspal dan biaya per ton masih dibaca dari Google Sheet. Salin sekali ke database CRM; "
                "setelah itu perubahan dilakukan di sini (Google Sheet tidak lagi dipakai untuk bagian ini).")
        if st.button("Salin harga aspal & biaya per ton ke database", key="kh_impor"):
            if not ada_h and src["harga"]:
                klk.simpan_tabel(ws_h, klk.KOLOM_HARGA, [dict(r) for r in src["harga"]])
            if not ada_b and src["param"]:
                klk.simpan_biaya(ws_b, date.today().year, src["param"])
            hapus_cache()
            st.session_state["pesan_kalk"] = "Harga aspal dan biaya per ton sudah disalin ke database."
            st.rerun()
        return
    with st.expander("✏️ Ubah harga aspal dan biaya per ton", expanded=False):
        st.caption("Tambah baris baru di paling bawah tabel. Tanggal berformat TTTT-BB-HH (contoh 2026-10-25). "
                   "Kolom 'Dipakai' diisi YA pada satu baris yang sedang berlaku.")
        df = pd.DataFrame(sorted(ada_h, key=lambda r: r["tgl_masuk"], reverse=True))[klk.KOLOM_HARGA]
        ed = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="kh_editor",
                            column_config={"tgl_masuk": st.column_config.TextColumn("Tanggal masuk"),
                                           "usd": st.column_config.NumberColumn("USD per ton", format="%.2f"),
                                           "kurs": st.column_config.NumberColumn("Kurs", format="%.0f"),
                                           "dipakai": st.column_config.TextColumn("Dipakai"),
                                           "stok_cabang": st.column_config.TextColumn("Stok cabang"),
                                           "keterangan": st.column_config.TextColumn("Keterangan")})
        if st.button("Simpan harga aspal", key="kh_simpan", type="primary"):
            baris, salah = [], []
            for i, r in ed.reset_index(drop=True).iterrows():
                tgl, usd, kurs = klk._tanggal(_teks_sel(r["tgl_masuk"])), _angka_sel(r["usd"]), _angka_sel(r["kurs"])
                if not (tgl and usd and kurs and usd > 0 and kurs > 0):
                    if any(_teks_sel(x) for x in r.values):
                        salah.append(i + 1)
                    continue
                baris.append({"tgl_masuk": tgl, "usd": usd, "kurs": kurs, "dipakai": "YA" if _teks_sel(r["dipakai"]).upper() == "YA" else "",
                              "stok_cabang": _teks_sel(r["stok_cabang"]), "keterangan": _teks_sel(r["keterangan"])})
            if salah:
                st.error(f"Baris {salah} belum lengkap atau tanggalnya salah, tidak ada yang disimpan.")
            elif not baris:
                st.error("Tabel kosong, tidak disimpan.")
            else:
                klk.simpan_tabel(ws_h, klk.KOLOM_HARGA, baris)
                hapus_cache()
                st.session_state["pesan_kalk"] = f"Harga aspal disimpan ({len(baris)} baris)."
                st.rerun()
        st.markdown("**Biaya per ton**")
        label = {"sewa_terminal": "Sewa terminal", "retribusi": "Retribusi keamanan", "kendaraan": "Kendaraan",
                 "bongkar_kapal": "Bongkar kapal", "karyawan": "Biaya karyawan", "operasional": "Biaya operasional"}
        kol = st.columns(3)
        nilai = {k: kol[i % 3].number_input(lab, value=float(ada_b.get(k, 0)), step=1000.0, format="%.0f", key=f"kb_{k}")
                 for i, (k, lab) in enumerate(label.items())}
        if st.button("Simpan biaya per ton", key="kb_simpan"):
            klk.simpan_biaya(ws_b, date.today().year, nilai)
            hapus_cache()
            st.session_state["pesan_kalk"] = "Biaya per ton disimpan."
            st.rerun()


def panel_kas_jalan(sh, klk, hapus_cache, admin):
    """Tab 'Kas jalan': dihitung otomatis dari parameter rute + harga Dexlite Jawa Tengah awal bulan (rumus: kaskalk.py)."""
    if sh is None:
        st.info("Mode lokal: kas jalan dihitung dari database CRM, tidak tersedia tanpa database.")
        return
    import kas_rute_awal
    if "pesan_kalk" in st.session_state:
        st.success(st.session_state.pop("pesan_kalk"))
    rute, dex_list, par = klk.rute_dari_db(sh), klk.dexlite_dari_db(sh), klk.kasparam_dari_db(sh)
    dex = klk.dexlite_berlaku(dex_list)
    bulan_ini = klk.sekarang().strftime("%Y-%m")
    # ---- harga Dexlite ----
    st.markdown("**Harga Dexlite Jawa Tengah (awal bulan)**")
    if dex is None:
        st.warning("Harga Dexlite belum diinput. Isi di tabel bawah (satu baris per bulan), lalu kas jalan terhitung otomatis.")
    elif dex["bulan"] < bulan_ini:
        st.warning(f"Harga Dexlite bulan {bulan_ini} belum diinput. Sementara memakai harga bulan {dex['bulan']}: "
                   f"Rp {int(dex['harga']):,}".replace(",", ".") + " per liter.")
    else:
        st.success(f"Dexlite bulan {dex['bulan']}: Rp {int(dex['harga']):,}".replace(",", ".") + " per liter. Kas jalan terhitung otomatis.")
    if admin:
        df_d = pd.DataFrame(dex_list if dex_list else [{"bulan": bulan_ini, "harga": None, "keterangan": ""}])[klk.KOLOM_DEXLITE]
        ed_d = st.data_editor(df_d, num_rows="dynamic", hide_index=True, width="stretch", key="kd_editor",
                              column_config={"bulan": st.column_config.TextColumn("Bulan (TTTT-BB)"),
                                             "harga": st.column_config.NumberColumn("Harga Dexlite per liter (Rp)", format="%.0f"),
                                             "keterangan": st.column_config.TextColumn("Keterangan")})
        if st.button("Simpan harga Dexlite", key="kd_simpan", type="primary"):
            baris, salah = [], []
            for i, r in ed_d.reset_index(drop=True).iterrows():
                b, h = _teks_sel(r["bulan"])[:7], _angka_sel(r["harga"])
                if not (re.match(r"\d{4}-(0[1-9]|1[0-2])$", b) and h and h > 0):
                    if any(_teks_sel(x) for x in r.values):
                        salah.append(i + 1)
                    continue
                baris.append({"bulan": b, "harga": h, "keterangan": _teks_sel(r["keterangan"])})
            if salah:
                st.error(f"Baris {salah} belum lengkap. Bulan berformat TTTT-BB (contoh 2026-11), harga angka lebih dari 0.")
            elif not baris:
                st.error("Tabel kosong, tidak disimpan.")
            else:
                klk.simpan_tabel(klk.ws_dexlite(sh), klk.KOLOM_DEXLITE, baris)
                hapus_cache()
                st.session_state["pesan_kalk"] = "Harga Dexlite disimpan."
                st.rerun()
    elif dex_list:
        st.dataframe(pd.DataFrame(dex_list), hide_index=True, width="stretch")
    # ---- rute ----
    if not rute:
        if admin:
            st.info("Data rute kas jalan belum ada di database. Isi sekali dari data awal (77 rute dari berkas KAS JALAN - JTICILACAP 2026).")
            if st.button("Isi data rute awal", key="kr_awal"):
                klk.simpan_tabel(klk.ws_rute(sh), klk.KOLOM_RUTE, kas_rute_awal.daftar())
                hapus_cache()
                st.session_state["pesan_kalk"] = "Data rute awal diisi (77 rute)."
                st.rerun()
        return
    if dex is None:
        return
    hs = klk.hitung_semua(rute, dex["harga"], par)
    st.markdown(f"**Kas jalan per rit** ({len(hs)} rute, Dexlite Rp {int(dex['harga']):,})".replace(",", "."))
    tabel = pd.DataFrame([{"Customer": x["customer"], "AMP": x["amp"], "Jarak PP (km)": x["jarak_km"], "15-16 ton": x["rit_1516"],
                           "17-18 ton": x["rit_1718"], "19-20 ton": x["rit_1920"]} for x in hs])
    cari = st.text_input("Cari customer atau AMP", key="kr_cari")
    if cari.strip():
        m = tabel["Customer"].str.contains(cari.strip(), case=False, na=False) | tabel["AMP"].str.contains(cari.strip(), case=False, na=False)
        tabel = tabel[m]
    st.dataframe(tabel, hide_index=True, width="stretch",
                 column_config={k: st.column_config.NumberColumn(format="%d") for k in ("Jarak PP (km)", "15-16 ton", "17-18 ton", "19-20 ton")})
    st.download_button("Unduh CSV", tabel.to_csv(index=False).encode("utf-8"), f"kas_jalan_{dex['bulan']}.csv", "text/csv", key="kr_unduh")
    with st.expander("Rincian perhitungan satu rute"):
        pilih = st.selectbox("Rute", range(len(hs)), format_func=lambda i: f"{hs[i]['customer']} - {hs[i]['amp']}", key="kr_pilih")
        x = hs[pilih]
        rp = lambda v: f"Rp {int(round(v)):,}".replace(",", ".")
        st.markdown(f"- Waktu tempuh {x['waktu_tempuh']:.2f} jam; total waktu {x['total_waktu']:.2f} jam; jam dasar komisi {x['total_jam_komisi']:.2f}\n"
                    f"- Uang makan sopir + kernet: {rp(x['uang_makan'])}\n"
                    f"- Biaya tetap: {rp(x['biaya_tetap'])}; biaya tidak tetap: {rp(x['biaya_tidak_tetap'])}\n"
                    f"- Transport sopir {rp(x['transport_sopir'])}; kernet {rp(x['transport_kernet'])}")
        st.dataframe(pd.DataFrame([{"Muatan": lab, "Solar": rp(x[k + '_solar']), "Kas jalan": rp(x[k + '_kas_jalan']),
                                    "Kas jalan + transport": rp(x[k + '_total']), "Pembulatan": rp(x[k])}
                                   for k, lab in (("rit_1516", "15-16 ton"), ("rit_1718", "17-18 ton"), ("rit_1920", "19-20 ton"))]),
                     hide_index=True, width="stretch")
    if not admin:
        return
    with st.expander("✏️ Parameter umum dan data rute"):
        st.markdown("**Parameter umum**")
        kol = st.columns(3)
        nilai = {k: kol[i % 3].number_input(ket, value=float(par[k]), key=f"kp_{k}", format="%.2f" if k.startswith("jtl") else "%.0f")
                 for i, (k, _, ket) in enumerate(klk.KASPARAM_BAWAAN)}
        if st.button("Simpan parameter umum", key="kp_simpan"):
            klk.simpan_tabel(klk.ws_kasparam(sh), klk.KOLOM_KASPARAM,
                             [{"kode": k, "nilai": nilai[k], "keterangan": ket} for k, _, ket in klk.KASPARAM_BAWAAN])
            hapus_cache()
            st.session_state["pesan_kalk"] = "Parameter umum disimpan."
            st.rerun()
        st.markdown("**Data rute** (jarak PP dalam km; biaya dalam rupiah per rit; kolom 'aktif' diisi TIDAK untuk menonaktifkan rute)")
        semua = [r for r in klk.baca(klk.ws_rute(sh))]
        df_r = pd.DataFrame(semua)[klk.KOLOM_RUTE]
        for k in klk.KOLOM_RUTE[2:-1]:
            df_r[k] = pd.to_numeric(df_r[k], errors="coerce")
        ed_r = st.data_editor(df_r, num_rows="dynamic", hide_index=True, width="stretch", key="kr_editor")
        if st.button("Simpan data rute", key="kr_simpan", type="primary"):
            baris = []
            for _, r in ed_r.reset_index(drop=True).iterrows():
                nama = _teks_sel(r["customer"])
                if not nama:
                    continue
                b = {"customer": nama, "amp": _teks_sel(r["amp"]), "aktif": "TIDAK" if _teks_sel(r["aktif"]).upper() == "TIDAK" else "YA",
                     "jtl_isi": _angka_sel(r["jtl_isi"])}
                for k in klk.KOLOM_RUTE[2:-2]:
                    b[k] = _angka_sel(r[k])
                baris.append(b)
            if not baris:
                st.error("Tabel kosong, tidak disimpan.")
            else:
                klk.simpan_tabel(klk.ws_rute(sh), klk.KOLOM_RUTE, baris)
                hapus_cache()
                st.session_state["pesan_kalk"] = f"Data rute disimpan ({len(baris)} rute)."
                st.rerun()
