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


def _panel_harga_aspal(sh, klk, hapus_cache, src, admin):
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
    with st.expander("✏️ Ubah harga aspal", expanded=False):
        st.caption("Tambah baris baru di paling bawah tabel. Tanggal berformat TTTT-BB-HH (contoh 2026-10-25). "
                   "Kolom 'Dipakai' diisi YA pada satu baris yang sedang berlaku.")
        df = pd.DataFrame(sorted(ada_h, key=lambda r: r["tgl_masuk"], reverse=True))[klk.KOLOM_HARGA]
        ed = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="kh_editor",
                            column_config={"tgl_masuk": st.column_config.TextColumn("Tanggal masuk"),
                                           "usd": st.column_config.NumberColumn("USD per ton", format="localized"),
                                           "kurs": st.column_config.NumberColumn("Kurs", format="localized"),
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


_LABEL_BIAYA = {"sewa_terminal": "Sewa terminal", "retribusi": "Retribusi keamanan", "kendaraan": "Kendaraan",
                "bongkar_kapal": "Bongkar kapal", "karyawan": "Biaya karyawan", "operasional": "Biaya operasional"}


def panel_biaya_ton(sh, klk, hapus_cache, P, admin):
    """Tab 'Biaya per ton': semua pengguna melihat; admin bisa mengubah dan menyimpan ke database CRM."""
    if "pesan_biaya" in st.session_state:
        st.success(st.session_state.pop("pesan_biaya"))
    df = pd.DataFrame([{"kode": k, "Biaya": lab, "Rp per ton": float(P.get(k, 0) or 0)} for k, lab in _LABEL_BIAYA.items()])
    if sh is None or not admin:
        st.dataframe(df[["Biaya", "Rp per ton"]], hide_index=True, width="stretch",
                     column_config={"Rp per ton": st.column_config.NumberColumn(format="localized")})
        if sh is not None:
            st.caption("Hanya admin yang bisa mengubah biaya per ton.")
        return
    st.caption(f"Ubah angka di kolom Rp per ton, lalu klik Simpan. Disimpan ke database CRM untuk tahun {date.today().year}.")
    ed = st.data_editor(df, hide_index=True, width="stretch", disabled=["kode", "Biaya"], key="bt_editor",
                        column_config={"kode": None,
                                       "Rp per ton": st.column_config.NumberColumn("Rp per ton", min_value=0, step=1000, format="localized")})
    if st.button("Simpan biaya per ton", key="bt_simpan", type="primary"):
        nilai, salah = {}, []
        for _, r in ed.iterrows():
            v = _angka_sel(r["Rp per ton"])
            if v is None or v < 0:
                salah.append(str(r["Biaya"]))
            else:
                nilai[str(r["kode"])] = v
        if salah:
            st.error("Angka belum benar untuk: " + ", ".join(salah) + ". Tidak ada yang disimpan.")
        else:
            klk.simpan_biaya(klk.ws_biaya(sh), date.today().year, nilai)
            hapus_cache()
            st.session_state["pesan_biaya"] = "Biaya per ton disimpan."
            st.rerun()


def _panel_kas_jalan(sh, klk, hapus_cache, admin, nama_pelanggan=None):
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
                                             "harga": st.column_config.NumberColumn("Harga Dexlite per liter (Rp)", format="localized"),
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
                 column_config={k: st.column_config.NumberColumn(format="localized") for k in ("Jarak PP (km)", "15-16 ton", "17-18 ton", "19-20 ton")})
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
    with st.expander("✏️ Ubah nama customer di kas jalan"):
        st.caption("Nama baru dipilih dari data pelanggan, supaya penulisannya sama dengan di pelanggan. Semua rute dengan nama lama ikut berubah (jarak dan biaya tidak berubah).")
        semua_r = klk.baca(klk.ws_rute(sh))
        daftar_nama = sorted({_teks_sel(r.get("customer")) for r in semua_r if _teks_sel(r.get("customer"))}, key=str.upper)
        c1, c2 = st.columns(2)
        lama = c1.selectbox("Nama customer sekarang", daftar_nama, index=None, placeholder="Pilih customer", key="kr_nama_lama")
        pilihan_baru = list(nama_pelanggan or [])
        usulan = None
        if lama and pilihan_baru:
            import difflib
            from crm_data import kunci_nama
            peta_k = {}
            for n in pilihan_baru:
                peta_k.setdefault(kunci_nama(n), n)
            mirip = difflib.get_close_matches(kunci_nama(lama), list(peta_k), n=1, cutoff=0.6)
            usulan = pilihan_baru.index(peta_k[mirip[0]]) if mirip else None
        baru = c2.selectbox("Nama baru (dari data pelanggan)", pilihan_baru, index=usulan, placeholder="Pilih nama di data pelanggan",
                            key=f"kr_nama_baru_{lama or ''}") or ""
        if lama and usulan is not None:
            st.caption("Nama baru sudah diisi dengan usulan yang paling mirip. Ganti bila kurang tepat.")
        jml = sum(1 for r in semua_r if _teks_sel(r.get("customer")) == lama) if lama else 0
        if lama:
            st.caption(f"{jml} rute akan memakai nama baru." if baru and baru != lama else "Ketik nama yang berbeda dari nama sekarang.")
        if st.button("Simpan nama baru", key="kr_nama_simpan", type="primary", disabled=not (lama and baru and baru != lama)):
            baris_n = []
            for r in semua_r:
                b_ = {k: r.get(k, "") for k in klk.KOLOM_RUTE}
                if _teks_sel(b_["customer"]) == lama:
                    b_["customer"] = baru
                baris_n.append(b_)
            klk.simpan_tabel(klk.ws_rute(sh), klk.KOLOM_RUTE, baris_n)
            hapus_cache()
            st.session_state["pesan_kalk"] = f"Nama \"{lama}\" diubah menjadi \"{baru}\" ({jml} rute)."
            st.rerun()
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


