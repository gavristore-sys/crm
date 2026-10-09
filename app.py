import pandas as pd
import streamlit as st
from crm_data import kunci_nama, label_bayar, ringkas_customer, ringkas_grup
from sheets_io import edit_kolom, tambah_pelanggan

STATUS = ["", "Aktif", "Prospek", "Tidak aktif"]  # ubah sesuai kebutuhan

st.set_page_config(page_title="CRM Pelanggan", layout="wide")


def rp(x):
    return "Rp " + f"{int(x):,}".replace(",", ".")


def rapikan(df):
    df = df.copy()
    df["plafon"] = pd.to_numeric(df["plafon"], errors="coerce").fillna(0).astype("int64")
    df["jt_tempo"] = pd.to_numeric(df["jt_tempo"], errors="coerce").fillna(0).astype(int)
    for c in df.columns.difference(["plafon", "jt_tempo"]):
        df[c] = df[c].fillna("").astype(str)
    df["cara_bayar"] = df["tk"].map(label_bayar)
    cari = ["id", "nama_customer", "nama_jobsite", "alamat", "kontak", "telp"]
    df["_teks"] = df[cari].agg(" ".join, axis=1).str.lower()
    return df


@st.cache_resource
def sambung():
    """Worksheet 'Pelanggan' di Google Sheets, atau None (mode lokal)."""
    if "gcp_service_account" not in st.secrets:
        return None
    import gspread
    gc = gspread.service_account_from_dict(dict(st.secrets["gcp_service_account"]))
    return gc.open_by_key(st.secrets["sheet_id"]).worksheet("Pelanggan")


@st.cache_data(ttl=300)  # baca ulang dari Sheets paling cepat tiap 5 menit (hemat kuota API)
def muat():
    ws = sambung()
    if ws is not None:
        return rapikan(pd.DataFrame(ws.get_all_records(numericise_ignore=["all"])))
    # mode lokal (tanpa Google): pakai file hasil `python crm_data.py cust.xls`
    return rapikan(pd.read_excel("pelanggan_bersih.xlsx", dtype=str))


df = muat()
cust = ringkas_customer(df)
grup = ringkas_grup(cust)
PLAFON = {"plafon": st.column_config.NumberColumn("Plafon", format="Rp %d")}

st.title("CRM Pelanggan")
if "pesan" in st.session_state:
    st.success(st.session_state.pop("pesan"))
a, b, c, d = st.columns(4)
a.metric("Customer", len(cust))
b.metric("Jobsite / cabang", len(df))
c.metric("Grup", len(grup))
d.metric("Total plafon", rp(cust["plafon"].sum()))

tab1, tab2, tab3 = st.tabs(["Pelanggan", "Grup", "Tambah pelanggan"])

with tab1:
    k1, k2, k3, k5, k4 = st.columns([3, 2, 2, 2, 1])
    cari = k1.text_input("Cari nama, alamat, kontak, telepon, kode")
    wil = k2.multiselect("Wilayah", sorted(x for x in df["wilayah"].unique() if x))
    kota = k3.multiselect("Kota", sorted(x for x in df["kota"].unique() if x))
    cb = k5.multiselect("Cara bayar", ["Tunai", "Kredit"])
    ada = k4.checkbox("Punya plafon")

    f = df
    if cari:
        f = f[f["_teks"].str.contains(cari.lower(), regex=False)]
    if wil:
        f = f[f["wilayah"].isin(wil)]
    if kota:
        f = f[f["kota"].isin(kota)]
    if cb:
        f = f[f["cara_bayar"].isin(cb)]
    if ada:
        f = f[f["plafon"] > 0]
    f = f.reset_index(drop=True)

    st.caption(f"{len(f)} dari {len(df)} baris. Klik satu baris untuk melihat detail.")
    sel = st.dataframe(
        f[["id", "nama_customer", "nama_jobsite", "kota", "cara_bayar", "plafon", "jt_tempo", "kd_group"]],
        hide_index=True, width="stretch", on_select="rerun",
        selection_mode="single-row", column_config=PLAFON)

    if sel.selection.rows:
        r = f.iloc[sel.selection.rows[0]]
        st.divider()
        st.subheader(r["nama_customer"])
        st.caption(r["nama_jobsite"])
        x, y = st.columns(2)
        x.markdown(f"**Alamat:** {r['alamat'] or '-'}\n\n"
                   f"**Kota / wilayah:** {r['kota'] or '-'} / {r['wilayah'] or '-'}\n\n"
                   f"**Jobsite:** {r['jobsite'] or '-'}")
        y.markdown(f"**Kontak:** {r['kontak'] or '-'}  ·  **Telp:** {r['telp'] or '-'}\n\n"
                   f"**NPWP:** {r['npwp'] or '-'}\n\n"
                   f"**Cara bayar:** {r['cara_bayar']}  ·  **Jatuh tempo:** {r['jt_tempo']} hari\n\n"
                   f"**Plafon kredit (per customer):** {rp(r['plafon'])}")
        anggota = cust[cust["kd_group"] == r["kd_group"]]
        if len(anggota) > 1:
            st.markdown(f"**Satu grup (kode {r['kd_group']}):** {len(anggota)} customer, "
                        f"total plafon {rp(anggota['plafon'].sum())}")
            st.dataframe(anggota[["nama_customer", "cara_bayar", "jumlah_jobsite", "plafon"]],
                         hide_index=True, width="stretch", column_config=PLAFON)
        else:
            st.caption(f"Tidak ada customer lain dalam grup {r['kd_group']}.")

        with st.expander("Ubah status / catatan"):
            ws = sambung()
            if ws is None:
                st.info("Mode lokal: pengeditan aktif setelah aplikasi terhubung ke Google Sheets.")
            else:
                serumpun = df[df["nama_customer"].map(kunci_nama) == kunci_nama(r["nama_customer"])]["id"].tolist()
                opsi = STATUS + ([r["status"]] if r["status"] not in STATUS else [])
                tgl0 = pd.to_datetime(r["terakhir_dihubungi"], errors="coerce")
                with st.form(f"edit_{r['id']}"):
                    status = st.selectbox("Status", opsi, index=opsi.index(r["status"]))
                    tgl = st.date_input("Terakhir dihubungi", value=None if pd.isna(tgl0) else tgl0.date())
                    catatan = st.text_area("Catatan", value=r["catatan"])
                    semua = st.checkbox(f"Terapkan ke semua jobsite customer ini ({len(serumpun)} baris)")
                    if st.form_submit_button("Simpan"):
                        ids = serumpun if semua else [r["id"]]
                        try:
                            edit_kolom(ws, ids, {"status": status, "catatan": catatan,
                                                 "terakhir_dihubungi": tgl.isoformat() if tgl else ""})
                        except Exception as e:
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            muat.clear()
                            st.session_state["pesan"] = f"Tersimpan untuk {len(ids)} baris."
                            st.rerun()

