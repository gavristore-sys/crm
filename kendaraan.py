"""Data kendaraan (truk tangki/mobil/motor) unit Cilacap: daftar, status STNK & KEUR, ubah/tambah (admin)."""
import datetime

KOLOM = ['id', 'no_pol', 'jenis', 'merk', 'thn_buat', 'kapasitas_kg', 'warna', 'pemilik', 'unit', 'lokasi', 'kondisi', 'tgl_stnk', 'tgl_keur', 'tgl_ibm', 'tgl_sipa', 'tgl_servis_next', 'no_stnk', 'no_bpkb', 'no_rangka', 'no_mesin', 'no_wa', 'aktif', 'catatan']
LABEL = {"no_pol": "No. polisi", "jenis": "Jenis", "merk": "Merk", "thn_buat": "Tahun pembuatan", "kapasitas_kg": "Kapasitas tangki (kg)",
         "warna": "Warna", "pemilik": "Pemilik", "unit": "Unit/PT", "lokasi": "Lokasi", "kondisi": "Kondisi",
         "tgl_stnk": "STNK berlaku s/d", "tgl_keur": "KEUR berlaku s/d", "tgl_ibm": "IBM s/d", "tgl_sipa": "SIPA s/d",
         "tgl_servis_next": "Servis berikut", "no_stnk": "No. STNK", "no_bpkb": "No. BPKB", "no_rangka": "No. rangka",
         "no_mesin": "No. mesin", "no_wa": "WA pengingat", "aktif": "Aktif", "catatan": "Catatan"}
KOLOM_TGL = ["tgl_stnk", "tgl_keur", "tgl_ibm", "tgl_sipa", "tgl_servis_next"]
AMBANG_HARI = 30