def _klien_ai():
    """Klien Claude bila anthropic_api_key ada di Secrets, selain itu None."""
    try:
        kunci = st.secrets.get("anthropic_api_key")
    except Exception:
        kunci = None
    if not kunci:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=kunci)


def _unggah_surat(sh, P, baris):
    """Admin: unggah surat PDF Pertamina, dibaca otomatis, tampil sebagai pratinjau yang bisa diedit, lalu disimpan setelah dikonfirmasi."""
    from kalkulasi_db import simpan_tabel
    n = st.session_state.get("pert_up_n", 0)
    with st.expander("📄 Unggah surat PDF Pertamina (dibaca otomatis)", expanded=False):
        st.caption("Unggah surat harga bulan berikutnya (boleh beberapa file sekaligus). Surat PDF berisi teks dibaca langsung; "
                   "surat hasil scan dibaca dengan Claude bila anthropic_api_key terisi. Hasilnya tampil dulu di bawah untuk dicek, "
                   "baru disimpan setelah Anda klik Simpan.")
        files = st.file_uploader("Surat harga Pertamina (PDF)", type=["pdf", "png", "jpg", "jpeg"], accept_multiple_files=True,
                                 key=f"pert_upload_{n}")
        if not files:
            return
        klien = _klien_ai()
        rows, catatan = [], []
        for f in files:
            data = f.getvalue()
            kunci = f"pert_baca_{f.name}_{len(data)}"
            if kunci not in st.session_state:
                with st.spinner(f"Membaca {f.name}..."):
                    st.session_state[kunci] = P.baca_surat(data, f.name, klien)
            hasil, metode, galat = st.session_state[kunci]
            if galat:
                st.error(f"{f.name}: {galat}")
                continue
            for p, h in hasil["harga"].items():
                if h:
                    rows.append({"berlaku": hasil["berlaku"], "jenis": hasil["jenis"], "produk": p, "harga": h})
            catatan += [f"{f.name}: {c}" for c in hasil["catatan"]]
            st.caption(f"✔ {f.name}: {hasil['jenis']}, berlaku {hasil['berlaku']} ({metode})")
        for c in catatan:
            st.caption("ℹ " + c)
        if not rows:
            return
        ada = {(r["berlaku"], r["jenis"], r["produk"]): r["harga"] for r in baris}
        for r in rows:
            k = (r["berlaku"], r["jenis"], r["produk"])
            r["status"] = "Baru" if k not in ada else ("Sama" if ada[k] == r["harga"] else f"Mengubah {P.rp(ada[k])}")
        st.markdown("**Pratinjau hasil bacaan** (cek angkanya, bisa diedit sebelum disimpan)")
        ed = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch", disabled=["status"], key=f"pert_pratinjau_{n}",
                            column_config={"berlaku": st.column_config.TextColumn("Berlaku"),
                                           "jenis": st.column_config.SelectboxColumn("Jenis", options=list(P.JENIS)),
                                           "produk": st.column_config.TextColumn("Produk"),
                                           "harga": st.column_config.NumberColumn("Harga (Rp/MT)", format="localized"),
                                           "status": st.column_config.TextColumn("Status")})
        if st.button("Simpan hasil bacaan ke riwayat", key=f"pert_simpan_baca_{n}", type="primary"):
            baru, salah = P.rapikan(ed[["berlaku", "jenis", "produk", "harga"]].to_dict("records"))
            if salah:
                st.error(f"Baris {salah} belum benar (tanggal TTTT-BB-HH, jenis, produk, harga). Tidak ada yang disimpan.")
            else:
                gab, n_baru, n_ubah = P.gabung(baris, baru)
                simpan_tabel(P.ws_pertamina(sh), P.KOLOM, gab)
                st.session_state["pesan_pert"] = f"Disimpan: {n_baru} harga baru, {n_ubah} harga diubah."
                st.session_state["pert_up_n"] = n + 1
                st.rerun()