with tab2:
    cg = st.text_input("Cari grup", key="cg")
    g = grup[grup["nama_grup"].str.contains(cg, case=False, regex=False)] if cg else grup
    st.dataframe(g, hide_index=True, width="stretch",
                 column_config={"total_plafon": st.column_config.NumberColumn(
                     "Total plafon", format="Rp %d")})
    if len(g):
        nama = g.set_index("kd_group")["nama_grup"]
        pilih = st.selectbox("Lihat anggota grup", g["kd_group"],
                             format_func=lambda k: f"{k} — {nama[k]}")
        st.dataframe(cust[cust["kd_group"] == pilih][["nama_customer", "cara_bayar", "jumlah_jobsite", "plafon"]],
                     hide_index=True, width="stretch", column_config=PLAFON)

with tab3:
    ws = sambung()
    if ws is None:
        st.info("Mode lokal: penambahan pelanggan aktif setelah aplikasi terhubung ke Google Sheets.")
    else:
        # key berubah setelah sukses supaya isian form kosong lagi
        with st.form(f"tambah_{st.session_state.get('n_tambah', 0)}"):
            c1, c2 = st.columns(2)
            nama = c1.text_input("Nama customer *")
            jobsite = c2.text_input("Jobsite / cabang (opsional)")
            alamat = st.text_input("Alamat")
            c3, c4, c5 = st.columns(3)
            wilayah = c3.text_input("Wilayah")
            kota = c4.text_input("Kota")
            grup_in = c5.text_input("Kode grup (kosong = grup sendiri)")
            c6, c7, c8 = st.columns(3)
            telp = c6.text_input("Telepon")
            kontak = c7.text_input("Kontak")
            npwp = c8.text_input("NPWP")
            c9, c10, c11 = st.columns(3)
            cb = c9.selectbox("Cara bayar", ["Tunai", "Kredit"])
            jt = c10.number_input("Jatuh tempo (hari)", min_value=0, step=1)
            plafon = c11.number_input("Plafon kredit (Rp)", min_value=0, step=1_000_000)
            c12, c13 = st.columns([1, 2])
            status = c12.selectbox("Status", STATUS)
            kode = c13.text_input("Kode customer (kosong = dibuat otomatis, CRM-0001 dst.)")
            catatan = st.text_area("Catatan")

            if st.form_submit_button("Tambah"):
                nama = nama.strip()
                ada = df[df["nama_customer"].map(kunci_nama) == kunci_nama(nama)]
                if not nama:
                    st.error("Nama customer wajib diisi.")
                elif cb == "Tunai" and plafon > 0:
                    st.error("Plafon hanya untuk pembayaran kredit.")
                elif cb == "Kredit" and not ada.empty and ada["plafon"].max() not in (0, plafon):
                    st.error(f"Customer ini sudah ada dengan plafon {rp(ada['plafon'].max())}. "
                             "Plafon berlaku per nama customer, samakan angkanya.")
                else:
                    j = jobsite.strip()
                    rec = {"id": kode.strip(), "nama_customer": nama,
                           "nama_jobsite": f"{nama} - {j}" if j else nama,
                           "alamat": alamat.strip(), "wilayah": wilayah.strip(), "kota": kota.strip(),
                           "jobsite": j, "telp": telp.strip(), "kontak": kontak.strip(),
                           "npwp": npwp.strip(), "tk": "T" if cb == "Tunai" else "K",
                           "jt_tempo": int(jt), "plafon": int(plafon), "kd_group": grup_in.strip(),
                           "status": status, "catatan": catatan.strip(), "terakhir_dihubungi": ""}
                    try:
                        kode_baru = tambah_pelanggan(ws, rec)
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat.clear()
                        st.session_state["n_tambah"] = st.session_state.get("n_tambah", 0) + 1
                        st.session_state["pesan"] = f"Pelanggan ditambahkan (kode {kode_baru})."
                        st.rerun()
