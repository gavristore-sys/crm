import hmac
from datetime import date, timedelta

import pandas as pd
import streamlit as st
from crm_data import kunci_nama, label_bayar, ringkas_customer, ringkas_grup
from sheets_io import edit_kolom, tambah_pelanggan
from auth import (PERAN, ada_admin_aktif, baca, cek_kekuatan, ganti_sandi, ganti_sandi_sendiri,
                  masuk, tambah_pengguna, ubah_nomor_wa, ws_pengguna)
from wa import normalisasi_nomor, samarkan
from interaksi import JENIS, KOLOM as KOLOM_INTERAKSI, info_kontak, jabatan_terakhir, kanonik, opsi_unik
from interaksi import tambah_interaksi, ubah_interaksi, ws_interaksi
from interaksi import baca as baca_interaksi
from tugas import KOLOM as KOLOM_TUGAS, hari_ini, selesaikan, tambah_tugas, ubah_tugas, ws_tugas
from tugas import baca as baca_tugas
from deal import KOLOM as KOLOM_DEAL, TAHAP, TERTUTUP, tambah_deal, ubah_deal, ws_deal
from deal import baca as baca_deal

STATUS = ["", "Aktif", "Prospek", "Tidak aktif"]  # ubah sesuai kebutuhan

st.set_page_config(page_title="CRM Pelanggan", layout="wide")


def rp(x):
    return "Rp " + f"{int(x):,}".replace(",", ".")


def rapikan(df):
    df = df.copy()
    if "marketing" not in df.columns:  # sheet lama tanpa kolom marketing
        df["marketing"] = ""
    df["plafon"] = pd.to_numeric(df["plafon"], errors="coerce").fillna(0).astype("int64")
    df["jt_tempo"] = pd.to_numeric(df["jt_tempo"], errors="coerce").fillna(0).astype(int)
    for c in df.columns.difference(["plafon", "jt_tempo"]):
        df[c] = df[c].fillna("").astype(str)
    df["cara_bayar"] = df["tk"].map(label_bayar)
    cari = ["id", "nama_customer", "nama_jobsite", "alamat", "kontak", "telp", "marketing"]
    df["_teks"] = df[cari].agg(" ".join, axis=1).str.lower()
    return df


@st.cache_resource
def buka_sheet():
    """File Google Sheet, atau None (mode lokal)."""
    if "gcp_service_account" not in st.secrets:
        return None
    import gspread
    gc = gspread.service_account_from_dict(dict(st.secrets["gcp_service_account"]))
    return gc.open_by_key(st.secrets["sheet_id"])