def _panel_harga_pertamina(sh, klk, admin):
    """Riwayat harga publish Pertamina per periode + naik/turun terhadap periode sebelumnya (acuan analisa harga jual)."""
    import pertamina_harga as P
    from kalkulasi_db import simpan_tabel
    st.markdown("### Riwayat harga publish Pertamina")
    st.caption("Harga publish PT Pertamina Trading & Services (wilayah Jawa Bagian Barat dan Tengah), IDR per MT, belum termasuk PPN 11%. "
               "Hanya acuan: harga ke tiap agen bisa berbeda. Yang dilihat di sini adalah naik/turun antar periode.")
    if "pesan_pert" in st.session_state:
        st.success(st.session_state.pop("pesan_pert"))
    baris = P.baca_pertamina(sh)
    if not baris:
        st.info("Belum ada data harga publish Pertamina.")
        if admin and st.button("Isi dari surat Pertamina yang ada (Apr, Jul-Nov 2026)", key="pert_awal", type="primary"):
            simpan_tabel(P.ws_pertamina(sh), P.KOLOM, P.data_awal())
            st.session_state["pesan_pert"] = "Data awal harga publish Pertamina disimpan."
            st.rerun()
        if admin:
            _unggah_surat(sh, P, baris)
        return
    jenis = st.radio("Jenis harga", list(P.JENIS), horizontal=True, key="pert_jenis",
                     help="Distributor = surat untuk distributor aspal. Satker = surat untuk satuan kerja/dinas (tank truck, drum).")
    produk, periode, h = P.tabel(baris, jenis)
    if not periode:
        st.caption("Belum ada data untuk jenis ini.")
    else:
        st.markdown("**Harga per periode (Rp/MT)**")
        df = pd.DataFrame([{"Berlaku": P.label(t), **{p: (P.rp(h[t][p]) if p in h[t] else "-") for p in produk}} for t in reversed(periode)])
        st.dataframe(df, hide_index=True, width="stretch")
        sel = P.selisih(produk, periode, h)
        st.markdown("**Naik/turun dibanding periode sebelumnya**")
        rows = []
        for r in reversed(sel):
            if not r["pembanding"]:
                continue
            rows.append({"Berlaku": P.label(r["periode"]), "Dibanding": P.label(r["pembanding"]),
                         **{p: (P.teks_selisih(r["produk"][p][0], r["produk"][p][1]) if p in r["produk"] else "-") for p in produk}})
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            if any(r["pembanding"] and (pd.Timestamp(r["periode"]) - pd.Timestamp(r["pembanding"])).days > 45 for r in sel):
                st.caption("Bila periode pembanding bukan bulan sebelumnya, berarti surat bulan di antaranya belum diinput.")
        else:
            st.caption("Butuh minimal dua periode untuk melihat naik/turun.")
        if len(periode) > 1:
            grafik = pd.DataFrame({p: [h[t].get(p) for t in periode] for p in produk}, index=[P.label(t) for t in periode])
            st.line_chart(grafik)
    if admin:
        _unggah_surat(sh, P, baris)
        with st.expander("Ubah / tambah harga publish (admin)"):
            st.caption("Satu baris per periode, jenis, dan produk. Berlaku = tanggal mulai (TTTT-BB-HH, contoh 2026-12-01). "
                       "Produk Distributor: " + ", ".join(P.PRODUK_DIST) + ". Produk Satker: " + ", ".join(P.PRODUK_SATKER) + ".")
            df_e = pd.DataFrame(baris if baris else [], columns=P.KOLOM)
            ed = st.data_editor(df_e, num_rows="dynamic", hide_index=True, width="stretch", key="pert_editor",
                                column_config={"berlaku": st.column_config.TextColumn("Berlaku (TTTT-BB-HH)"),
                                               "jenis": st.column_config.SelectboxColumn("Jenis", options=list(P.JENIS)),
                                               "produk": st.column_config.TextColumn("Produk"),
                                               "harga": st.column_config.NumberColumn("Harga (Rp/MT)", format="%.0f")})
            if st.button("Simpan harga publish", key="pert_simpan", type="primary"):
                bersih, salah = P.rapikan(ed.reset_index(drop=True).to_dict("records"))
                if salah:
                    st.error(f"Baris {salah} belum lengkap atau salah format (tanggal TTTT-BB-HH, jenis, produk, harga lebih dari 0).")
                elif not bersih:
                    st.error("Tabel kosong, tidak disimpan.")
                else:
                    simpan_tabel(P.ws_pertamina(sh), P.KOLOM, bersih)
                    st.session_state["pesan_pert"] = "Harga publish Pertamina disimpan."
                    st.rerun()


def _ukur(fn, nama, admin_idx):
    """Jalankan panel dan, untuk admin, tampilkan jumlah kueri database + waktu panel (diagnosa kecepatan)."""
    import time
    def bungkus(*a, **kw):
        try:
            from pgsheet import STAT
        except Exception:
            return fn(*a, **kw)
        n0, d0, t0 = STAT.n, STAT.detik, time.perf_counter()
        try:
            return fn(*a, **kw)
        finally:
            if a[admin_idx]:
                st.caption(f"⏱ {nama}: {STAT.n - n0} kueri database, {STAT.detik - d0:.2f} dtk di database, {time.perf_counter() - t0:.2f} dtk total")
    return bungkus


panel_harga_aspal = _ukur(_panel_harga_aspal, "Harga aspal", 4)
_pert = _ukur(_panel_harga_pertamina, "Harga publish Pertamina", 2)


def panel_harga_pertamina(sh, klk, admin):
    if sh is None:
        st.info("Mode lokal: riwayat harga publish tersimpan di database CRM, tidak tersedia tanpa database.")
        return
    _pert(sh, klk, admin)
panel_kas_jalan = _ukur(_panel_kas_jalan, "Kas jalan", 3)