_AWAL = [[137, 'B 9313 PFA', 'Tangki Aspal', '', '2015', '20000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2025-05-28', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [138, 'B 9840 PA', 'Tangki Aspal', '', '2008', '19000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2028-08-13', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [139, 'B 9346 PFA', 'Tangki Aspal', '', '2014', '20000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2026-05-03', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [140, 'E 8749 AT', 'Tangki Aspal', '', '2012', '19000', '', 'PT. JAYA TRADE INDONESIA - CIREBON', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2027-03-28', '2024-02-04', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [141, 'B 9132 PFA', 'Tangki Aspal', '', '2012', '22000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2027-06-15', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [142, 'B 9309 PFA', 'Tangki Aspal', '', '2015', '20000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2025-05-25', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [143, 'B 9306 PFA', 'Tangki Aspal', '', '2015', '20000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2025-05-25', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [144, 'B 9059 PFA', 'Tangki Aspal', '', '2011', '22000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2026-05-11', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [145, 'B 9137 PFA', 'Tangki Aspal', '', '2012', '22000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2027-08-30', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [146, 'B 9238 PDC', 'Tangki Aspal', '', '2013', '20000', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2028-08-26', '2024-01-11', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [147, 'B 1675 PYB', 'Mini Bus', '', '', '', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2025-08-14', '', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [148, 'B 1876 PFF', 'Mini Bus', '', '', '', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2024-02-04', '', '', '', '', '', '', '', '', '081213310197', 'YA', ''], [149, 'B 3853 PGY', 'Motor', '', '', '', '', 'PT. JAYA TRADE INDONESIA - PUSAT', 'PT JAYA TRADE INDONESIA - CILACAP', 'JAWA TENGAH - 53213', 'Layak', '2024-03-05', '', '', '', '', '', '', '', '', '081213310197', 'YA', '']]


def data_awal():
    return [dict(zip(KOLOM, r)) for r in _AWAL]


def ws_kendaraan(sh):
    from kalkulasi import _ws
    return _ws(sh, "Kendaraan", KOLOM, 100)


def baca(sh):
    baris = ws_kendaraan(sh).get_all_records(numericise_ignore=["all"])
    return [{k: ("" if r.get(k) is None else str(r.get(k))).strip() for k in KOLOM} for r in baris if str(r.get("no_pol", "")).strip()]


def simpan(sh, baris):
    import kalkulasi_db as db
    db.simpan_tabel(ws_kendaraan(sh), KOLOM, baris)


def _tgl(v):
    try:
        return datetime.date.fromisoformat(str(v).strip()[:10])
    except ValueError:
        return None


def sisa_hari(tgl, hari_ini=None):
    t = _tgl(tgl)
    return None if t is None else (t - (hari_ini or datetime.date.today())).days


def status(tgl, hari_ini=None):
    d = sisa_hari(tgl, hari_ini)
    if d is None:
        return "-"
    if d < 0:
        return "Lewat %d hari" % -d
    if d <= AMBANG_HARI:
        return "Segera (%d hari)" % d
    return "Aman (%d hari)" % d


def perlu_perhatian(r, hari_ini=None):
    if str(r.get("aktif", "YA")).upper() != "YA":
        return False
    for k in ("tgl_stnk", "tgl_keur"):
        d = sisa_hari(r.get(k), hari_ini)
        if d is not None and d <= AMBANG_HARI:
            return True
    return False


def _angka(v):
    try:
        return int(float(str(v).replace(".", "").replace(",", ".")))
    except ValueError:
        return 0


# ---------- supir & kernet ----------
KOLOM_AWAK = ["id", "nama", "peran", "unit", "no_hp", "kendaraan", "aktif", "catatan"]
LABEL_AWAK = {"nama": "Nama", "peran": "Peran", "unit": "Unit", "no_hp": "No. HP", "kendaraan": "Kendaraan (no. polisi)",
              "aktif": "Aktif", "catatan": "Catatan"}
_SUPIR = ["Waryanto", "Sumarno", "Adib", "Yulianto", "Sukamto", "Nasirin", "Nasarudin", "Wahyu", "Yatno", "Supriyanto", "Rian"]
_KERNET = ["Waluyo", "Kundarto", "Sudar", "Satim", "Karsim", "Agung", "Daryono", "Rasikun", "Kuswanto", "Heri", "Junianto"]
UNIT = "Terminal aspal curah Cilacap"


def awak_awal():
    daftar = [(n, "Supir") for n in _SUPIR] + [(n, "Kernet") for n in _KERNET]
    return [{"id": str(i), "nama": n, "peran": p, "unit": UNIT, "no_hp": "", "kendaraan": "", "aktif": "YA", "catatan": ""}
            for i, (n, p) in enumerate(daftar, 1)]


def ws_awak(sh):
    from kalkulasi import _ws
    return _ws(sh, "SupirKernet", KOLOM_AWAK, 100)


def baca_awak(sh):
    baris = ws_awak(sh).get_all_records(numericise_ignore=["all"])
    return [{k: ("" if r.get(k) is None else str(r.get(k))).strip() for k in KOLOM_AWAK} for r in baris if str(r.get("nama", "")).strip()]


def simpan_awak(sh, baris):
    import kalkulasi_db as db
    db.simpan_tabel(ws_awak(sh), KOLOM_AWAK, baris)


def panel_awak(sh, admin=False):
    import pandas as pd
    import streamlit as st
    baris = baca_awak(sh)
    if not baris:
        st.info("Data supir dan kernet masih kosong.")
        if admin and st.button("Isi data awal (11 supir, 11 kernet)", key="awak_awal"):
            simpan_awak(sh, awak_awal())
            st.rerun()
        return
    aktif = [r for r in baris if r["aktif"].upper() == "YA"]
    c1, c2 = st.columns(2)
    c1.metric("Supir aktif", sum(1 for r in aktif if r["peran"] == "Supir"))
    c2.metric("Kernet aktif", sum(1 for r in aktif if r["peran"] == "Kernet"))
    peran = st.radio("Tampilkan", ["Semua", "Supir", "Kernet"], horizontal=True, key="awak_peran")
    tampil = [r for r in baris if peran == "Semua" or r["peran"] == peran]
    df = pd.DataFrame([{"Nama": r["nama"], "Peran": r["peran"], "Unit": r["unit"], "No. HP": r["no_hp"] or "-",
                        "Kendaraan": r["kendaraan"] or "-", "Aktif": r["aktif"]} for r in tampil])
    st.dataframe(df, use_container_width=True, hide_index=True)
    if not admin:
        return
    with st.expander("Ubah / tambah supir dan kernet (admin)"):
        hasil = st.data_editor(pd.DataFrame(baris)[KOLOM_AWAK[1:]].rename(columns=LABEL_AWAK), num_rows="dynamic",
                               use_container_width=True, hide_index=True, key="awak_editor")
        st.caption("Peran: Supir atau Kernet. Aktif: YA atau TIDAK.")
        if st.button("Simpan data supir dan kernet", type="primary", key="awak_simpan"):
            balik = {v: k for k, v in LABEL_AWAK.items()}
            baru = []
            for i, rr in enumerate(hasil.rename(columns=balik).to_dict("records"), 1):
                d = {k: ("" if rr.get(k) is None or str(rr.get(k)) == "nan" else str(rr.get(k)).strip()) for k in KOLOM_AWAK[1:]}
                if not d["nama"]:
                    continue
                d["peran"] = d["peran"].capitalize() if d["peran"].capitalize() in ("Supir", "Kernet") else "Supir"
                d["aktif"] = (d["aktif"] or "YA").upper()
                d["id"] = str(i)
                baru.append(d)
            simpan_awak(sh, baru)
            st.success(f"Tersimpan: {len(baru)} orang.")
            st.rerun()


def panel_kendaraan_menu(sh, admin=False):
    import streamlit as st
    t1, t2 = st.tabs(["Kendaraan", "Supir dan kernet"])
    with t1:
        panel_kendaraan(sh, admin)
    with t2:
        panel_awak(sh, admin)


def panel_kendaraan(sh, admin=False):
    import pandas as pd
    import streamlit as st
    baris = baca(sh)
    if not baris:
        st.info("Data kendaraan masih kosong.")
        if admin and st.button("Isi data awal (13 kendaraan Cilacap)", key="kend_awal"):
            simpan(sh, data_awal())
            st.rerun()
        return
    hari_ini = datetime.date.today()
    aktif = [r for r in baris if r["aktif"].upper() == "YA"]
    perhatian = [r for r in aktif if perlu_perhatian(r, hari_ini)]
    tangki = [r for r in aktif if r["kapasitas_kg"]]
    c1, c2, c3 = st.columns(3)
    c1.metric("Kendaraan aktif", len(aktif))
    c2.metric("Kapasitas tangki total", f"{sum(_angka(r['kapasitas_kg']) for r in tangki):,}".replace(",", ".") + " kg")
    c3.metric("STNK/KEUR lewat atau segera", len(perhatian))
    if perhatian:
        st.warning("Perlu diperpanjang: " + ", ".join(r["no_pol"] for r in perhatian))
    semua = st.checkbox("Tampilkan juga kendaraan tidak aktif", key="kend_semua")
    tampil = baris if semua else aktif
    df = pd.DataFrame([{"No. polisi": r["no_pol"], "Jenis": r["jenis"], "Tahun": r["thn_buat"] or "-",
                        "Kapasitas (kg)": r["kapasitas_kg"] or "-", "Kondisi": r["kondisi"],
                        "STNK s/d": r["tgl_stnk"] or "-", "Status STNK": status(r["tgl_stnk"], hari_ini),
                        "KEUR s/d": r["tgl_keur"] or "-", "Status KEUR": status(r["tgl_keur"], hari_ini),
                        "Pemilik": r["pemilik"]} for r in tampil])
    st.dataframe(df, use_container_width=True, hide_index=True)
    if not admin:
        return
    with st.expander("Ubah / tambah kendaraan (admin)"):
        ed = pd.DataFrame(baris)[KOLOM[1:]].rename(columns=LABEL)
        hasil = st.data_editor(ed, num_rows="dynamic", use_container_width=True, hide_index=True, key="kend_editor")
        st.caption("Tanggal ditulis YYYY-MM-DD (contoh 2027-06-15). Kolom Aktif: YA atau TIDAK. Kapasitas dalam kg.")
        if st.button("Simpan data kendaraan", type="primary", key="kend_simpan"):
            balik = {v: k for k, v in LABEL.items()}
            baru = []
            for i, rr in enumerate(hasil.rename(columns=balik).to_dict("records"), 1):
                d = {k: ("" if rr.get(k) is None or str(rr.get(k)) == "nan" else str(rr.get(k)).strip()) for k in KOLOM[1:]}
                if not d["no_pol"]:
                    continue
                for k in KOLOM_TGL:
                    if d[k] and _tgl(d[k]) is None:
                        st.error(f"Tanggal tidak valid di {d['no_pol']} ({LABEL[k]}): {d[k]}. Pakai format YYYY-MM-DD.")
                        return
                d["aktif"] = (d["aktif"] or "YA").upper()
                d["id"] = str(i)
                baru.append(d)
            simpan(sh, baru)
            st.success(f"Tersimpan: {len(baru)} kendaraan.")
            st.rerun()