@st.cache_resource
def sambung():
    """Tab 'Pelanggan', atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else sh.worksheet("Pelanggan")


@st.cache_resource
def sambung_pengguna():
    """Tab 'Pengguna' (dibuat otomatis jika belum ada)."""
    return ws_pengguna(buka_sheet())


@st.cache_resource
def sambung_interaksi():
    """Tab 'Interaksi' (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_interaksi(sh)


@st.cache_resource
def sambung_tugas():
    """Tab 'Tugas' (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_tugas(sh)


@st.cache_resource
def sambung_deal():
    """Tab 'Deal' (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_deal(sh)


@st.cache_data(ttl=300)  # baca ulang dari Sheets paling cepat tiap 5 menit (hemat kuota API)
def muat():
    ws = sambung()
    if ws is not None:
        return rapikan(pd.DataFrame(ws.get_all_records(numericise_ignore=["all"])))
    # mode lokal (tanpa Google): pakai file hasil `python crm_data.py cust.xls`
    return rapikan(pd.read_excel("pelanggan_bersih.xlsx", dtype=str))


@st.cache_data(ttl=300)
def muat_interaksi():
    ws = sambung_interaksi()
    d = pd.DataFrame(baca_interaksi(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=KOLOM_INTERAKSI).fillna("").astype(str)
    d["kunci"] = d["nama_customer"].map(kunci_nama)
    d["_n"] = pd.to_numeric(d["id"], errors="coerce")
    return d.sort_values(["tanggal", "_n"], ascending=False).drop(columns="_n")


@st.cache_data(ttl=120)
def muat_tugas():
    ws = sambung_tugas()
    d = pd.DataFrame(baca_tugas(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=KOLOM_TUGAS).fillna("").astype(str)
    d["kunci"] = d["nama_customer"].map(kunci_nama)
    d["tempo"] = pd.to_datetime(d["jatuh_tempo"], errors="coerce")
    return d


@st.cache_data(ttl=120)
def muat_deal():
    ws = sambung_deal()
    d = pd.DataFrame(baca_deal(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=KOLOM_DEAL).fillna("").astype(str)
    d["kunci"] = d["nama_customer"].map(kunci_nama)
    d["nilai_n"] = pd.to_numeric(d["nilai"], errors="coerce").fillna(0).astype("int64")
    return d


def pindah_tahap_cb(id_deal):
    """Dipanggil saat dropdown tahap pada kartu diubah."""
    try:
        ubah_deal(sambung_deal(), id_deal, {"tahap": st.session_state[f"tahap_{id_deal}"]},
                  st.session_state.get("pengguna", {}).get("username", ""))
    except Exception as e:
        st.session_state["galat_deal"] = str(e)
    else:
        muat_deal.clear()
        st.session_state["pesan"] = "Tahap peluang diperbarui."


@st.cache_data(ttl=300)
def muat_no_wa():
    ws = sambung_pengguna()
    return {} if ws is None else {str(u["username"]): str(u.get("no_wa", "")) for u in baca(ws)}


@st.cache_data(ttl=300)
def muat_user_aktif():
    ws = sambung_pengguna()
    if ws is None:
        return {}
    return {str(u["username"]): str(u.get("marketing", "")) for u in baca(ws)
            if str(u["aktif"]).strip().lower() == "ya"}


def pengaturan_awal(ws_p):
    st.subheader("Pengaturan awal: buat admin")
    kode = str(st.secrets.get("kode_setup", ""))
    if len(kode) < 12:
        st.info('Tambahkan baris `kode_setup = "teks-acak-minimal-12-karakter"` di Secrets '
                '(di atas baris [gcp_service_account]), lalu reboot aplikasi.')
        return
    with st.form("awal"):
        k = st.text_input("Kode setup", type="password")
        u = st.text_input("Username admin")
        n = st.text_input("Nama")
        s1 = st.text_input("Kata sandi", type="password")
        s2 = st.text_input("Ulangi kata sandi", type="password")
        if st.form_submit_button("Buat admin"):
            if not hmac.compare_digest(k.encode(), kode.encode()):
                st.error("Kode setup salah.")
            elif s1 != s2:
                st.error("Kata sandi tidak sama.")
            else:
                try:
                    tambah_pengguna(ws_p, u, n, "admin", s1)
                except ValueError as e:
                    st.error(str(e))
                except Exception as e:
                    st.error(f"Gagal menyimpan: {e}")
                else:
                    st.session_state["pesan"] = "Admin dibuat. Silakan masuk."
                    st.rerun()


def halaman_masuk(ws_p):
    st.title("CRM Pelanggan")
    if "pesan" in st.session_state:
        st.success(st.session_state.pop("pesan"))
    if not ada_admin_aktif(baca(ws_p)):
        pengaturan_awal(ws_p)
        st.stop()
    with st.form("masuk"):
        u = st.text_input("Username")
        s = st.text_input("Kata sandi", type="password")
        kirim = st.form_submit_button("Masuk")
    if kirim:
        try:
            p, pesan = masuk(ws_p, u, s)
        except Exception as e:
            st.error(f"Gagal memeriksa login: {e}")
        else:
            if p:
                st.session_state["pengguna"] = {"username": p["username"],
                                                "nama": p["nama"] or p["username"], "peran": p["peran"],
                                                "marketing": p.get("marketing", "")}
                st.rerun()
            st.error(pesan)
    st.stop()


# ---- gerbang login: semua data di bawah baris ini hanya untuk pengguna yang sudah masuk ----
ws_p = sambung_pengguna() if sambung() is not None else None
if ws_p is None:  # mode lokal (tanpa Google Sheets): tanpa login
    pengguna = {"username": "lokal", "nama": "Mode lokal", "peran": "admin", "marketing": ""}
else:
    pengguna = st.session_state.get("pengguna")
    if pengguna is None:
        halaman_masuk(ws_p)
bisa_ubah = pengguna["peran"] in ("admin", "staf")

with st.sidebar:
    st.markdown(f"**{pengguna['nama']}**  \n{pengguna['peran']}" + (f" · {pengguna['marketing']}" if pengguna.get("marketing") else ""))
    if ws_p is not None:
        with st.expander("Ganti kata sandi"):
            with st.form("form_ganti_sandi"):
                lama = st.text_input("Kata sandi lama", type="password")
                baru = st.text_input("Kata sandi baru", type="password")
                ulang = st.text_input("Ulangi kata sandi baru", type="password")
                if st.form_submit_button("Simpan"):
                    if baru != ulang:
                        st.error("Kata sandi baru tidak sama.")
                    else:
                        try:
                            ganti_sandi_sendiri(ws_p, pengguna["username"], lama, baru)
                        except ValueError as e:
                            st.error(str(e))
                        except Exception as e:
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            st.success("Kata sandi diganti.")
        with st.expander("Nomor WhatsApp pengingat"):
            tersimpan = muat_no_wa().get(pengguna["username"], "")
            st.caption(f"Tersimpan: {samarkan(tersimpan)}" if tersimpan else "Belum ada nomor tersimpan.")
            with st.form("form_no_wa"):
                nomor_baru = st.text_input("Nomor WhatsApp (contoh: 0812xxxxxxx)")
                if st.form_submit_button("Simpan nomor"):
                    try:
                        ubah_nomor_wa(ws_p, pengguna["username"], nomor_baru)
                    except ValueError as e:
                        st.error(str(e))
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat_no_wa.clear()
                        st.session_state["pesan"] = "Nomor WhatsApp tersimpan." if nomor_baru.strip() else "Nomor WhatsApp dihapus."
                        st.rerun()
            st.caption("Kosongkan lalu simpan untuk berhenti menerima pengingat.")
        if st.button("Keluar"):
            st.session_state.clear()
            st.rerun()

if pengguna["peran"] != "admin" and not pengguna.get("marketing", "").strip():
    st.warning("Akun Anda belum dihubungkan ke marketing, jadi belum ada data yang dapat ditampilkan. "
               "Hubungi admin.")
    st.stop()

df_semua = muat()
if pengguna["peran"] == "admin":
    df = df_semua  # admin melihat semua customer
else:  # marketing hanya melihat customer miliknya
    mk_saya = pengguna["marketing"].strip().lower()
    df = df_semua[df_semua["marketing"].str.strip().str.lower() == mk_saya]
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

nama_tab = ["Catat cepat", "Pelanggan", "Grup", "Tambah pelanggan", "Tugas", "Pipeline"] + (["Pengguna"] if pengguna["peran"] == "admin" else [])
tabs = st.tabs(nama_tab)
tab_cepat, tab1, tab2, tab3, tab_tugas, tab_pipeline = tabs[:6]

with tab1:
    k1, k2, k3, k5, k6, k4 = st.columns([3, 2, 2, 2, 2, 1])
    cari = k1.text_input("Cari nama, alamat, kontak, telepon, kode, marketing")
    wil = k2.multiselect("Wilayah", sorted(x for x in df["wilayah"].unique() if x))
    kota = k3.multiselect("Kota", sorted(x for x in df["kota"].unique() if x))
    cb = k5.multiselect("Cara bayar", ["Tunai", "Kredit"])
    mk = k6.multiselect("Marketing", sorted(x for x in df["marketing"].unique() if x))
    ada = k4.checkbox("Punya plafon")

    f = df
    if cari:
        f = f[f["_teks"].str.contains(cari.lower(), regex=False)]
    if wil:
        f = f[f["wilayah"].isin(wil)]
    if kota:
        f = f[f["kota"].isin(kota)]
    if mk:
        f = f[f["marketing"].isin(mk)]
    if cb:
        f = f[f["cara_bayar"].isin(cb)]
    if ada:
        f = f[f["plafon"] > 0]
    f = f.reset_index(drop=True)

    st.caption(f"{len(f)} dari {len(df)} baris. Klik satu baris untuk melihat detail.")
    sel = st.dataframe(
        f[["id", "nama_customer", "nama_jobsite", "kota", "marketing", "cara_bayar", "plafon", "jt_tempo",
           "terakhir_dihubungi", "kd_group"]],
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
                   f"**Plafon kredit (per customer):** {rp(r['plafon'])}\n\n"
                   f"**Marketing:** {r['marketing'] or '-'}")
        anggota = cust[cust["kd_group"] == r["kd_group"]]
        if len(anggota) > 1:
            st.markdown(f"**Satu grup (kode {r['kd_group']}):** {len(anggota)} customer, "
                        f"total plafon {rp(anggota['plafon'].sum())}")
            st.dataframe(anggota[["nama_customer", "cara_bayar", "jumlah_jobsite", "plafon"]],
                         hide_index=True, width="stretch", column_config=PLAFON)
        else:
            st.caption(f"Tidak ada customer lain dalam grup {r['kd_group']}.")

        st.markdown("**Riwayat interaksi**")
        kunci_r = kunci_nama(r["nama_customer"])
        serumpun_df = df[df["nama_customer"].map(kunci_nama) == kunci_r]
        inter = muat_interaksi()
        riwayat = inter[inter["kunci"] == kunci_r]
        # saran isian: hanya dari catatan customer yang boleh dilihat akun ini; milik customer ini ditaruh di atas
        inter_ok = inter[inter["kunci"].isin(set(df["nama_customer"].map(kunci_nama)))]
        opsi_pic = opsi_unik(inter_ok["nama_pic"], riwayat["nama_pic"])
        opsi_jab = opsi_unik(inter_ok["jabatan_pic"], riwayat["jabatan_pic"])
        if riwayat.empty:
            st.caption("Belum ada interaksi tercatat untuk customer ini.")
        else:
            ter = riwayat.iloc[0]
            st.caption(f"Terakhir: {ter['tanggal']} · {ter['jenis']} · {ter['dicatat_oleh']}")
            with st.expander(f"Lihat riwayat interaksi ({len(riwayat)})", expanded=False):
                semua_inter = st.checkbox(f"Tampilkan semua ({len(riwayat)})", key="semua_inter") \
                    if len(riwayat) > 10 else False
                for _, it in (riwayat if semua_inter else riwayat.head(10)).iterrows():
                    st.markdown(f"**{it['tanggal']}** · {it['jenis']} · {it['dicatat_oleh']}")
                    info = info_kontak(it["nama_pic"], it["jabatan_pic"], it["lokasi"])
                    if info:
                        st.caption(info)
                    st.write(it["ringkasan"] + (f"  \n*Hasil:* {it['hasil']}" if it["hasil"] else "")
                             + (f"  \n*(diubah oleh {it['diubah_oleh']}, {it['diubah_pada'][:10]})*" if it["diubah_oleh"] else ""))

        ws_i = sambung_interaksi()
        if bisa_ubah and ws_i is not None:
            with st.expander("Catat interaksi baru"):
                ids_site = serumpun_df["id"].tolist()
                nama_site = dict(zip(serumpun_df["id"], serumpun_df["nama_jobsite"]))
                n_i = st.session_state.get("n_inter", 0)
                pic_n = st.selectbox("Nama PIC customer", opsi_pic, index=None, accept_new_options=True,
                                     placeholder="Ketik untuk mencari, atau tulis nama baru",
                                     key=f"pic_n_{r['id']}_{n_i}")
                jab0 = kanonik(jabatan_terakhir(zip(riwayat["nama_pic"], riwayat["jabatan_pic"]), pic_n),
                               opsi_jab) if pic_n else ""
                pic_j = st.selectbox("Jabatan PIC", opsi_jab, accept_new_options=True,
                                     index=opsi_jab.index(jab0) if jab0 in opsi_jab else None,
                                     placeholder="Ketik untuk mencari, atau tulis jabatan baru",
                                     key=f"pic_j_{r['id']}_{n_i}_{pic_n or ''}")
                st.caption("Pilihan diambil dari data yang pernah dicatat. Nama atau jabatan baru bisa langsung diketik.")
                with st.form(f"inter_{n_i}"):
                    a1, a2, a3 = st.columns(3)
                    tgl_i = a1.date_input("Tanggal", value=hari_ini())
                    jenis = a2.selectbox("Jenis", JENIS)
                    site = a3.selectbox("Jobsite", ids_site, index=ids_site.index(r["id"]),
                                        format_func=lambda i: nama_site[i])
                    lokasi_i = st.text_input("Lokasi interaksi")
                    ringkasan = st.text_area("Ringkasan")
                    hasil = st.text_input("Hasil / tindak lanjut (opsional)")
                    if st.form_submit_button("Simpan interaksi"):
                        try:
                            tambah_interaksi(ws_i, {
                                "tanggal": tgl_i.isoformat(), "id_pelanggan": site,
                                "nama_customer": r["nama_customer"], "jenis": jenis,
                                "ringkasan": ringkasan.strip(), "hasil": hasil.strip(),
                                "nama_pic": kanonik(pic_n, opsi_pic), "jabatan_pic": kanonik(pic_j, opsi_jab),
                                "lokasi": " ".join(lokasi_i.split()),
                                "dicatat_oleh": pengguna["username"]})
                        except ValueError as e:
                            st.error(str(e))
                        except Exception as e:
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            pesan = "Interaksi tersimpan."
                            try:  # perbarui 'terakhir dihubungi' di semua jobsite customer ini bila lebih baru
                                terbaru = max([x for x in serumpun_df["terakhir_dihubungi"] if x] + [""])
                                if tgl_i.isoformat() > terbaru:
                                    edit_kolom(sambung(), ids_site, {"terakhir_dihubungi": tgl_i.isoformat()})
                            except Exception as e:
                                pesan = f"Interaksi tersimpan, tetapi gagal memperbarui 'terakhir dihubungi': {e}"
                            muat.clear()
                            muat_interaksi.clear()
                            st.session_state["n_inter"] = st.session_state.get("n_inter", 0) + 1
                            st.session_state["pesan"] = pesan
                            st.rerun()
        elif ws_i is None:
            st.caption("Mode lokal: pencatatan interaksi aktif setelah terhubung ke Google Sheets.")

        if bisa_ubah and ws_i is not None and not riwayat.empty:
            bisa = riwayat if pengguna["peran"] == "admin" else riwayat[riwayat["dicatat_oleh"] == pengguna["username"]]
            if not bisa.empty:
                with st.expander("Ubah interaksi"):
                    if len(bisa) < len(riwayat):
                        st.caption("Anda hanya dapat mengubah interaksi yang Anda catat sendiri.")
                    label = {i: f"{t} · {j} · {s[:40]}" for i, t, j, s in
                             zip(bisa["id"], bisa["tanggal"], bisa["jenis"], bisa["ringkasan"])}
                    id_pilih = st.selectbox("Pilih interaksi", list(label), format_func=lambda i: label[i],
                                            key=f"pilih_inter_{r['id']}")
                    it_e = bisa[bisa["id"] == id_pilih].iloc[0]
                    tg0 = pd.to_datetime(it_e["tanggal"], errors="coerce")
                    with st.form(f"ubah_inter_{id_pilih}"):
                        f1, f2 = st.columns(2)
                        tgl_e = f1.date_input("Tanggal", value=hari_ini() if pd.isna(tg0) else tg0.date())
                        jenis_e = f2.selectbox("Jenis", JENIS, index=JENIS.index(it_e["jenis"])
                                               if it_e["jenis"] in JENIS else len(JENIS) - 1)
                        ringkasan_e = st.text_area("Ringkasan", value=it_e["ringkasan"])
                        hasil_e = st.text_input("Hasil / tindak lanjut (opsional)", value=it_e["hasil"])
                        w1, w2, w3 = st.columns(3)
                        nama_k = kanonik(it_e["nama_pic"], opsi_pic)
                        pic_n_e = w1.selectbox("Nama PIC customer", opsi_pic, accept_new_options=True,
                                               index=opsi_pic.index(nama_k) if nama_k in opsi_pic else None,
                                               placeholder="Ketik atau pilih", key=f"pic_n_e_{id_pilih}")
                        jab_k = kanonik(it_e["jabatan_pic"], opsi_jab)
                        pic_j_e = w2.selectbox("Jabatan PIC", opsi_jab, accept_new_options=True,
                                               index=opsi_jab.index(jab_k) if jab_k in opsi_jab else None,
                                               placeholder="Ketik atau pilih", key=f"pic_j_e_{id_pilih}")
                        lokasi_e = w3.text_input("Lokasi interaksi", value=it_e["lokasi"])
                        if st.form_submit_button("Simpan perubahan"):
                            try:
                                ubah_interaksi(ws_i, id_pilih, {"tanggal": tgl_e.isoformat(), "jenis": jenis_e,
                                                                "ringkasan": ringkasan_e.strip(),
                                                                "hasil": hasil_e.strip(), "nama_pic": kanonik(pic_n_e, opsi_pic),
                                                                "jabatan_pic": kanonik(pic_j_e, opsi_jab), "lokasi": lokasi_e.strip()},
                                          pengguna["username"])
                            except ValueError as e:
                                st.error(str(e))
                            except Exception as e:
                                st.error(f"Gagal menyimpan: {e}")
                            else:
                                pesan = "Interaksi diperbarui."
                                try:  # 'terakhir dihubungi' ikut maju bila tanggal baru lebih baru dari yang tercatat
                                    ids_semua = serumpun_df["id"].tolist()
                                    terbaru = max([x for x in serumpun_df["terakhir_dihubungi"] if x] + [""])
                                    if tgl_e.isoformat() > terbaru:
                                        edit_kolom(sambung(), ids_semua, {"terakhir_dihubungi": tgl_e.isoformat()})
                                except Exception as e:
                                    pesan = f"Interaksi diperbarui, tetapi gagal memperbarui 'terakhir dihubungi': {e}"
                                muat.clear()
                                muat_interaksi.clear()
                                st.session_state["pesan"] = pesan
                                st.rerun()

        ws_t = sambung_tugas()
        tg_c = muat_tugas()
        tg_semua = tg_c[tg_c["kunci"] == kunci_r]
        tg_c = tg_semua[tg_semua["status"] != "selesai"]
        if not tg_c.empty:
            st.markdown("**Tugas terbuka**")
            for _, t in tg_c.sort_values("tempo").iterrows():
                st.write(f"{t['jatuh_tempo'] or 'tanpa tanggal'} · {t['judul']} (untuk {t['ditugaskan_ke'] or '-'})")
        tg_selesai = tg_semua[tg_semua["status"] == "selesai"].sort_values("selesai_pada", ascending=False)
        if not tg_selesai.empty:
            with st.expander(f"Tugas selesai ({len(tg_selesai)})"):
                for _, t in tg_selesai.head(20).iterrows():
                    st.write(f"✓ {t['judul']} · jatuh tempo {t['jatuh_tempo'] or '-'} · "
                             f"selesai {t['selesai_pada'][:10] or '-'} (untuk {t['ditugaskan_ke'] or '-'})"
                             + (f" · diubah oleh {t['diubah_oleh']}" if t["diubah_oleh"] else ""))

        if bisa_ubah and ws_t is not None and not tg_semua.empty:
            if pengguna["peran"] == "admin":
                tg_bisa = tg_semua
            else:  # non-admin: tugas yang ia buat atau yang ditugaskan kepadanya
                tg_bisa = tg_semua[(tg_semua["dibuat_oleh"] == pengguna["username"])
                                   | (tg_semua["ditugaskan_ke"] == pengguna["username"])]
            if not tg_bisa.empty:
                tg_bisa = tg_bisa.assign(_selesai=tg_bisa["status"] == "selesai").sort_values(["_selesai", "tempo"])
                with st.expander("Ubah tugas"):
                    if len(tg_bisa) < len(tg_semua):
                        st.caption("Anda hanya dapat mengubah tugas yang Anda buat atau yang ditugaskan kepada Anda.")
                    label_t = {i: ("✓ " if s == "selesai" else "") + f"{j or 'tanpa tanggal'} · {u[:40]}"
                               for i, j, u, s in zip(tg_bisa["id"], tg_bisa["jatuh_tempo"],
                                                     tg_bisa["judul"], tg_bisa["status"])}
                    id_t = st.selectbox("Pilih tugas", list(label_t), format_func=lambda i: label_t[i],
                                        key=f"pilih_tugas_{r['id']}")
                    t_e = tg_bisa[tg_bisa["id"] == id_t].iloc[0]
                    opsi_e = sorted(muat_user_aktif()) if pengguna["peran"] == "admin" else [pengguna["username"]]
                    if t_e["ditugaskan_ke"] and t_e["ditugaskan_ke"] not in opsi_e:
                        opsi_e.append(t_e["ditugaskan_ke"])
                    opsi_e = opsi_e or [pengguna["username"]]
                    tempo0 = pd.to_datetime(t_e["jatuh_tempo"], errors="coerce")
                    with st.form(f"ubah_tugas_{id_t}"):
                        judul_e = st.text_input("Judul tugas", value=t_e["judul"])
                        g1, g2, g3 = st.columns(3)
                        tempo_e = g1.date_input("Jatuh tempo", value=hari_ini() if pd.isna(tempo0) else tempo0.date())
                        pemilik_e = g2.selectbox("Ditugaskan ke", opsi_e,
                                                 index=opsi_e.index(t_e["ditugaskan_ke"])
                                                 if t_e["ditugaskan_ke"] in opsi_e else 0)
                        status_e = g3.selectbox("Status", ["belum", "selesai"],
                                                index=1 if t_e["status"] == "selesai" else 0)
                        if st.form_submit_button("Simpan perubahan"):
                            isi_t = {"judul": judul_e.strip(), "jatuh_tempo": tempo_e.isoformat(),
                                     "ditugaskan_ke": pemilik_e}
                            if status_e != t_e["status"]:
                                isi_t["status"] = status_e
                            try:
                                ubah_tugas(ws_t, id_t, isi_t, pengguna["username"])
                            except ValueError as e:
                                st.error(str(e))
                            except Exception as e:
                                st.error(f"Gagal menyimpan: {e}")
                            else:
                                muat_tugas.clear()
                                st.session_state["pesan"] = "Tugas diperbarui."
                                st.rerun()

        if bisa_ubah and ws_t is not None:
            with st.expander("Buat tugas follow-up"):
                peta_user = muat_user_aktif()  # {username: marketing}
                opsi_user = (sorted(peta_user) if pengguna["peran"] == "admin" else []) or [pengguna["username"]]
                pemilik_awal = next((u for u, m in peta_user.items()
                                     if r["marketing"] and m.strip().lower() == r["marketing"].strip().lower()),
                                    pengguna["username"])
                with st.form(f"tugas_{st.session_state.get('n_tugas', 0)}"):
                    judul_t = st.text_input("Judul tugas (misalnya: telepon untuk penawaran)")
                    b1, b2 = st.columns(2)
                    tempo_t = b1.date_input("Jatuh tempo", value=hari_ini() + timedelta(days=3))
                    pemilik = b2.selectbox("Ditugaskan ke", opsi_user,
                                           index=opsi_user.index(pemilik_awal)
                                           if pemilik_awal in opsi_user else 0)
                    if st.form_submit_button("Simpan tugas"):
                        try:
                            tambah_tugas(ws_t, {"id_pelanggan": r["id"], "nama_customer": r["nama_customer"],
                                                "judul": judul_t.strip(), "jatuh_tempo": tempo_t.isoformat(),
                                                "ditugaskan_ke": pemilik, "dibuat_oleh": pengguna["username"]})
                        except ValueError as e:
                            st.error(str(e))
                        except Exception as e:
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            muat_tugas.clear()
                            st.session_state["n_tugas"] = st.session_state.get("n_tugas", 0) + 1
                            st.session_state["pesan"] = "Tugas tersimpan."
                            st.rerun()

        ws_d = sambung_deal()
        dl_c = muat_deal()
        dl_semua = dl_c[dl_c["kunci"] == kunci_r]
        dl_c = dl_semua[~dl_semua["tahap"].isin(TERTUTUP)]
        if not dl_c.empty:
            st.markdown("**Peluang penjualan terbuka**")
            for _, d_ in dl_c.iterrows():
                st.write(f"{d_['nama_deal']} · {d_['tahap']} · {rp(d_['nilai_n'])}"
                         f" (closing {d_['tgl_closing_perkiraan'] or '-'})")
        dl_tutup = dl_semua[dl_semua["tahap"].isin(TERTUTUP)].sort_values("tgl_diperbarui", ascending=False)
        if not dl_tutup.empty:
            with st.expander(f"Peluang selesai ({len(dl_tutup)})"):
                for _, d_ in dl_tutup.head(20).iterrows():
                    st.write(f"{'✓' if d_['tahap'] == 'Menang' else '✗'} {d_['nama_deal']} · {d_['tahap']} · "
                             f"{rp(d_['nilai_n'])} · {d_['tgl_diperbarui'] or '-'}"
                             + (f" · diubah oleh {d_['diubah_oleh']}" if d_["diubah_oleh"] else ""))

        if bisa_ubah and ws_d is not None and not dl_semua.empty:
            dl_urut = dl_semua.assign(_tutup=dl_semua["tahap"].isin(TERTUTUP)).sort_values(["_tutup", "tgl_closing_perkiraan"])
            with st.expander("Ubah peluang"):
                label_d = {i: f"{n[:40]} · {t} · {rp(v)}" for i, n, t, v in
                           zip(dl_urut["id"], dl_urut["nama_deal"], dl_urut["tahap"], dl_urut["nilai_n"])}
                id_d = st.selectbox("Pilih peluang", list(label_d), format_func=lambda i: label_d[i],
                                    key=f"pilih_deal_{r['id']}")
                d_e = dl_urut[dl_urut["id"] == id_d].iloc[0]
                closing0 = pd.to_datetime(d_e["tgl_closing_perkiraan"], errors="coerce")
                with st.form(f"ubah_deal_{id_d}"):
                    nama_e = st.text_input("Nama peluang", value=d_e["nama_deal"])
                    h1, h2, h3 = st.columns(3)
                    nilai_e = h1.number_input("Nilai (Rp)", min_value=0, step=1_000_000, value=int(d_e["nilai_n"]))
                    tahap_e = h2.selectbox("Tahap", TAHAP, index=TAHAP.index(d_e["tahap"]) if d_e["tahap"] in TAHAP else 0)
                    closing_e = h3.date_input("Perkiraan closing",
                                              value=hari_ini() if pd.isna(closing0) else closing0.date())
                    if st.form_submit_button("Simpan perubahan"):
                        try:
                            ubah_deal(ws_d, id_d, {"nama_deal": nama_e.strip(), "nilai": int(nilai_e),
                                                   "tahap": tahap_e, "tgl_closing_perkiraan": closing_e.isoformat()},
                                      pengguna["username"])
                        except ValueError as e:
                            st.error(str(e))
                        except Exception as e:
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            muat_deal.clear()
                            st.session_state["pesan"] = "Peluang diperbarui."
                            st.rerun()

        if bisa_ubah and ws_d is not None:
            with st.expander("Buat peluang penjualan"):
                with st.form(f"deal_{st.session_state.get('n_deal', 0)}"):
                    nama_d = st.text_input("Nama peluang (misalnya: pengadaan paket B)")
                    e1, e2, e3 = st.columns(3)
                    nilai_d = e1.number_input("Nilai (Rp)", min_value=0, step=1_000_000)
                    tahap_d = e2.selectbox("Tahap", [t for t in TAHAP if t not in TERTUTUP])
                    tempo_d = e3.date_input("Perkiraan closing", value=hari_ini() + timedelta(days=30))
                    if st.form_submit_button("Simpan peluang"):
                        try:
                            tambah_deal(ws_d, {"id_pelanggan": r["id"], "nama_customer": r["nama_customer"],
                                               "nama_deal": nama_d.strip(), "tahap": tahap_d,
                                               "nilai": int(nilai_d), "tgl_closing_perkiraan": tempo_d.isoformat(),
                                               "dibuat_oleh": pengguna["username"]})
                        except ValueError as e:
                            st.error(str(e))
                        except Exception as e:
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            muat_deal.clear()
                            st.session_state["n_deal"] = st.session_state.get("n_deal", 0) + 1
                            st.session_state["pesan"] = "Peluang penjualan tersimpan."
                            st.rerun()

        with st.expander("Ubah status / catatan"):
            ws = sambung()
            if not bisa_ubah:
                st.info("Peran Anda hanya dapat melihat data.")
            elif ws is None:
                st.info("Mode lokal: pengeditan aktif setelah aplikasi terhubung ke Google Sheets.")
            else:
                serumpun = df[df["nama_customer"].map(kunci_nama) == kunci_nama(r["nama_customer"])]["id"].tolist()
                opsi = STATUS + ([r["status"]] if r["status"] not in STATUS else [])
                tgl0 = pd.to_datetime(r["terakhir_dihubungi"], errors="coerce")
                with st.form(f"edit_{r['id']}"):
                    status = st.selectbox("Status", opsi, index=opsi.index(r["status"]))
                    tgl = st.date_input("Terakhir dihubungi", value=None if pd.isna(tgl0) else tgl0.date())
                    catatan = st.text_area("Catatan", value=r["catatan"])
                    mk_pilih, mk_baru = r["marketing"], ""
                    if pengguna["peran"] == "admin":
                        daftar_mk = sorted(x for x in df["marketing"].unique() if x)
                        opsi_mk = [""] + daftar_mk
                        mk_pilih = st.selectbox("Marketing (berlaku untuk semua jobsite customer ini)", opsi_mk,
                                                index=opsi_mk.index(r["marketing"]))
                        mk_baru = st.text_input("Marketing baru (isi hanya jika namanya belum ada di daftar)")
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
                            mk_final = mk_baru.strip() or mk_pilih
                            pesan_mk = ""
                            if mk_final != r["marketing"]:
                                try:
                                    edit_kolom(ws, serumpun, {"marketing": mk_final})
                                except Exception as e:
                                    pesan_mk = f" Marketing gagal disimpan: {e}"
                            st.session_state["pesan"] = f"Tersimpan untuk {len(ids)} baris." + pesan_mk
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
    if not bisa_ubah:
        st.info("Peran Anda hanya dapat melihat data.")
    elif ws is None:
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
            mk_pilih, mk_baru = pengguna.get("marketing", ""), ""
            if pengguna["peran"] == "admin":
                daftar_mk = sorted(x for x in df["marketing"].unique() if x)
                m1, m2 = st.columns(2)
                mk_pilih = m1.selectbox("Marketing", [""] + daftar_mk)
                mk_baru = m2.text_input("Marketing baru (jika namanya belum ada di daftar)")
            catatan = st.text_area("Catatan")

            if st.form_submit_button("Tambah"):
                nama = nama.strip()
                ada = df[df["nama_customer"].map(kunci_nama) == kunci_nama(nama)]
                ada_lain = ada.empty and not df_semua[df_semua["nama_customer"].map(kunci_nama) == kunci_nama(nama)].empty
                if not nama:
                    st.error("Nama customer wajib diisi.")
                elif ada_lain:
                    st.error("Nama customer ini sudah terdaftar atas marketing lain. Hubungi admin.")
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
                           "status": status, "catatan": catatan.strip(), "terakhir_dihubungi": "",
                           "marketing": mk_baru.strip() or mk_pilih}
                    try:
                        kode_baru = tambah_pelanggan(ws, rec)
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat.clear()
                        st.session_state["n_tambah"] = st.session_state.get("n_tambah", 0) + 1
                        st.session_state["pesan"] = f"Pelanggan ditambahkan (kode {kode_baru})."
                        st.rerun()

if len(tabs) > 6:  # tab khusus admin
    with tabs[6]:
        if ws_p is None:
            st.info("Manajemen pengguna aktif setelah aplikasi terhubung ke Google Sheets.")
        else:
            users = pd.DataFrame(baca(ws_p))
            if "marketing" not in users.columns:
                users["marketing"] = ""
            if "no_wa" not in users.columns:
                users["no_wa"] = ""
            st.dataframe(users[["username", "nama", "peran", "marketing", "no_wa", "aktif", "gagal", "terkunci_hingga", "dibuat"]],
                         hide_index=True, width="stretch")

            st.markdown("**Tambah pengguna**")
            with st.form(f"user_baru_{st.session_state.get('n_user', 0)}"):
                c1, c2, c3 = st.columns(3)
                u = c1.text_input("Username")
                n = c2.text_input("Nama")
                r = c3.selectbox("Peran", PERAN, index=1)
                mk_u = st.selectbox("Marketing (wajib untuk non-admin, agar bisa melihat customernya)",
                                    [""] + sorted(x for x in df_semua["marketing"].unique() if x))
                no_wa_u = st.text_input("Nomor WhatsApp pengingat (opsional, contoh: 0812xxxxxxx)")
                s = st.text_input("Kata sandi awal (minimal 8 karakter)", type="password")
                if st.form_submit_button("Tambah pengguna"):
                    try:
                        tambah_pengguna(ws_p, u, n, r, s, mk_u, no_wa_u)
                    except ValueError as e:
                        st.error(str(e))
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        st.session_state["n_user"] = st.session_state.get("n_user", 0) + 1
                        st.session_state["pesan"] = f"Pengguna {u.strip().lower()} ditambahkan."
                        st.rerun()

            st.markdown("**Ubah pengguna**")
            pilih = st.selectbox("Pengguna", users["username"].tolist())
            kini = users[users["username"] == pilih].iloc[0]
            with st.form(f"ubah_{pilih}"):
                peran_b = st.selectbox("Peran", PERAN,
                                       index=PERAN.index(kini["peran"]) if kini["peran"] in PERAN else 1)
                aktif_b = st.checkbox("Aktif", value=str(kini["aktif"]).strip().lower() == "ya")
                opsi_mkb = [""] + sorted(x for x in df_semua["marketing"].unique() if x)
                mk_awal = str(kini.get("marketing", ""))
                if mk_awal not in opsi_mkb:
                    opsi_mkb.append(mk_awal)
                mk_b = st.selectbox("Marketing", opsi_mkb, index=opsi_mkb.index(mk_awal))
                no_wa_b = st.text_input("Nomor WhatsApp pengingat (kosongkan untuk menghapus)",
                                        value=str(kini.get("no_wa", "")))
                buka = st.checkbox("Buka kunci akun (hapus hitungan salah sandi)")
                sandi_b = st.text_input("Kata sandi baru (kosongkan jika tidak diganti)", type="password")
                if st.form_submit_button("Simpan perubahan"):
                    if pilih == pengguna["username"] and (peran_b != "admin" or not aktif_b):
                        st.error("Anda tidak dapat menurunkan atau menonaktifkan akun Anda sendiri.")
                    else:
                        try:
                            if sandi_b:
                                cek_kekuatan(sandi_b)
                            isi = {"peran": peran_b, "aktif": "ya" if aktif_b else "tidak", "marketing": mk_b,
                                   "no_wa": normalisasi_nomor(no_wa_b)}
                            if buka:
                                isi.update({"gagal": 0, "terkunci_hingga": ""})
                            edit_kolom(ws_p, [pilih], isi, kolom_kunci="username")
                            if sandi_b:
                                ganti_sandi(ws_p, pilih, sandi_b)
                        except ValueError as e:
                            st.error(str(e))
                        except Exception as e:
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            st.session_state["pesan"] = f"Perubahan untuk {pilih} tersimpan."
                            st.rerun()

with tab_tugas:
    ws_t = sambung_tugas()
    hari = pd.Timestamp(hari_ini())
    if ws_t is None:
        st.info("Mode lokal: tugas aktif setelah aplikasi terhubung ke Google Sheets.")
    else:
        tg = muat_tugas()
        if pengguna["peran"] != "admin":  # hanya tugas untuk customer yang boleh dilihat
            tg = tg[tg["kunci"].isin(set(df["nama_customer"].map(kunci_nama)))]
        saya = st.checkbox("Hanya tugas saya", value=True)
        buka = tg[tg["status"] != "selesai"]
        if saya:
            buka = buka[buka["ditugaskan_ke"] == pengguna["username"]]
        buka = buka.assign(selisih=(buka["tempo"] - hari).dt.days).sort_values(["tempo", "id"])

        m1, m2, m3 = st.columns(3)
        m1.metric("Terlambat", int((buka["selisih"] < 0).sum()))
        m2.metric("Hari ini", int((buka["selisih"] == 0).sum()))
        m3.metric("7 hari ke depan", int(((buka["selisih"] > 0) & (buka["selisih"] <= 7)).sum()))
        if buka.empty:
            st.caption("Tidak ada tugas terbuka. Buat tugas dari halaman detail pelanggan (tab Pelanggan).")

        kelompok = [("Terlambat", buka["selisih"] < 0), ("Hari ini", buka["selisih"] == 0),
                    ("7 hari ke depan", (buka["selisih"] > 0) & (buka["selisih"] <= 7)),
                    ("Lebih dari 7 hari / tanpa tanggal", ~(buka["selisih"] <= 7))]
        for nama_k, mask in kelompok:
            g = buka[mask]
            if g.empty:
                continue
            st.markdown(f":red[**{nama_k}**] ({len(g)})" if nama_k == "Terlambat" else f"**{nama_k}** ({len(g)})")
            for _, t in g.iterrows():
                c1, c2 = st.columns([6, 1])
                c1.markdown(f"{t['judul']} · **{t['nama_customer']}**  \n"
                            f"{t['jatuh_tempo'] or 'tanpa tanggal'} · untuk {t['ditugaskan_ke'] or '-'}")
                if bisa_ubah and c2.button("Selesai", key=f"selesai_{t['id']}"):
                    try:
                        selesaikan(ws_t, t["id"])
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat_tugas.clear()
                        st.session_state["pesan"] = "Tugas ditandai selesai."
                        st.rerun()

        with st.expander("Pelanggan yang lama tidak dihubungi"):
            batas = st.slider("Lebih dari (hari)", 7, 180, 30)
            hanya_plafon = st.checkbox("Hanya yang punya plafon", value=True)
            cu = (df.assign(kunci=df["nama_customer"].map(kunci_nama)).groupby("kunci", as_index=False)
                    .agg(nama_customer=("nama_customer", "first"),
                         terakhir_dihubungi=("terakhir_dihubungi", "max"), plafon=("plafon", "max")))
            cu["hari_sejak"] = (hari - pd.to_datetime(cu["terakhir_dihubungi"], errors="coerce")).dt.days
            lama = cu[(cu["hari_sejak"] > batas) | cu["hari_sejak"].isna()]
            if hanya_plafon:
                lama = lama[lama["plafon"] > 0]
            st.caption(f"{len(lama)} customer. Kolom tanggal kosong = belum pernah ada interaksi tercatat.")
            st.dataframe(lama.sort_values("plafon", ascending=False)
                         [["nama_customer", "terakhir_dihubungi", "hari_sejak", "plafon"]],
                         hide_index=True, width="stretch", column_config=PLAFON)

with tab2:
    with st.expander("Ringkasan per marketing"):
        if df["marketing"].eq("").all():
            st.caption("Kolom marketing belum terisi.")
        else:
            dm = df.assign(kunci=df["nama_customer"].map(kunci_nama),
                           marketing=df["marketing"].replace("", "(belum ada)"))
            per = dm.groupby(["marketing", "kunci"], as_index=False).agg(
                plafon=("plafon", "max"), jobsite=("id", "count"))
            ringkas = (per.groupby("marketing", as_index=False)
                          .agg(customer=("kunci", "count"), jobsite=("jobsite", "sum"),
                               total_plafon=("plafon", "sum"))
                          .sort_values("total_plafon", ascending=False))
            st.dataframe(ringkas, hide_index=True, width="stretch",
                         column_config={"total_plafon": st.column_config.NumberColumn(
                             "Total plafon", format="Rp %d")})

with tab_pipeline:
    if sambung_deal() is None:
        st.info("Mode lokal: pipeline aktif setelah aplikasi terhubung ke Google Sheets.")
    else:
        kunci_ok = df["nama_customer"].map(kunci_nama)
        peta_mk = df.assign(kunci=kunci_ok).drop_duplicates("kunci").set_index("kunci")["marketing"]
        dl = muat_deal()
        dl = dl[dl["kunci"].isin(set(kunci_ok))]  # hanya customer yang boleh dilihat (admin: semua)
        dl = dl.assign(marketing=dl["kunci"].map(peta_mk).fillna(""))
        if pengguna["peran"] == "admin":
            mk_p = st.multiselect("Marketing", sorted(x for x in dl["marketing"].unique() if x), key="mk_pipeline")
            if mk_p:
                dl = dl[dl["marketing"].isin(mk_p)]

        terbuka = dl[~dl["tahap"].isin(TERTUTUP)]
        menang = dl[dl["tahap"] == "Menang"]
        selesai = len(menang) + int((dl["tahap"] == "Kalah").sum())
        bulan = hari_ini().isoformat()[:7]
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Peluang terbuka", len(terbuka))
        q2.metric("Nilai pipeline", rp(terbuka["nilai_n"].sum()))
        q3.metric("Menang bulan ini", rp(menang[menang["tgl_diperbarui"].str[:7] == bulan]["nilai_n"].sum()))
        q4.metric("Win rate", f"{len(menang) / selesai:.0%}" if selesai else "-")

        galat = st.session_state.pop("galat_deal", None)
        if galat:
            st.error(f"Gagal menyimpan: {galat}")
        if dl.empty:
            st.caption("Belum ada peluang penjualan. Buat dari halaman detail pelanggan (tab Pelanggan).")
        semua_k = st.checkbox("Tampilkan semua kartu", value=False)
        for kol, tahap in zip(st.columns(len(TAHAP)), TAHAP):
            g = dl[dl["tahap"] == tahap]
            g = (g.sort_values("tgl_diperbarui", ascending=False) if tahap in TERTUTUP
                 else g.sort_values("tgl_closing_perkiraan"))
            kol.markdown(f"**{tahap}**")
            kol.caption(f"{len(g)} · {rp(g['nilai_n'].sum())}")
            for _, d_ in (g if semua_k else g.head(10)).iterrows():
                with kol.container(border=True):
                    st.markdown(f"**{d_['nama_deal']}**")
                    st.caption(d_["nama_customer"] + (f" · {d_['marketing']}"
                               if pengguna["peran"] == "admin" and d_["marketing"] else ""))
                    st.write(rp(d_["nilai_n"]) + (f" · closing {d_['tgl_closing_perkiraan']}"
                             if d_["tgl_closing_perkiraan"] and tahap not in TERTUTUP else ""))
                    kunci_w = f"tahap_{d_['id']}"
                    st.session_state[kunci_w] = tahap  # data di Sheet adalah acuan
                    st.selectbox("Tahap", TAHAP, key=kunci_w, label_visibility="collapsed",
                                 disabled=not bisa_ubah, on_change=pindah_tahap_cb, args=(d_["id"],))
            if not semua_k and len(g) > 10:
                kol.caption(f"+{len(g) - 10} lainnya")


# ---------------- Catat cepat (layar ringkas untuk ponsel) ----------------
def _cepat_pill():  # memilih dari tombol "sering dikunjungi" mengosongkan pencarian
    st.session_state[f"cepat_sel_{st.session_state.get('n_cepat', 0)}"] = None


def _cepat_sel():  # memilih dari pencarian mengosongkan tombol
    st.session_state[f"cepat_pill_{st.session_state.get('n_cepat', 0)}"] = None


with tab_cepat:
    ws_ic = sambung_interaksi()
    if "pesan_cepat" in st.session_state:
        st.success(st.session_state.pop("pesan_cepat"))
    if not bisa_ubah:
        st.info("Peran Anda hanya dapat melihat data, jadi tidak dapat mencatat interaksi.")
    elif ws_ic is None:
        st.info("Mode lokal: pencatatan interaksi aktif setelah aplikasi terhubung ke Google Sheets.")
    elif df.empty:
        st.info("Belum ada pelanggan yang dapat Anda lihat.")
    else:
        n_c = st.session_state.get("n_cepat", 0)
        kunci_df = df["nama_customer"].map(kunci_nama)
        pel = df.assign(kunci=kunci_df).groupby("kunci", as_index=False).agg(nama=("nama_customer", "first"))
        inter_c = muat_interaksi()
        inter_c = inter_c[inter_c["kunci"].isin(set(kunci_df))]  # hanya customer yang boleh dilihat
        milik = inter_c[inter_c["dicatat_oleh"] == pengguna["username"]]
        pel["saya"] = pel["kunci"].map(milik.groupby("kunci").size()).fillna(0).astype(int)
        pel["total"] = pel["kunci"].map(inter_c.groupby("kunci").size()).fillna(0).astype(int)
        pel["terakhir"] = pel["kunci"].map(inter_c.groupby("kunci")["tanggal"].max()).fillna("")
        # paling sering Anda catat di atas; seri -> paling banyak dicatat siapa pun -> paling baru -> abjad
        pel = pel.sort_values(["saya", "total", "terakhir", "nama"], ascending=[False, False, False, True])
        nama_k = dict(zip(pel["kunci"], pel["nama"]))
        etiket = {k: nama_k[k] + (f" · {s}×" if s else "") for k, s in zip(pel["kunci"], pel["saya"])}

        sering = pel[pel["saya"] > 0]["kunci"].head(6).tolist()
        if sering:
            pil = st.pills("Sering dikunjungi", sering, selection_mode="single", format_func=lambda k: nama_k[k],
                           key=f"cepat_pill_{n_c}", on_change=_cepat_pill)
        else:
            pil = None
            st.caption("Pelanggan yang sering Anda catat akan muncul di sini sebagai tombol pintas.")
        sel = st.selectbox("Pelanggan", pel["kunci"].tolist(), index=None, format_func=lambda k: etiket[k],
                           placeholder="Ketik untuk mencari pelanggan", key=f"cepat_sel_{n_c}", on_change=_cepat_sel)
        kunci_p = sel or pil

        if not kunci_p:
            st.caption("Pilih pelanggan untuk mulai mencatat.")
        else:
            sites = df[kunci_df == kunci_p]
            riw_c = inter_c[inter_c["kunci"] == kunci_p]
            nama_c = sites["nama_customer"].iloc[0]
            st.markdown(f"**{nama_c}**")
            if riw_c.empty:
                st.caption("Belum ada interaksi tercatat untuk customer ini.")
            else:
                t_ = riw_c.iloc[0]
                ket = info_kontak(t_["nama_pic"], t_["jabatan_pic"], t_["lokasi"])
                st.caption(f"Terakhir: {t_['tanggal']} · {t_['jenis']} · {t_['dicatat_oleh']}" + (f" · {ket}" if ket else ""))

            ids_s = sites["id"].tolist()
            nama_s = dict(zip(sites["id"], sites["nama_jobsite"]))
            if len(ids_s) > 1:
                awal_s = next((i for i in riw_c["id_pelanggan"] if i in ids_s), ids_s[0])
                site_c = st.selectbox("Jobsite", ids_s, index=ids_s.index(awal_s), format_func=lambda i: nama_s[i],
                                      key=f"cepat_site_{n_c}_{kunci_p}")
            else:
                site_c = ids_s[0]

            opsi_pic_c = opsi_unik(inter_c["nama_pic"], riw_c["nama_pic"])
            opsi_jab_c = opsi_unik(inter_c["jabatan_pic"], riw_c["jabatan_pic"])
            pic_c = st.selectbox("Nama PIC customer", opsi_pic_c, index=None, accept_new_options=True,
                                 placeholder="Ketik atau pilih nama PIC", key=f"cepat_pic_{n_c}_{kunci_p}")
            jab0 = kanonik(jabatan_terakhir(zip(riw_c["nama_pic"], riw_c["jabatan_pic"]), pic_c),
                           opsi_jab_c) if pic_c else ""
            jab_c = st.selectbox("Jabatan PIC", opsi_jab_c, accept_new_options=True,
                                 index=opsi_jab_c.index(jab0) if jab0 in opsi_jab_c else None,
                                 placeholder="Ketik atau pilih jabatan", key=f"cepat_jab_{n_c}_{kunci_p}_{pic_c or ''}")

            with st.form(f"cepat_form_{n_c}"):
                f1, f2 = st.columns(2)
                jenis_c = f1.selectbox("Jenis", JENIS, index=JENIS.index("Kunjungan"))
                tgl_c = f2.date_input("Tanggal", value=hari_ini())
                lokasi_c = st.text_input("Lokasi")
                ringkasan_c = st.text_area("Ringkasan", height=100)
                hasil_c = st.text_input("Hasil / tindak lanjut (opsional)")
                if st.form_submit_button("Simpan interaksi", type="primary"):
                    try:
                        tambah_interaksi(ws_ic, {
                            "tanggal": tgl_c.isoformat(), "id_pelanggan": site_c, "nama_customer": nama_c,
                            "jenis": jenis_c, "nama_pic": kanonik(pic_c, opsi_pic_c),
                            "jabatan_pic": kanonik(jab_c, opsi_jab_c), "lokasi": " ".join(lokasi_c.split()),
                            "ringkasan": ringkasan_c.strip(), "hasil": hasil_c.strip(),
                            "dicatat_oleh": pengguna["username"]})
                    except ValueError as e:
                        st.error(str(e))
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        pesan_c = f"Tersimpan: {jenis_c} dengan {nama_c}."
                        try:  # 'terakhir dihubungi' di semua jobsite customer ini ikut maju bila tanggalnya lebih baru
                            terbaru = max([x for x in sites["terakhir_dihubungi"] if x] + [""])
                            if tgl_c.isoformat() > terbaru:
                                edit_kolom(sambung(), ids_s, {"terakhir_dihubungi": tgl_c.isoformat()})
                        except Exception as e:
                            pesan_c += f" Namun gagal memperbarui 'terakhir dihubungi': {e}"
                        muat.clear()
                        muat_interaksi.clear()
                        st.session_state["n_cepat"] = n_c + 1
                        st.session_state["pesan_cepat"] = pesan_c
                        st.rerun()
