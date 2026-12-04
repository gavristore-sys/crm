import hmac
import os
import re
import time
import inspect
import json
import shutil
from datetime import date, timedelta


def _sorot_gt(r):
    """Gaya baris GRAND TOTAL pada tabel: latar kuning dan huruf tebal."""
    v_ = [str(v).strip().upper() for v in r.values]
    if "GRAND TOTAL" in v_:
        gaya = "background-color:#fde68a;color:#111827;font-weight:bold"
    elif "SUB TOTAL" in v_:
        gaya = "background-color:#dbeafe;color:#111827;font-weight:bold"
    else:
        gaya = ""
    return [gaya] * len(r)


import pandas as pd
import altair as alt
import streamlit as st
from sumber import SUMBER
from unit import NAMA_PRODUK, NAMA_UNIT, PRODUK_BAWAAN, UNIT_BAWAAN, daftar_unit, kunci_folder_data, produk_dari, unit_dari, kg_per_satuan
from crm_data import kunci_nama, label_bayar, ringkas_customer, ringkas_grup
from sheets_io import edit_kolom, tambah_pelanggan
from auth import (PERAN, ada_admin_aktif, baca, cek_kekuatan, ganti_sandi, ganti_sandi_sendiri,
                  masuk, tambah_pengguna, ubah_nomor_wa, ws_pengguna)
from wa import kirim_fonnte, normalisasi_nomor, samarkan
from stafwa import baca as baca_staf, nonaktifkan_staf, tambah_staf, ws_staf
from interaksi import JENIS, KOLOM as KOLOM_INTERAKSI, info_kontak, jabatan_terakhir, kanonik, opsi_unik
from interaksi import MAKS_LAMPIRAN, daftar_lampiran, gabung_lampiran, tambah_interaksi, ubah_interaksi, ws_interaksi
from interaksi import baca as baca_interaksi
from tugas import MAKS_LAMPIRAN as MAKS_LAMPIRAN_TUGAS
from tugas import KATEGORI_INTERNAL, KOLOM as KOLOM_TUGAS, hari_ini, sekarang, selesaikan, tambah_tugas, ubah_tugas, ws_tugas
from tugas import baca as baca_tugas
from deal import KOLOM as KOLOM_DEAL, TAHAP, TERTUTUP, tambah_deal, ubah_deal, ws_deal
from deal import baca as baca_deal
from kontak import KOLOM as KOLOM_KONTAK, BEBERAPA, CAKUPAN, GRUP, SATU, berlaku, daftar_customer, link_telp, link_wa
from kontak import tambah_kontak, tampil_nomor, ubah_kontak, uraikan_cakupan, ws_kontak
from kontak import baca as baca_kontak
import lokasi as lok
if not hasattr(lok, "titik_ftid"):   # modul lama masih tersimpan di memori server setelah deploy -> muat ulang
    import importlib
    lok = importlib.reload(lok)
from keluhan import KATEGORI, PRIORITAS, STATUS as STATUS_KELUHAN, TERBUKA, tambah_keluhan, ubah_keluhan, umur_hari, ws_keluhan
from keluhan import KOLOM as KOLOM_KELUHAN
from keluhan import baca as baca_keluhan
import hargakompetitor as hkp
from dokumen import JENIS as JENIS_DOKUMEN, KOLOM as KOLOM_DOKUMEN, cari_duplikat, jalur_folder, sha256_hex, tambah_dokumen, ws_dokumen
from dokumen import BUKTI, MAKS_BERKAS_BUKTI, MAKS_HALAMAN, MAKS_MB, cek_isian, daftar_berkas, hapus_dokumen
from dokumen import periksa_berkas, set_tautan_publik, set_wa_terkirim, ubah_dokumen
from dokumen import CARA_BAYAR as CARA_BAYAR_DOK
from dokumen import baca as baca_dokumen_sheet, nama_file as nama_file_dokumen
from baca_dokumen import MODEL_BAWAAN, bukti_kosong, cocokkan_customer, gabung_bukti, parse_kuantitas
from baca_dokumen import baca as baca_isi_dokumen
from baca_lokal import baca as baca_lokal_isi
from pesan_spk import fmt_angka_id, fmt_kuantitas, keterangan_bukti, keterangan_po, susun_pesan_spk
from hakakses import MENU as MENU_APLIKASI, hak_efektif, hapus_hak, ringkas_hak, simpan_hak, ws_hak
from hakakses import baca as baca_hak
import drive_io
import rencana as rcn
import penjualan as pjl
import ketrencana as ktr
import rencana_unit as rcu
import kalkulasi as klk
import kalk_ui
import kendaraan
import biaya_kas
import laporan_armada
import ban
import biaya_kendaraan
import kalkulasi_pdf
import stok_keluar as stk
import stok_harian as skh
import isi_kilang
import nota_pertamina
import nomor_surat as nsr
import surat_pdf
import ttd_pad
from dbf import baca_dbf, info_dbf
import tempfile
from impor_dbf import baca_berkas, gabung_folder, keluarkan_dbt, nama_arsip, nama_dbt
from penagihan import TABEL as TABEL_PEN, TAHAP as TAHAP_SIKLUS, TAHUN_AWAL, TAHUN_PIUTANG, tambah_piutang_lama, bangun_siklus, gabung_isi, ganti_isi, hitung_tahap
from penagihan import jenis_berkas, limit_pada, siapkan as siapkan_pen, siapkan_limit, ws_tabel
from penagihan import BEDA as BUKTI_BEDA, COCOK as BUKTI_COCOK, cocokkan_bukti, tagihan_per_po
from penagihan import BUCKET as BUCKET_UMUR, BELUM_TTK as BELUM_TTK_UMUR, bangun_piutang, ringkas_umur_piutang
from penagihan import baca as baca_pen, marketing_surat_jalan
from suratjalan import KOLOM as KOLOM_SJ, KOLOM_DBF as KOLOM_SJ_DBF, SUMBER_DBF as SUMBER_SJ, ws_suratjalan
from suratjalan import atur_tautan, bandingkan, batal as sj_batal, dari_dbf, daftar_po, impor as impor_sj
import marketing_map as mm
import kinerja as kn
from selisih_tonase import TOLERANSI_PERSEN, baris_susut, rekap_supir
from suratjalan import ke_kg, kg_hitung, ringkas_po, saran_massal, selisih_persen, terkirim_per_po, angka as angka_sj
from suratjalan import baca as baca_sj, baris_ganda as baris_ganda_sj, rapikan_ganda as rapikan_ganda_sj
from suratjalan import tautan_nomor_po

STATUS = ["", "Aktif", "Prospek", "Tidak aktif"]  # ubah sesuai kebutuhan

st.set_page_config(page_title="CRM Pelanggan", layout="wide")

st.markdown("""<style>
/* Warna netral (translusen) supaya terbaca di tema terang maupun gelap; aksen merah Jaya Trade */
:root { --merah: #E42328; }
.block-container { padding-top: 2.2rem; max-width: 1400px; }
h1, h2, h3 { letter-spacing: -0.01em; }
h2 { border-bottom: 3px solid var(--merah); padding-bottom: .25rem; display: inline-block; }
div[data-testid="stMetric"] { background: rgba(128,128,128,.10); border: 1px solid rgba(128,128,128,.25); border-left: 5px solid var(--merah);
    border-radius: 10px; padding: .7rem 1rem; }
div[data-testid="stMetricLabel"] p { opacity: .75; font-size: .82rem; font-weight: 600; text-transform: uppercase; letter-spacing: .03em; }
div[data-testid="stMetricValue"] { font-weight: 700; font-size: clamp(.95rem, 1.4vw, 1.5rem); line-height: 1.2; }
div[data-testid="stMetricValue"] > div { overflow: visible !important; text-overflow: clip !important; white-space: normal; overflow-wrap: anywhere; }
button[data-baseweb="tab"] { font-weight: 600; }
button[data-baseweb="tab"][aria-selected="true"] { color: var(--merah); }
div[data-baseweb="tab-highlight"] { background-color: var(--merah) !important; }
div.stButton > button, div.stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button { border-radius: 8px; font-weight: 600; }
div.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primary"],
div.stDownloadButton > button[kind="primary"] { background: var(--merah); border-color: var(--merah); color: #fff; }
div[data-testid="stExpander"] { border: 1px solid rgba(128,128,128,.30); border-radius: 10px; }
div[data-testid="stForm"] { border: 1px solid rgba(128,128,128,.30); border-radius: 10px; }
section[data-testid="stSidebar"] { border-right: 4px solid var(--merah); }
@media (max-width: 640px) { .block-container { padding-left: .8rem; padding-right: .8rem; } }
</style>""", unsafe_allow_html=True)


def rp(x):
    return "Rp " + f"{int(x):,}".replace(",", ".")


def rp_ringkas(x):
    """Rupiah singkat untuk kartu angka sempit: Rp 12,3 miliar / Rp 1,2 triliun."""
    x = float(x)
    for batas, satuan in ((1e12, "triliun"), (1e9, "miliar"), (1e6, "juta")):
        if abs(x) >= batas:
            return f"Rp {x / batas:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + f" {satuan}"
    return rp(x)


_dataframe_asli = st.dataframe


def _dataframe_rp(data=None, *args, **kw):
    """st.dataframe dengan kolom berformat 'Rp %d' / '%d kg' ditampilkan memakai pemisah titik (Rp 1.234.567), nilainya tetap angka (bisa diurutkan)."""
    FORMAT = {"Rp %d": ("Rp ", ""), "%d kg": ("", " kg")}
    warna = kw.pop("_warna", None)   # {kolom: warna latar} untuk mewarnai sel kolom tertentu (hanya bersama kolom berformat)
    try:
        cfg = dict(kw.get("column_config") or {})
        kolom = {k: FORMAT[(v.get("type_config") or {}).get("format")] for k, v in cfg.items()
                 if isinstance(v, dict) and (v.get("type_config") or {}).get("format") in FORMAT
                 and isinstance(data, pd.DataFrame) and k in data.columns}
        if kolom:
            baru_cfg = {**cfg, **{k: {**cfg[k], "type_config": {**cfg[k]["type_config"], "format": None}} for k in kolom}}
            def buat(awalan, akhiran):
                return lambda v: f"{awalan}{int(round(v)):,}".replace(",", ".") + akhiran if pd.api.types.is_number(v) and pd.notna(v) else ""
            def umum(v):
                if v is None or (isinstance(v, float) and pd.isna(v)):
                    return ""
                return f"{v:.0f}" if isinstance(v, float) and float(v).is_integer() else str(v)
            gaya = data.style.format({c: (buat(*kolom[c]) if c in kolom else umum) for c in data.columns})
            for c_w, w_ in (warna or {}).items():
                if c_w in data.columns:
                    gaya = gaya.set_properties(subset=[c_w], **{"background-color": w_, "color": "#1b2027"})
            return _dataframe_asli(gaya, *args, **{**kw, "column_config": baru_cfg})
    except Exception:
        pass
    return _dataframe_asli(data, *args, **kw)


st.dataframe = _dataframe_rp


def rapikan(df):
    df = df.copy()
    if "marketing" not in df.columns:  # sheet lama tanpa kolom marketing
        df["marketing"] = ""
    df["unit"] = df["unit"].map(unit_dari) if "unit" in df.columns else UNIT_BAWAAN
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
    if "database_url" in st.secrets:
        from pgsheet import PgSheet
        return PgSheet(st.secrets["database_url"])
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


@st.cache_resource
def sambung_kontak():
    """Tab 'Kontak' (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_kontak(sh)


@st.cache_resource
def sambung_keluhan():
    """Tab 'Keluhan' (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_keluhan(sh)


@st.cache_data(ttl=300)
def muat_kontak():
    ws = sambung_kontak()
    d = pd.DataFrame(baca_kontak(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=KOLOM_KONTAK).fillna("").astype(str)
    d["kunci"] = d["nama_customer"].map(kunci_nama)
    return d


@st.cache_data(ttl=120)
def muat_keluhan():
    ws = sambung_keluhan()
    d = pd.DataFrame(baca_keluhan(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=KOLOM_KELUHAN).fillna("").astype(str)
    d["kunci"] = d["nama_customer"].map(kunci_nama)
    d["_rank"] = d["prioritas"].map({"Tinggi": 0, "Sedang": 1, "Rendah": 2}).fillna(3)  # Tinggi paling atas
    return d


@st.cache_resource
def sambung_harga_kompetitor():
    sh = buka_sheet()
    return None if sh is None else hkp.ws_harga(sh)


@st.cache_data(ttl=120)
def muat_harga_kompetitor():
    ws = sambung_harga_kompetitor()
    d = pd.DataFrame(hkp.baca(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=hkp.KOLOM).fillna("").astype(str)
    d["kunci"] = d["nama_customer"].map(kunci_nama)
    return d


def _harga_kompetitor():
    """Sub-menu Aktivitas > Harga kompetitor: catat harga jual kompetitor yang diketahui di customer (acuan analisa Asisten)."""
    if sambung_harga_kompetitor() is None:
        st.info("Mode lokal: harga kompetitor aktif setelah aplikasi terhubung ke database.")
        return
    d = muat_harga_kompetitor()
    d = d[d["batal"].str.upper() != "Y"]
    if pengguna["peran"] != "admin":   # hanya customer yang boleh dilihat akun ini
        d = d[d["kunci"].isin(set(df["nama_customer"].map(kunci_nama)))]
    st.caption("Catat harga jual kompetitor yang Anda ketahui di customer. Data ini dibaca Asisten sebagai acuan analisa harga.")
    ring = hkp.ringkas(d.to_dict("records"))
    m1, m2, m3 = st.columns(3)
    m1.metric("Catatan (90 hari)", sum(r_["catatan"] for r_ in ring))
    m2.metric("Kompetitor terdata", len(ring))
    m3.metric("Catatan terbaru", ring[0]["terakhir"] if ring else "-")
    fr = lambda v_: f"{v_:,.0f}".replace(",", ".")
    if ring:
        st.markdown("**Ringkasan per kompetitor (90 hari terakhir, Rp/kg)**")
        st.dataframe(pd.DataFrame([{"Kompetitor": r_["kompetitor"], "Catatan": r_["catatan"], "Terendah": fr(r_["terendah"]),
                                    "Rata-rata": fr(r_["rata_rata"]), "Tertinggi": fr(r_["tertinggi"]), "Terakhir": r_["terakhir"]}
                                   for r_ in ring]), hide_index=True, width="stretch")
    if bisa_input:
        with st.expander("Catat harga kompetitor baru", expanded=not len(d)):
            pel = (df.assign(kunci=df["nama_customer"].map(kunci_nama)).groupby("kunci", as_index=False).agg(nama=("nama_customer", "first")))
            peta = dict(zip(pel["kunci"], pel["nama"]))
            n_ = st.session_state.get("n_hk", 0)
            kc = st.selectbox("Customer", sorted(peta, key=lambda k_: peta[k_]), index=None, format_func=lambda k_: peta[k_],
                              placeholder="Ketik untuk mencari customer", key=f"hk_cust_{n_}")
            c1, c2 = st.columns(2)
            nama_ada = {}
            for nm_ in muat_harga_kompetitor()["kompetitor"]:
                nm_ = " ".join(str(nm_).split())
                if nm_:
                    nama_ada.setdefault(nm_.upper(), nm_)
            kk_komp = f"hk_komp_{n_}"
            ketik_k = c1.selectbox("Nama kompetitor / pemasok lain", sorted(nama_ada.values(), key=str.upper), index=None,
                                   accept_new_options=True, placeholder="Ketik untuk mencari, atau tulis nama baru", key=kk_komp)
            komp = " ".join(str(ketik_k or "").split())
            if komp.upper() in nama_ada:   # sudah ada dengan huruf besar/kecil berbeda: pakai penulisan yang ada
                komp = nama_ada[komp.upper()]
            produk = c2.text_input("Produk", value="Aspal curah", key=f"hk_prod_{n_}")
            c3, c4, c5 = st.columns([2, 1, 2])
            harga = c3.text_input("Harga", placeholder="mis. 10.500", key=f"hk_harga_{n_}")
            satuan = c4.selectbox("Satuan", hkp.SATUAN, key=f"hk_sat_{n_}")
            tgl = c5.date_input("Tanggal info", value=hari_ini(), max_value=hari_ini(), key=f"hk_tgl_{n_}")
            c6, c7, c8 = st.columns(3)
            ppn = c6.selectbox("PPN", hkp.PPN, key=f"hk_ppn_{n_}")
            syarat = c7.selectbox("Syarat kirim", hkp.SYARAT, key=f"hk_syarat_{n_}")
            opsi_term = ["Tunai", "7 hari", "14 hari", "30 hari", "45 hari", "60 hari"]
            for t_ in muat_harga_kompetitor()["term_bayar"]:
                t_ = " ".join(str(t_).split())
                if t_ and t_.upper() not in {o_.upper() for o_ in opsi_term}:
                    opsi_term.append(t_)
            term = c8.selectbox("Termin bayar", opsi_term, index=None, accept_new_options=True,
                                placeholder="Ketik untuk mencari, atau tulis termin baru", key=f"hk_term_{n_}")
            term = " ".join(str(term or "").split())
            c9, c10, c11 = st.columns(3)
            vol = c9.text_input("Volume (ton)", key=f"hk_vol_{n_}")
            sumber = c10.selectbox("Sumber info", hkp.SUMBER, key=f"hk_sumber_{n_}")
            yakin = c11.selectbox("Tingkat keyakinan", hkp.KEYAKINAN, index=1, key=f"hk_yakin_{n_}")
            cat = st.text_area("Catatan", key=f"hk_cat_{n_}", height=80)
            pencatat_h = pilih_pencatat(st, f"hk_pencatat_{n_}")
            lamp_h = st.file_uploader(f"Lampiran bukti (opsional): foto/screenshot penawaran, PO, atau PDF. PDF, JPG, atau PNG, maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file, hingga {MAKS_LAMPIRAN} file",
                                      type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True, key=f"hk_lamp_{n_}")
            if st.button("Simpan harga kompetitor", key=f"hk_simpan_{n_}"):
                tersimpan_h = []
                try:
                    if not kc:
                        raise ValueError("Customer wajib dipilih.")
                    files_h = [(b_.name, b_.getvalue()) for b_ in (lamp_h or [])]
                    galat_h = galat_lampiran(files_h, untuk="catatan harga")
                    if galat_h:
                        raise ValueError(" ".join(galat_h))
                    hkp.periksa_input({"nama_customer": peta[kc], "kompetitor": komp, "harga": harga, "satuan": satuan, "tanggal": tgl.isoformat()})
                    if files_h:
                        tersimpan_h = unggah_lampiran(files_h, tgl.isoformat(), "Harga kompetitor", peta[kc], kategori="Harga kompetitor")
                    sites_ = df[df["nama_customer"].map(kunci_nama) == kc]
                    hkp.tambah_harga(sambung_harga_kompetitor(), {
                        "tanggal": tgl.isoformat(), "id_pelanggan": str(sites_["id"].iloc[0]) if "id" in sites_.columns and len(sites_) else "",
                        "nama_customer": peta[kc], "kompetitor": komp.strip(), "produk": produk.strip(), "harga": harga, "satuan": satuan,
                        "ppn": ppn, "syarat_kirim": syarat, "term_bayar": term.strip(), "volume_ton": vol.strip(), "sumber_info": sumber,
                        "keyakinan": yakin, "catatan": cat.strip(), "lampiran": gabung_lampiran({}, tersimpan_h),
                        "dibuat_oleh": pencatat_h})
                except ValueError as e_:
                    st.error(str(e_))
                except Exception as e_:
                    if tersimpan_h:
                        batalkan_unggahan(sesi_drive(), tersimpan_h)
                    st.error(f"Gagal menyimpan: {e_}")
                else:
                    muat_harga_kompetitor.clear()
                    st.session_state["n_hk"] = n_ + 1
                    st.session_state["pesan"] = "Harga kompetitor tersimpan."
                    st.rerun()
    if d.empty:
        st.caption("Belum ada catatan harga kompetitor.")
        return
    f1, f2 = st.columns(2)
    pk = f1.multiselect("Kompetitor", sorted(d["kompetitor"].str.upper().unique()))
    pc = f2.multiselect("Customer", sorted(d["nama_customer"].unique()))
    v = d if not pk else d[d["kompetitor"].str.upper().isin(pk)]
    v = v if not pc else v[v["nama_customer"].isin(pc)]
    v = v.assign(_n=pd.to_numeric(v["id"], errors="coerce")).sort_values(["tanggal", "_n"], ascending=False)
    v = v.assign(file=v["lampiran"].map(lambda x_: f"📎 {len(daftar_lampiran({'lampiran': x_}))}" if daftar_lampiran({"lampiran": x_}) else ""))
    tampil_v = v[["id", "tanggal", "nama_customer", "kompetitor", "produk", "harga_rp_kg", "ppn", "syarat_kirim", "term_bayar", "volume_ton",
                  "keyakinan", "sumber_info", "file", "catatan", "dibuat_oleh"]].rename(columns={"harga_rp_kg": "Rp/kg"})
    sel = st.dataframe(tampil_v, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="tabel_hk")
    if sel.selection.rows:
        b_ = v.iloc[sel.selection.rows[0]]
        if daftar_lampiran({"lampiran": b_["lampiran"]}):
            st.markdown(f"**Lampiran catatan #{b_['id']}**")
            tombol_unduh_dokumen({"id": f"hk{b_['id']}", "berkas": b_["lampiran"]}, "hk")
    if sel.selection.rows and (bisa_edit or b_["dibuat_oleh"] == pengguna.get("username", "")):
        sid = b_["id"]
        ws_hk = sambung_harga_kompetitor()
        with st.expander(f"Ubah atau hapus catatan #{sid} ({b_['kompetitor']} di {b_['nama_customer']}, {b_['tanggal']})", expanded=True):
            sem = muat_harga_kompetitor()
            ada_k = {}
            for nm_ in sem["kompetitor"]:
                nm_ = " ".join(str(nm_).split())
                if nm_:
                    ada_k.setdefault(nm_.upper(), nm_)
            opsi_k = sorted(ada_k.values(), key=str.upper)
            opsi_t = ["Tunai", "7 hari", "14 hari", "30 hari", "45 hari", "60 hari"]
            for t_ in list(sem["term_bayar"]) + [b_["term_bayar"]]:
                t_ = " ".join(str(t_).split())
                if t_ and t_.upper() not in {o_.upper() for o_ in opsi_t}:
                    opsi_t.append(t_)
            pos = lambda opsi_, nilai_: opsi_.index(nilai_) if nilai_ in opsi_ else None
            e1, e2 = st.columns(2)
            ek = e1.selectbox("Nama kompetitor / pemasok lain", opsi_k, index=pos(opsi_k, b_["kompetitor"]), accept_new_options=True,
                              placeholder="Ketik untuk mencari, atau tulis nama baru", key=f"hke_komp_{sid}")
            ep = e2.text_input("Produk", value=b_["produk"], key=f"hke_prod_{sid}")
            e3, e4, e5 = st.columns([2, 1, 2])
            eh = e3.text_input("Harga", value=str(hkp.angka(b_["harga"]) and int(hkp.angka(b_["harga"]))), key=f"hke_harga_{sid}")
            es = e4.selectbox("Satuan", hkp.SATUAN, index=pos(hkp.SATUAN, b_["satuan"]) or 0, key=f"hke_sat_{sid}")
            try:
                tgl0 = date.fromisoformat(b_["tanggal"])
            except ValueError:
                tgl0 = hari_ini()
            et = e5.date_input("Tanggal info", value=tgl0, max_value=hari_ini(), key=f"hke_tgl_{sid}")
            e6, e7, e8 = st.columns(3)
            epn = e6.selectbox("PPN", hkp.PPN, index=pos(hkp.PPN, b_["ppn"]) or 0, key=f"hke_ppn_{sid}")
            esy = e7.selectbox("Syarat kirim", hkp.SYARAT, index=pos(hkp.SYARAT, b_["syarat_kirim"]) or 0, key=f"hke_syarat_{sid}")
            etm = e8.selectbox("Termin bayar", opsi_t, index=pos(opsi_t, " ".join(b_["term_bayar"].split())), accept_new_options=True,
                               placeholder="Ketik untuk mencari, atau tulis termin baru", key=f"hke_term_{sid}")
            e9, e10, e11 = st.columns(3)
            ev = e9.text_input("Volume (ton)", value=b_["volume_ton"], key=f"hke_vol_{sid}")
            esm = e10.selectbox("Sumber info", hkp.SUMBER, index=pos(hkp.SUMBER, b_["sumber_info"]) or 0, key=f"hke_sumber_{sid}")
            eky = e11.selectbox("Tingkat keyakinan", hkp.KEYAKINAN, index=pos(hkp.KEYAKINAN, b_["keyakinan"]) or 0, key=f"hke_yakin_{sid}")
            ec = st.text_area("Catatan", value=b_["catatan"], key=f"hke_cat_{sid}", height=80)
            ada_l = daftar_lampiran({"lampiran": b_["lampiran"]})
            lamp_e = st.file_uploader(f"Tambah lampiran (opsional): PDF, JPG, atau PNG, maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file"
                                      + (f", sudah ada {len(ada_l)} dari {MAKS_LAMPIRAN}" if ada_l else ""),
                                      type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True, key=f"hke_lamp_{sid}")
            if st.button("Simpan perubahan", key=f"hke_simpan_{sid}", type="primary"):
                baru_l = []
                try:
                    nama_k = " ".join(str(ek or "").split())
                    nama_k = ada_k.get(nama_k.upper(), nama_k)
                    files_e = [(b2_.name, b2_.getvalue()) for b2_ in (lamp_e or [])]
                    galat_e = galat_lampiran(files_e, sudah=len(ada_l), untuk="catatan harga")
                    if galat_e:
                        raise ValueError(" ".join(galat_e))
                    isi_e = {"tanggal": et.isoformat(), "kompetitor": nama_k, "produk": ep.strip(), "harga": eh, "satuan": es, "ppn": epn,
                             "syarat_kirim": esy, "term_bayar": " ".join(str(etm or "").split()), "volume_ton": ev.strip(),
                             "sumber_info": esm, "keyakinan": eky, "catatan": ec.strip()}
                    hkp.periksa_input({**b_.to_dict(), **isi_e, "nama_customer": b_["nama_customer"]})
                    if not nama_k:
                        raise ValueError("Nama kompetitor wajib diisi.")
                    if files_e:
                        baru_l = unggah_lampiran(files_e, et.isoformat(), "Harga kompetitor", b_["nama_customer"], sudah=len(ada_l), kategori="Harga kompetitor")
                        isi_e["lampiran"] = gabung_lampiran({"lampiran": b_["lampiran"]}, baru_l)
                    hkp.ubah_harga(ws_hk, sid, b_.to_dict(), isi_e, pengguna.get("username", ""))
                except ValueError as e_:
                    st.error(str(e_))
                except Exception as e_:
                    if baru_l:
                        batalkan_unggahan(sesi_drive(), baru_l)
                    st.error(f"Gagal menyimpan: {e_}")
                else:
                    muat_harga_kompetitor.clear()
                    st.session_state["pesan"] = f"Catatan #{sid} diperbarui."
                    st.rerun()
            st.divider()
            yakin_h = st.checkbox("Saya yakin ingin menghapus catatan ini", key=f"hke_yakinhapus_{sid}")
            if st.button("Hapus catatan", key=f"hke_hapus_{sid}", disabled=not yakin_h):
                try:
                    hkp.batalkan(ws_hk, sid, pengguna.get("username", ""))
                except Exception as e_:
                    st.error(f"Gagal menghapus: {e_}")
                else:
                    muat_harga_kompetitor.clear()
                    st.session_state["pesan"] = f"Catatan #{sid} dihapus."
                    st.rerun()
            st.caption("Catatan yang dihapus tidak tampil lagi dan tidak dibaca Asisten. Barisnya tetap tersimpan sebagai jejak audit, begitu pula file lampiran di Drive.")

def _rahasia(nama, bawaan=""):
    try:
        return st.secrets.get(nama, bawaan)
    except Exception:
        return bawaan


@st.cache_resource
def sambung_dokumen():
    """Tab 'Dokumen' (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_dokumen(sh)


@st.cache_data(ttl=300)
def muat_dokumen():
    ws = sambung_dokumen()
    d = pd.DataFrame(baca_dokumen_sheet(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=KOLOM_DOKUMEN).fillna("").astype(str)
    d = d[d["dihapus_pada"] == ""]  # dokumen yang sudah dihapus tidak tampil dan tidak dihitung
    d["kunci"] = d["nama_customer"].map(kunci_nama)
    d["_n"] = pd.to_numeric(d["id"], errors="coerce").fillna(0)
    return d.sort_values("_n", ascending=False).drop(columns=["_n"])


def unit_aktif():
    """Unit yang sedang dipilih di sidebar; JTC bila pilihan unit belum tampil (baru ada satu unit)."""
    return unit_dari(st.session_state.get("filter_unit"))


def produk_aktif():
    """Produk yang sedang dipilih di sidebar (CURAH bila belum ada pilihan)."""
    return produk_dari(st.session_state.get("filter_produk"))


def folder_data_unit():
    """Isi Secrets folder data Drive unit aktif: drive_folder_data (JTC), drive_folder_data_JTI, drive_folder_data_GBU."""
    return _rahasia(kunci_folder_data(unit_aktif()))


@st.cache_resource
def _sambung_sj(unit, produk=PRODUK_BAWAAN):
    """Surat jalan sebuah unit dan produk (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_suratjalan(sh, unit, produk)


def sambung_sj():
    return _sambung_sj(unit_aktif(), produk_aktif())


def _baca_sj(unit, produk=PRODUK_BAWAAN):
    """Surat jalan unit+produk dibaca langsung (tanpa cache) -- dipakai ringkasan lintas unit agar memori tidak menumpuk."""
    ws = _sambung_sj(unit, produk)
    d = pd.DataFrame(baca_sj(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=KOLOM_SJ).fillna("").astype(str)
    d = d[d["no_do"].str.strip() != ""]  # baris kosong sisa penghapusan manual di Sheet diabaikan
    d = ke_kg(d, ("qkotor_b", "qtera_b", "qbersih_b", "qkotor_m", "qtera_m", "qbersih_m"), kg_per_satuan(produk))   # Bag 25 kg, Drum 200 kg
    # nomor SJ ganda dihitung sekali: yang ditautkan ke PO didahulukan, lalu yang paling atas
    d = d.assign(_tt=(d["id_po_dok"].str.strip() == "")).sort_values("_tt", kind="stable")
    return d.drop_duplicates("no_do", keep="first").drop(columns="_tt").sort_index()


@st.cache_data(ttl=300, max_entries=8)
def _muat_sj(unit, produk=PRODUK_BAWAAN):
    return _baca_sj(unit, produk)


def muat_sj():
    return _muat_sj(unit_aktif(), produk_aktif())


muat_sj.clear = _muat_sj.clear


@st.cache_data(ttl=300, max_entries=8)
def _ganda_sj(unit, produk=PRODUK_BAWAAN):
    ws = _sambung_sj(unit, produk)
    return baris_ganda_sj(baca_sj(ws)) if ws is not None else []


def ganda_sj_unit():
    return _ganda_sj(unit_aktif(), produk_aktif())


ganda_sj_unit.clear = _ganda_sj.clear


@st.cache_resource
def _sambung_pen(jenis, unit, produk=PRODUK_BAWAAN):
    """Salinan tabel internal (Permohonan, Kwitansi, Pembayaran, TandaTerima, LimitCus) sebuah unit dan produk, atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_tabel(sh, jenis, unit, produk)


def sambung_pen(jenis):
    return _sambung_pen(jenis, unit_aktif(), produk_aktif())


@st.cache_resource
def klk_pdf_dari_isi(isi, hs=None, P=None):
    """PDF lembar kalkulasi dari isi riwayat (hs dihitung ulang dengan parameter yang tersimpan bila tidak diberikan)."""
    if hs is None:
        Pk = {**(P or {}), **{k_: float(v_) for k_, v_ in (isi.get("param") or {}).items()}}
        hs = klk.hitung(float(isi.get("harga_incl_ppn") or 0), float(isi.get("usd") or 0), float(isi.get("kurs") or 0), float(isi.get("bulan_bayar") or 0),
                        float(isi.get("angk", isi.get("angkutan_per_ton") or 0) or 0), Pk, float(isi.get("provisi_persen") or 0) / 100,
                        float(isi.get("bea_masuk") or 0))
    try:
        tg = date.fromisoformat(isi["tanggal_cetak"]) if isi.get("tanggal_cetak") else hari_ini()
    except ValueError:
        tg = hari_ini()
    ttd = {str(t_["id"]): t_ for t_ in (muat_ttd() or [])}
    return kalkulasi_pdf.buat_pdf({
        "keterangan": isi.get("ket", "JTI-C"), "bulan": float(isi.get("bulan_bayar") or 0), "kurs": float(isi.get("kurs") or 0), "usd": float(isi.get("usd") or 0),
        "customer": isi.get("nama") or "(tanpa nama)", "lokasi": isi.get("lokasi", ""), "hs": hs, "harga_incl": float(isi.get("harga_incl_ppn") or 0),
        "bea_masuk": float(isi.get("bea_masuk") or 0), "provisi": float(isi.get("provisi_persen") or 0) / 100,
        "bunga": float(isi.get("bunga_persen") or 0) / 100, "tanggal": tg,
        "mengetahui": {"nama": isi.get("m_nama", ""), "jabatan": isi.get("m_jabatan", ""), "gambar": gambar_ttd(ttd.get(str(isi.get("m_ttd", ""))))},
        "dibuat": {"nama": isi.get("d_nama", ""), "jabatan": isi.get("d_jabatan", ""), "gambar": gambar_ttd(ttd.get(str(isi.get("d_ttd", ""))))}})


@st.cache_data(ttl=300, show_spinner="Membaca data kalkulasi...")
def muat_sumber_kalk(file_id):
    """Harga aspal, biaya per ton, dan kas jalan: dari database CRM bila sudah ada; sisanya dari Google Sheet 'Kalkulasi CILACAP'."""
    sh = buka_sheet()
    db_harga, db_biaya, db_ongkos, db_judul = [], {}, [], ""
    if sh is not None:
        try:
            db_harga, db_biaya = klk.harga_dari_db(sh), klk.biaya_dari_db(sh)
        except Exception:
            pass
        try:
            db_ongkos, db_judul = klk.ongkos_dari_db(sh)
        except Exception:
            pass
    if db_harga and db_biaya and db_ongkos:   # semuanya sudah di database: tidak perlu Google Sheets
        return {"harga": db_harga, "param": db_biaya, "ongkos": db_ongkos, "judul_kas": db_judul, "sumber": ("database", "database", "database")}
    src = klk.baca_sumber(sesi_drive(), file_id)
    if db_harga:
        src["harga"] = db_harga
    if db_biaya:
        src["param"] = {**src["param"], **db_biaya}
    if db_ongkos:
        src["ongkos"], src["judul_kas"] = db_ongkos, db_judul
    src["sumber"] = ("database" if db_harga else "Google Sheet", "database" if db_biaya else "Google Sheet", "database" if db_ongkos else "Google Sheet")
    return src


def sambung_kalk(nama):
    sh = buka_sheet()
    if sh is None:
        return None
    return klk.ws_param(sh) if nama == "param" else klk.ws_riwayat(sh)


@st.cache_data(ttl=120)
def muat_param_kalk():
    ws = sambung_kalk("param")
    return klk.baca(ws) if ws is not None else []


@st.cache_data(ttl=120)
def muat_riwayat_kalk():
    ws = sambung_kalk("riwayat")
    return klk.baca(ws) if ws is not None else []


def sambung_ket():
    """Tab 'KetRencana' (keterangan pencapaian rencana vs realisasi), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ktr.ws_ket(sh)


@st.cache_data(ttl=120)
def muat_ket():
    ws = sambung_ket()
    return ktr.baca(ws) if ws is not None else []


@st.cache_data(ttl=60, show_spinner=False)
def muat_nilai_tab_rencana(file_id, judul):
    return rcn._nilai_tab(sesi_drive_rencana(), file_id, judul)


def editor_rencana_sheet(file_id, judul_tab, vol_mode, thn_r, bln_r):
    """Sunting rencana mingguan Cilacap langsung di web; perubahan ditulis ke sel yang sama di Google Sheet rencana (sel lain tidak disentuh)."""
    try:
        nilai = muat_nilai_tab_rencana(file_id, judul_tab)
    except drive_io.DriveError as e:
        st.warning(f"Rencana tidak bisa dibuka untuk disunting: {e}")
        return
    kolom_minggu, baris_cus = rcn.posisi_tab(nilai)
    if not baris_cus:
        return
    satuan = "kg" if vol_mode else "Rp"
    kol = sorted(kolom_minggu)
    label = {j_: f"M{kolom_minggu[j_][0]} ({kolom_minggu[j_][1]}-{kolom_minggu[j_][2]})" for j_ in kol}

    def _sel(b_, j_):
        baris = nilai[b_ - 1]
        return rcn.angka_sel(baris[j_]) if j_ < len(baris) else 0.0

    awal = pd.DataFrame([{"Customer": n_, **{label[j_]: _sel(b_, j_) for j_ in kol}} for b_, n_ in baris_cus],
                        index=[b_ for b_, _ in baris_cus])
    awal = awal[awal[[label[j_] for j_ in kol]].sum(axis=1) > 0]   # customer tanpa angka rencana M1-M4 tidak ditampilkan
    if awal.empty:
        return
    with st.expander(f"Input rencana {'Volume' if vol_mode else 'Cash in'} (tersinkron ke Google Sheet)"):
        st.caption(f"Ubah angka rencana per minggu ({satuan}); tombol Simpan menulis nilainya ke sel yang sama di spreadsheet '{judul_tab}'. "
                   "Hanya sel yang Anda ubah yang ditulis. Customer baru atau baris total tetap diatur langsung di spreadsheet.")
        cfg = {"Customer": st.column_config.TextColumn(disabled=True, width="large")}
        for j_ in kol:
            cfg[label[j_]] = st.column_config.NumberColumn(min_value=0, step=1, format="%d " + satuan if vol_mode else "Rp %d")
        edit = st.data_editor(awal, hide_index=True, width="stretch", disabled=not bisa_input, column_config=cfg,
                              key=f"rvs_ed_{file_id}_{judul_tab}")
        if st.button("Simpan ke Google Sheet", key=f"rvs_simpan_{file_id}_{judul_tab}", disabled=not bisa_input):
            ubah = {}
            for b_ in awal.index:
                for j_ in kol:
                    baru, lama = float(edit.at[b_, label[j_]] or 0), float(awal.at[b_, label[j_]])
                    if abs(baru - lama) > 0.0001:
                        ubah[(b_, j_)] = int(baru) if baru == int(baru) else baru
            if not ubah:
                st.info("Tidak ada perubahan.")
            else:
                try:
                    n_ = rcn.tulis_sel(sesi_drive_rencana(), file_id, judul_tab, ubah)
                except drive_io.DriveError as e:
                    st.error(f"Gagal menulis ke spreadsheet: {e} Pastikan akun aplikasi punya akses Editor ke file ini.")
                else:
                    muat_nilai_tab_rencana.clear()
                    muat_rencana.clear()
                    st.session_state["pesan"] = f"{n_} sel rencana ditulis ke Google Sheet."
                    st.rerun()


def tampil_rencana_banding(data_r, real_r, real_tunai_r, vol_mode, thn_r, bln_r, bulan_ket, jenis_ket, sumber_r, mk_peta=None, boleh=None, peta_mk=None, baca_saja=False, minggu_bawaan=None):
    """Tabel rencana vs realisasi (KPI, tabel per customer + Marketing, keterangan, tunai). Dipakai Cilacap (rencana dari Drive) dan unit lain (input di aplikasi)."""
    mk_peta = mk_peta or {}
    baris_r, tanpa_rc, tanpa_rl = rcn.susun(data_r, real_r, minggu_bawaan)
    if boleh is not None:
        baris_r = [b_ for b_ in baris_r if b_["kunci"] in boleh]
    if not baris_r:
        st.info("Belum ada rencana maupun realisasi untuk bulan ini.")
        return
    satuan = "kg" if vol_mode else "Rp"
    fm = (lambda v_: f"{int(round(v_)):,}".replace(",", ".") + " kg") if vol_mode else rp
    tot_rc = sum(b_["rencana"] for b_ in baris_r)
    tot_rl = sum(b_["realisasi"] for b_ in baris_r)
    jt_rc = rcn.rencana_sampai(baris_r, hari_ini(), thn_r, bln_r)
    rl_jt = sum(b_["realisasi"] for b_ in baris_r if b_["rencana"] > 0)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Rencana bulan ini", fm(tot_rc))
    k2.metric("Realisasi", fm(tot_rl))
    k3.metric("Capaian bulan", f"{tot_rl / tot_rc:.0%}" if tot_rc else "-",
              help="Realisasi dibanding total rencana satu bulan penuh.")
    k4.metric("Capaian s.d. hari ini", f"{tot_rl / jt_rc:.0%}" if jt_rc else "-",
              help="Realisasi dibanding rencana yang jatuh tempo sampai hari ini (minggu yang sudah lewat atau berjalan).")
    mg_r = sorted({b_["minggu"] for b_ in baris_r})
    lab_r = {m_: next((f"M{m_} ({b_['dari']}-{b_['sampai']})" for b_ in baris_r if b_["minggu"] == m_), f"M{m_}") for m_ in mg_r}
    per_c = {}
    for b_ in baris_r:
        c_ = per_c.setdefault(b_["customer"], {"Customer": b_["customer"], "Saldo piutang awal": b_["saldo"] if not vol_mode else None})
        c_[f"{lab_r[b_['minggu']]} rencana"] = b_["rencana"]
        c_[f"{lab_r[b_['minggu']]} realisasi"] = b_["realisasi"]
        c_["Total rencana"] = c_.get("Total rencana", 0.0) + b_["rencana"]
        c_["Total realisasi"] = c_.get("Total realisasi", 0.0) + b_["realisasi"]
    tr_ = pd.DataFrame(list(per_c.values()))
    if vol_mode:
        tr_ = tr_.drop(columns=["Saldo piutang awal"])
    tr_["Selisih"] = tr_["Total realisasi"] - tr_["Total rencana"]
    tr_["Capaian (%)"] = [round(rl_ / rc2_ * 100) if rc2_ else None for rl_, rc2_ in zip(tr_["Total realisasi"], tr_["Total rencana"])]
    tr_ = tr_[(tr_["Total rencana"] > 0) | (tr_["Total realisasi"] > 0)].sort_values("Total rencana", ascending=False)
    jml_ = {c_: tr_[c_].sum() for c_ in tr_.columns if c_ not in ("Customer", "Capaian (%)")}
    jml_["Customer"] = "TOTAL"
    jml_["Capaian (%)"] = round(jml_["Total realisasi"] / jml_["Total rencana"] * 100) if jml_["Total rencana"] else None
    tr_ = pd.concat([tr_, pd.DataFrame([jml_])], ignore_index=True)
    try:
        ket_r = ktr.peta(muat_ket(), bulan_ket, jenis_ket)
    except Exception as e:
        ket_r = {}
        st.warning(f"Keterangan pencapaian tidak bisa dibaca: {e}")
    tr_["Keterangan"] = [ket_r.get(kunci_nama(c_), "") if c_ != "TOTAL" else "" for c_ in tr_["Customer"]]
    peta_mk = peta_mk or {}
    def _mk(c_):
        if c_ == "TOTAL":
            return ""
        k_ = kunci_nama(c_)
        return mk_peta.get(k_) or peta_mk.get(k_) or peta_mk.get(rcn.cocokkan_nama(c_, list(peta_mk)) or "", "")
    tr_["Marketing"] = [_mk(c_) for c_ in tr_["Customer"]]
    urut_k = (["Customer", "Marketing"] + ([] if vol_mode else ["Saldo piutang awal"])
              + [f"{lab_r[m_]} {j_}" for m_ in mg_r for j_ in ("rencana", "realisasi")]
              + ["Total rencana", "Total realisasi", "Selisih", "Capaian (%)", "Keterangan"])
    tr_ = tr_[[c_ for c_ in urut_k if c_ in tr_.columns]]
    fmt_k = "%d kg" if vol_mode else "Rp %d"
    cfg_r = {c_: st.column_config.NumberColumn(format=fmt_k) for c_ in tr_.columns if c_ not in ("Customer", "Marketing", "Capaian (%)", "Keterangan")}
    cfg_r["Capaian (%)"] = st.column_config.NumberColumn(format="%d%%")
    cfg_r["Customer"] = st.column_config.TextColumn(pinned=True, width="medium")   # nama customer tetap terlihat saat tabel digeser ke kanan
    _palet_r = ["#dbeafe", "#dcfce7", "#fef3c7", "#fce7f3", "#ede9fe", "#ffedd5", "#cffafe"]   # satu warna per minggu; Total realisasi: hijau tua lembut
    _warna_r = {f"{lab_r[m_]} realisasi": _palet_r[i_ % len(_palet_r)] for i_, m_ in enumerate(mg_r)}
    _warna_r["Total realisasi"] = "#bbf7d0"
    st.dataframe(tr_, hide_index=True, width="stretch", column_config=cfg_r, _warna=_warna_r)
    st.download_button("Unduh CSV", tr_.to_csv(index=False).encode("utf-8-sig"), f"rencana_vs_realisasi_{thn_r}-{bln_r:02d}.csv", "text/csv")
    isi_ket = tr_[tr_["Customer"] != "TOTAL"][["Customer", "Total rencana", "Total realisasi", "Capaian (%)", "Keterangan"]].copy()
    isi_ket["Status"] = ["Belum tercapai" if rl_ < rc_ - 0.5 else "Melebihi target" if rl_ > rc_ + 0.5 else "Tercapai"
                         for rl_, rc_ in zip(isi_ket["Total realisasi"], isi_ket["Total rencana"])]
    isi_ket = isi_ket.reset_index(drop=True)
    kosong_ket = int(((isi_ket["Status"] != "Tercapai") & (isi_ket["Keterangan"].str.strip() == "")).sum())
    if not baca_saja:   # tautan publik tidak menampilkan editor keterangan (kolom Keterangan tetap tampil di tabel)
        with st.expander(f"Keterangan pencapaian ({kosong_ket} customer belum diberi keterangan)", expanded=kosong_ket > 0 and bisa_input):
            st.caption("Jelaskan mengapa rencana belum tercapai atau melebihi target. Keterangan disimpan per bulan, per jenis "
                       f"({'Volume' if vol_mode else 'Cash in'}), per customer, dan tampil di kolom Keterangan pada tabel di atas.")
            sunting = st.data_editor(
                isi_ket[["Customer", "Status", "Total rencana", "Total realisasi", "Capaian (%)", "Keterangan"]],
                hide_index=True, width="stretch", disabled=not bisa_input, key=f"ket_ed_{bulan_ket}_{jenis_ket}",
                column_config={"Customer": st.column_config.TextColumn(disabled=True),
                               "Status": st.column_config.TextColumn(disabled=True),
                               "Total rencana": st.column_config.NumberColumn(format=fmt_k, disabled=True),
                               "Total realisasi": st.column_config.NumberColumn(format=fmt_k, disabled=True),
                               "Capaian (%)": st.column_config.NumberColumn(format="%d%%", disabled=True),
                               "Keterangan": st.column_config.TextColumn(max_chars=500, width="large")})
            if st.button("Simpan keterangan", key=f"ket_simpan_{bulan_ket}_{jenis_ket}", disabled=not bisa_input):
                ubah_ket = [(kunci_nama(c_), c_, str(k_ or "").strip()) for c_, k_, k0_ in
                            zip(sunting["Customer"], sunting["Keterangan"], isi_ket["Keterangan"]) if str(k_ or "").strip() != str(k0_).strip()]
                if not ubah_ket:
                    st.info("Tidak ada perubahan.")
                else:
                    try:
                        n_ket = ktr.simpan(sambung_ket(), bulan_ket, jenis_ket, ubah_ket, pengguna["username"])
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat_ket.clear()
                        st.session_state["pesan"] = f"Keterangan {n_ket} customer disimpan."
                        st.rerun()
    st.caption(f"Sumber rencana: {sumber_r}. Realisasi "
               + ("= tonase kirim surat jalan (bukan hasil bongkar) menurut tanggal DO, surat jalan batal tidak dihitung."
                  if vol_mode else "= total bayar (nilai + adm) menurut tanggal bayar, tanpa pembelian tunai; pembayaran batal tidak dihitung.")
               + " Nama customer di rencana dicocokkan ke data internal tanpa memperhatikan PT/CV dan keterangan dalam kurung; "
                 "bila beberapa baris rencana bernama sama, rencananya dijumlahkan.")
    if not vol_mode:
        jml_tn = sum(sum(h_.values()) for h_ in real_tunai_r.values())
        st.markdown("**Pembelian tunai (di luar realisasi cash in di atas)**")
        st.metric("Total pembelian tunai bulan ini", rp(jml_tn))
        if jml_tn:
            tn_ = pd.DataFrame([{"Customer": k_.title(), "Pembelian tunai": sum(h_.values())}
                                for k_, h_ in real_tunai_r.items() if sum(h_.values()) > 0]
                               ).sort_values("Pembelian tunai", ascending=False)
            st.dataframe(tn_, hide_index=True, width="stretch",
                         column_config={"Pembelian tunai": st.column_config.NumberColumn(format="localized")})
        st.caption("Pembelian tunai = pembayaran yang tanggal bayarnya paling lama 1 hari setelah tanggal kwitansi. "
                   "Tidak dihitung ke realisasi cash in terhadap rencana, jadi cicilan piutang customer yang juga membeli tunai tidak tercampur.")
    if tanpa_rl:
        st.warning("Nama di rencana yang tidak ditemukan di data internal (realisasi dianggap nol): " + ", ".join(tanpa_rl))
    if tanpa_rc:
        st.info("Customer yang ada realisasi tetapi tidak ada di rencana bulan ini: " + ", ".join(k_.title() for k_ in tanpa_rc))

@st.cache_data(ttl=600, show_spinner=False)
def nama_marketing_permohonan():
    """Nama marketing baku dari n_mkt tabel Permohonan semua unit+produk (hanya daftar nama kecil yang di-cache, bukan datanya)."""
    peta = _peta_marketing()
    hasil = set()
    for u_, p_ in dict.fromkeys((u_, p_) for u_, p_, j_, _ in SUMBER if j_ == "keuangan"):
        try:
            hasil |= {mm.baku(n_, peta) for n_ in _baca_pen("Permohonan", u_, p_)["n_mkt"]}
        except Exception:
            continue
    return sorted(hasil - {""})


@st.cache_data(ttl=300, max_entries=10, show_spinner=False)
def hitung_kinerja(unit, produk, thn, bln, sd_iso):
    """Kinerja per marketing satu unit+produk (data dibaca tanpa cache; hanya hasil ringkas yang disimpan)."""
    sj = _baca_sj(unit, produk).to_dict("records")
    mhn, kwt, byr, ttk = (_baca_pen(j_, unit, produk).to_dict("records") for j_ in ("Permohonan", "Kwitansi", "Pembayaran", "TandaTerima"))
    try:
        spm, po = (_baca_pen(j_, unit, produk).to_dict("records") for j_ in ("SPM", "PO"))
    except Exception:
        spm, po = [], []
    kwt = tambah_piutang_lama(kwt, unit, produk)
    master = muat()
    nama_kc = {**{str(r_["k_cus"]): r_["n_cus"] for r_ in sj if r_["k_cus"]}, **dict(zip(master["id"].astype(str), master["nama_customer"]))}
    jt_n = pd.to_numeric(master["jt_tempo"], errors="coerce")
    jt_kc = {str(i_): int(j_) for i_, j_ in zip(master["id"], jt_n) if pd.notna(j_) and j_ > 0}
    mk_cust = {kunci_nama(n_): str(m_).strip() for n_, m_ in zip(master["nama_customer"], master["marketing"]) if str(m_).strip()}
    diag = []
    _, pc, tanpa = kn.susun(sj, mhn, kwt, byr, ttk, nama_kc, jt_kc, thn, bln, date.fromisoformat(sd_iso), hari_ini(), _peta_marketing(), mk_cust, spm=spm, po=po, diag=diag)
    for d_ in diag:
        d_["unit"], d_["produk"] = unit, produk
    return pc, tanpa, diag


def tampil_kinerja_marketing():
    """Volume kirim, penjualan, cash in, dan piutang per marketing (n_mkt di permohonan kwitansi; kwitansi ikut permohonan pertama)."""
    hr = hari_ini()
    c1, c2, c3 = st.columns([2, 2, 2])
    unit_k = c1.selectbox("Unit", ["SEMUA"] + list(NAMA_UNIT), key="km_unit", format_func=lambda k_: "Semua unit" if k_ == "SEMUA" else NAMA_UNIT.get(k_, k_))
    pasang = list(dict.fromkeys((u_, p_) for u_, p_, j_, _ in SUMBER if j_ == "keuangan" and (unit_k == "SEMUA" or u_ == unit_k)))
    prod_opsi = ["SEMUA"] + list(dict.fromkeys(p_ for _, p_ in pasang))
    if st.session_state.get("km_produk") not in prod_opsi:
        st.session_state["km_produk"] = "SEMUA"
    produk_k = c2.selectbox("Produk", prod_opsi, key="km_produk", format_func=lambda k_: "Semua produk" if k_ == "SEMUA" else NAMA_PRODUK.get(k_, k_))
    bulan_pil = [(hr.year + (hr.month - 1 - d_) // 12, (hr.month - 1 - d_) % 12 + 1) for d_ in range(12)]
    thn_k, bln_k = bulan_pil[c3.selectbox("Bulan", range(12), key="km_bulan", format_func=lambda i_: f"{_BLN_ID[bulan_pil[i_][1] - 1]} {bulan_pil[i_][0]}")]
    akhir = (date(thn_k + (bln_k == 12), bln_k % 12 + 1, 1) - timedelta(days=1))
    sd = min(hr, akhir)
    pasang = [(u_, p_) for u_, p_ in pasang if produk_k == "SEMUA" or p_ == produk_k]
    gabung, tanpa_kg, diag_all = {}, 0.0, []
    with st.spinner("Menghitung..."):
        for u_, p_ in pasang:
            try:
                pc_, tg_, dg_ = hitung_kinerja(u_, p_, thn_k, bln_k, sd.isoformat())
            except Exception as e:
                st.warning(f"{NAMA_UNIT.get(u_, u_)} / {NAMA_PRODUK.get(p_, p_)} dilewati: {e}")
                continue
            tanpa_kg += tg_
            diag_all += dg_
            for k_, v_ in pc_.items():
                g_ = gabung.setdefault(k_, {c_: 0.0 for c_ in v_})
                for c_, x_ in v_.items():
                    g_[c_] += x_
    if pengguna["peran"] != "admin":   # non-admin: hanya customer miliknya (marketing sama, atau customer yang belum punya marketing)
        master = muat()
        mk_s = str(pengguna.get("marketing", "")).strip().lower()
        mk_m = master["marketing"].astype(str).str.strip().str.lower()
        boleh = set(master.loc[(mk_m == mk_s) | (mk_m == ""), "nama_customer"].map(kunci_nama)) | set(df["nama_customer"].map(kunci_nama))
        gabung = {k_: v_ for k_, v_ in gabung.items() if kunci_nama(k_[1]) in boleh}
        tanpa_kg = 0.0
    if not gabung:
        st.info("Belum ada data untuk pilihan ini.")
        return
    dk = pd.DataFrame([{"Marketing": m_, "Customer": c_, **v_} for (m_, c_), v_ in gabung.items()])
    per_m = dk.groupby("Marketing")[["kg", "sj", "penjualan", "cash_in", "piutang", "lewat_tempo"]].sum().sort_values("penjualan", ascending=False)
    tm = pd.DataFrame({"Marketing": per_m.index, "Volume (ton)": per_m["kg"].values / 1000, "Surat jalan": per_m["sj"].astype(int).values,
                       "Penjualan (Rp)": per_m["penjualan"].values, "Cash in (Rp)": per_m["cash_in"].values,
                       "Piutang (Rp)": per_m["piutang"].values, "Piutang lewat tempo (Rp)": per_m["lewat_tempo"].values})
    tot = {"Marketing": "TOTAL", **{c_: tm[c_].sum() for c_ in tm.columns[1:]}}
    tm = pd.concat([pd.DataFrame([tot]), tm], ignore_index=True)
    fmt_r = st.column_config.NumberColumn(format="localized")
    cfg = {c_: fmt_r for c_ in tm.columns if c_.endswith("(Rp)")}
    cfg["Volume (ton)"] = st.column_config.NumberColumn(format="%.1f")
    st.dataframe(tm, hide_index=True, width="stretch", column_config=cfg)
    st.download_button("Unduh CSV", tm.to_csv(index=False).encode("utf-8-sig"), f"kinerja_marketing_{thn_k}-{bln_k:02d}.csv", "text/csv")
    pilih_m = st.selectbox("Rincian per customer", ["(pilih marketing)"] + list(per_m.index), key="km_rinci")
    if pilih_m != "(pilih marketing)":
        r_ = dk[dk["Marketing"] == pilih_m].sort_values("penjualan", ascending=False)
        tr = pd.DataFrame({"Customer": r_["Customer"], "Volume (ton)": r_["kg"] / 1000, "Surat jalan": r_["sj"].astype(int),
                           "Penjualan (Rp)": r_["penjualan"], "Cash in (Rp)": r_["cash_in"], "Piutang (Rp)": r_["piutang"],
                           "Piutang lewat tempo (Rp)": r_["lewat_tempo"]})
        st.dataframe(tr, hide_index=True, width="stretch", column_config=cfg)
    if pengguna["peran"] == "admin" and diag_all:
        with st.expander("Diagnosa asal marketing surat jalan (admin)"):
            dd = pd.DataFrame(diag_all)
            st.caption("Asal: Permohonan = n_mkt permohonan; SPM/PO = dari tb_do/tb_po; Customer = dari data customer; - = tidak ada sama sekali. "
                       "n_mkt mentah = tulisan asli sebelum dipetakan ke nama baku.")
            pil_d = st.selectbox("Tampilkan marketing", ["(tanpa marketing) dan JUNIOR S"] + sorted(dd["marketing"].unique()), key="km_diag")
            tampil_d = dd[dd["marketing"].isin([kn.TANPA, "JUNIOR S"])] if pil_d.startswith("(tanpa") else dd[dd["marketing"] == pil_d]
            ring = tampil_d.groupby(["marketing", "asal", "n_mkt_mentah", "alasan"], dropna=False).agg(surat_jalan=("no_do", "count"), ton=("kg", lambda s_: round(s_.sum() / 1000, 1))).reset_index()
            st.dataframe(ring, hide_index=True, width="stretch")
            st.dataframe(tampil_d[["unit", "produk", "no_do", "customer", "marketing", "asal", "n_mkt_mentah", "alasan", "kg"]], hide_index=True, width="stretch")
    st.caption("Marketing = n_mkt di permohonan kwitansi (nama baku menurut pemetaan di menu Pengguna). Surat jalan dan kwitansi ikut n_mkt permohonan "
               "pertama; bila kosong, memakai marketing di data customer. Volume dan penjualan sama dengan menu Penjualan tunai & kredit (menurut "
               f"tanggal surat jalan bulan ini); cash in = pembayaran bulan ini; piutang per {sd.strftime('%d-%m-%Y')} sama dengan menu Piutang."
               + (f" Surat jalan tanpa n_mkt di permohonan (belum ditagih): {fmt_angka_id(round(tanpa_kg / 1000, 1))} ton, dimasukkan ke marketing customer." if tanpa_kg else ""))


def data_rencana(unit, produk, semua=False):
    """Data satu unit+produk untuk menu Rencana vs realisasi (tidak bergantung pada filter sidebar):
    surat jalan, pembayaran/kwitansi, nama customer, peta marketing (master CRM), dan customer yang boleh dilihat pengguna."""
    sj = _muat_sj(unit, produk)
    lim = _muat_pen("LimitCus", unit, produk)
    master = muat()
    if "unit" not in master.columns:
        master = master.assign(unit=UNIT_BAWAAN)
    peta_mk = {kunci_nama(n_): str(m_ or "").strip() for n_, m_ in zip(master["nama_customer"], master.get("marketing", ""))}
    nama = {str(n_).strip() for n_ in list(sj["n_cus"]) + list(lim["n_cus"]) if str(n_).strip()}
    nama |= {str(n_).strip() for n_ in master.loc[master["unit"] == unit, "nama_customer"] if str(n_).strip()}
    kc = {**{str(k_): n_ for k_, n_ in zip(lim["k_cus"], lim["n_cus"]) if str(k_).strip()},
          **{str(r_["k_cus"]): r_["n_cus"] for r_ in sj.to_dict("records") if r_["k_cus"]}}
    boleh = None
    if not semua and pengguna["peran"] != "admin":   # semua=True: tautan publik baca-saja (tanpa login) melihat semua customer
        mk_saya = str(pengguna.get("marketing", "")).strip().lower()
        mk_df = master.get("marketing", pd.Series("", index=master.index)).astype(str).str.strip().str.lower()
        boleh = set(master.loc[(mk_df == mk_saya) | (mk_df == ""), "nama_customer"].map(kunci_nama)) | set(df["nama_customer"].map(kunci_nama))
        sj = sj[sj["n_cus"].map(kunci_nama).isin(boleh)]
    return {"sj": sj.to_dict("records"), "pen": (lambda j_: _muat_pen(j_, unit, produk)), "nama": sorted(nama),
            "nama_kc": kc, "peta_mk": peta_mk, "boleh": boleh}


def sambung_rencana_unit():
    """Tab 'RencanaUnit' (rencana per unit yang diinput di aplikasi), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else rcu.ws_rencana(sh)


@st.cache_data(ttl=60)
def muat_rencana_unit():
    ws = sambung_rencana_unit()
    return rcu.baca(ws) if ws is not None else []


_BLN_ID = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def tampil_rencana_unit(unit_r, produk_r, dt, baca_saja=False, awalan="rvu"):
    """Rencana volume / cash in unit selain Cilacap: diinput di sini per customer per minggu (M1-M4) dengan Marketing penanggung jawab."""
    hr = hari_ini()
    bulan_pil = [(hr.year + (hr.month - 1 + d_) // 12, (hr.month - 1 + d_) % 12 + 1) for d_ in range(-5, 3)]
    r1, r2 = st.columns([3, 3])
    thn_r, bln_r = bulan_pil[r1.selectbox("Bulan rencana", range(len(bulan_pil)), index=5, key=f"{awalan}_bulan",
                                          format_func=lambda i_: f"{_BLN_ID[bulan_pil[i_][1] - 1]} {bulan_pil[i_][0]}")]
    jenis_rv = r2.radio("Yang dibandingkan", ["Volume (kg)", "Cash in (Rp)"], horizontal=True, key=f"{awalan}_jenis")
    vol_mode = jenis_rv.startswith("Volume")
    jenis_k = "Volume" if vol_mode else "CashIn"
    bulan_k = f"{thn_r}-{bln_r:02d}"
    try:
        semua = muat_rencana_unit()
    except Exception as e:
        st.error(f"Rencana tidak bisa dibaca: {e}")
        return
    tersimpan = rcu.ambil(semua, bulan_k, unit_r, produk_r, jenis_k)
    master = sorted(set(dt["nama"]) | {r_["customer"] for r_ in tersimpan})
    peta_mk_master = dt["peta_mk"]
    try:   # pilihan Marketing = nama marketing di n_mkt permohonan kwitansi (unit+produk ini), sesudah pemetaan nama baku
        _peta_mkt_r = _peta_marketing()
        _mk_n = {mm.baku(n_, _peta_mkt_r) for n_ in dt["pen"]("Permohonan")["n_mkt"]} - {""}
    except Exception:
        _mk_n = set()
    opsi_mk = sorted(_mk_n | {r_["marketing"] for r_ in tersimpan if r_["marketing"]})
    satuan = "kg" if vol_mode else "Rp"
    awal = pd.DataFrame([{"Customer": r_["customer"], "Marketing": r_["marketing"] or peta_mk_master.get(kunci_nama(r_["customer"]), ""),
                          **{f"M{i}": r_[f"m{i}"] for i in rcu.MINGGU}} for r_ in tersimpan],
                        columns=["Customer", "Marketing", "M1", "M2", "M3", "M4"])
    for i_ in rcu.MINGGU:
        awal[f"M{i_}"] = awal[f"M{i_}"].astype(float)
    awal = awal[awal[[f"M{i_}" for i_ in rcu.MINGGU]].sum(axis=1) > 0].reset_index(drop=True)   # tanpa angka M1-M4 tidak ditampilkan
    if not baca_saja:
        with st.expander(f"Input rencana {jenis_rv} - {unit_r} / {produk_r} ({len(tersimpan)} customer)", expanded=not tersimpan and bisa_input):
            st.caption(f"Isi rencana per customer per minggu dalam {satuan} (M1 = tgl 1-7, M2 = 8-14, M3 = 15-21, M4 = 22-akhir bulan). "
                       "Pilih customer dari daftar; Marketing terisi otomatis dari data customer bila dikosongkan dan bisa diganti. "
                       "Tambah baris di bagian bawah tabel; hapus baris dengan memilihnya lalu menekan Delete.")
            cfg = {"Customer": st.column_config.SelectboxColumn("Customer", options=master, required=True, width="large"),
                   "Marketing": st.column_config.SelectboxColumn("Marketing (penanggung jawab)", options=opsi_mk, width="medium")}
            for i_ in rcu.MINGGU:
                cfg[f"M{i_}"] = st.column_config.NumberColumn(f"M{i_} ({rcu.MINGGU[i_][0]}-{rcu.MINGGU[i_][1]})", min_value=0, step=1,
                                                             format="%d " + satuan if vol_mode else "Rp %d")
            edit = st.data_editor(awal, num_rows="dynamic", hide_index=True, width="stretch", disabled=not bisa_input, column_config=cfg,
                                  key=f"rvu_ed_{unit_r}_{produk_r}_{bulan_k}_{jenis_k}")
            if st.button("Simpan rencana", key=f"rvu_simpan_{unit_r}_{produk_r}_{bulan_k}_{jenis_k}", disabled=not bisa_input):
                rows = []
                for _, r_ in edit.iterrows():
                    nama = str(r_["Customer"] or "").strip()
                    if not nama or nama.lower() == "nan":
                        continue
                    mk = str(r_["Marketing"] or "").strip()
                    if mk.lower() == "nan":
                        mk = ""
                    rows.append({"customer": nama, "marketing": mk or peta_mk_master.get(kunci_nama(nama), ""),
                                 **{f"m{i}": float(r_[f"M{i}"] or 0) for i in rcu.MINGGU}})
                try:
                    n_ = rcu.simpan(sambung_rencana_unit(), bulan_k, unit_r, produk_r, jenis_k, rows, pengguna["username"])
                except Exception as e:
                    st.error(f"Gagal menyimpan: {e}")
                else:
                    muat_rencana_unit.clear()
                    st.session_state["pesan"] = f"Rencana {n_} customer disimpan." if n_ else "Tidak ada perubahan."
                    st.rerun()
    data_r = rcu.ke_data(tersimpan)
    if not data_r:   # realisasi tetap ditampilkan walau rencana belum ada
        st.info(f"Belum ada rencana {jenis_rv} untuk {unit_r} / {produk_r} bulan ini"
                + ("; realisasi tetap ditampilkan di bawah." if baca_saja else ". Isi di bagian Input rencana di atas; realisasi tetap ditampilkan di bawah."))
    if vol_mode:
        real_r, real_tunai_r = rcn.realisasi_volume(dt["sj"], thn_r, bln_r), None
    else:
        byr_r = dt["pen"]("Pembayaran").to_dict("records")
        tunai_r = rcn.tanggal_kwitansi(dt["pen"]("Kwitansi").to_dict("records"))
        real_r = rcn.realisasi_cashin(byr_r, dt["nama_kc"], thn_r, bln_r, tunai_r, "piutang")
        real_tunai_r = rcn.realisasi_cashin(byr_r, dt["nama_kc"], thn_r, bln_r, tunai_r, "tunai")
    tampil_rencana_banding(data_r, real_r, real_tunai_r, vol_mode, thn_r, bln_r, f"{bulan_k}|{unit_r}|{produk_r}", jenis_k,
                           f"input di aplikasi ({unit_r} / {produk_r})", rcu.peta_marketing(tersimpan), dt["boleh"], dt["peta_mk"], baca_saja=baca_saja,
                           minggu_bawaan={m_: v_ for m_, v_ in rcu.MINGGU.items()})


def tampil_rencana_pilihan(unit, produk, dt, baca_saja=False, awalan="rv"):
    """Isi menu Rencana vs realisasi untuk satu unit+produk: Cilacap Curah membaca rencana dari spreadsheet Drive, unit lain dari input aplikasi.
    baca_saja=True (tautan publik): tanpa editor rencana dan keterangan."""
    if (unit, produk) != ("JTC", "CURAH"):
        tampil_rencana_unit(unit, produk, dt, baca_saja, awalan + "u")
        return
    if not _rahasia("drive_folder_rencana"):
        st.info("Belum diatur. Isi `drive_folder_rencana` di Secrets dengan ID atau alamat folder Google Drive yang berisi spreadsheet "
                "rencana bulanan (mis. 'Oktober 26'). Akun yang dipakai aplikasi harus bisa membuka folder itu.")
        return
    try:
        berkas_r = [f_ for f_ in muat_file_rencana() if f_["bulan"]]
    except drive_io.DriveError as e:
        st.error(str(e))
        berkas_r = []
    if berkas_r:
        r1, r2 = st.columns([3, 3])
        ini = (hari_ini().year, hari_ini().month)
        idx_r = next((i_ for i_, f_ in enumerate(berkas_r) if tuple(f_["bulan"]) == ini), 0)
        f_pilih = berkas_r[r1.selectbox("Bulan rencana", range(len(berkas_r)), index=idx_r, key=f"{awalan}_file",
                                         format_func=lambda i_: berkas_r[i_]["name"])]
        jenis_rv = r2.radio("Yang dibandingkan", ["Volume (kg)", "Cash in (Rp)"], horizontal=True, key=f"{awalan}_jenis")
        thn_r, bln_r = f_pilih["bulan"]
        try:
            rc_ = muat_rencana(f_pilih["id"], thn_r, bln_r)
        except drive_io.DriveError as e:
            st.error(str(e))
            rc_ = None
        if rc_ is not None:
            vol_mode = jenis_rv.startswith("Volume")
            data_r = rc_["Vol" if vol_mode else "CashIn"]
            tab_r = rc_["tab_vol" if vol_mode else "tab_cash"]
            if not data_r and not vol_mode and thn_r <= 2025:
                st.info("Rencana Cash in tahun 2025 diabaikan. Pilih bulan 2026 untuk melihat Cash in.")
            else:
                if not data_r:   # realisasi tetap ditampilkan walau rencana belum ada
                    st.warning(f"Tab {'Vol' if vol_mode else 'Cash in'} untuk {f_pilih['name']} tidak ditemukan atau kosong"
                               + (f" (dicari: {tab_r})" if tab_r else "") + "; realisasi tetap ditampilkan di bawah.")
                if vol_mode:
                    real_r = rcn.realisasi_volume(dt["sj"], thn_r, bln_r)
                else:
                    nama_kc_r = dt["nama_kc"]
                    byr_r = dt["pen"]("Pembayaran").to_dict("records")
                    tunai_r = rcn.tanggal_kwitansi(dt["pen"]("Kwitansi").to_dict("records"))
                    real_r = rcn.realisasi_cashin(byr_r, nama_kc_r, thn_r, bln_r, tunai_r, "piutang")
                    real_tunai_r = rcn.realisasi_cashin(byr_r, nama_kc_r, thn_r, bln_r, tunai_r, "tunai")
                if not baca_saja and data_r:
                    editor_rencana_sheet(f_pilih["id"], tab_r, vol_mode, thn_r, bln_r)
                tampil_rencana_banding(data_r, real_r, None if vol_mode else real_tunai_r, vol_mode, thn_r, bln_r,
                                       f"{thn_r}-{bln_r:02d}", "Volume" if vol_mode else "CashIn", f"{f_pilih['name']} / tab {tab_r}",
                                       None, dt["boleh"], dt["peta_mk"], baca_saja=baca_saja, minggu_bawaan=dict(rcu.MINGGU))


def sambung_surat():
    """Tab 'SuratKeluar' (riwayat surat yang dibuat di aplikasi), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else nsr.ws_surat(sh)


@st.cache_data(ttl=120)
def muat_riwayat_surat():
    ws = sambung_surat()
    return nsr.baca_riwayat(ws) if ws is not None else []


def sambung_ttd():
    """Tab 'TandaTangan' (daftar tanda tangan digital), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else nsr.ws_ttd(sh)


@st.cache_data(ttl=120)
def muat_ttd():
    ws = sambung_ttd()
    return nsr.baca_ttd(ws) if ws is not None else []


def gambar_ttd(rec):
    """Bytes PNG tanda tangan dari satu baris daftar, atau None."""
    import base64
    try:
        return base64.b64decode(rec["gambar"]) if rec and rec.get("gambar") else None
    except Exception:
        return None


@st.cache_data(ttl=30, show_spinner=False)
def intip_nomor(file_id, tahun):
    return nsr.intip(sesi_drive(), file_id, tahun)


def _baca_pen(jenis, unit, produk=PRODUK_BAWAAN):
    ws = _sambung_pen(jenis, unit, produk)
    d = pd.DataFrame(baca_pen(ws)) if ws is not None else pd.DataFrame()
    d = d.reindex(columns=TABEL_PEN[jenis]["kolom"]).fillna("").astype(str)
    return ke_kg(d, ("qty_keu",), kg_per_satuan(produk)) if jenis == "Permohonan" else d   # jumlah bag/drum -> kg


@st.cache_data(ttl=300, max_entries=24)
def _muat_pen(jenis, unit, produk=PRODUK_BAWAAN):
    return _baca_pen(jenis, unit, produk)


def mkt_sj_dari(sj_records, unit, produk, baca=None):
    """{no_do: n_mkt} dari SPM (tb_do) / PO (tb_po) untuk unit+produk; {} bila kedua tabel belum diunggah atau tidak terbaca."""
    baca = baca or _muat_pen
    try:
        return marketing_surat_jalan(sj_records, baca("SPM", unit, produk).to_dict("records"), baca("PO", unit, produk).to_dict("records"))
    except Exception:
        return {}


def muat_pen(jenis):
    return _muat_pen(jenis, unit_aktif(), produk_aktif())


muat_pen.clear = _muat_pen.clear


@st.cache_data(ttl=300, show_spinner=False)
def _peta_marketing():
    """{alias: nama baku} pemetaan nama marketing (admin); kosong bila tabel belum ada."""
    sh = buka_sheet()
    if sh is None:
        return {}
    try:
        return mm.baca_peta(sh.worksheet(mm.NAMA_TAB).get_all_records(numericise_ignore=["all"]))
    except Exception:
        return {}


def label_harga():
    """Judul kolom harga PO: Drum dan Bag tertera per drum / per bag, produk lain per kg."""
    return {"DRUM": "Harga per drum", "DRUM_EMUL": "Harga per drum", "BAG": "Harga per bag"}.get(produk_dari(produk_aktif()), "Harga")


def harga_kg(harga):
    """Harga per kg dari harga per drum/bag (angka atau teks); None bila produk dicatat per kg atau harga kosong."""
    f = kg_per_satuan(produk_aktif())
    h = angka_sj(harga)
    return None if f == 1 or not h else round(h / f, 2)


@st.cache_resource
def sesi_drive_data():
    """Sesi Drive untuk membaca folder data DBF (drive_folder_data). Gagal (tidak di-cache) bila belum diisi."""
    if not _rahasia("drive_folder_data"):
        raise drive_io.DriveError("drive_folder_data belum diisi di Secrets.")
    return drive_io.buat_sesi(st.secrets)


@st.cache_resource
def _jejak_impor_drive():
    """{id file Drive: modifiedTime yang sudah diimpor} selama server berjalan; berkas yang sama tidak diunduh ulang."""
    return {}


def perbarui_dari_drive(lapor=lambda t_: None, jumlah_bulan=2):
    """Baca berkas DBF yang BARU dari folder 2 bulan terakhir di Drive (arsip besar seperti jtc.7z tidak dibaca), lalu impor ke Sheet.
    Mengembalikan (ringkasan, galat) berupa daftar teks. Cara gabung sama dengan menu Impor (data lama tidak dihapus)."""
    if not folder_data_unit():
        return [], [f"{kunci_folder_data(unit_aktif())} belum diisi di Secrets."]
    ws_sj_ = sambung_sj()
    if ws_sj_ is None:
        return [], ["Google Sheet belum terhubung."]
    sesi_ = sesi_drive_data()
    induk_ = drive_io.id_folder(folder_data_unit())
    lapor("Membaca daftar folder bulan di Drive...")
    bulan_ = sorted((f_ for f_ in drive_io.daftar_anak(sesi_, induk_) if f_["mimeType"] == drive_io.FOLDER and re.fullmatch(r"\d{6}", f_["name"])),
                    key=lambda f_: f_["name"])[-jumlah_bulan:]
    if not bulan_:
        return [], ["Tidak ada folder bulan (mis. 202611) di folder data Drive."]
    jejak_ = _jejak_impor_drive()
    berkas_, baru_ = [], []
    for fb_ in bulan_:
        for f_ in drive_io.daftar_anak(sesi_, fb_["id"]):
            if f_["mimeType"] != drive_io.FOLDER and nama_dbt(f_["name"]):
                berkas_.append((fb_["name"], f_))
                if jejak_.get(f_["id"]) != f_["modifiedTime"]:
                    baru_.append((fb_["name"], f_))
    lapor(f"Folder {', '.join(f_['name'] for f_ in bulan_)}: {len(berkas_)} berkas DBT, {len(baru_)} baru atau berubah.")
    if not baru_:
        return ["Tidak ada berkas baru di Drive sejak pembaruan terakhir."], []
    galat_, hasil_ = [], []
    for jalur_, f_ in baru_:
        lapor(f"Mengunduh {jalur_}/{f_['name']}...")
        try:
            raw_ = drive_io.unduh_file(sesi_, f_["id"])
            jn_, rc_, _jml, _lw = baca_berkas(raw_, TAHUN_AWAL, jalur_)
        except Exception as e_:
            galat_.append(f"{jalur_}/{f_['name']}: gagal dibaca ({e_})")
            continue
        hasil_.append((jalur_, f_["name"], jn_, rc_, f_))
    paket_ = gabung_folder([(j_, n_, jn_, rc_) for j_, n_, jn_, rc_, _f in sorted(hasil_, key=lambda x_: (x_[0], x_[1].lower()))])
    ringkas_, jenis_gagal_ = [], set()
    for jn_, rc_ in paket_.items():
        if not rc_:
            continue
        lapor(f"Menyimpan {jn_} ({len(rc_)} baris) ke Sheet...")
        try:
            if jn_ == "SuratJalan":
                h_ = impor_sj(ws_sj_, rc_)
                ringkas_.append(f"surat jalan {h_[0]} baru, {h_[1]} diperbarui")
            else:
                b_, u_, s_, t_ = gabung_isi(sambung_pen(jn_), jn_, rc_)
                ringkas_.append(f"{jn_}: {b_} baru, {u_} diperbarui")
        except Exception as e_:
            jenis_gagal_.add(jn_)
            galat_.append(f"{jn_}: gagal disimpan ({e_})")
    for _j, _n, jn_, _rc, f_ in hasil_:
        if jn_ not in jenis_gagal_:
            jejak_[f_["id"]] = f_["modifiedTime"]
    return ringkas_, galat_


@st.cache_data(ttl=60, show_spinner=False)
def _sinkron_terakhir():
    """Per komputer pengunggah: (komputer, lokasi, waktu sukses terakhir, waktu jalan terakhir) dari crm._unggah_log."""
    try:
        from psycopg2 import sql
        sh_ = buka_sheet()
        if sh_ is None or not hasattr(sh_, "_tx"):
            return []
        with sh_._tx() as cur_:
            cur_.execute(sql.SQL("SELECT komputer, (array_agg(lokasi ORDER BY waktu DESC))[1], max(waktu) FILTER (WHERE status <> 'gagal'), max(waktu) "
                                 "FROM {} GROUP BY komputer ORDER BY komputer").format(sh_._t("_unggah_log")))
            return [tuple(r_) for r_ in cur_.fetchall()]
    except Exception:   # tabel belum ada / bukan database: abaikan saja
        return []


@st.cache_data(ttl=60, show_spinner=False)
def _log_unggah_terbaru(n=40):
    """Baris terbaru crm._unggah_log apa adanya (kolom ditentukan komputer pengunggah) untuk diagnosa: (kolom, baris)."""
    try:
        from psycopg2 import sql
        sh_ = buka_sheet()
        if sh_ is None or not hasattr(sh_, "_tx"):
            return [], []
        with sh_._tx() as cur_:
            cur_.execute(sql.SQL("SELECT * FROM {} ORDER BY waktu DESC LIMIT %s").format(sh_._t("_unggah_log")), (n,))
            return [d_[0] for d_ in cur_.description], [tuple(str(x_) for x_ in r_) for r_ in cur_.fetchall()]
    except Exception as e_:   # noqa: BLE001
        return ["galat"], [(str(e_),)]


def peringatan_unggah_lama(ambang_jam=24):
    """Beranda: tampilkan hanya komputer pengunggah DBF yang belum berhasil mengunggah lebih dari `ambang_jam` jam (atau belum pernah). Normal = tidak tampil apa-apa."""
    from datetime import datetime, timedelta, timezone
    wib_ = timezone(timedelta(hours=7))
    sekarang_ = datetime.now(wib_)
    for kom_, lok_, ok_, jalan_ in _sinkron_terakhir():
        if ok_ is None:
            st.error(f"Unggahan DBF dari {kom_} ({lok_}) belum pernah berhasil.")
            continue
        ok_ = ok_.astimezone(wib_)
        umur_ = sekarang_ - ok_
        if umur_ > timedelta(hours=ambang_jam):
            st.error(f"Unggahan DBF dari {kom_} ({lok_}) terakhir berhasil {ok_:%d-%m-%Y %H:%M} WIB, sudah {int(umur_.total_seconds() // 3600)} jam. Cek komputer pengunggah.")


def info_sinkron(ringkas=False):
    """Teks 'terakhir masuk' dari komputer pengunggah DBF + peringatan bila lama tidak ada kabar (jam kerja > 4 jam).
    ringkas=True (Beranda): hanya log admin; peringatan > 24 jam ditampilkan terpisah oleh peringatan_unggah_lama."""
    from datetime import datetime, timedelta, timezone
    wib_ = timezone(timedelta(hours=7))
    sekarang_ = datetime.now(wib_)
    biasa_ = []
    for kom_, lok_, ok_, jalan_ in ([] if ringkas else _sinkron_terakhir()):
        if ok_ is None:
            st.warning(f"Unggahan DBF dari {kom_} ({lok_}) belum pernah berhasil.")
            continue
        ok_ = ok_.astimezone(wib_)
        umur_ = sekarang_ - ok_
        teks_ = f"Data DBF terakhir masuk: {ok_:%d-%m-%Y %H:%M} WIB ({kom_}: {lok_})"
        kerja_ = 8 <= sekarang_.hour < 21
        if umur_ > timedelta(hours=4 if kerja_ else 16):
            st.error(teks_ + ". Sudah lebih dari " + str(int(umur_.total_seconds() // 3600)) + " jam tanpa kabar; cek komputer pengunggah.")
        else:
            biasa_.append(f"{ok_:%d-%m-%Y %H:%M} WIB ({kom_}: {lok_})")
    if "pengguna" in globals() and (pengguna or {}).get("peran") == "admin":
        with st.expander("Log unggahan DBF (admin)"):
            kol_, bar_ = _log_unggah_terbaru()
            if bar_:
                import pandas as _pd
                st.dataframe(_pd.DataFrame(bar_, columns=kol_), use_container_width=True, hide_index=True)
                st.caption("40 baris terbaru. Cari baris berstatus gagal pada lokasi SURAT JALAN dan baca pesannya.")
            else:
                st.caption("Log belum ada.")
    if biasa_:
        st.markdown("<div style='font-size:11px;color:#888;line-height:1.2;margin:-6px 0 -6px 0'>Data DBF terakhir masuk: " + ", ".join(biasa_) + "</div>", unsafe_allow_html=True)


@st.fragment
def blok_tugas_beranda(ada_aktivitas, bisa_ubah):
    """Kotak ringkasan tugas dan daftar 'Perlu perhatian' di Beranda. Tombol Selesai hanya menjalankan ulang bagian ini:
    angka dan daftar diperbarui tanpa memuat ulang seluruh halaman."""
    t_buka = pd.DataFrame()
    ws_ = None
    try:
        ws_ = sambung_tugas()
        if ws_ is not None:
            tg_b = muat_tugas()
            tg_b = tg_b[(tg_b["status"] != "selesai") & (tg_b["ditugaskan_ke"] == pengguna["username"])]
            t_buka = tg_b.assign(selisih=(tg_b["tempo"] - pd.Timestamp(hari_ini())).dt.days)
    except Exception:
        pass
    b2_, b3_, b4_ = st.columns(3)
    b2_.metric("Tugas saya terbuka", len(t_buka))
    b3_.metric("Terlambat", int((t_buka["selisih"] < 0).sum()) if not t_buka.empty else 0)
    b4_.metric("Jatuh tempo hari ini", int((t_buka["selisih"] == 0).sum()) if not t_buka.empty else 0)
    if ada_aktivitas:
        for kol_, kunci_ in ((b2_, "nav_t1"), (b3_, "nav_t2"), (b4_, "nav_t3")):
            if kol_.button("Buka", key=kunci_):
                buka_menu("Aktivitas", None, "Per customer")
                st.rerun()   # pindah menu = muat ulang seluruh halaman
    if t_buka.empty:
        return
    urgen_ = t_buka[t_buka["selisih"] <= 0].sort_values("tempo")
    if urgen_.empty:
        return
    st.markdown("**Perlu perhatian**")
    for _, t_ in urgen_.head(8).iterrows():
        cb1, cb2 = st.columns([6, 1])
        cb1.markdown(f"{'🔴' if t_['selisih'] < 0 else '🟠'} {t_['judul']} · **{t_['nama_customer'] or 'Internal · ' + (t_['kategori'] or 'Umum')}** · {t_['jatuh_tempo']}")
        if bisa_ubah and ws_ is not None and cb2.button("Selesai", key=f"selesai_b_{t_['id']}"):
            try:
                selesaikan(ws_, t_["id"])
            except Exception as e_:
                st.error(f"Gagal menyimpan: {e_}")
            else:
                muat_tugas.clear()
                st.rerun(scope="fragment")


def tombol_muat_ulang(kunci, ringkas=False):
    """Segarkan tampilan: kosongkan cache bacaan database. Data DBF masuk sendiri dari komputer kantor (tiap jam)."""
    if st.button("\U0001f504 Segarkan tampilan", key=kunci,
                 help="Memuat ulang semua tampilan dari database. Data DBF dikirim otomatis tiap jam dari komputer kantor, jadi tidak perlu diambil manual."):
        st.cache_data.clear()
        st.session_state["pesan"] = "Tampilan disegarkan."
        st.rerun()
    info_sinkron(ringkas)


@st.cache_resource
def sesi_drive_rencana():
    """Sesi Drive untuk membaca spreadsheet rencana (folder drive_folder_rencana)."""
    if not _rahasia("drive_folder_rencana"):
        raise drive_io.DriveError("drive_folder_rencana belum diisi di Secrets.")
    return drive_io.buat_sesi(st.secrets)


@st.cache_data(ttl=300, show_spinner="Membaca daftar file rencana di Drive...")
def muat_file_rencana():
    return rcn.daftar_file_rencana(sesi_drive_rencana(), drive_io.id_folder(_rahasia("drive_folder_rencana")))


@st.cache_data(ttl=300, show_spinner="Membaca rencana dari Drive...")
def muat_rencana(file_id, tahun, bulan):
    return rcn.baca_rencana(sesi_drive_rencana(), file_id, tahun, bulan)


@st.cache_resource
def sesi_drive():
    """Sesi Google Drive. Gagal (tidak disimpan di cache) bila belum dikonfigurasi."""
    if not _rahasia("drive_folder_id"):
        raise drive_io.DriveError("drive_folder_id belum diisi di Secrets.")
    return drive_io.buat_sesi(st.secrets)


@st.cache_resource
def cache_folder_drive():
    return {}


@st.cache_resource
def klien_anthropic():
    """Klien Claude untuk membaca dokumen, atau None bila anthropic_api_key belum diisi."""
    kunci = _rahasia("anthropic_api_key")
    if not kunci:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=kunci)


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


@st.cache_resource
def sambung_hak():
    """Tab 'HakAkses' (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_hak(sh)


@st.cache_data(ttl=60)
def muat_hak():
    """{username huruf kecil: pengaturan hak} yang diatur admin."""
    ws = sambung_hak()
    return baca_hak(ws) if ws is not None else {}


@st.cache_data(ttl=60)
def muat_pengguna_ringkas():
    """Pengguna aktif: [{username, nama, peran}]."""
    ws = sambung_pengguna()
    if ws is None:
        return []
    return [{"username": str(u["username"]), "nama": str(u.get("nama", "")), "peran": str(u.get("peran", "")),
             "marketing": str(u.get("marketing", ""))}
            for u in baca(ws) if str(u["aktif"]).strip().lower() == "ya"]



def pilih_pencatat(wadah, kunci):
    """Pilihan 'Dicatat oleh' untuk form interaksi: bawaan pengguna yang login, bisa diganti ke pengguna aktif lain. Mengembalikan username."""
    sendiri = pengguna["username"]
    nama_u = {u["username"]: u["nama"] for u in muat_pengguna_ringkas()}
    nama_u.setdefault(sendiri, pengguna.get("nama", ""))
    daftar = sorted(nama_u, key=lambda u: (u != sendiri, u.lower()))
    return wadah.selectbox("Dicatat oleh", daftar, index=0, key=kunci,
                           format_func=lambda u: f"{u} ({nama_u[u]})" if nama_u.get(u) and nama_u[u] != u else u)

def panel_hak_akses():
    """Atur menu yang tampil dan hak atas data (lihat, input, edit, hapus) untuk tiap pengguna. Khusus admin;
    admin sendiri selalu punya semua menu dan semua hak."""
    ws_h = sambung_hak()
    if ws_h is None:
        st.caption("Mode lokal: hak akses aktif setelah aplikasi terhubung ke Google Sheets.")
        return
    akun = [u for u in muat_pengguna_ringkas() if u["peran"] != "admin"]
    if not akun:
        st.caption("Belum ada pengguna non-admin.")
        return
    peta = {u["username"]: u for u in akun}
    pilih = st.selectbox("Pengguna", list(peta), format_func=lambda u: f"{u} ({peta[u]['peran']})", key="hak_user")
    h = hak_efektif(peta[pilih]["peran"], muat_hak().get(pilih.lower()))
    st.caption(("Diatur admin" if h["eksplisit"] else f"Bawaan peran {peta[pilih]['peran']}") + " · " + ringkas_hak(h))
    menu_p = st.multiselect("Menu yang ditampilkan", MENU_APLIKASI, default=h["menu"], key=f"hak_menu_{pilih}")
    semua = st.checkbox("Semua hak (lihat, input, edit, hapus)", value=h["input"] and h["edit"] and h["hapus_semua"],
                        key=f"hak_all_{pilih}")
    if semua:
        b_in = b_ed = b_hp = True
    else:
        st.caption("Hak lihat data selalu aktif untuk menu yang ditampilkan.")
        b_in = st.checkbox("Input data (menambah)", value=h["input"], key=f"hak_in_{pilih}")
        b_ed = st.checkbox("Edit data (mengubah)", value=h["edit"], key=f"hak_ed_{pilih}")
        b_hp = st.checkbox("Hapus data", value=h["hapus_semua"], key=f"hak_hp_{pilih}")
    if not menu_p:
        st.warning("Tidak ada menu yang dipilih: pengguna ini tidak akan melihat apa pun setelah login.")
    if st.button("Simpan hak akses", type="primary", key=f"hak_simpan_{pilih}"):
        try:
            simpan_hak(ws_h, pilih, menu_p, b_in, b_ed, b_hp, pengguna["username"])
        except Exception as e:
            st.error(f"Gagal menyimpan: {e}")
        else:
            muat_hak.clear()
            st.session_state["pesan"] = f"Hak akses {pilih} disimpan."
            st.rerun()
    if h["eksplisit"] and st.button("Kembalikan ke hak bawaan peran", key=f"hak_reset_{pilih}"):
        try:
            hapus_hak(ws_h, pilih)
        except Exception as e:
            st.error(f"Gagal menyimpan: {e}")
        else:
            muat_hak.clear()
            st.session_state["pesan"] = f"Hak akses {pilih} dikembalikan ke bawaan peran."
            st.rerun()
    if st.checkbox("Tampilkan ringkasan semua pengguna", key="hak_ringkasan"):
        baris = []
        for u in akun:
            hh = hak_efektif(u["peran"], muat_hak().get(u["username"].lower()))
            baris.append({"pengguna": u["username"], "peran": u["peran"], "menu": f"{len(hh['menu'])}/{len(MENU_APLIKASI)}",
                          "hak": ringkas_hak(hh), "diatur": "admin" if hh["eksplisit"] else "bawaan"})
        st.dataframe(pd.DataFrame(baris), hide_index=True, width="stretch")


@st.cache_resource
def sambung_staf_wa():
    """Tab 'StafWA' (dibuat otomatis jika belum ada), atau None (mode lokal)."""
    sh = buka_sheet()
    return None if sh is None else ws_staf(sh)


def panel_koneksi_wa():
    """Cek status perangkat WhatsApp di Fonnte (khusus admin)."""
    token = _rahasia("fonnte_token")
    if not token:
        st.caption("Token Fonnte belum diisi di Secrets (fonnte_token), jadi koneksi belum bisa dicek.")
        return
    st.caption("Pengingat tugas dikirim lewat Fonnte. Tombol ini memeriksa apakah perangkat WhatsApp-nya masih terhubung.")
    if st.button("Cek koneksi WhatsApp", key="cek_wa"):
        import requests
        try:
            d = requests.post("https://api.fonnte.com/device", headers={"Authorization": token}, timeout=20).json()
        except Exception as e:
            st.error(f"Gagal menghubungi Fonnte: {e}")
            return
        status = str(d.get("device_status", "")).lower()
        if not status:
            st.error(f"Fonnte tidak mengembalikan status perangkat: {str(d.get('reason') or d)[:200]}")
        elif status == "connect":
            st.success("WhatsApp terhubung.")
        else:
            st.error(f"WhatsApp TERPUTUS (status: {status}). Buka dashboard Fonnte untuk menyambungkan ulang.")
        if status:
            st.caption(f"Nomor: {samarkan(str(d.get('device') or '-'))} · paket: {d.get('package', '-')} · sisa kuota: {d.get('quota', '-')}")


def panel_staf_wa():
    """Kelola daftar staf penerima WhatsApp (khusus admin). Akun pengguna yang punya nomor WhatsApp otomatis ikut
    menjadi pilihan; di sini admin menambahkan staf yang tidak punya akun."""
    ws_s = sambung_staf_wa()
    if ws_s is None:
        st.caption("Mode lokal: daftar staf aktif setelah aplikasi terhubung ke Google Sheets.")
        return
    staf = baca_staf(ws_s)
    if staf:
        st.markdown("\n".join(f"- {x['nama']} · {samarkan(x['no_wa'])}" for x in staf))
    else:
        st.caption("Belum ada staf yang ditambahkan di sini. Akun pengguna yang punya nomor WhatsApp juga otomatis menjadi pilihan.")
    n_s = st.session_state.get("n_staf_wa", 0)
    nama_s = st.text_input("Nama staf", key=f"staf_nama_{n_s}")
    no_s = st.text_input("Nomor WhatsApp (contoh 0812xxxxxxx)", key=f"staf_no_{n_s}")
    if st.button("Tambah staf", key="staf_tambah"):
        try:
            tambah_staf(ws_s, nama_s, no_s, pengguna["username"])
        except ValueError as e:
            st.error(str(e))
        else:
            muat_staf_wa.clear()
            st.session_state["n_staf_wa"] = n_s + 1
            st.session_state["pesan"] = f"Staf {nama_s.strip()} ditambahkan."
            st.rerun()
    if staf:
        nama_dari = {x["no_wa"]: x["nama"] for x in staf}
        hapus_n = st.selectbox("Keluarkan staf dari daftar", list(nama_dari), index=None, format_func=lambda n: nama_dari[n],
                               placeholder="Pilih staf", key="staf_hapus")
        if hapus_n and st.button("Keluarkan", key="staf_keluar"):
            nonaktifkan_staf(ws_s, hapus_n)
            muat_staf_wa.clear()
            st.session_state["pesan"] = f"Staf {nama_dari[hapus_n]} dikeluarkan dari daftar."
            st.rerun()


@st.cache_data(ttl=300)
def muat_penerima_wa():
    """Pengguna aktif berperan admin / staf yang punya nomor WhatsApp: [{username, nama, no_wa}]."""
    ws = sambung_pengguna()
    if ws is None:
        return []
    return [{"username": str(u["username"]), "nama": str(u.get("nama", "")), "no_wa": str(u.get("no_wa", ""))}
            for u in baca(ws) if str(u["aktif"]).strip().lower() == "ya"
            and str(u.get("peran", "")) in ("admin", "staf") and str(u.get("no_wa", "")).strip()]


@st.cache_data(ttl=60)
def muat_staf_wa():
    """Staf yang bisa dipilih sebagai penerima WhatsApp: akun pengguna admin/staf yang punya nomor WhatsApp, ditambah staf
    yang didaftarkan admin (nama di daftar admin menimpa nama akun). Nama dibuat unik. -> [{nama, no_wa}]"""
    ws = sambung_staf_wa()
    daftar = {u["no_wa"]: u["nama"] or u["username"] for u in muat_penerima_wa()}
    for x in (baca_staf(ws) if ws is not None else []):
        daftar[x["no_wa"]] = x["nama"]
    hasil = sorted(({"nama": n, "no_wa": no} for no, n in daftar.items()), key=lambda x: x["nama"].lower())
    hitung = {}
    for h_ in hasil:
        hitung[h_["nama"]] = hitung.get(h_["nama"], 0) + 1
    for h_ in hasil:
        if hitung[h_["nama"]] > 1:
            h_["nama"] = f"{h_['nama']} (…{h_['no_wa'][-4:]})"
    return hasil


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


def _rahasia_cookie():
    for k in ("cookie_secret", "database_url", "sheet_id"):
        if k in st.secrets:
            return str(st.secrets[k]).encode()
    return b"crm-cilacap"


def _tanda_tangan(username, exp, hash_sandi):
    return hmac.new(_rahasia_cookie(), f"{username}|{exp}|{hash_sandi}".encode(), "sha256").hexdigest()


def _buat_token(p, hari=1):
    import base64
    u = str(p["username"]).strip().lower()
    exp = int(time.time()) + hari * 86400
    mentah = f"{u}|{exp}|{_tanda_tangan(u, exp, p['password_hash'])}"
    return base64.urlsafe_b64encode(mentah.encode()).decode().rstrip("=")


def _cek_token(ws_p, t):
    import base64
    try:
        u, exp, tt = base64.urlsafe_b64decode(t + "=" * (-len(t) % 4)).decode().split("|")
        if int(exp) < time.time():
            return None
        p = next((x for x in baca(ws_p) if str(x["username"]).strip().lower() == u), None)
        if p is None or str(p["aktif"]).strip().lower() != "ya":
            return None
        if not hmac.compare_digest(tt, _tanda_tangan(u, exp, p["password_hash"])):
            return None
    except Exception:
        return None
    return {"username": p["username"], "nama": p["nama"] or p["username"], "peran": p["peran"],
            "marketing": p.get("marketing", "")}


def _pulihkan_login(ws_p):
    """Ingat login + menu terakhir: token bertanda tangan (1 hari) dan menu terakhir disimpan di sessionStorage tab (hilang saat tab ditutup).
    Saat halaman dibuka ulang, skrip kecil mengisikannya ke kotak teks tersembunyi; server memeriksa tanda tangannya.
    Selama pemeriksaan ini hanya tampil 'Memuat', jadi halaman login tidak berkedip."""
    import json as _json
    import streamlit.components.v1 as komponen
    from urllib.parse import unquote
    hapus = "<script>try{parent.sessionStorage.removeItem('crm_login');try{parent.localStorage.removeItem('crm_login');}catch(e){}}catch(e){}</script>"
    if st.session_state.get("_keluar"):
        komponen.html(hapus, height=0)
        return None
    if st.session_state.get("_tok_selesai"):   # pemeriksaan token sudah dilakukan; tampilkan form login biasa
        return None
    raw = st.session_state.get("_tok_masuk", "")
    if raw:
        st.session_state["_tok_selesai"] = True
        tok, _, menu = raw.partition("~")
        if tok == "-":
            return None
        pg = _cek_token(ws_p, tok)
        if pg:
            st.session_state["pengguna"] = pg
            try:
                nav = _json.loads(unquote(menu)) if menu else None
                if isinstance(nav, list) and len(nav) == 2 and all(isinstance(x, str) for x in nav):
                    st.session_state["nav_menu"], st.session_state["nav_sub"] = nav
            except Exception:
                pass
            return pg
        komponen.html(hapus, height=0)
        return None
    st.markdown('<style>div[data-testid="stTextInput"]:has(input[aria-label="tok"]){display:none}</style>',
                unsafe_allow_html=True)
    st.text_input("tok", key="_tok_masuk", label_visibility="collapsed")
    st.caption("Memuat...")
    st.button("Tampilkan halaman login", key="_tok_lewati", on_click=lambda: st.session_state.update(_tok_masuk="-"))
    komponen.html("<script>(function(){try{var t=parent.sessionStorage.getItem('crm_login')||'-';"
                  "var m=parent.sessionStorage.getItem('crm_menu')||'';var n=0;"
                  "(function go(){var i=parent.document.querySelector('input[aria-label=tok]');"
                  "if(!i){if(n++<40)setTimeout(go,150);return;}"
                  "var s=Object.getOwnPropertyDescriptor(parent.HTMLInputElement.prototype,'value').set;"
                  "s.call(i,t+'~'+encodeURIComponent(m));i.dispatchEvent(new Event('input',{bubbles:true}));"
                  "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',code:'Enter',keyCode:13,which:13,bubbles:true}));"
                  "})();}catch(e){}})();</script>", height=0)
    st.stop()


def _simpan_menu(menu, sub):
    import json as _json
    import streamlit.components.v1 as komponen
    j = _json.dumps([str(menu), str(sub)]).replace("</", "<\\/")
    komponen.html("<script>try{parent.sessionStorage.setItem('crm_menu'," + _json.dumps(j) + ");}catch(e){}</script>", height=0)


def _pasang_cookie_login(ws_p, pengguna):
    """Simpan/segarkan token ingat-login di browser selama pengguna masuk."""
    import streamlit.components.v1 as komponen
    t = st.session_state.pop("_pasang_cookie", None) or st.session_state.get("_tok_cookie")
    if not t:
        try:
            p = next((x for x in baca(ws_p) if str(x["username"]).strip().lower() == str(pengguna["username"]).strip().lower()), None)
            t = _buat_token(p) if p else None
        except Exception:
            t = None
    if t:
        st.session_state["_tok_cookie"] = t
        komponen.html(f"<script>try{{parent.sessionStorage.setItem('crm_login','{t}');}}catch(e){{}}</script>", height=0)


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
                st.session_state.pop("_keluar", None)
                st.session_state["_pasang_cookie"] = _buat_token(p)
                st.session_state["_riw_cara"] = "kata sandi"
                st.rerun()
            catat_riwayat_web("gagal", detail=str(pesan)[:200], username=str(u).strip().lower()[:60])
            st.error(pesan)
    st.stop()


def tampil_data_isi_kilang(daftar_ik, boleh_unduh=True):
    """Tampilan baca-saja data Isi Kilang & AMU (dipakai menu Isi Kilang dan tautan bagi tanpa login)."""
    if not daftar_ik:
        return
    fk_ik = lambda v_: f"{int(round(v_)):,}".replace(",", ".")
    tgl_id = lambda iso_: f"{iso_[8:10]}-{iso_[5:7]}-{iso_[:4]}" if len(iso_) == 10 else ""
    urut_ik = sorted(daftar_ik, key=lambda t_: t_["mulai"] or "9999", reverse=True)
    tahun_ik = sorted({t_["mulai"][:4] for t_ in daftar_ik if t_["mulai"]}, reverse=True)
    pil_th = st.radio("Tahun", ["Semua"] + tahun_ik, horizontal=True, key="ik_tahun")
    urut_f = [t_ for t_ in urut_ik if pil_th == "Semua" or t_["mulai"][:4] == pil_th]
    t1_, t2_, t3_, t4_ = st.columns(4)
    t1_.metric("Nota / SO", len(urut_f))
    t2_.metric("Total terisi", fk_ik(sum(t_["total_isi"] for t_ in urut_f)) + " kg")
    t3_.metric("Rit", sum(len(t_["baris"]) for t_ in urut_f))
    t4_.metric("Rata-rata per rit", fk_ik(sum(t_["total_isi"] for t_ in urut_f) / max(1, sum(len(t_["baris"]) for t_ in urut_f))) + " kg")
    bln_ik = {k_: v_ for k_, v_ in isi_kilang.per_bulan(urut_f).items()}
    if bln_ik:
        st.markdown("**Volume isi per bulan (ton)**")
        st.bar_chart(pd.DataFrame({"Ton": [round(v_["kg"] / 1000, 1) for v_ in bln_ik.values()]}, index=list(bln_ik.keys())))
    st.markdown("**Rekap per nota / SO**")
    rek_ik = pd.DataFrame([{"Nota / SO": t_["judul"], "Mulai": tgl_id(t_["mulai"]), "Selesai": tgl_id(t_["selesai"]),
                            "Volume SO (kg)": t_["total_so"], "Terisi (kg)": t_["total_isi"],
                            "Sisa / (lebih) (kg)": t_["selisih"], "Rit": len(t_["baris"])} for t_ in urut_f])
    st.dataframe(rek_ik.style.format({c_: fk_ik for c_ in ("Volume SO (kg)", "Terisi (kg)", "Sisa / (lebih) (kg)")}),
                 hide_index=True, width="stretch")
    st.markdown("**Rincian per nota**")
    pil_ik = st.selectbox("Nota / SO", [t_["id"] for t_ in urut_f], key="ik_nota",
                          format_func=lambda n_: next(f"{t_['tab']} · {t_['judul']} ({fk_ik(t_['total_so'])} kg)" for t_ in urut_f if t_["id"] == n_))
    tk = next(t_ for t_ in urut_f if t_["id"] == pil_ik)
    st.caption(tk["judul"])
    d1_, d2_, d3_, d4_ = st.columns(4)
    d1_.metric("Volume SO", fk_ik(tk["total_so"]) + " kg")
    d2_.metric("Terisi", fk_ik(tk["total_isi"]) + " kg")
    d3_.metric("Sisa" if tk["selisih"] >= 0 else "Lebih ambil", fk_ik(abs(tk["selisih"])) + " kg")
    d4_.metric("Rit", len(tk["baris"]))
    tabel_ik = pd.DataFrame([{"No": i_ + 1, "Tanggal isi": tgl_id(b_["tanggal"]), "No. mobil": b_["mobil"], "Supir": b_["supir"],
                              "Volume (kg)": b_["kg"], "Stok masuk ke / unit": b_["stok_masuk"] or b_["unit"],
                              "Tujuan": b_["tujuan"], "Lokasi isi": b_.get("lokasi", ""), "Sisa (kg)": b_["sisa"]} for i_, b_ in enumerate(tk["baris"])])
    lok_ik = {}
    for b_ in tk["baris"]:
        lok_ik[b_.get("lokasi") or "Belum dicatat"] = lok_ik.get(b_.get("lokasi") or "Belum dicatat", 0) + b_["kg"]
    if any(k_ != "Belum dicatat" for k_ in lok_ik):
        st.caption("Per lokasi isi: " + " · ".join(f"{k_} {fk_ik(v_)} kg" for k_, v_ in sorted(lok_ik.items())))
    st.dataframe(tabel_ik.style.format({"Volume (kg)": fk_ik, "Sisa (kg)": fk_ik}), hide_index=True, width="stretch")
    st.download_button("Unduh CSV rincian", tabel_ik.to_csv(index=False).encode("utf-8-sig"), f"isi_kilang_{pil_ik.replace(' ', '_').replace('#', '_')}.csv", "text/csv")
    st.caption("Sumber: Google Sheet Data Isi Kilang & AMU Pertamina Cilacap (satu tab = satu nota/SO), diperbarui otomatis tiap 5 menit "
               "atau klik Segarkan. Sisa dihitung berurutan dari volume SO dan tambahan nota.")


def _perangkat_dari_ua(ua):
    """Ringkas User-Agent menjadi 'Android · Chrome' dst. (cukup untuk membedakan pengunjung)."""
    u_ = (ua or "").lower()
    os_ = next((n_ for k_, n_ in (("android", "Android"), ("iphone", "iPhone"), ("ipad", "iPad"), ("windows", "Windows"), ("mac os", "Mac"), ("linux", "Linux")) if k_ in u_), "Lainnya")
    br_ = next((n_ for k_, n_ in (("edg/", "Edge"), ("opr/", "Opera"), ("firefox", "Firefox"), ("chrome", "Chrome"), ("safari", "Safari")) if k_ in u_), "Lainnya")
    return f"{os_} · {br_}"


def _koneksi_pg():
    import psycopg2
    from pgsheet import bersihkan_dsn
    return psycopg2.connect(bersihkan_dsn(st.secrets["database_url"]), connect_timeout=10)


def _model_dari_ua(ua):
    """Model perangkat bila tertera di User-Agent (Android lama, iPhone/iPad); Chrome terbaru menyembunyikan model Android, hasilnya kosong."""
    m_ = re.search(r"Android [\d.]+; ([^;)]+)", ua or "")
    if m_ and m_.group(1).strip() not in ("K", "Mobile"):
        return m_.group(1).strip()
    return next((n_ for k_, n_ in (("iPhone", "iPhone"), ("iPad", "iPad")) if k_ in (ua or "")), "")


@st.cache_data(ttl=86400, show_spinner=False)
def _lokasi_dari_ip(ip):
    """Perkiraan lokasi dan penyedia jaringan dari IP (layanan ipwho.is); ('', '') bila IP kosong/privat atau layanan tidak menjawab."""
    try:
        if not ip or re.match(r"^(10\.|127\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|::1|fe80)", ip):
            return "", ""
        import requests
        r_ = requests.get(f"https://ipwho.is/{ip}", params={"fields": "success,city,region,country,connection"}, timeout=3).json()
        if not r_.get("success"):
            return "", ""
        lok_ = ", ".join(x_ for x_ in (r_.get("city"), r_.get("region"), r_.get("country")) if x_)
        return lok_, str((r_.get("connection") or {}).get("isp") or "")
    except Exception:
        return "", ""


def catat_akses_publik(halaman, detail=""):
    """Catat satu baris tiap kali tautan publik dibuka (sekali per sesi browser): waktu, ID pengunjung (cookie), perkiraan lokasi dari IP,
    jaringan, perangkat, model, bahasa. Gagal mencatat tidak boleh mengganggu halaman."""
    try:
        if "database_url" not in st.secrets or st.session_state.get("_akses_" + halaman):
            return
        st.session_state["_akses_" + halaman] = True
        import uuid
        import streamlit.components.v1 as komponen
        h_ = st.context.headers
        ip_ = str(h_.get("X-Forwarded-For", "") or "").split(",")[0].strip()
        ua_ = str(h_.get("User-Agent", "") or "")[:300]
        bahasa_ = str(h_.get("Accept-Language", "") or "").split(",")[0].split(";")[0].strip()
        id_ = str(st.context.cookies.get("jti_pengunjung", "") or "")
        if not re.fullmatch(r"[0-9a-f]{12}", id_):
            id_ = uuid.uuid4().hex[:12]
        # ID pengunjung disimpan di cookie browser (bukan ID perangkat keras): pengunjung yang sama di browser yang sama dikenali saat membuka lagi
        komponen.html(f"<script>try{{parent.document.cookie='jti_pengunjung={id_}; max-age=31536000; path=/; SameSite=Lax';}}catch(e){{}}</script>", height=0)
        lokasi_, isp_ = _lokasi_dari_ip(ip_)
        con = _koneksi_pg()
        try:
            cur = con.cursor()
            cur.execute("CREATE SCHEMA IF NOT EXISTS pasar")
            cur.execute("CREATE TABLE IF NOT EXISTS pasar.akses_publik (id bigserial PRIMARY KEY, waktu timestamptz NOT NULL DEFAULT now(), "
                        "halaman text NOT NULL, detail text, ip text, perangkat text, user_agent text)")
            for kol_ in ("id_pengunjung", "lokasi", "jaringan", "model", "bahasa"):
                cur.execute(f"ALTER TABLE pasar.akses_publik ADD COLUMN IF NOT EXISTS {kol_} text")
            cur.execute("INSERT INTO pasar.akses_publik (halaman, detail, ip, perangkat, user_agent, id_pengunjung, lokasi, jaringan, model, bahasa) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (halaman, detail, ip_, _perangkat_dari_ua(ua_), ua_, id_, lokasi_, isp_, _model_dari_ua(ua_), bahasa_))
            con.commit()
        finally:
            con.close()
    except Exception:
        pass


def baca_akses_publik(halaman, batas=300):
    """Riwayat pembukaan tautan publik (terbaru dulu, waktu WIB); [] bila belum ada atau tidak terbaca."""
    try:
        con = _koneksi_pg()
        try:
            cur = con.cursor()
            cur.execute("SELECT to_char(waktu AT TIME ZONE 'Asia/Jakarta', 'DD-MM-YYYY HH24:MI'), COALESCE(id_pengunjung, ''), COALESCE(lokasi, ''), "
                        "COALESCE(jaringan, ''), COALESCE(perangkat, ''), COALESCE(model, ''), COALESCE(bahasa, ''), COALESCE(ip, ''), COALESCE(detail, '') "
                        "FROM pasar.akses_publik WHERE halaman = %s ORDER BY waktu DESC LIMIT %s", (halaman, batas))
            return cur.fetchall()
        finally:
            con.close()
    except Exception:
        return []


def tampil_riwayat_akses(halaman, kunci):
    """Admin: tabel riwayat siapa (ID pengunjung, lokasi, perangkat) yang membuka tautan publik dan kapan."""
    if not st.toggle("Tampilkan riwayat yang membuka tautan", key=f"akses_{kunci}"):
        return
    rw_ = baca_akses_publik(halaman)
    if not rw_:
        st.info("Belum ada yang membuka tautan ini sejak pencatatan dipasang.")
        return
    d_ = pd.DataFrame(rw_, columns=["Waktu (WIB)", "ID pengunjung", "Perkiraan lokasi", "Jaringan", "Perangkat", "Model", "Bahasa", "IP", "Halaman dibuka"])
    d_.insert(2, "Kunjungan ke", d_.groupby("ID pengunjung").cumcount(ascending=False).add(1).where(d_["ID pengunjung"] != "", None))
    unik_ = d_["ID pengunjung"].where(d_["ID pengunjung"] != "", d_["IP"] + d_["Perangkat"]).nunique()
    m1_, m2_ = st.columns(2)
    m1_.metric("Total dibuka", len(d_))
    m2_.metric("Pengunjung unik", int(unik_))
    st.dataframe(d_, hide_index=True, width="stretch")
    st.download_button("Unduh CSV riwayat", d_.to_csv(index=False).encode("utf-8-sig"), f"riwayat_akses_{halaman}.csv", "text/csv", key=f"akses_unduh_{kunci}")
    st.caption("Pengunjung tautan tidak login, jadi tidak ada nama. ID pengunjung = kode acak yang disimpan di cookie browser (browser/perangkat yang sama dikenali "
               "saat membuka lagi; ganti browser, mode penyamaran, atau hapus cookie = ID baru). Lokasi adalah perkiraan dari IP (kota/wilayah, bukan alamat; "
               "lewat data seluler bisa meleset jauh). Model kosong bila browser menyembunyikannya. Satu catatan per sesi browser, maksimal 300 terbaru.")


def _info_klien():
    """IP, perkiraan lokasi, jaringan, perangkat, model, bahasa dari permintaan browser saat ini."""
    h_ = st.context.headers
    ip_ = str(h_.get("X-Forwarded-For", "") or "").split(",")[0].strip()
    ua_ = str(h_.get("User-Agent", "") or "")[:300]
    lokasi_, isp_ = _lokasi_dari_ip(ip_)
    return {"ip": ip_, "lokasi": lokasi_, "jaringan": isp_, "perangkat": _perangkat_dari_ua(ua_), "model": _model_dari_ua(ua_),
            "bahasa": str(h_.get("Accept-Language", "") or "").split(",")[0].split(";")[0].strip()}


def catat_riwayat_web(jenis, menu="", detail="", username=None):
    """Riwayat pemakaian CRM (tabel pasar.riwayat_web): jenis 'masuk' (sesi baru, sekali per sesi), 'menu' (tiap pindah menu), 'gagal' (login salah).
    Gagal mencatat tidak boleh mengganggu aplikasi."""
    try:
        if "database_url" not in st.secrets:
            return
        pg_ = st.session_state.get("pengguna") or {}
        if jenis == "masuk":
            if st.session_state.get("_riw_masuk"):
                return
            st.session_state["_riw_masuk"] = True
            detail = detail or st.session_state.pop("_riw_cara", "ingat-login")
        k_ = _info_klien()
        con = _koneksi_pg()
        try:
            cur = con.cursor()
            if not st.session_state.get("_riw_tabel"):
                cur.execute("CREATE SCHEMA IF NOT EXISTS pasar")
                cur.execute("CREATE TABLE IF NOT EXISTS pasar.riwayat_web (id bigserial PRIMARY KEY, waktu timestamptz NOT NULL DEFAULT now(), "
                            "username text, nama text, peran text, jenis text NOT NULL, menu text, detail text, ip text, lokasi text, jaringan text, "
                            "perangkat text, model text, bahasa text)")
                cur.execute("CREATE INDEX IF NOT EXISTS riwayat_web_waktu ON pasar.riwayat_web (waktu DESC)")
                st.session_state["_riw_tabel"] = True
            cur.execute("INSERT INTO pasar.riwayat_web (username, nama, peran, jenis, menu, detail, ip, lokasi, jaringan, perangkat, model, bahasa) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (username if username is not None else pg_.get("username", ""), pg_.get("nama", ""), pg_.get("peran", ""), jenis, menu, detail,
                         k_["ip"], k_["lokasi"], k_["jaringan"], k_["perangkat"], k_["model"], k_["bahasa"]))
            if jenis == "masuk":
                cur.execute("DELETE FROM pasar.riwayat_web WHERE waktu < now() - interval '180 days'")   # simpan 6 bulan terakhir
            con.commit()
        finally:
            con.close()
    except Exception:
        pass


def tampil_riwayat_web():
    """Admin: siapa yang login dan memakai CRM (ringkasan per pengguna + rincian)."""
    try:
        con = _koneksi_pg()
        try:
            cur = con.cursor()
            cur.execute("SELECT username, max(nama), to_char(max(waktu) AT TIME ZONE 'Asia/Jakarta', 'DD-MM-YYYY HH24:MI'), "
                        "count(*) FILTER (WHERE jenis = 'masuk' AND waktu > now() - interval '30 days'), "
                        "count(*) FILTER (WHERE jenis = 'menu' AND waktu > now() - interval '30 days'), "
                        "(array_agg(COALESCE(lokasi, '') ORDER BY waktu DESC))[1], (array_agg(COALESCE(perangkat, '') ORDER BY waktu DESC))[1] "
                        "FROM pasar.riwayat_web WHERE jenis IN ('masuk', 'menu') GROUP BY username ORDER BY max(waktu) DESC")
            ring_ = cur.fetchall()
        finally:
            con.close()
    except Exception:
        ring_ = []
    if not ring_:
        st.info("Belum ada riwayat sejak pencatatan dipasang. Riwayat terisi saat pengguna masuk dan berpindah menu.")
        return
    st.markdown("**Ringkasan per pengguna**")
    st.dataframe(pd.DataFrame(ring_, columns=["Username", "Nama", "Terakhir aktif (WIB)", "Sesi 30 hari", "Menu dibuka 30 hari", "Lokasi terakhir", "Perangkat terakhir"]),
                 hide_index=True, width="stretch")
    c1_, c2_ = st.columns(2)
    f_user_ = c1_.selectbox("Rincian untuk", ["Semua"] + [r_[0] for r_ in ring_], key="riw_user")
    f_jenis_ = c2_.radio("Jenis", ["Semua", "Masuk", "Menu", "Gagal login"], horizontal=True, key="riw_jenis")
    kode_ = {"Masuk": "masuk", "Menu": "menu", "Gagal login": "gagal"}.get(f_jenis_)
    try:
        con = _koneksi_pg()
        try:
            cur = con.cursor()
            cur.execute("SELECT to_char(waktu AT TIME ZONE 'Asia/Jakarta', 'DD-MM-YYYY HH24:MI:SS'), COALESCE(username, ''), COALESCE(peran, ''), jenis, "
                        "COALESCE(menu, ''), COALESCE(detail, ''), COALESCE(lokasi, ''), COALESCE(jaringan, ''), COALESCE(perangkat, ''), COALESCE(model, ''), "
                        "COALESCE(ip, '') FROM pasar.riwayat_web WHERE (%s = 'Semua' OR username = %s) AND (%s::text IS NULL OR jenis = %s) "
                        "ORDER BY waktu DESC LIMIT 500", (f_user_, f_user_, kode_, kode_))
            rin_ = cur.fetchall()
        finally:
            con.close()
    except Exception:
        rin_ = []
    d_ = pd.DataFrame(rin_, columns=["Waktu (WIB)", "Username", "Peran", "Jenis", "Menu", "Keterangan", "Perkiraan lokasi", "Jaringan", "Perangkat", "Model", "IP"])
    d_["Jenis"] = d_["Jenis"].map({"masuk": "Masuk", "menu": "Buka menu", "gagal": "Gagal login"}).fillna(d_["Jenis"])
    st.dataframe(d_, hide_index=True, width="stretch")
    st.download_button("Unduh CSV rincian", d_.to_csv(index=False).encode("utf-8-sig"), "riwayat_web_crm.csv", "text/csv", key="riw_unduh")
    st.caption("Masuk = sesi baru (Keterangan: kata sandi = login manual, ingat-login = otomatis dari cookie; membuka tab/browser baru dihitung sesi baru). "
               "Lokasi adalah perkiraan dari IP. 500 catatan terbaru; riwayat disimpan 6 bulan.")


def _token_kilang():
    """Token tautan baca-saja Isi Kilang; berubah bila 'tautan_kilang_versi' di Secrets diganti (mencabut tautan lama)."""
    return hmac.new(_rahasia_cookie(), f"kilang|{_rahasia('tautan_kilang_versi', '1')}".encode(), "sha256").hexdigest()[:32]


@st.cache_data(ttl=300, show_spinner="Membaca data isi kilang...")
def _muat_isi_kilang_bersama(sid):
    return isi_kilang.baca_semua(drive_io.buat_sesi(st.secrets), sid)


def halaman_kilang_publik():
    st.title("Data pengisian Kilang & AMU Cilacap")
    catat_akses_publik("kilang")
    st.caption("Halaman ini hanya untuk dilihat. Pembukaan halaman dicatat (waktu, perkiraan lokasi, jenis perangkat) untuk keperluan internal Jaya Trade Indonesia.")
    try:
        daftar = _muat_isi_kilang_bersama(skh.id_sheet(_rahasia("sheet_kilang_id")))
    except Exception:
        st.warning("Data belum bisa dibaca. Coba lagi beberapa saat.")
        st.stop()
    tampil_data_isi_kilang(daftar)
    st.stop()


_tk_url = st.query_params.get("kilang")
if _tk_url:
    if hmac.compare_digest(str(_tk_url), _token_kilang()):
        halaman_kilang_publik()
    else:
        st.error("Tautan tidak berlaku. Minta tautan baru ke admin.")
        st.stop()


def _token_rencana():
    """Token tautan baca-saja Rencana vs realisasi; berubah bila 'tautan_rencana_versi' di Secrets diganti (mencabut tautan lama)."""
    return hmac.new(_rahasia_cookie(), f"rencana|{_rahasia('tautan_rencana_versi', '1')}".encode(), "sha256").hexdigest()[:32]


def halaman_rencana_publik():
    """Rencana vs realisasi baca-saja tanpa login (tautan ?rencana=<token>): pilih unit dan produk, tanpa editor rencana/keterangan."""
    st.title("Rencana vs realisasi")
    u1_, u2_ = st.columns([2, 2])
    unit_p = u1_.selectbox("Unit", list(NAMA_UNIT), key="rvp_unit", index=list(NAMA_UNIT).index(UNIT_BAWAAN) if UNIT_BAWAAN in NAMA_UNIT else 0,
                           format_func=lambda k_: NAMA_UNIT.get(k_, k_))
    prod_p = list(dict.fromkeys(p_ for u_, p_, j_, _ in sorted(SUMBER, key=lambda r_: r_[2] != "surat_jalan") if u_ == unit_p)) or [PRODUK_BAWAAN]
    if st.session_state.get("rvp_produk") not in prod_p:
        st.session_state["rvp_produk"] = PRODUK_BAWAAN if PRODUK_BAWAAN in prod_p else prod_p[0]
    produk_p = u2_.selectbox("Produk", prod_p, key="rvp_produk", format_func=lambda k_: NAMA_PRODUK.get(k_, k_))
    catat_akses_publik("rencana", f"{NAMA_UNIT.get(unit_p, unit_p)} / {NAMA_PRODUK.get(produk_p, produk_p)}")
    st.caption("Halaman ini hanya untuk dilihat. Pembukaan halaman dicatat (waktu, perkiraan lokasi, jenis perangkat) untuk keperluan internal Jaya Trade Indonesia.")
    try:
        dt_p = data_rencana(unit_p, produk_p, semua=True)
        tampil_rencana_pilihan(unit_p, produk_p, dt_p, baca_saja=True, awalan="rvp")
    except Exception:
        st.warning("Data belum bisa dibaca. Coba lagi beberapa saat.")
    st.stop()


_tr_url = st.query_params.get("rencana")
if _tr_url:
    if hmac.compare_digest(str(_tr_url), _token_rencana()):
        halaman_rencana_publik()
    else:
        st.error("Tautan tidak berlaku. Minta tautan baru ke admin.")
        st.stop()


# ---- gerbang login: semua data di bawah baris ini hanya untuk pengguna yang sudah masuk ----
ws_p = sambung_pengguna() if sambung() is not None else None
if ws_p is None:  # mode lokal (tanpa Google Sheets): tanpa login
    pengguna = {"username": "lokal", "nama": "Mode lokal", "peran": "admin", "marketing": ""}
else:
    pengguna = st.session_state.get("pengguna")
    if pengguna is None:
        pengguna = _pulihkan_login(ws_p)
    if pengguna is None:
        halaman_masuk(ws_p)
    if ws_p is not None:
        _pasang_cookie_login(ws_p, pengguna)
def catat_aktivitas(username):
    """Catat 'ada pengguna aktif' (paling sering tiap 5 menit per sesi). Dipakai workflow jaga_aktif untuk tahu kapan
    aplikasi sepi. Gagal mencatat tidak boleh mengganggu aplikasi."""
    try:
        if "database_url" not in st.secrets or time.time() - st.session_state.get("_akt_catat", 0) < 300:
            return
        st.session_state["_akt_catat"] = time.time()
        import psycopg2
        from pgsheet import bersihkan_dsn
        con = psycopg2.connect(bersihkan_dsn(st.secrets["database_url"]), connect_timeout=10)
        try:
            cur = con.cursor()
            cur.execute("CREATE SCHEMA IF NOT EXISTS pasar")   # skema yang sama dengan data pasar: akun GitHub Actions sudah boleh membacanya
            cur.execute("CREATE TABLE IF NOT EXISTS pasar.aktivitas_web (username text PRIMARY KEY, waktu timestamptz NOT NULL)")
            cur.execute("INSERT INTO pasar.aktivitas_web (username, waktu) VALUES (%s, now()) "
                        "ON CONFLICT (username) DO UPDATE SET waktu = now()", (username,))
            con.commit()
        finally:
            con.close()
    except Exception:
        pass


if ws_p is not None:
    catat_aktivitas(pengguna["username"])
catat_riwayat_web("masuk")
hak = hak_efektif(pengguna["peran"], muat_hak().get(pengguna["username"].strip().lower()))
menu_ok = [m for m in MENU_APLIKASI if m in hak["menu"]]  # menu yang boleh ditampilkan
bisa_input, bisa_edit = hak["input"], hak["edit"]
bisa_hapus = hak["hapus_semua"] or hak["hapus_sendiri"]

menu_slot = st.sidebar.container()   # menu utama di bagian atas sidebar (diisi di bawah)
with st.sidebar:
    st.markdown(f"**{pengguna['nama']}**  \n{pengguna['peran']}" + (f" · {pengguna['marketing']}" if pengguna.get("marketing") else "")
                + f"  \nHak: {ringkas_hak(hak)}")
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
        if pengguna["peran"] == "admin":
            with st.expander("🔐 Hak akses pengguna"):
                panel_hak_akses()
            with st.expander("📇 Staf penerima WhatsApp"):
                panel_staf_wa()
            with st.expander("📱 Koneksi WhatsApp"):
                panel_koneksi_wa()
        if st.button("Keluar"):
            st.session_state.clear()
            st.session_state["_keluar"] = True
            st.session_state.pop("_riw_masuk", None)   # login berikutnya di tab yang sama dicatat sebagai sesi baru
            st.session_state.pop("_riw_menu", None)
            st.rerun()

# Sementara: semua marketing melihat semua customer. Matikan dengan mengisi di Secrets:  marketing_lihat_semua = false
# (setelah itu marketing hanya melihat customer miliknya, ditambah customer yang belum diberi marketing).
MARKETING_LIHAT_SEMUA = str(st.secrets.get("marketing_lihat_semua", True)).strip().lower() not in ("false", "0", "tidak", "no")
if pengguna["peran"] != "admin" and not pengguna.get("marketing", "").strip() and not MARKETING_LIHAT_SEMUA:
    st.warning("Akun Anda belum dihubungkan ke marketing, jadi belum ada data yang dapat ditampilkan. "
               "Hubungi admin.")
    st.stop()

df_semua = muat()
if "unit" not in df_semua.columns:  # hasil cache lama (sebelum kolom unit ada)
    df_semua = df_semua.assign(unit=UNIT_BAWAAN)
# Unit dan produk selalu tampil (semua unit): data tiap unit+produk ada di tabel gabungan dan dipilih lewat filter di sidebar.
_unit_ada = list(NAMA_UNIT)
_unit_pilih = st.sidebar.selectbox("Unit", _unit_ada, key="filter_unit", format_func=lambda k_: NAMA_UNIT.get(k_, k_))
_produk_unit = [p_ for u_, p_, j_, _ in sorted(SUMBER, key=lambda r_: r_[2] != "surat_jalan") if u_ == _unit_pilih]   # produk yang punya sumber surat jalan ATAU keuangan
_produk_unit = list(dict.fromkeys(_produk_unit or [PRODUK_BAWAAN]))
if len(_produk_unit) > 1 or _produk_unit[0] != PRODUK_BAWAAN:
    if st.session_state.get("filter_produk") not in _produk_unit:
        st.session_state["filter_produk"] = _produk_unit[0]   # ganti unit: produk pertama unit itu
    st.sidebar.selectbox("Produk", _produk_unit, key="filter_produk", format_func=lambda k_: NAMA_PRODUK.get(k_, k_))
else:
    st.session_state["filter_produk"] = PRODUK_BAWAAN
df_master_kunci_ = set(df_semua["nama_customer"].map(kunci_nama))   # seluruh master CRM (semua unit)
# Daftar customer mengikuti unit dan produk yang dipilih: customer yang tercatat di surat jalan atau limit customer unit+produk itu
# (data tiap unit+produk datang dari folder programnya sendiri), ditambah customer master yang diberi unit itu bila produknya produk utama unit tsb.
try:
    _nama_up = {kunci_nama(x_) for x_ in muat_sj()["n_cus"]} | {kunci_nama(x_) for x_ in muat_pen("LimitCus")["n_cus"]}
except Exception:
    _nama_up = None
if _nama_up is None:   # data unit belum terbaca: pakai aturan lama (unit di master)
    if (df_semua["unit"] == _unit_pilih).any():
        df_semua = df_semua[df_semua["unit"] == _unit_pilih]
else:
    _utama_ = st.session_state.get("filter_produk") == _produk_unit[0]
    _kunci_ = df_semua["nama_customer"].map(kunci_nama)
    _ok_ = _kunci_.isin(_nama_up) | ((df_semua["unit"] == _unit_pilih) & _utama_)
    df_semua = df_semua[_ok_]
    # Customer yang baru ada di master sistem internal (DBM001 -> LimitCus) tetapi belum ada di master CRM dan belum punya surat jalan:
    # tetap dimasukkan (id = kode customer di unit itu), supaya bisa dipilih untuk dokumen, rekap hutang, dan seterusnya.
    try:
        _lim_ = muat_pen("LimitCus")
        _lim_ = _lim_[_lim_["n_cus"].astype(str).str.strip() != ""]
        if not _lim_.empty:
            _lim_ = _lim_[_lim_["bulan"].astype(str) == _lim_["bulan"].astype(str).max()]
            _ada_ = set(df_semua["nama_customer"].map(kunci_nama)) | set(df_master_kunci_)
            _baru_ = _lim_.assign(_k=_lim_["n_cus"].map(kunci_nama))
            _baru_ = _baru_[~_baru_["_k"].isin(_ada_)].drop_duplicates("_k")
            if not _baru_.empty:
                _mentah_ = pd.DataFrame({"id": _baru_["k_cus"].astype(str), "nama_customer": _baru_["n_cus"].astype(str).str.strip(),
                                         "nama_jobsite": _baru_["n_cus"].astype(str).str.strip(), "alamat": "", "wilayah": "", "kota": "", "jobsite": "",
                                         "telp": "", "kontak": "", "npwp": "", "tk": "", "jt_tempo": 0,
                                         "plafon": pd.to_numeric(_baru_["limit"], errors="coerce").fillna(0), "kd_group": "", "status": "",
                                         "catatan": "", "terakhir_dihubungi": "", "marketing": "", "unit": _unit_pilih})
                df_semua = pd.concat([df_semua, rapikan(_mentah_)], ignore_index=True)
    except Exception:   # noqa: BLE001  data limit belum terbaca: daftar customer tetap seperti biasa
        pass
    if df_semua.empty:
        st.info("Belum ada customer untuk unit dan produk ini (menunggu data dari uploader). Pilih unit atau produk lain di sidebar.")
        st.stop()
if pengguna["peran"] == "admin" or MARKETING_LIHAT_SEMUA:
    df = df_semua  # admin (dan sementara semua marketing) melihat semua customer
else:  # marketing melihat customer miliknya + customer yang belum diberi marketing (mis. customer baru dari DBM001)
    mk_saya = pengguna["marketing"].strip().lower()
    mk_df_ = df_semua["marketing"].str.strip().str.lower()
    df = df_semua[(mk_df_ == mk_saya) | (mk_df_ == "")]
cust = ringkas_customer(df)
grup = ringkas_grup(cust)
PLAFON = {"plafon": st.column_config.NumberColumn("Plafon", format="localized")}

def _rekap_dasar(unit, produk, admin, kunci_boleh, sj_f, pen_f):
    """Baris dasar volume dan penjualan (tunai/kredit) per surat jalan dan kwitansi; [] bila data belum ada. sj_f/pen_f = pembaca data."""
    if _sambung_sj(unit, produk) is None:
        return []
    sj_b = sj_f(unit, produk)
    if not admin:
        sj_b = sj_b[sj_b["n_cus"].map(kunci_nama).isin(set(kunci_boleh))]
    sj_bl = sj_b.to_dict("records")
    kwt_b, byr_b, ttk_b = (pen_f(j_, unit, produk).to_dict("records") for j_ in ("Kwitansi", "Pembayaran", "TandaTerima"))
    return pjl.rekap(bangun_siklus(sj_bl, pen_f("Permohonan", unit, produk).to_dict("records"), kwt_b, byr_b, ttk_b, hari_ini(), mkt_sj=mkt_sj_dari(sj_bl, unit, produk, pen_f)), sj_bl, kwt_b, byr_b)


@st.cache_data(ttl=300, show_spinner=False, max_entries=8)
def rekap_penjualan_data(unit, produk, admin, kunci_boleh):
    return _rekap_dasar(unit, produk, admin, kunci_boleh, _muat_sj, _muat_pen)


@st.cache_data(ttl=900, show_spinner=False, max_entries=8)
def penjualan_harian(unit, produk, admin, kunci_boleh):
    """Penjualan tunai/kredit dan volume per tanggal DO, hasilnya kecil. Membaca data tanpa menyimpannya di cache (aman untuk memori),
    dipakai ringkasan dan grafik harga Beranda lintas unit. Semua kategori disertakan (volume = semua surat jalan). [{bulan, tgl, kategori, nilai, kg}]"""
    agr = {}
    for r_ in _rekap_dasar(unit, produk, admin, kunci_boleh, _baca_sj, _baca_pen):
        tg_ = str(r_.get("tgl") or str(r_["bulan"]) + "-01")[:10]
        k_ = (tg_, str(r_["bulan"]), r_["kategori"])
        a_ = agr.setdefault(k_, [0.0, 0.0])
        a_[0] += r_["nilai"]
        a_[1] += r_["kg"]
    return [{"tgl": k_[0], "bulan": k_[1], "kategori": k_[2], "nilai": v_[0], "kg": v_[1]} for k_, v_ in sorted(agr.items())]


@st.cache_data(ttl=300, show_spinner=False, max_entries=8)
def piutang_beranda_data(unit, produk, admin, kunci_boleh, tgl):
    """(total piutang, piutang umur kwitansi > 90 hari) per tanggal laporan; None bila data kwitansi belum ada. Sama dengan menu Piutang (dasar tanggal kwitansi)."""
    if _sambung_sj(unit, produk) is None:
        return None
    kwt_p, byr_p, ttk_p = (_muat_pen(j_, unit, produk).to_dict("records") for j_ in ("Kwitansi", "Pembayaran", "TandaTerima"))
    if not kwt_p:
        return None
    kwt_p = tambah_piutang_lama(kwt_p, unit, produk)
    sj_p = _muat_sj(unit, produk)
    nama_p = {**{str(r_["k_cus"]): r_["n_cus"] for r_ in sj_p.to_dict("records") if r_["k_cus"]},
              **dict(zip(df["id"].astype(str), df["nama_customer"]))}
    jt_p = pd.to_numeric(df["jt_tempo"], errors="coerce")
    jt_kc = {str(i_): int(j_) for i_, j_ in zip(df["id"], jt_p) if pd.notna(j_) and j_ > 0}
    piu_p, _ = bangun_piutang(kwt_p, byr_p, ttk_p, nama_p, jt_kc, tgl)
    if not admin:
        piu_p = [p_ for p_ in piu_p if kunci_nama(p_["customer"]) in set(kunci_boleh)]
    bel_p = [p_ for p_ in piu_p if not p_["lunas"]]
    return (sum(p_["sisa"] for p_ in bel_p), sum(p_["sisa"] for p_ in bel_p if p_["umur_kwt"] > 90))


# unit dan produk yang diringkas di Beranda (urut tampil); GBU hanya punya Curah
RINGKAS_BERANDA = (("JTC", "CURAH"), ("JTI", "CURAH"), ("JTI", "JAP"), ("JTE", "DRUM_EMUL"), ("JTE", "CURAH_EMUL"), ("GBU", "CURAH"))


@st.cache_data(ttl=900, show_spinner=False, max_entries=24)
def piutang_periode_data(unit, produk, admin, kunci_boleh, dari, sampai):
    """Piutang sebuah unit+produk untuk periode dari..sampai (date): saldo awal (posisi akhir hari sebelum `dari`), pembayaran di periode,
    saldo akhir (posisi per `sampai`) dan umurnya (menurut tanggal kwitansi): 0-90, 91-180, 181-365, > 365 hari (rinci per tahun kwitansi).
    Memakai bangun_piutang yang sama dengan menu Piutang; None bila data kwitansi belum ada."""
    if _sambung_sj(unit, produk) is None:
        return None
    kwt_p, byr_p, ttk_p = (_baca_pen(j_, unit, produk).to_dict("records") for j_ in ("Kwitansi", "Pembayaran", "TandaTerima"))
    if not kwt_p:
        return None
    kwt_p = tambah_piutang_lama(kwt_p, unit, produk)
    sj_p = _baca_sj(unit, produk)[["k_cus", "n_cus"]]
    nama_p = {**{str(r_["k_cus"]): r_["n_cus"] for r_ in sj_p.to_dict("records") if r_["k_cus"]},
              **dict(zip(df["id"].astype(str), df["nama_customer"]))}
    jt_p = pd.to_numeric(df["jt_tempo"], errors="coerce")
    jt_kc = {str(i_): int(j_) for i_, j_ in zip(df["id"], jt_p) if pd.notna(j_) and j_ > 0}
    boleh = set(kunci_boleh)

    def posisi(tg):
        piu_, _ = bangun_piutang(kwt_p, byr_p, ttk_p, nama_p, jt_kc, tg)
        if not admin:
            piu_ = [p_ for p_ in piu_ if kunci_nama(p_["customer"]) in boleh]
        return [p_ for p_ in piu_ if not p_["lunas"]]

    akhir_l = posisi(sampai)
    # saldo awal = posisi akhir hari sebelum `dari`: hanya kwitansi dan pembayaran bertanggal < dari, dihitung per `dari` supaya kwitansi
    # yang bertanggal persis sehari sebelumnya (mis. 31 Okt) ikut (bangun_piutang tidak menghitung kwitansi belum bayar yang bertanggal persis sd)
    dari_s_ = dari.isoformat()
    kwt_aw = [k_ for k_ in kwt_p if str(k_.get("tgl_kwt", "")).strip()[:10] < dari_s_]
    byr_aw = [b_ for b_ in byr_p if (str(b_.get("tgl_bayar") or b_.get("tgl_rk") or "").strip()[:10] or "0000") < dari_s_]
    piu_aw, _ = bangun_piutang(kwt_aw, byr_aw, ttk_p, nama_p, jt_kc, dari)
    if not admin:
        piu_aw = [p_ for p_ in piu_aw if kunci_nama(p_["customer"]) in boleh]
    awal_l = [p_ for p_ in piu_aw if not p_["lunas"]]
    y0 = sampai.year
    d_ = {"awal": sum(p_["sisa"] for p_ in awal_l), "akhir": sum(p_["sisa"] for p_ in akhir_l), "b1": 0.0, "b2": 0.0, "b3": 0.0,
          "t1": 0.0, "t2": 0.0, "t3": 0.0, "t4": 0.0, "bayar": 0.0}
    for p_ in akhir_l:
        u_ = p_["umur_kwt"]
        if u_ <= 90:
            d_["b1"] += p_["sisa"]
        elif u_ <= 180:
            d_["b2"] += p_["sisa"]
        elif u_ <= 365:
            d_["b3"] += p_["sisa"]
        else:
            thn_k = int(str(p_["tgl_kwt"])[:4])
            d_["t1" if thn_k >= y0 - 1 else "t2" if thn_k == y0 - 2 else "t3" if thn_k == y0 - 3 else "t4"] += p_["sisa"]
    # pembayaran yang diterima dalam periode, atas kwitansi normal/realisasi (bukan uang muka 'U') yang tidak batal
    sah = {str(k_.get("no_kwt", "")).strip() for k_ in kwt_p if str(k_.get("type_kwt", "")).strip().upper() != "U" and not str(k_.get("id_batal", "")).strip()}
    a_s, z_s = dari.isoformat(), sampai.isoformat()
    for b_ in byr_p:
        tg_ = str(b_.get("tgl_bayar") or b_.get("tgl_rk") or "").strip()[:10]
        if not tg_ or tg_ < a_s or tg_ > z_s or str(b_.get("btl_byr", "")).strip() or str(b_.get("no_kwt", "")).strip() not in sah:
            continue
        if not admin and kunci_nama(nama_p.get(str(b_.get("k_cus", "")).strip()) or "") not in boleh:
            continue
        d_["bayar"] += angka_sj(b_.get("total_byr"))
    return d_


def ringkasan_unit_produk(admin, kunci_boleh, tgl, dari=None, sampai=None):
    """Per unit+produk: piutang (saldo awal, pembayaran, saldo akhir, umur) dan penjualan (tunai, kredit, kg).
    Penjualan/volume = baris yang tanggal DO-nya di antara dari..sampai (bawaan: 1 Januari s.d. tgl tahun berjalan)."""
    dari = dari or date(tgl.year, 1, 1)
    sampai = sampai or tgl
    dari_s, sampai_s = dari.isoformat(), sampai.isoformat()
    hasil = []
    for u_, p_ in RINGKAS_BERANDA:
        d_ = {"unit": u_, "produk": p_, "awal": 0.0, "bayar": 0.0, "akhir": 0.0, "b1": 0.0, "b2": 0.0, "b3": 0.0,
              "t1": 0.0, "t2": 0.0, "t3": 0.0, "t4": 0.0, "nilai": 0.0, "tunai": 0.0, "kredit": 0.0, "kg": 0.0}
        try:
            pi_ = piutang_periode_data(u_, p_, admin, kunci_boleh, dari, sampai)
            if pi_:
                d_.update(pi_)
            for r_ in penjualan_harian(u_, p_, admin, kunci_boleh):
                tg_ = r_["tgl"]
                if tg_ < dari_s or tg_ > sampai_s:
                    continue
                d_["kg"] += r_["kg"]
                if r_["kategori"] == pjl.TUNAI:
                    d_["tunai"] += r_["nilai"]
                elif r_["kategori"] == pjl.KREDIT:
                    d_["kredit"] += r_["nilai"]
            d_["nilai"] = d_["tunai"] + d_["kredit"]
        except Exception as e_:
            d_["galat"] = f"{type(e_).__name__}: {e_}"
        hasil.append(d_)
    return hasil


def tabel_ringkasan_html(rg, thn):
    """Tabel ringkasan Beranda berwarna dengan header dua tingkat. Rupiah ditampilkan dalam juta agar muat; volume dalam ton.
    rg: hasil ringkasan_unit_produk; thn: tahun acuan umur > 365 hari (tahun 'sampai')."""
    def n(x, d=0):
        return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    jt = lambda x: n(x)   # Rupiah penuh
    kolom = ["awal", "tunai", "kredit", "kg", "bayar", "akhir", "b1", "b2", "b3", "t1", "t2", "t3", "t4"]
    tot = {k_: sum(d_[k_] for d_ in rg) for k_ in kolom}
    warna_unit = {"JTC": "#c0392b", "JTI": "#2471a3", "JTE": "#7d3c98", "GBU": "#1e8449"}
    gaya = (
        "<style>.rgt{width:100%;overflow-x:auto;border-radius:12px;box-shadow:0 2px 10px rgba(0,0,0,.15);margin:.25rem 0 .5rem}"
        ".rgt table{border-collapse:collapse;width:100%;min-width:1500px;font-size:.84rem;font-family:inherit}"
        ".rgt th{background:linear-gradient(135deg,#c0392b,#e4572e);color:#fff;padding:7px 9px;text-align:right;font-weight:600;white-space:nowrap}"
        ".rgt th.c{text-align:center;border-bottom:1px solid rgba(255,255,255,.45)}"
        ".rgt th.l,.rgt td.l{text-align:left}"
        ".rgt td{padding:8px 9px;text-align:right;color:#1f2933;background:#fff;border-bottom:1px solid #eceff1;white-space:nowrap}"
        ".rgt tr.b:nth-child(even) td{background:#fbf3f1}"
        ".rgt tr.b:hover td{background:#fff3cd}"
        ".rgt td.unit{font-weight:700;text-align:left}"
        ".rgt .chip{display:inline-block;padding:2px 10px;border-radius:999px;color:#fff;font-weight:600;font-size:.78rem}"
        ".rgt td.tunai{color:#1e8449;font-weight:600}.rgt td.kredit{color:#b9770e;font-weight:600}"
        ".rgt td.sk{border-left:2px solid #e4572e}"
        ".rgt td.tua{background:#fdecea!important;color:#b71c1c;font-weight:700}"
        ".rgt td.nol{color:#b0bec5;font-weight:400;background:inherit!important}"
        ".rgt tr.tot td{background:#2c3e50!important;color:#fff;font-weight:700;border-bottom:none}"
        ".rgt tr.tot td.tua{background:#b71c1c!important;color:#fff}"
        ".rgt tr.tot td.tunai,.rgt tr.tot td.kredit{color:#fff}</style>")
    h = ['<div class="rgt"><table><thead>',
         '<tr><th class="l" rowspan="2">Unit</th><th class="l" rowspan="2">Produk</th><th rowspan="2">Saldo awal</th>'
         '<th class="c" colspan="3">Penjualan</th><th rowspan="2">Pembayaran</th><th rowspan="2">Saldo akhir</th>'
         '<th rowspan="2">0–90 hari</th><th rowspan="2">91–180 hari</th><th rowspan="2">181–365 hari</th>'
         '<th class="c" colspan="4">Piutang &gt; 365 hari (menurut tahun kwitansi)</th></tr>',
         f'<tr><th>Tunai</th><th>Kredit</th><th>Volume (ton)</th><th>{thn - 1}</th><th>{thn - 2}</th><th>{thn - 3}</th><th>&lt; {thn - 3}</th></tr>',
         "</thead><tbody>"]

    def sel(v, kls="", rp=True):
        nol = " nol" if not v else ""
        return f'<td class="{kls}{nol}">{jt(v) if rp else n(v)}</td>'

    def baris_html(d_, awal_html):
        r_ = awal_html
        r_ += sel(d_["awal"]) + sel(d_["tunai"], "tunai sk") + sel(d_["kredit"], "kredit") + sel(d_["kg"] / 1000, "", False)
        r_ += sel(d_["bayar"], "sk") + sel(d_["akhir"], "sk")
        r_ += sel(d_["b1"], "sk") + sel(d_["b2"]) + sel(d_["b3"])
        r_ += sel(d_["t1"], "sk tua") + sel(d_["t2"], "tua") + sel(d_["t3"], "tua") + sel(d_["t4"], "tua")
        return r_ + "</tr>"

    for d_ in rg:
        wr = warna_unit.get(d_["unit"], "#546e7a")
        h.append(baris_html(d_, f'<tr class="b"><td class="unit"><span class="chip" style="background:{wr}">{NAMA_UNIT.get(d_["unit"], d_["unit"])}</span></td>'
                                f'<td class="l">{NAMA_PRODUK.get(d_["produk"], d_["produk"])}</td>'))
    h.append(baris_html(tot, '<tr class="tot"><td class="unit">TOTAL</td><td class="l"></td>'))
    h.append("</tbody></table></div>")
    return gaya + "".join(h)


@st.cache_data(ttl=300, show_spinner=False, max_entries=8)
def tanggal_data_terakhir(unit, produk):
    """Tanggal terbaru tiap sumber data impor: (surat jalan, kwitansi, pembayaran); None bila belum ada."""
    if sambung_sj() is None:
        return None
    def maks(nilai):
        t_ = pd.to_datetime(pd.Series(list(nilai)).astype(str).str[:10], errors="coerce")
        return t_.max().date() if len(t_) and pd.notna(t_.max()) else None
    return (maks(muat_sj()["tgl_do"]), maks(muat_pen("Kwitansi")["tgl_kwt"]), maks(muat_pen("Pembayaran")["tgl_rk"]))


_galat_hdr = []
try:
    piutang_hdr = piutang_beranda_data(unit_aktif(), produk_aktif(), pengguna["peran"] == "admin", tuple(sorted(set(df["nama_customer"].map(kunci_nama)))), hari_ini())
except Exception as e_:
    piutang_hdr = None
    _galat_hdr.append(f"piutang: {type(e_).__name__}: {e_}")
try:
    dasar_hdr = rekap_penjualan_data(unit_aktif(), produk_aktif(), pengguna["peran"] == "admin", tuple(sorted(set(df["nama_customer"].map(kunci_nama)))))
except Exception as e_:
    dasar_hdr = []
    _galat_hdr.append(f"penjualan: {type(e_).__name__}: {e_}")
try:
    tgl_data_hdr = tanggal_data_terakhir(unit_aktif(), produk_aktif())
except Exception:
    tgl_data_hdr = None

# ---------------- Keluhan & buku kontak PIC (dipakai di halaman detail pelanggan dan tab Keluhan) ----------------
def _norm_teks(x):
    return " ".join(str(x).split()).lower()


def _opsi_pj(awal=""):
    """(peta {username: marketing}, daftar penanggung jawab yang boleh dipilih akun ini)."""
    peta = muat_user_aktif()
    opsi = (sorted(peta) if pengguna["peran"] == "admin" else []) or [pengguna["username"]]
    if awal and awal not in opsi:
        opsi.append(awal)
    return peta, opsi


def _idx(daftar, nilai, bawaan=0):
    return daftar.index(nilai) if nilai in daftar else bawaan


def kontak_berlaku(kunci_c, sites):
    """Kontak (semua status) yang tampil di customer ini: dicatat di sini, atau menangani grup / beberapa customer
    yang mencakup customer ini. sites = baris Pelanggan (jobsite) customer ini."""
    kt = muat_kontak()
    grup_c = {str(g).strip() for g in sites["kd_group"] if str(g).strip()}
    mask = pd.Series([berlaku(k, kunci_c, grup_c) for _, k in kt.iterrows()], index=kt.index, dtype=bool)
    return kt[mask]


def pilih_cakupan(kunci_w, nama_c, sites, awal=SATU, kd_awal="", lain_awal=()):
    """Pilihan 'PIC ini menangani': satu customer / beberapa customer / semua customer di satu grup.
    Dipakai di luar st.form supaya isian lanjutannya langsung muncul. Mengembalikan (cakupan, kd_group, list customer lain)."""
    grup_opsi = sorted({str(g).strip() for g in sites["kd_group"] if str(g).strip()})
    cak = st.radio("PIC ini menangani", CAKUPAN, index=_idx(CAKUPAN, awal), key=f"cak_{kunci_w}",
                   captions=["Hanya customer ini", "Customer ini dan beberapa customer lain yang Anda pilih",
                             "Semua customer yang ada dalam grup yang sama"])
    kd, lain = "", []
    if cak == BEBERAPA:
        unik = {}
        for n in df["nama_customer"]:
            if kunci_nama(n) != kunci_nama(nama_c):
                unik.setdefault(kunci_nama(n), n)
        semua = sorted(unik.values())
        awal_k = {kunci_nama(x) for x in lain_awal}
        lain = st.multiselect("Customer lain yang ditangani", semua, default=[n for n in semua if kunci_nama(n) in awal_k],
                              placeholder="Ketik untuk mencari customer", key=f"lain_{kunci_w}")
    elif cak == GRUP:
        if kd_awal and kd_awal not in grup_opsi:
            grup_opsi.append(kd_awal)
        if not grup_opsi:
            st.warning("Customer ini belum punya kode grup, jadi pilihan grup belum bisa dipakai.")
        else:
            if len(grup_opsi) == 1:
                kd = grup_opsi[0]
            else:
                kd = st.selectbox("Grup yang ditangani", grup_opsi, index=_idx(grup_opsi, kd_awal),
                                  key=f"grup_{kunci_w}")
            n = df[df["kd_group"].astype(str).str.strip() == kd]["nama_customer"].map(kunci_nama).nunique()
            st.caption(f"Kontak ini akan tampil di semua customer pada grup {kd} ({n} customer).")
    return cak, kd, lain


def baca_isi(data, nama, jenis, ai, model_ai, mode, daftar):
    """Baca satu dokumen. Mode 'otomatis' (bawaan): Claude bila tersedia, jika gagal memakai pembacaan lokal tanpa AI.
    Mode 'claude': hanya Claude. Mode 'lokal': hanya pembacaan lokal (gratis, tanpa batas pemakaian).
    Hasil memuat '_sumber' dan '_catatan'."""
    catatan = ""
    if mode in ("claude", "otomatis") and ai is not None and not st.session_state.get("dok_ai_mati"):
        try:
            h = baca_isi_dokumen(ai, data, nama, jenis, model_ai)
            h["_sumber"] = "claude"
            if jenis in JENIS_DOKUMEN and not h.get("jenis"):
                h["jenis"] = jenis
            return h
        except Exception as e:
            if mode == "claude":
                raise
            galat = str(e)
            if any(k in galat.lower() for k in ("credit balance", "authentication", "x-api-key", "permission")):
                st.session_state["dok_ai_mati"] = True  # jangan dicoba lagi pada sesi ini
            catatan = f"Pembacaan AI tidak tersedia ({galat[:90]}), jadi dipakai pembacaan lokal."
    h = baca_lokal_isi(data, nama, jenis, daftar)
    h["_sumber"] = "lokal"
    h["_catatan"] = " ".join(x for x in (catatan, h.get("_catatan", "")) if x)
    return h


def baca_banyak(files, jenis, ai, model_ai, mode, daftar):
    """files = [(nama, isi)]. Satu file: dibaca biasa. Beberapa file (hanya Bukti Pembayaran): tiap file dibaca
    sendiri-sendiri, lalu digabung menjadi satu isian: tanggal terlama, nilai dan biaya admin dijumlahkan, data yang
    berbeda-beda dirinci di keterangan. File yang tidak terbaca dicatat di '_gagal' dan tidak ikut dijumlahkan."""
    if len(files) == 1:
        nama, isi = files[0]
        h = baca_isi(isi, nama, jenis, ai, model_ai, mode, daftar)
        if h.get("jenis") == BUKTI:
            m = gabung_bukti([h])
            m.update({k: v for k, v in h.items() if k.startswith("_")})
            return m
        return h
    hasil, gagal, sumber, teks = [], [], set(), []
    for nama, isi in files:
        try:
            h = baca_isi(isi, nama, BUKTI, ai, model_ai, mode, daftar)
        except Exception as e:
            gagal.append(f"{nama} ({str(e)[:80]})")
            continue
        if bukti_kosong(h):
            gagal.append(f"{nama} (tidak ada data yang bisa dikenali, mungkin tulisan tangan atau foto kurang jelas)")
            continue
        hasil.append(h)
        sumber.add(h.get("_sumber", ""))
        if h.get("_teks"):
            teks.append(f"=== {nama} ===\n{h['_teks']}")
    if not hasil:
        raise ValueError("Tidak satu pun file bisa dibaca otomatis: " + "; ".join(gagal))
    m = gabung_bukti(hasil)
    m["_sumber"] = next(iter(sumber)) if len(sumber) == 1 else "campuran"
    m["_metode"] = ", ".join(sorted({h["_metode"] for h in hasil if h.get("_metode")}))
    m["_catatan"] = " ".join(h["_catatan"] for h in hasil if h.get("_catatan"))[:300]
    m["_gagal"] = gagal
    m["_teks"] = "\n\n".join(teks)[:6000]
    return m


def ambil_hasil(files, tok, jenis, ai, model_ai, mode, daftar, spinner):
    """Hasil baca untuk satu kelompok file; dibaca sekali per sesi lalu disimpan (kegagalan juga disimpan)."""
    cache = st.session_state.setdefault("dok_baca", {})
    if tok not in cache and (mode != "claude" or ai is not None):
        with st.spinner(spinner):
            try:
                cache[tok] = baca_banyak(files, jenis, ai, model_ai, mode, daftar)
            except Exception as e:
                cache[tok] = {"_error": str(e)[:300]}
    return cache.get(tok, {}), cache


def tampil_status_baca(hasil):
    if hasil.get("_error"):
        st.warning(f"Dokumen belum bisa dibaca otomatis ({hasil['_error']}). Isi manual di bawah.")
    elif hasil:
        if hasil.get("_sumber") == "claude":
            st.success("Dibaca dengan AI (Claude). Periksa dan koreksi isian di bawah sebelum menyimpan.")
        else:
            st.success(f"Dibaca secara lokal ({hasil.get('_metode') or 'tanpa AI'}). Hasilnya perkiraan: "
                       "periksa teliti nomor dokumen, tanggal, dan nilai sebelum menyimpan.")
        if hasil.get("_gagal"):
            st.warning("Belum terbaca: " + "; ".join(hasil["_gagal"]) +
                       ". Nilai dan biaya dari file itu belum ikut dijumlahkan, tambahkan manual di bawah.")
        if hasil.get("_catatan"):
            st.caption(hasil["_catatan"])
        if hasil.get("jenis") == "PO":
            kosong = [n for n, k in (("nilai", "nilai"), ("kuantitas", "kuantitas")) if not hasil.get(k)]
            if kosong:
                st.info("PO ini belum terbaca " + " dan ".join(kosong) + ". Buka 'Lihat teks yang terbaca dari dokumen' untuk "
                        "melihat apa yang terbaca, isi manual di bawah, atau gunakan pembacaan Claude (lebih tahan terhadap "
                        "format PO yang berbeda-beda).")
        if hasil.get("_teks"):
            with st.expander("Lihat teks yang terbaca dari dokumen"):
                st.text(hasil["_teks"][:3000])


def form_bukti(hasil, tk, label_no, tampil_ref=True, dengan_tanggal=False):
    """Isian Bukti Pembayaran (dipakai untuk unggah bukti sendiri dan bukti yang dilampirkan pada PO).
    Nomor dokumen / ID transaksi boleh kosong. Mengembalikan dict isian."""
    h = {}
    if dengan_tanggal:
        tgl_aw = date.fromisoformat(hasil["tanggal_dokumen"]) if hasil.get("tanggal_dokumen") else hari_ini()
        h["tgl"] = st.date_input("Tanggal bukti pembayaran", value=tgl_aw, key=f"bk_t_{tk}")
    h["no"] = st.text_input(label_no, value=hasil.get("no_dokumen", ""), key=f"bk_n_{tk}")
    d1, d2 = st.columns(2)
    h["nilai"] = d1.number_input("Nilai (Rp), nominal yang dikirim tanpa biaya admin", min_value=0,
                                 value=int(hasil.get("nilai") or 0), step=1000, format="%d", key=f"bk_v_{tk}")
    h["ref"] = d2.text_input("Nomor referensi (PO / faktur yang dibayar)", value=hasil.get("no_referensi", ""),
                             key=f"bk_r_{tk}") if tampil_ref else ""
    e1, e2 = st.columns(2)
    h["bank"] = e1.text_input("Bank tujuan", value=hasil.get("bank_tujuan", ""), key=f"bk_bk_{tk}")
    h["rek"] = e2.text_input("No. rekening tujuan", value=hasil.get("no_rekening_tujuan", ""), key=f"bk_rt_{tk}")
    f1, f2 = st.columns(2)
    h["biaya"] = f1.number_input("Biaya admin (Rp), biarkan 0 bila tidak ada", min_value=0,
                                 value=int(hasil.get("biaya_admin") or 0), step=500, format="%d", key=f"bk_ba_{tk}")
    h["jtrx"] = f2.text_input("Jenis transaksi", value=hasil.get("jenis_transaksi", ""), key=f"bk_jt_{tk}")
    h["sumber"] = st.text_input("Rekening sumber (nomor dan nama pemilik)", value=hasil.get("rekening_sumber", ""),
                                key=f"bk_rs_{tk}")
    h["ket"] = st.text_area("Keterangan (berita transfer; untuk beberapa bukti: rincian tiap transfer)",
                            value=hasil.get("keterangan", ""), height=120, key=f"bk_k_{tk}")
    return h


def batalkan_unggahan(sesi, tersimpan):
    for b_ in tersimpan:
        try:
            drive_io.buang_file(sesi, b_["drive_file_id"])
        except Exception:
            pass


def simpan_ke_drive(sesi, files, jenis, tanggal_iso, no_dok, customer):
    """Unggah semua file ke folder <utama>/<jenis>/<customer>. Bila ada yang gagal, yang sudah terunggah dibatalkan."""
    folder_utama = drive_io.id_folder(_rahasia("drive_folder_id"))
    tersimpan, folder = [], ""
    try:
        for i, (nama_b, isi_b) in enumerate(files, 1):
            nm_i = nama_file_dokumen(jenis, tanggal_iso, no_dok, customer, nama_b.rsplit(".", 1)[-1], i, len(files))
            hd = drive_io.simpan_dokumen(sesi, folder_utama, jalur_folder(jenis, customer), nm_i,
                                         drive_io.mime_dari_nama(nm_i), isi_b, cache_folder_drive())
            tersimpan.append({"nama_file": nm_i, "ukuran_kb": max(1, len(isi_b) // 1024), "sha256": sha256_hex(isi_b),
                              "drive_file_id": hd["id"], "drive_url": hd["url"]})
            folder = hd["folder"]
    except Exception:
        batalkan_unggahan(sesi, tersimpan)
        raise
    return tersimpan, folder


def galat_lampiran(files, sudah=0, untuk="interaksi"):
    """Pesan kesalahan untuk file lampiran (kosong = semua sah): PDF/JPG/PNG, maks. 3 MB dan 5 halaman per file."""
    galat = []
    if sudah + len(files) > MAKS_LAMPIRAN:
        galat.append(f"Maksimal {MAKS_LAMPIRAN} lampiran per {untuk}" + (f" (sudah ada {sudah})." if sudah else "."))
    for nama_b, isi_b in files:
        try:
            periksa_berkas(nama_b, isi_b)
        except ValueError as e:
            galat.append(f"{nama_b}: {e}")
    shas_ = [sha256_hex(isi) for _, isi in files]
    if len(set(shas_)) < len(shas_):
        galat.append("Ada file yang sama terunggah dua kali. Hapus salah satunya.")
    return galat


def unggah_lampiran(files, tanggal_iso, jenis, customer, sudah=0, kategori="Interaksi"):
    """Unggah lampiran ke <folder utama>/<kategori>/<customer> (kategori: Interaksi atau Tugas). Bila ada yang gagal, yang sudah terunggah dibuang."""
    sesi = sesi_drive()
    folder_utama = drive_io.id_folder(_rahasia("drive_folder_id"))
    tersimpan = []
    try:
        for i, (nama_b, isi_b) in enumerate(files, 1):
            nm_i = nama_file_dokumen(kategori, tanggal_iso, jenis, customer, nama_b.rsplit(".", 1)[-1],
                                     sudah + i, sudah + len(files))
            hd = drive_io.simpan_dokumen(sesi, folder_utama, jalur_folder(kategori, customer), nm_i,
                                         drive_io.mime_dari_nama(nm_i), isi_b, cache_folder_drive())
            tersimpan.append({"nama_file": nm_i, "ukuran_kb": max(1, len(isi_b) // 1024), "sha256": sha256_hex(isi_b),
                              "drive_file_id": hd["id"], "drive_url": hd["url"]})
    except Exception:
        batalkan_unggahan(sesi, tersimpan)
        raise
    return tersimpan


def catat_dokumen(ws, dasar, tersimpan, folder):
    rec = {**dasar, "nama_file": tersimpan[0]["nama_file"], "ukuran_kb": sum(b_["ukuran_kb"] for b_ in tersimpan),
           "sha256": tersimpan[0]["sha256"], "folder": folder, "drive_file_id": tersimpan[0]["drive_file_id"],
           "drive_url": tersimpan[0]["drive_url"], "diunggah_oleh": pengguna["username"],
           "berkas": json.dumps(tersimpan, ensure_ascii=False)}
    return tambah_dokumen(ws, rec)


def tombol_unduh_dokumen(d, kp):
    """Unduh lewat aplikasi (tanpa perlu akses Google Drive): ambil dulu, lalu tombol unduh muncul.
    Dokumen yang terdiri dari beberapa file menampilkan satu tombol per file."""
    berkas = daftar_berkas(d)
    for i, b in enumerate(berkas):
        kk = f"dl_{kp}_{d['id']}_{i}"
        isi = st.session_state.get(kk)
        nama_b = b.get("nama_file") or f"file {i + 1}"
        if len(berkas) > 1:
            st.caption(nama_b)
        if isi is None:
            if st.button("Ambil file" if len(berkas) == 1 else f"Ambil file {i + 1}", key=f"{kk}_b"):
                try:
                    with st.spinner("Mengambil dari Google Drive..."):
                        st.session_state[kk] = drive_io.unduh_file(sesi_drive(), b["drive_file_id"])
                except Exception as e:
                    st.error(str(e))
                else:
                    st.rerun()
        else:
            st.download_button("⬇ Unduh" if len(berkas) == 1 else f"⬇ Unduh file {i + 1}", isi, file_name=nama_b,
                               mime=drive_io.mime_dari_nama(nama_b), key=f"{kk}_d")


def ringkas_dokumen(d):
    teks = (f"{d['tanggal_dokumen']} · {d['nama_customer']}"
            + (f" · {rp(d['nilai'])}" if str(d["nilai"]).isdigit() else "")
            + (f" · ref. {d['no_referensi']}" if d["no_referensi"] else "")
            + (f" · PJ {d['penanggung_jawab']}" if d.get("penanggung_jawab") else ""))
    if d["jenis"] == "PO":
        teks += f" · {d['jenis_aspal']}" if d["jenis_aspal"] else ""
        teks += (f" · {fmt_kuantitas(d['kuantitas'], d['satuan'])}" if fmt_kuantitas(d["kuantitas"], d["satuan"]) else "")
        teks += f" · {d['cara_bayar']}" if d["cara_bayar"] else ""
    if d["jenis"] == BUKTI and (d["bank_tujuan"] or d["no_rekening_tujuan"]):
        teks += f" · ke {d['bank_tujuan']} {d['no_rekening_tujuan']}".rstrip()
    return teks


def rincian_dokumen(d):
    """Baris rincian khusus PO (kuantitas, cara bayar) dan Bukti Pembayaran (bank, rekening, biaya, jenis transaksi)."""
    baris = []
    if d["jenis"] == "PO":
        if d["jenis_aspal"]:
            baris.append(f"Jenis aspal: {d['jenis_aspal']}")
        if fmt_kuantitas(d["kuantitas"], d["satuan"]):
            baris.append(f"Kuantitas: {fmt_kuantitas(d['kuantitas'], d['satuan'])}")
        if fmt_angka_id(d["harga_per_kg"]):
            baris.append(f"Harga per kg: Rp{fmt_angka_id(d['harga_per_kg'])}")
        if d["cara_bayar"]:
            baris.append(f"Cara pembayaran: {'CBD (Cash Before Delivery)' if d['cara_bayar'] == 'CBD' else d['cara_bayar']}")
    for label, kunci in (("Bank tujuan", "bank_tujuan"), ("No. rekening tujuan", "no_rekening_tujuan"),
                         ("Rekening sumber", "rekening_sumber"), ("Jenis transaksi", "jenis_transaksi")):
        if d[kunci]:
            baris.append(f"{label}: {d[kunci]}")
    if str(d["biaya_admin"]).isdigit():
        baris.append(f"Biaya admin: {rp(d['biaya_admin'])}")
    return baris


def bagian_dokumen(kunci_c, kp):
    """Dokumen satu customer di halaman detail (tertutup, dengan jumlahnya)."""
    if sambung_dokumen() is None:
        return
    dk = muat_dokumen()
    dk = dk[dk["kunci"] == kunci_c]
    if dk.empty:
        st.caption("Dokumen: belum ada. Unggah lewat tab Dokumen.")
        return
    with st.expander(f"Dokumen ({len(dk)})"):
        for _, d in dk.head(30).iterrows():
            c1, c2 = st.columns([4, 2])
            c1.markdown(f"**{d['jenis']}** · {d['no_dokumen']}")
            c1.caption(ringkas_dokumen(d))
            with c2:
                tombol_unduh_dokumen(d, kp)
        if len(dk) > 30:
            st.caption(f"Menampilkan 30 terbaru dari {len(dk)}. Lihat semuanya di tab Dokumen.")


def panel_ubah_dokumen(d, sesi, ws, nama_opsi, unik_c):
    """Ubah isian dokumen yang sudah tersimpan. Bila customer / tanggal / nomor berubah, nama dan folder file di
    Google Drive ikut disesuaikan. Jenis dokumen tidak bisa diubah."""
    jenis, id_d = d["jenis"], d["id"]
    st.caption(f"Jenis ({jenis}) tidak bisa diubah; bila salah jenis, hapus lalu unggah ulang. Mengubah customer, "
               "tanggal, atau nomor juga menyesuaikan nama dan folder file di Google Drive.")
    kc = kunci_nama(d["nama_customer"])
    sekarang_c = unik_c.get(kc, d["nama_customer"])
    opsi = nama_opsi if sekarang_c in nama_opsi else [sekarang_c] + list(nama_opsi)
    try:
        tgl_aw = date.fromisoformat(d["tanggal_dokumen"])
    except ValueError:
        tgl_aw = hari_ini()
    with st.form(f"dok_ubah_{id_d}"):
        cust = st.selectbox("Nama customer", opsi, index=_idx(opsi, sekarang_c), accept_new_options=pengguna["peran"] == "admin",
                            key=f"ub_c_{id_d}")
        u1, u2 = st.columns(2)
        no = u1.text_input("Nomor dokumen" + (" (boleh kosong)" if jenis == BUKTI else ""), value=d["no_dokumen"] if d["no_dokumen"] != "-" else "",
                           key=f"ub_n_{id_d}")
        tgl = u2.date_input("Tanggal dokumen", value=tgl_aw, key=f"ub_t_{id_d}")
        v1, v2 = st.columns(2)
        nilai = v1.number_input("Total nilai PO (Rp)" if jenis == "PO" else "Nilai (Rp)", min_value=0, value=int(d["nilai"]) if str(d["nilai"]).isdigit() else 0,
                                step=1000, format="%d", key=f"ub_v_{id_d}")
        ref = v2.text_input("Nomor referensi", value=d["no_referensi"], key=f"ub_r_{id_d}")
        kuantitas_t = satuan = cara = bank = rek = jtrx = sumber = jenis_aspal = harga_t = ""
        biaya = 0
        if jenis == "PO":
            q1, q2, q3 = st.columns([2, 1, 2])
            kuantitas_t = q1.text_input("Kuantitas / tonase (contoh 36.000 atau 12,5)", value=fmt_angka_id(d["kuantitas"]),
                                        key=f"ub_q_{id_d}")
            ops = list(dict.fromkeys(OPSI_SATUAN + ([d["satuan"]] if d["satuan"] else [])))
            satuan = q2.selectbox("Satuan", ops, index=_idx(ops, d["satuan"], None), accept_new_options=True,
                                  placeholder="ton, kg, m3, ...", key=f"ub_s_{id_d}") or ""
            cara = q3.selectbox("Cara pembayaran", CARA_BAYAR_DOK, index=_idx(CARA_BAYAR_DOK, d["cara_bayar"], None),
                                format_func=lambda c: "CBD (Cash Before Delivery)" if c == "CBD" else c,
                                placeholder="Pilih cara pembayaran", key=f"ub_cb_{id_d}") or ""
            harga_t = st.text_input("Harga per kg (Rp, contoh 17.500 atau 17.250,5)", value=fmt_angka_id(d["harga_per_kg"]),
                                    key=f"ub_h_{id_d}")
            opsi_a = list(dict.fromkeys(OPSI_ASPAL + ([d["jenis_aspal"]] if d["jenis_aspal"] else [])))
            jenis_aspal = st.selectbox("Jenis aspal", opsi_a, index=_idx(opsi_a, d["jenis_aspal"], None),
                                       accept_new_options=True, placeholder="Ketik atau pilih jenis aspal",
                                       key=f"ub_ja_{id_d}") or ""
        if jenis == BUKTI:
            e1, e2 = st.columns(2)
            bank = e1.text_input("Bank tujuan", value=d["bank_tujuan"], key=f"ub_bk_{id_d}")
            rek = e2.text_input("No. rekening tujuan", value=d["no_rekening_tujuan"], key=f"ub_rt_{id_d}")
            f1, f2 = st.columns(2)
            biaya = f1.number_input("Biaya admin (Rp)", min_value=0, value=int(d["biaya_admin"]) if str(d["biaya_admin"]).isdigit() else 0,
                                    step=500, format="%d", key=f"ub_ba_{id_d}")
            jtrx = f2.text_input("Jenis transaksi", value=d["jenis_transaksi"], key=f"ub_jt_{id_d}")
            sumber = st.text_input("Rekening sumber", value=d["rekening_sumber"], key=f"ub_rs_{id_d}")
        _, opsi_pj_u = _opsi_pj(d.get("penanggung_jawab", ""))
        pj_u = st.selectbox("Penanggung jawab", [""] + opsi_pj_u, index=_idx([""] + opsi_pj_u, d.get("penanggung_jawab", "")),
                            key=f"ub_pj_{id_d}")
        ket = st.text_area("Keterangan", value=d["keterangan"], height=120, key=f"ub_k_{id_d}")
        simpan = st.form_submit_button("Simpan perubahan dokumen", type="primary")
    if not simpan:
        return
    cust_final = (unik_c.get(kunci_nama(cust)) or " ".join(str(cust).split())) if cust else ""
    kuantitas = ""
    if kuantitas_t.strip():
        q_ = parse_kuantitas(kuantitas_t)
        if q_ is None:
            st.error("Kuantitas tidak terbaca sebagai angka. Contoh: 36.000 atau 12,5.")
            return
        kuantitas = q_
    harga = ""
    if harga_t.strip():
        harga = parse_kuantitas(harga_t)
        if harga is None:
            st.error("Harga per kg tidak terbaca sebagai angka. Contoh: 17.500 atau 17.250,5.")
            return
    isi = {"nama_customer": cust_final, "no_dokumen": no, "tanggal_dokumen": tgl.isoformat(),
           "nilai": int(nilai) if nilai else "", "no_referensi": ref, "keterangan": ket, "kuantitas": kuantitas,
           "satuan": satuan, "cara_bayar": cara, "jenis_aspal": jenis_aspal, "harga_per_kg": harga, "bank_tujuan": bank, "no_rekening_tujuan": rek,
           "biaya_admin": int(biaya) if biaya else "", "rekening_sumber": sumber, "jenis_transaksi": jtrx,
           "penanggung_jawab": pj_u}
    try:
        bersih = cek_isian({**isi, "jenis": jenis})  # periksa dulu sebelum menyentuh Google Drive
    except ValueError as e:
        st.error(str(e))
        return
    berkas = daftar_berkas(d)
    folder_baru = "/".join(jalur_folder(jenis, bersih["nama_customer"]))
    pindah = folder_baru != d["folder"]
    gagal, baru, fid_folder = [], [], None
    if sesi is not None and berkas:
        if pindah:
            induk = drive_io.id_folder(_rahasia("drive_folder_id"))
            try:
                for bagian in jalur_folder(jenis, bersih["nama_customer"]):
                    induk = drive_io.cari_atau_buat_folder(sesi, bagian, induk, cache_folder_drive())
                fid_folder = induk
            except Exception as e:
                gagal.append(f"folder baru ({str(e)[:60]})")
        for i, b_ in enumerate(berkas, 1):
            nm = nama_file_dokumen(jenis, bersih["tanggal_dokumen"], bersih["no_dokumen"], bersih["nama_customer"],
                                   str(b_.get("nama_file", "")).rsplit(".", 1)[-1], i, len(berkas))
            ganti, b2 = nm != b_.get("nama_file"), dict(b_)
            if ganti or (pindah and fid_folder):
                try:
                    drive_io.ubah_file(sesi, b_["drive_file_id"], nama=nm if ganti else None,
                                       folder_baru_id=fid_folder if pindah else None)
                    b2["nama_file"] = nm
                except Exception as e:
                    gagal.append(f"{b_.get('nama_file')} ({str(e)[:60]})")
            baru.append(b2)
    else:
        baru = berkas
    teknis = {"folder": folder_baru if (not pindah or (fid_folder and not gagal) or not berkas or sesi is None) else d["folder"]}
    if baru:
        teknis.update({"nama_file": baru[0]["nama_file"], "berkas": json.dumps(baru, ensure_ascii=False)})
    try:
        ubah_dokumen(ws, id_d, jenis, {**isi, **teknis}, pengguna["username"])
    except Exception as e:
        st.error(f"Gagal menyimpan perubahan: {e}")
        return
    muat_dokumen.clear()
    pesan = "Dokumen diperbarui."
    if sesi is None and (pindah or berkas):
        pesan += " Google Drive belum siap, jadi nama dan folder file di Drive belum disesuaikan."
    if gagal:
        pesan += " Sebagian file di Drive belum bisa disesuaikan: " + "; ".join(gagal) + "."
    st.session_state["pesan"] = pesan
    st.rerun()


def panel_hapus_dokumen(d, sesi, ws):
    """Hapus dokumen: file di Drive dipindah ke tempat sampah (bisa dipulihkan dari Drive), baris di Sheet ditandai
    terhapus sehingga tidak tampil lagi di aplikasi."""
    jumlah = len(daftar_berkas(d))
    st.warning(f"Menghapus {d['jenis']} {d['no_dokumen']} ({d['nama_customer']}). {jumlah} file di Google Drive dipindah ke "
               "tempat sampah Drive dan dokumen ini hilang dari daftar. Dokumen lain yang terkait (misalnya bukti "
               "pembayaran milik PO ini) tidak ikut terhapus.")
    yakin = st.checkbox("Saya yakin ingin menghapus dokumen ini", key=f"hp_y_{d['id']}")
    if st.button("Hapus dokumen", disabled=not yakin, key=f"hp_b_{d['id']}"):
        gagal = []
        if sesi is not None:
            for b_ in daftar_berkas(d):
                try:
                    drive_io.buang_file(sesi, b_["drive_file_id"])
                except Exception as e:
                    gagal.append(f"{b_.get('nama_file')} ({str(e)[:60]})")
        try:
            hapus_dokumen(ws, d["id"], pengguna["username"])
        except Exception as e:
            st.error(f"Gagal menghapus: {e}")
            return
        muat_dokumen.clear()
        for k_ in [k for k in st.session_state if str(k).startswith(f"dl_tab_{d['id']}_")]:
            del st.session_state[k_]
        pesan = f"Dokumen {d['jenis']} {d['no_dokumen']} dihapus."
        if sesi is None and jumlah:
            pesan += " Google Drive belum siap, jadi file di Drive tidak dipindah ke tempat sampah."
        if gagal:
            pesan += " File yang belum bisa dibuang dari Drive: " + "; ".join(gagal) + "."
        st.session_state["pesan"] = pesan
        st.rerun()


OPSI_SATUAN = ["ton", "kg", "m3", "liter", "batang", "sak", "unit", "pcs"]
OPSI_ASPAL = ["Aspal curah Pen 60/70", "Aspal drum Pen 60/70", "Aspal curah Pen 80/100", "Aspal Pen 40/50",
              "Aspal emulsi", "Aspal modifikasi (PMB)"]


def pilih_staf_wa(kp):
    """(nomor 62xxx, nama staf). Pilih NAMA staf penerima; nomornya diambil dari daftar staf (akun pengguna yang punya
    nomor WhatsApp, atau staf yang ditambahkan admin di sidebar). Pilihan terakhir diingat selama sesi."""
    staf = muat_staf_wa()
    if not staf:
        st.caption("Belum ada staf penerima WhatsApp. Admin dapat menambahkannya di sidebar (Staf penerima WhatsApp), atau staf "
                   "mengisi nomor WhatsApp di akunnya.")
        return "", ""
    nama = [x["nama"] for x in staf]
    terakhir = st.session_state.get("wa_staf_terakhir")
    pilih = st.selectbox("Kirim WhatsApp ke staf", nama, index=nama.index(terakhir) if terakhir in nama else 0,
                         key=f"wa_staf_{kp}")
    st.session_state["wa_staf_terakhir"] = pilih
    nomor = staf[nama.index(pilih)]["no_wa"]
    st.caption(f"Nomor tujuan: {samarkan(nomor)}")
    return nomor, pilih


def bagikan_berkas(sesi, ws, id_d, berkas, peringatan):
    """Buat file bisa dibuka lewat link (perlu agar WhatsApp / Fonnte bisa mengambilnya). True bila semua berhasil."""
    ok = True
    for b_ in berkas:
        try:
            drive_io.bagikan_tautan(sesi, b_["drive_file_id"])
        except Exception as e:
            ok = False
            peringatan.append(f"{b_.get('nama_file')}: {str(e)[:90]}")
    if ok and id_d:
        try:
            set_tautan_publik(ws, id_d, True)
        except Exception:
            pass
    return ok


def kirim_dokumen_wa(sesi, ws, po, bukti, nomor, nama_staf, ref_po=""):
    """Kirim PO dan bukti pembayaran ke staf yang dipilih. Dengan fonnte_token: dikirim otomatis, tiap file sebagai
    lampiran WhatsApp beserta keterangannya (PO: customer, no. PO, tanggal, qty, harga per satuan, total nilai, jenis
    aspal; bukti: customer, tanggal bayar, nilai bayar, no. PO). Tanpa token, atau bila ada yang gagal, pesan cadangan
    (satu teks berisi keterangan dan tautan) disiapkan untuk dikirim manual.
    po = (id, info, berkas) atau None; bukti = [(id, info, berkas)]."""
    token = _rahasia("fonnte_token")
    peringatan = []
    for id_d, _, berkas in ([po] if po else []) + list(bukti):
        bagikan_berkas(sesi, ws, id_d, berkas, peringatan)
    po_info = {**po[1], "links": [b_["drive_url"] for b_ in po[2] if b_.get("drive_url")]} if po else None
    bukti_info = [{**b[1], "links": [b_["drive_url"] for b_ in b[2] if b_.get("drive_url")]} for b in bukti]
    pesan = susun_pesan_spk(po_info, bukti_info, pengguna["nama"] or pengguna["username"], ref_po)
    hasil = {"penerima": nama_staf, "otomatis": bool(token), "url": link_wa(nomor, pesan), "pesan": pesan,
             "peringatan": peringatan, "terkirim": [], "gagal": []}
    muat_dokumen.clear()
    if not token:
        return hasil
    antrean = []  # (label, keterangan, berkas, id dokumen)
    if po:
        for i, b_ in enumerate(po[2], 1):
            antrean.append(("PO", keterangan_po(po[1]) if i == 1 else f"*PO* ({i} dari {len(po[2])})", b_, po[0]))
    no_po = po[1]["no_dokumen"] if po else ref_po
    for id_b, info_b, berkas_b in bukti:
        for i, b_ in enumerate(berkas_b, 1):
            antrean.append((f"Bukti pembayaran {i}/{len(berkas_b)}", keterangan_bukti(info_b, no_po, i, len(berkas_b)), b_, id_b))
    hasil_id = {}
    for n, (label, ket, b_, id_d) in enumerate(antrean):
        if n:
            time.sleep(2)  # jeda agar urutan pesan di WhatsApp tetap
        nama_f = b_.get("nama_file") or "dokumen"
        ok, info = kirim_fonnte(token, nomor, ket, url=drive_io.url_unduh_langsung(b_["drive_file_id"]), nama_file=nama_f)
        catatan = ""
        if not ok:  # cadangan: kirim keterangan beserta tautan lihat
            ok2, info2 = kirim_fonnte(token, nomor, ket + ("\n" + b_["drive_url"] if b_.get("drive_url") else ""))
            if ok2:
                ok, catatan = True, f" (lampiran gagal: {str(info)[:60]}; dikirim sebagai tautan)"
            else:
                info = f"{str(info)[:60]} / {str(info2)[:60]}"
        (hasil["terkirim"] if ok else hasil["gagal"]).append(f"{label}: {nama_f}" + (catatan if ok else f" ({info})"))
        hasil_id.setdefault(id_d, []).append(ok)
    waktu = sekarang().strftime("%Y-%m-%d %H:%M")
    for id_d, oks in hasil_id.items():
        if all(oks):
            try:
                set_wa_terkirim(ws, id_d, f"{nama_staf} · {waktu}")
            except Exception:
                pass
    muat_dokumen.clear()
    return hasil


def _info_po(d):
    return {k: d[k] for k in ("nama_customer", "no_dokumen", "tanggal_dokumen", "jenis_aspal", "kuantitas", "satuan",
                              "cara_bayar", "nilai", "keterangan", "harga_per_kg")}


def _info_bukti(d):
    return {k: d[k] for k in ("nama_customer", "tanggal_dokumen", "nilai", "bank_tujuan", "no_rekening_tujuan")}


def data_wa_dari_baris(d, dk):
    """Bahan pesan WhatsApp dari dokumen yang sudah tersimpan: PO beserta bukti pembayaran terkaitnya, atau bukti
    pembayaran beserta PO yang dirujuknya. dk = dokumen yang boleh dilihat. -> (po, bukti, ref_po)"""
    lain = dk[(dk["kunci"] == d["kunci"]) & (dk["id"] != d["id"])]
    if d["jenis"] == "PO":
        no = str(d["no_dokumen"]).lower()
        bk = lain[(lain["jenis"] == BUKTI) & (lain["no_referensi"].str.lower() == no)] if no not in ("", "-") else lain.iloc[0:0]
        return ((d["id"], _info_po(d), daftar_berkas(d)),
                [(r_["id"], _info_bukti(r_), daftar_berkas(r_)) for _, r_ in bk.iterrows()], "")
    return None, [(d["id"], _info_bukti(d), daftar_berkas(d))], d["no_referensi"]  # bukti dikirim sendiri; PO hanya disebut nomornya


def blok_wa():
    """Hasil pengiriman WhatsApp setelah dokumen disimpan (atau dikirim ulang dari kartu dokumen)."""
    wa = st.session_state.get("wa_spk")
    if not wa:
        return
    if wa.get("otomatis"):
        if wa.get("terkirim") and not wa.get("gagal"):
            st.success(f"WhatsApp terkirim otomatis ke {wa['penerima']}: " + "; ".join(wa["terkirim"]) + ".")
        elif wa.get("terkirim"):
            st.warning(f"Sebagian terkirim ke {wa['penerima']}: " + "; ".join(wa["terkirim"]) + ". Gagal: " + "; ".join(wa["gagal"]))
        else:
            st.error("Pengiriman WhatsApp otomatis gagal: " + "; ".join(wa.get("gagal", [])))
    else:
        st.info(f"Pengiriman otomatis belum aktif (isi fonnte_token di Secrets), jadi pesan disiapkan untuk dikirim manual ke "
                f"{wa['penerima']}.")
    if not wa.get("otomatis") or wa.get("gagal"):
        st.link_button("📲 Kirim manual lewat WhatsApp", wa["url"], type="primary")
        if len(wa["url"]) > 3500:
            st.caption("Pesannya panjang (banyak file). Bila WhatsApp tidak menampilkannya lengkap, salin isi pesan dari "
                       "'Lihat isi pesan' di bawah dan tempel manual.")
    if wa.get("peringatan"):
        st.warning("Tautan sebagian file belum bisa dibuat terbuka untuk umum, jadi mungkin hanya bisa dibuka akun Google yang "
                   "punya akses: " + "; ".join(wa["peringatan"]))
    with st.expander("Lihat isi pesan"):
        st.text(wa["pesan"])
    if st.button("Selesai, tutup", key="wa_spk_tutup"):
        st.session_state.pop("wa_spk", None)
        st.rerun()


def kartu_keluhan(k):
    warna = {"Tinggi": "red", "Sedang": "orange"}.get(k["prioritas"], "gray")
    u = umur_hari(k["tanggal"])
    st.markdown(f"**{k['judul']}** · :{warna}[{k['prioritas']}] · {k['status']}")
    st.caption(f"{k['kategori']} · sejak {k['tanggal']}" + (f" ({u} hari)" if u is not None else "")
               + f" · PJ: {k['penanggung_jawab'] or '-'}" + (f" · disampaikan oleh {k['nama_pic']}" if k["nama_pic"] else ""))
    if k["uraian"]:
        st.write(k["uraian"])
    if k["perkembangan"]:
        st.caption("Perkembangan:  \n" + k["perkembangan"].replace("\n", "  \n"))
    if k["penyelesaian"]:
        st.write(f"**Penyelesaian:** {k['penyelesaian']}" + (f" (selesai {k['tgl_selesai']})" if k["tgl_selesai"] else ""))


def form_keluhan_baru(nama_c, sites, riwayat, kp):
    """Form keluhan baru untuk satu customer. sites = baris Pelanggan (jobsite) customer itu."""
    ws_l = sambung_keluhan()
    n_l = st.session_state.get("n_keluhan", 0)
    kt = kontak_berlaku(kunci_nama(nama_c), sites)
    kt = kt[kt["aktif"].str.strip().str.lower() != "tidak"]
    opsi_pic = opsi_unik(list(kt["nama_pic"]) + list(riwayat["nama_pic"]), prioritas=list(kt["nama_pic"]))
    banyak = len(sites) > 1
    ids_s = ([""] if banyak else []) + sites["id"].tolist()
    nama_s = dict(zip(sites["id"], sites["nama_jobsite"]))
    peta, opsi_user = _opsi_pj()
    mk = sites["marketing"].iloc[0]
    awal = next((u for u, m in peta.items() if mk and m.strip().lower() == mk.strip().lower()), pengguna["username"])
    with st.form(f"kl_baru_{kp}_{n_l}"):
        judul = st.text_input("Judul keluhan (ringkas, misalnya: semen retak saat diterima)")
        uraian = st.text_area("Uraian", height=100)
        a1, a2 = st.columns(2)
        kategori = a1.selectbox("Kategori", KATEGORI)
        prioritas = a2.selectbox("Prioritas", PRIORITAS, index=1)
        b1, b2 = st.columns(2)
        pelapor = b1.selectbox("Disampaikan oleh (PIC)", opsi_pic, index=None, accept_new_options=True,
                               placeholder="Ketik atau pilih")
        pj = b2.selectbox("Penanggung jawab", opsi_user, index=_idx(opsi_user, awal))
        c1, c2 = st.columns(2)
        tgl = c1.date_input("Tanggal keluhan", value=hari_ini())
        site = c2.selectbox("Jobsite terkait", ids_s, format_func=lambda i: nama_s.get(i, "Umum / semua jobsite")) \
            if banyak else ids_s[0]
        pencatat_k = pilih_pencatat(st, f"pencatat_kl_{kp}_{n_l}")
        if st.form_submit_button("Simpan keluhan", type="primary"):
            try:
                tambah_keluhan(ws_l, {"tanggal": tgl.isoformat(), "id_pelanggan": site, "nama_customer": nama_c,
                                      "judul": judul.strip(), "uraian": uraian.strip(), "kategori": kategori,
                                      "prioritas": prioritas, "nama_pic": kanonik(pelapor or "", opsi_pic),
                                      "penanggung_jawab": pj, "dibuat_oleh": pencatat_k})
            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                st.error(f"Gagal menyimpan: {e}")
            else:
                muat_keluhan.clear()
                st.session_state["n_keluhan"] = n_l + 1
                st.session_state["pesan"] = "Keluhan tersimpan."
                st.rerun()


def panel_ubah_keluhan(kl, kp):
    """Perbarui satu keluhan (status, catatan perkembangan, penyelesaian, ...). kl = keluhan yang boleh dipilih."""
    ws_l = sambung_keluhan()
    urut = kl.assign(_t=kl["status"].isin(TERBUKA)).sort_values(["_t", "_rank", "tanggal"],
                                                                 ascending=[False, True, True])
    if len(urut) == 1:
        id_k = urut["id"].iloc[0]
    else:
        label = {i: ("" if s in TERBUKA else "✓ ") + f"{t} · {j[:40]}"
                 for i, t, j, s in zip(urut["id"], urut["tanggal"], urut["judul"], urut["status"])}
        id_k = st.selectbox("Pilih keluhan", list(label), format_func=lambda i: label[i], key=f"kl_pilih_{kp}")
    k = kl[kl["id"] == id_k].iloc[0]
    _, opsi_user = _opsi_pj(k["penanggung_jawab"])
    with st.form(f"kl_ubah_{kp}_{id_k}"):
        st.caption(f"{k['nama_customer']} · dicatat {k['tanggal']} oleh {k['dibuat_oleh'] or '-'}"
                   + (f" · terakhir diubah oleh {k['diubah_oleh']} ({k['diubah_pada'][:10]})" if k["diubah_oleh"] else ""))
        judul_e = st.text_input("Judul", value=k["judul"])
        uraian_e = st.text_area("Uraian", value=k["uraian"], height=100)
        c1, c2, c3 = st.columns(3)
        status_e = c1.selectbox("Status", STATUS_KELUHAN, index=_idx(STATUS_KELUHAN, k["status"]))
        prio_e = c2.selectbox("Prioritas", PRIORITAS, index=_idx(PRIORITAS, k["prioritas"], 1))
        pj_e = c3.selectbox("Penanggung jawab", opsi_user, index=_idx(opsi_user, k["penanggung_jawab"]))
        kat_e = st.selectbox("Kategori", KATEGORI, index=_idx(KATEGORI, k["kategori"]))
        if k["perkembangan"]:
            st.caption("Perkembangan sejauh ini:  \n" + k["perkembangan"].replace("\n", "  \n"))
        catatan_e = st.text_area("Tambah catatan perkembangan", height=80,
                                 placeholder="Mis. sudah menghubungi pabrik, barang pengganti dikirim Jumat")
        sel_e = st.text_area("Penyelesaian (wajib diisi bila status diubah ke Selesai)", value=k["penyelesaian"], height=80)
        if st.form_submit_button("Simpan perubahan", type="primary"):
            isi = {"judul": judul_e.strip(), "uraian": uraian_e.strip(), "kategori": kat_e, "prioritas": prio_e,
                   "penanggung_jawab": pj_e, "penyelesaian": sel_e.strip(), "catatan_baru": catatan_e}
            if status_e != k["status"]:
                isi["status"] = status_e
            try:
                ubah_keluhan(ws_l, id_k, isi, pengguna["username"], k["perkembangan"])
            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                st.error(f"Gagal menyimpan: {e}")
            else:
                muat_keluhan.clear()
                st.session_state["pesan"] = "Keluhan diperbarui."
                st.rerun()


def bagian_keluhan(kunci_c, nama_c, sites, riwayat, kp):
    """Keluhan satu customer di halaman detail: yang masih terbuka selalu tampil."""
    if sambung_keluhan() is None:
        st.caption("Mode lokal: pencatatan keluhan aktif setelah aplikasi terhubung ke Google Sheets.")
        return
    kl = muat_keluhan()
    kl = kl[kl["kunci"] == kunci_c]
    terbuka = kl[kl["status"].isin(TERBUKA)].sort_values(["_rank", "tanggal"])
    selesai = kl[kl["status"] == "Selesai"].sort_values("tgl_selesai", ascending=False)
    if terbuka.empty:
        st.markdown("**Keluhan**")
        st.caption("Tidak ada keluhan terbuka.")
    else:
        st.markdown(f":red[**Keluhan terbuka ({len(terbuka)})**]")
        for _, k in terbuka.iterrows():
            kartu_keluhan(k)
    if not selesai.empty:
        with st.expander(f"Keluhan selesai ({len(selesai)})"):
            for _, k in selesai.head(20).iterrows():
                st.markdown(f"✓ **{k['judul']}** · {k['kategori']}")
                st.caption(f"Dicatat {k['tanggal']} · selesai {k['tgl_selesai'] or '-'}"
                           + (f" · {k['penyelesaian']}" if k["penyelesaian"] else ""))
    if bisa_input:
        with st.expander("Catat keluhan baru"):
            form_keluhan_baru(nama_c, sites, riwayat, kp)
    if bisa_edit and not kl.empty:
        with st.expander("Perbarui keluhan"):
            panel_ubah_keluhan(kl, kp)


def bagian_kontak(kunci_c, nama_c, riwayat, kp, sites):
    """Buku kontak PIC satu customer (termasuk PIC yang menangani grup / beberapa customer, termasuk customer ini),
    dengan tombol sekali klik ke WhatsApp."""
    ws_k = sambung_kontak()
    if ws_k is None:
        st.caption("Mode lokal: buku kontak aktif setelah aplikasi terhubung ke Google Sheets.")
        return
    kt = kontak_berlaku(kunci_c, sites)
    aktif = kt[kt["aktif"].str.strip().str.lower() != "tidak"]
    st.markdown(f"**Kontak PIC ({len(aktif)})**")
    if aktif.empty:
        st.caption("Belum ada kontak PIC tersimpan untuk customer ini.")
    for _, k in aktif.iterrows():
        c1, c2, c3 = st.columns([5, 2, 2])
        nomor = tampil_nomor(k["no_hp"])
        teks = f"**{k['nama_pic']}**" + (f" · {k['jabatan']}" if k["jabatan"] else "")
        teks += f"  \n{nomor}" if nomor else "  \n:gray[belum ada nomor HP]"
        if k["catatan"]:
            teks += f"  \n:gray[{k['catatan']}]"
        cakupan_txt = uraikan_cakupan(k)
        if cakupan_txt:
            teks += f"  \n:gray[{cakupan_txt}]"
        if k["kunci"] != kunci_c:
            teks += f"  \n:gray[Dicatat di customer {k['nama_customer']}]"
        c1.markdown(teks)
        if nomor:
            c2.link_button("💬 WhatsApp", link_wa(k["no_hp"]), help=f"Buka WhatsApp ke {k['nama_pic']}")
            c3.link_button("📞 Telepon", link_telp(k["no_hp"]), help=f"Telepon {k['nama_pic']}")
    ada = {_norm_teks(n) for n in kt["nama_pic"]}
    belum = [n for n in opsi_unik(riwayat["nama_pic"]) if _norm_teks(n) not in ada]
    if belum:
        st.caption("Nama PIC di catatan interaksi yang belum ada di buku kontak: "
                   + ", ".join(belum[:8]) + ("…" if len(belum) > 8 else ""))
    if not (bisa_input or bisa_edit):
        return
    n_k = st.session_state.get("n_kontak", 0)
    with st.expander("Tambah / ubah kontak"):
        if bisa_input:
            st.markdown("**Tambah kontak**")
            opsi_semua = opsi_unik(list(riwayat["nama_pic"]) + list(kt["nama_pic"]))
            opsi_nama = [n for n in opsi_unik(riwayat["nama_pic"]) if _norm_teks(n) not in ada]
            opsi_jab = opsi_unik(list(riwayat["jabatan_pic"]) + list(kt["jabatan"]))
            nama_n = st.selectbox("Nama PIC", opsi_nama, index=None, accept_new_options=True,
                                  placeholder="Ketik nama baru, atau pilih dari catatan interaksi",
                                  key=f"kt_nama_{kp}_{n_k}")
            jab0 = kanonik(jabatan_terakhir(zip(riwayat["nama_pic"], riwayat["jabatan_pic"]), nama_n),
                           opsi_jab) if nama_n else ""
            jab_n = st.selectbox("Jabatan", opsi_jab, index=_idx(opsi_jab, jab0, None), accept_new_options=True,
                                 placeholder="Ketik atau pilih jabatan", key=f"kt_jab_{kp}_{n_k}_{nama_n or ''}")
            cak_n, kd_n, lain_n = pilih_cakupan(f"n_{kp}_{n_k}", nama_c, sites)
            with st.form(f"kt_baru_{kp}_{n_k}"):
                hp_n = st.text_input("Nomor HP / WhatsApp (contoh: 0812xxxxxxx)")
                cat_n = st.text_input("Catatan (opsional, misalnya: hubungi sebelum jam 3 sore)")
                pencatat_kt = pilih_pencatat(st, f"pencatat_kt_{kp}_{n_k}")
                if st.form_submit_button("Simpan kontak", type="primary"):
                    try:
                        tambah_kontak(ws_k, {"nama_customer": nama_c, "nama_pic": kanonik(nama_n or "", opsi_semua),
                                             "jabatan": kanonik(jab_n or "", opsi_jab), "no_hp": hp_n, "catatan": cat_n,
                                             "cakupan": cak_n, "kd_group": kd_n, "customer_lain": lain_n,
                                             "dibuat_oleh": pencatat_kt})
                    except ValueError as e:
                        st.error(str(e))
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat_kontak.clear()
                        st.session_state["n_kontak"] = n_k + 1
                        st.session_state["pesan"] = "Kontak tersimpan."
                        st.rerun()
        if bisa_edit and not kt.empty:
            st.markdown("**Ubah kontak**")
            label = {i: n + (" (nonaktif)" if a.strip().lower() == "tidak" else "")
                     for i, n, a in zip(kt["id"], kt["nama_pic"], kt["aktif"])}
            id_k = st.selectbox("Pilih kontak", list(label), format_func=lambda i: label[i], key=f"kt_pilih_{kp}")
            k_e = kt[kt["id"] == id_k].iloc[0]
            cak_e, kd_e, lain_e = pilih_cakupan(f"e_{kp}_{id_k}", k_e["nama_customer"], sites,
                                                k_e["cakupan"] or SATU, k_e["kd_group"],
                                                daftar_customer(k_e["customer_lain"]))
            with st.form(f"kt_ubah_{kp}_{id_k}"):
                e1, e2 = st.columns(2)
                nama_e = e1.text_input("Nama PIC", value=k_e["nama_pic"])
                jab_e = e2.text_input("Jabatan", value=k_e["jabatan"])
                hp_e = st.text_input("Nomor HP / WhatsApp", value=tampil_nomor(k_e["no_hp"]) or k_e["no_hp"])
                cat_e = st.text_input("Catatan", value=k_e["catatan"])
                aktif_e = st.checkbox("Aktif (hilangkan centang bila PIC sudah tidak bekerja di sana)",
                                      value=k_e["aktif"].strip().lower() != "tidak")
                if st.form_submit_button("Simpan perubahan"):
                    try:
                        ubah_kontak(ws_k, id_k, {"nama_pic": nama_e, "jabatan": jab_e, "no_hp": hp_e,
                                                 "catatan": cat_e, "aktif": "ya" if aktif_e else "tidak",
                                                 "cakupan": cak_e, "kd_group": kd_e, "customer_lain": lain_e},
                                    pengguna["username"], pemilik=k_e["nama_customer"])
                    except ValueError as e:
                        st.error(str(e))
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat_kontak.clear()
                        st.session_state["pesan"] = "Kontak diperbarui."
                        st.rerun()


# Tugas Internal dipindah jadi bagian di menu Aktivitas (tidak lagi jadi menu sendiri)
_MENU_LEBUR = ("Tugas Internal", "Catat Cepat Interaksi", "Keluhan")   # tidak lagi menu sendiri; jadi bagian di menu Aktivitas
nama_tab = (["Beranda"] + [m for m in MENU_APLIKASI if (m in menu_ok and m not in _MENU_LEBUR) or (m == "Aktivitas" and any(x in menu_ok for x in _MENU_LEBUR))]
            + (["Wawasan", "Konten", "Asisten", "Pengguna"] if pengguna["peran"] == "admin" else []))
# Piutang dan Rencana vs realisasi: menu sendiri (hak aksesnya ikut menu Penjualan & Pengiriman); isinya tetap dari blok Penjualan & Pengiriman
MENU_PISAH = ("Piutang", "Rekap Hutang", "Rencana vs realisasi", "Kinerja marketing", "Stok harian", "Isi Kilang")
if "Penjualan & Pengiriman" in nama_tab:
    _ip = nama_tab.index("Penjualan & Pengiriman") + 1
    nama_tab[_ip:_ip] = list(MENU_PISAH)
# urutan sidebar: bagian atas tetap, sisanya di bawahnya menurut urutan semula
_MENU_ATAS = ["Beranda", "Aktivitas", "Dokumen", "Kalkulasi Harga", "Surat Keluar", "Rekap Hutang", "Piutang", "Rencana vs realisasi", "Kinerja marketing", "Stok harian", "Isi Kilang",
              "Data Biaya", "Asisten", "Konten", "Wawasan", "Pelanggan dan Grup", "Penjualan & Pengiriman", "Pengguna", "Kendaraan & Supir - Kernet"]
nama_tab = [m for m in _MENU_ATAS if m in nama_tab] + [m for m in nama_tab if m not in _MENU_ATAS]
if not menu_ok and pengguna["peran"] != "admin":
    st.warning("Akun Anda belum diberi menu apa pun. Hubungi admin untuk mengatur hak akses.")
IKON_MENU = {"Konten": ":material/campaign:", "Wawasan": ":material/insights:", "Asisten": ":material/smart_toy:", "Beranda": ":material/home:", "Catat Cepat Interaksi": ":material/bolt:", "Pelanggan dan Grup": ":material/group:", "Aktivitas": ":material/assignment_turned_in:",
             "Grup": ":material/account_tree:", "Tambah pelanggan": ":material/person_add:", "Tugas Internal": ":material/check_box:", "Keluhan": ":material/warning:",
             "Dokumen": ":material/folder_open:", "Penjualan & Pengiriman": ":material/local_shipping:", "Pipeline": ":material/filter_alt:",
             "Surat Keluar": ":material/mail:", "Kalkulasi Harga": ":material/calculate:", "Kendaraan & Supir - Kernet": ":material/directions_car:", "Data Biaya": ":material/request_quote:", "Piutang": ":material/payments:", "Rencana vs realisasi": ":material/bar_chart:", "Kinerja marketing": ":material/leaderboard:", "Stok harian": ":material/warehouse:", "Isi Kilang": ":material/oil_barrel:", "Pengguna": ":material/admin_panel_settings:"}
MENU_PP = "Penjualan & Pengiriman"
# nama tampilan menu; kunci asli tetap dipakai untuk hak akses yang sudah tersimpan
LABEL_MENU = {"Piutang": "Piutang & Pemakaian Plafon", "Isi Kilang": "Data pengisian Kilang & AMU Cilacap"}
SUB_PP = {"Cocokkan": ":material/link:", "Siklus penagihan": ":material/autorenew:", "Cek bukti bayar": ":material/receipt_long:",
          "Penjualan tunai & kredit": ":material/account_balance_wallet:", "Stok keluar harian": ":material/inventory_2:",
          "Per PO": ":material/description:", "Semua surat jalan": ":material/list:", "Selisih tonase bongkar": ":material/scale:", "Rekap supir & kenek": ":material/badge:", "Impor": ":material/upload:"}
CSS_MENU = """<style>
[data-testid="stSidebarHeader"]{height:2.2rem;min-height:0;padding-top:.4rem;padding-bottom:0}
[data-testid="stSidebarUserContent"]{padding-top:0 !important;margin-top:-.6rem}
.st-key-menu_nav{gap:2px}
.st-key-menu_nav button{justify-content:flex-start;min-height:36px;padding:4px 12px;border-radius:8px;border:none;box-shadow:none}
.st-key-menu_nav button>div{justify-content:flex-start}
.st-key-menu_nav button p{text-align:left;font-size:14px}
.st-key-menu_nav button[kind="secondary"]{background:transparent}
.st-key-menu_nav button[kind="secondary"]:hover{background:rgba(228,35,40,.10);color:inherit}
.st-key-menu_nav button[kind="primary"] p{font-weight:600}
.st-key-menu_nav [class*="st-key-menusub_"] button{min-height:30px;padding:2px 12px 2px 34px}
.st-key-menu_nav [class*="st-key-menusub_"] button p{font-size:13px}
</style>"""
_AWAL_SUB = "\u00a0\u00a0\u00a0\u00a0- "   # penanda submenu di sidebar
def buka_piutang(hanya_90):
    """Pintasan dari Beranda: buka Penjualan & Pengiriman > Piutang (opsional hanya umur > 90 hari)."""
    st.session_state["nav_menu"] = "Piutang" if "Piutang" in nama_tab else MENU_PP
    st.session_state["pi_90"] = bool(hanya_90)


def buka_menu(menu, sub=None, bagian=None):
    """Pintasan dari kotak ringkasan Beranda ke halaman menunya."""
    st.session_state["nav_menu"] = menu
    if sub:
        st.session_state["nav_sub"] = sub
    if bagian:
        st.session_state["akt_utama"] = bagian


def _klik_menu(item):
    """Tombol menu sidebar: simpan pilihan sebelum halaman digambar ulang."""
    if item.startswith(_AWAL_SUB):
        st.session_state["nav_menu"], st.session_state["nav_sub"] = MENU_PP, item[len(_AWAL_SUB):]
    else:
        st.session_state["nav_menu"] = item


with menu_slot:
    for _k, _v in (("nav_menu", "Beranda"), ("nav_sub", "Cocokkan")):
        st.session_state.setdefault(_k, _v)
    if st.session_state["nav_sub"] not in SUB_PP:   # submenu lama (mis. Piutang) sudah jadi menu sendiri
        st.session_state["nav_sub"] = "Cocokkan"
    if st.session_state["nav_menu"] not in nama_tab:
        st.session_state["nav_menu"] = "Beranda"
    _simpan_menu(st.session_state["nav_menu"], st.session_state["nav_sub"])
    ada_pp = MENU_PP in nama_tab   # submenu Penjualan & Pengiriman selalu ditampilkan
    buka_sub = ada_pp and st.session_state["nav_menu"] == MENU_PP   # True bila yang aktif salah satu submenu
    item_menu, ikon_menu = [], []
    for m_ in nama_tab:
        item_menu.append(m_)
        ikon_menu.append(IKON_MENU.get(m_, ":material/circle:"))
        if m_ == MENU_PP:
            for sub_, ik_ in SUB_PP.items():
                item_menu.append(_AWAL_SUB + sub_)
                ikon_menu.append(ik_)
    aktif = _AWAL_SUB + st.session_state["nav_sub"] if buka_sub else st.session_state["nav_menu"]
    idx_aktif = item_menu.index(aktif) if aktif in item_menu else 0
    # tombol bawaan Streamlit: tidak bergantung pada komponen luar yang bisa gagal dimuat di browser
    st.markdown(CSS_MENU, unsafe_allow_html=True)
    pilih_item = item_menu[idx_aktif]
    with st.container(key="menu_nav"):
        for i_, item_ in enumerate(item_menu):
            sub_ = item_.startswith(_AWAL_SUB)
            st.button(item_[len(_AWAL_SUB):] if sub_ else LABEL_MENU.get(item_, item_), key=f"menu{'sub' if sub_ else ''}_{i_}", icon=ikon_menu[i_],
                      type="primary" if i_ == idx_aktif else "secondary", width="stretch", on_click=_klik_menu, args=(item_,))
    st.divider()
# terjemahkan pilihan sidebar menjadi menu + submenu; susun ulang sidebar bila submenu perlu dibuka/ditutup
if pilih_item.startswith(_AWAL_SUB):
    st.session_state["nav_menu"], st.session_state["nav_sub"] = MENU_PP, pilih_item[len(_AWAL_SUB):]
else:
    st.session_state["nav_menu"] = pilih_item
if (MENU_PP in nama_tab and st.session_state["nav_menu"] == MENU_PP) != buka_sub:
    st.rerun()
pilih_menu = st.session_state["nav_menu"]
_nama_log = pilih_menu if pilih_menu != MENU_PP else f"{pilih_menu} › {st.session_state.get('nav_sub', '')}"
if st.session_state.get("_riw_menu") != _nama_log:   # catat tiap pindah menu (bukan tiap interaksi di menu yang sama)
    st.session_state["_riw_menu"] = _nama_log
    catat_riwayat_web("menu", menu=_nama_log)
_judul_menu = "CRM Pelanggan" if pilih_menu == "Beranda" else LABEL_MENU.get(pilih_menu, pilih_menu)   # Beranda: nama aplikasi; menu lain: nama menunya
if pilih_menu not in ("Beranda", "Wawasan", "Konten", "Asisten", "Pengguna", "Rencana vs realisasi", "Kinerja marketing"):   # (Rencana vs realisasi punya pilihan Unit/Produk sendiri) menu yang datanya mengikuti filter Unit dan Produk (di dasar sidebar): tampilkan di samping judul
    st.markdown(f'# {_judul_menu} <span style="display:inline-block;margin-left:14px;padding:2px 12px;border-radius:999px;background:rgba(228,35,40,.10);'
                f'border:1px solid rgba(228,35,40,.35);font-size:13px;font-weight:400;letter-spacing:0;vertical-align:middle;white-space:nowrap">'
                f'Unit: <b>{NAMA_UNIT.get(unit_aktif(), unit_aktif())}</b> &nbsp;·&nbsp; Produk: <b>{NAMA_PRODUK.get(produk_aktif(), produk_aktif())}</b></span>',
                unsafe_allow_html=True)
else:
    st.title(_judul_menu)
if "pesan" in st.session_state:
    st.success(st.session_state.pop("pesan"))
# hanya menu yang dipilih yang dijalankan (yang lain bernilai None dan blok kodenya dilewati)
_tab_menu = {m: (st.container() if m == pilih_menu else None) for m in nama_tab}
tab_beranda = _tab_menu.get("Beranda")
tab_cepat, _tab_pg, tab_akt, tab_tugas, tab_keluhan, tab_dokumen, tab_sj, tab_pipeline, tab_surat, tab_kalk, _tab_kend, *_tab_sisa = (_tab_menu.get(m) for m in MENU_APLIKASI)
if pilih_menu in MENU_PISAH and tab_sj is None:   # Piutang / Rencana vs realisasi memakai blok Penjualan & Pengiriman
    tab_sj = _tab_menu.get(pilih_menu)
tab1 = tab2 = tab3 = None   # menu "Pelanggan dan Grup": tiga sub-tab di dalam satu menu
if _tab_pg is not None:
    with _tab_pg:
        tab1, tab2, tab3 = st.tabs(["Pelanggan", "Grup", "Tambah pelanggan"])
tab_pengguna = _tab_menu.get("Pengguna")

def bagian_interaksi(r, kunci_r, inter, riwayat):
    """Riwayat, catat, dan ubah interaksi satu customer."""
    serumpun_df = df[df["nama_customer"].map(kunci_nama) == kunci_r]   # semua jobsite customer ini
    st.markdown("**Riwayat interaksi**")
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
                if daftar_lampiran(it):
                    st.caption("📎 Lampiran bukti")
                    tombol_unduh_dokumen({"id": it["id"], "berkas": it["lampiran"]}, "inter")

    ws_i = sambung_interaksi()
    if bisa_input and ws_i is not None:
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
                pencatat_i = pilih_pencatat(st, f"pencatat_i_{n_i}")
                ringkasan = st.text_area("Ringkasan")
                hasil = st.text_input("Hasil / tindak lanjut (opsional)")
                ingat_i = st.date_input("Ingatkan pada (bila ada tindak lanjut)", value=hari_ini() + timedelta(days=3), help="Jika Hasil / tindak lanjut diisi, aplikasi membuat tugas dan pengingat WhatsApp dikirim pada tanggal ini.")
                lamp_i = st.file_uploader(f"Lampiran bukti (opsional): PDF, JPG, atau PNG, maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file, hingga {MAKS_LAMPIRAN} file", type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True, key=f"lamp_i_{n_i}")
                if st.form_submit_button("Simpan interaksi"):
                    try:
                        files_l = [(b.name, b.getvalue()) for b in (lamp_i or [])]
                        galat_l = galat_lampiran(files_l)
                        if galat_l:
                            raise ValueError(" ".join(galat_l))
                        if not ringkasan.strip():
                            raise ValueError("Ringkasan wajib diisi.")
                        tersimpan_l = unggah_lampiran(files_l, tgl_i.isoformat(), jenis, r["nama_customer"]) if files_l else []
                        try:
                            tambah_interaksi(ws_i, {
                                "tanggal": tgl_i.isoformat(), "id_pelanggan": site,
                                "nama_customer": r["nama_customer"], "jenis": jenis,
                                "ringkasan": ringkasan.strip(), "hasil": hasil.strip(),
                                "nama_pic": kanonik(pic_n, opsi_pic), "jabatan_pic": kanonik(pic_j, opsi_jab),
                                "lokasi": " ".join(lokasi_i.split()),
                                "lampiran": gabung_lampiran({}, tersimpan_l),
                                "dicatat_oleh": pencatat_i})
                        except Exception:
                            if tersimpan_l:
                                batalkan_unggahan(sesi_drive(), tersimpan_l)
                            raise
                    except ValueError as e:
                        st.error(str(e))
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        pesan = "Interaksi tersimpan."
                        if hasil.strip():   # tindak lanjut jadi tugas, supaya pengingat WhatsApp harian ikut mengirimnya
                            try:
                                ws_tl = sambung_tugas()
                                if ws_tl is None:
                                    raise RuntimeError("tugas belum terhubung ke Google Sheets")
                                tambah_tugas(ws_tl, {"id_pelanggan": site, "nama_customer": r["nama_customer"],
                                                     "judul": "Tindak lanjut: " + hasil.strip(), "jatuh_tempo": ingat_i.isoformat(),
                                                     "ditugaskan_ke": pencatat_i, "dibuat_oleh": pengguna["username"]})
                                muat_tugas.clear()
                                pesan = f"Interaksi tersimpan. Pengingat WhatsApp tindak lanjut dijadwalkan {ingat_i.strftime('%d-%m-%Y')}."
                            except Exception as e:
                                pesan = f"Interaksi tersimpan, tetapi pengingat tindak lanjut gagal dibuat: {e}"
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

    if bisa_edit and ws_i is not None and not riwayat.empty:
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
                    ada_l = daftar_lampiran(it_e)
                    if ada_l:
                        st.caption("Lampiran saat ini: " + ", ".join(x.get("nama_file", "file") for x in ada_l))
                    lamp_e = st.file_uploader("Tambah lampiran bukti (opsional)", type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True,
                                              key=f"lamp_e_{id_pilih}_{st.session_state.get('n_lamp_e', 0)}")
                    if st.form_submit_button("Simpan perubahan"):
                        try:
                            files_l = [(b.name, b.getvalue()) for b in (lamp_e or [])]
                            galat_l = galat_lampiran(files_l, sudah=len(ada_l))
                            if galat_l:
                                raise ValueError(" ".join(galat_l))
                            tersimpan_l = unggah_lampiran(files_l, tgl_e.isoformat(), jenis_e, r["nama_customer"],
                                                          sudah=len(ada_l)) if files_l else []
                            isi_e = {"tanggal": tgl_e.isoformat(), "jenis": jenis_e,
                                     "ringkasan": ringkasan_e.strip(),
                                     "hasil": hasil_e.strip(), "nama_pic": kanonik(pic_n_e, opsi_pic),
                                     "jabatan_pic": kanonik(pic_j_e, opsi_jab), "lokasi": lokasi_e.strip()}
                            if tersimpan_l:
                                isi_e["lampiran"] = gabung_lampiran(it_e, tersimpan_l)
                            try:
                                ubah_interaksi(ws_i, id_pilih, isi_e, pengguna["username"])
                            except Exception:
                                if tersimpan_l:
                                    batalkan_unggahan(sesi_drive(), tersimpan_l)
                                raise
                        except ValueError as e:
                            st.error(str(e))
                        except Exception as e:
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            pesan = "Interaksi diperbarui."
                            st.session_state["n_lamp_e"] = st.session_state.get("n_lamp_e", 0) + 1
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



def bagian_tugas(r, kunci_r):
    """Tugas follow-up satu customer: daftar, ubah, buat baru."""
    ws_t = sambung_tugas()
    tg_c = muat_tugas()
    tg_semua = tg_c[tg_c["kunci"] == kunci_r]
    tg_c = tg_semua[tg_semua["status"] != "selesai"]
    if not tg_c.empty:
        st.markdown("**Tugas terbuka**")
        for _, t in tg_c.sort_values("tempo").iterrows():
            st.write(f"{t['jatuh_tempo'] or 'tanpa tanggal'} · {t['judul']} (untuk {t['ditugaskan_ke'] or '-'})"
                     + (f" · 📎 {len(daftar_lampiran(t))}" if daftar_lampiran(t) else ""))
            if daftar_lampiran(t):
                with st.expander(f"Lampiran tugas: {t['judul'][:40]}"):
                    tombol_unduh_dokumen({"id": t["id"], "berkas": t["lampiran"]}, "tugas")
    tg_selesai = tg_semua[tg_semua["status"] == "selesai"].sort_values("selesai_pada", ascending=False)
    if not tg_selesai.empty:
        with st.expander(f"Tugas selesai ({len(tg_selesai)})"):
            for _, t in tg_selesai.head(20).iterrows():
                st.write(f"✓ {t['judul']} · jatuh tempo {t['jatuh_tempo'] or '-'} · "
                         f"selesai {t['selesai_pada'][:10] or '-'} (untuk {t['ditugaskan_ke'] or '-'})"
                         + (f" · diubah oleh {t['diubah_oleh']}" if t["diubah_oleh"] else ""))

    if bisa_edit and ws_t is not None and not tg_semua.empty:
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
                ada_lt = daftar_lampiran(t_e)
                if ada_lt:
                    st.caption("Lampiran saat ini")
                    tombol_unduh_dokumen({"id": t_e["id"], "berkas": t_e["lampiran"]}, "tugas_e")
                with st.form(f"ubah_tugas_{id_t}"):
                    judul_e = st.text_input("Judul tugas", value=t_e["judul"])
                    g1, g2, g3 = st.columns(3)
                    tempo_e = g1.date_input("Jatuh tempo", value=hari_ini() if pd.isna(tempo0) else tempo0.date())
                    pemilik_e = g2.selectbox("Ditugaskan ke", opsi_e,
                                             index=opsi_e.index(t_e["ditugaskan_ke"])
                                             if t_e["ditugaskan_ke"] in opsi_e else 0)
                    status_e = g3.selectbox("Status", ["belum", "selesai"],
                                            index=1 if t_e["status"] == "selesai" else 0)
                    lamp_te = st.file_uploader(f"Tambah lampiran (opsional): PDF, JPG, atau PNG, maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file, hingga {MAKS_LAMPIRAN_TUGAS} file",
                                               type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True,
                                               key=f"lamp_te_{id_t}_{st.session_state.get('n_lamp_te', 0)}")
                    if st.form_submit_button("Simpan perubahan"):
                        tersimpan_t = []
                        try:
                            files_t = [(b.name, b.getvalue()) for b in (lamp_te or [])]
                            galat_t = galat_lampiran(files_t, sudah=len(ada_lt), untuk="tugas")
                            if galat_t:
                                raise ValueError(" ".join(galat_t))
                            isi_t = {"judul": judul_e.strip(), "jatuh_tempo": tempo_e.isoformat(),
                                     "ditugaskan_ke": pemilik_e}
                            if status_e != t_e["status"]:
                                isi_t["status"] = status_e
                            if files_t:
                                tersimpan_t = unggah_lampiran(files_t, tempo_e.isoformat(), "tugas", r["nama_customer"],
                                                              sudah=len(ada_lt), kategori="Tugas")
                                isi_t["lampiran"] = gabung_lampiran(t_e, tersimpan_t)
                            ubah_tugas(ws_t, id_t, isi_t, pengguna["username"])
                        except ValueError as e:
                            if tersimpan_t:
                                batalkan_unggahan(sesi_drive(), tersimpan_t)
                            st.error(str(e))
                        except Exception as e:
                            if tersimpan_t:
                                batalkan_unggahan(sesi_drive(), tersimpan_t)
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            muat_tugas.clear()
                            st.session_state["n_lamp_te"] = st.session_state.get("n_lamp_te", 0) + 1
                            st.session_state["pesan"] = "Tugas diperbarui."
                            st.rerun()

    if bisa_input and ws_t is not None:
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
                pencatat_t = pilih_pencatat(st, f"pencatat_t_{st.session_state.get('n_tugas', 0)}")
                lamp_t = st.file_uploader(f"Lampiran (opsional): PDF, JPG, atau PNG, maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file, hingga {MAKS_LAMPIRAN_TUGAS} file",
                                          type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True,
                                          key=f"lamp_t_{st.session_state.get('n_tugas', 0)}")
                if st.form_submit_button("Simpan tugas"):
                    tersimpan_t = []
                    try:
                        files_t = [(b.name, b.getvalue()) for b in (lamp_t or [])]
                        galat_t = galat_lampiran(files_t, untuk="tugas")
                        if galat_t:
                            raise ValueError(" ".join(galat_t))
                        if not judul_t.strip():
                            raise ValueError("Judul tugas wajib diisi.")
                        if files_t:
                            tersimpan_t = unggah_lampiran(files_t, tempo_t.isoformat(), "tugas", r["nama_customer"], kategori="Tugas")
                        tambah_tugas(ws_t, {"id_pelanggan": r["id"], "nama_customer": r["nama_customer"],
                                            "judul": judul_t.strip(), "jatuh_tempo": tempo_t.isoformat(),
                                            "ditugaskan_ke": pemilik, "dibuat_oleh": pencatat_t,
                                            "lampiran": gabung_lampiran({}, tersimpan_t)})
                    except ValueError as e:
                        st.error(str(e))
                    except Exception as e:
                        if tersimpan_t:
                            batalkan_unggahan(sesi_drive(), tersimpan_t)
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat_tugas.clear()
                        st.session_state["n_tugas"] = st.session_state.get("n_tugas", 0) + 1
                        st.session_state["pesan"] = "Tugas tersimpan."
                        st.rerun()



def bagian_peluang(r, kunci_r):
    """Peluang penjualan satu customer."""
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

    if bisa_edit and ws_d is not None and not dl_semua.empty:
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

    if bisa_input and ws_d is not None:
        with st.expander("Buat peluang penjualan"):
            with st.form(f"deal_{st.session_state.get('n_deal', 0)}"):
                nama_d = st.text_input("Nama peluang (misalnya: pengadaan paket B)")
                e1, e2, e3 = st.columns(3)
                nilai_d = e1.number_input("Nilai (Rp)", min_value=0, step=1_000_000)
                tahap_d = e2.selectbox("Tahap", [t for t in TAHAP if t not in TERTUTUP])
                tempo_d = e3.date_input("Perkiraan closing", value=hari_ini() + timedelta(days=30))
                pencatat_d = pilih_pencatat(st, f"pencatat_d_{st.session_state.get('n_deal', 0)}")
                if st.form_submit_button("Simpan peluang"):
                    try:
                        tambah_deal(ws_d, {"id_pelanggan": r["id"], "nama_customer": r["nama_customer"],
                                           "nama_deal": nama_d.strip(), "tahap": tahap_d,
                                           "nilai": int(nilai_d), "tgl_closing_perkiraan": tempo_d.isoformat(),
                                           "dibuat_oleh": pencatat_d})
                    except ValueError as e:
                        st.error(str(e))
                    except Exception as e:
                        st.error(f"Gagal menyimpan: {e}")
                    else:
                        muat_deal.clear()
                        st.session_state["n_deal"] = st.session_state.get("n_deal", 0) + 1
                        st.session_state["pesan"] = "Peluang penjualan tersimpan."
                        st.rerun()

if tab1 is not None:
    with tab1:
        if pengguna["peran"] == "admin":
            with st.expander("Cek nama customer di surat jalan yang belum terdaftar di data pelanggan"):
                st.caption("Membandingkan nama customer (n_cus) di surat jalan semua unit dan produk dengan data pelanggan. Penulisan 'PT.' dan 'PT' dianggap sama.")
                if st.button("Periksa sekarang", key="cek_nama_sj"):
                    import difflib
                    master_ = muat()
                    nama_master_ = {}
                    for n_ in master_["nama_customer"]:
                        if str(n_).strip():
                            nama_master_.setdefault(kunci_nama(n_), str(n_).strip())
                    hasil_ = []
                    with st.spinner("Membaca surat jalan semua unit dan produk..."):
                        for u_, p_ in dict.fromkeys((u0_, p0_) for u0_, p0_, j0_, _ in SUMBER if j0_ == "surat_jalan"):
                            try:
                                sj_ = _muat_sj(u_, p_)
                            except Exception:   # noqa: BLE001
                                continue
                            sj_ = sj_[sj_["n_cus"].astype(str).str.strip() != ""]
                            sj_ = sj_.assign(_k=sj_["n_cus"].map(kunci_nama))
                            for k_, g_ in sj_[~sj_["_k"].isin(nama_master_)].groupby("_k"):
                                mirip_ = difflib.get_close_matches(k_, list(nama_master_), n=1, cutoff=0.6)
                                hasil_.append({"Unit": NAMA_UNIT.get(u_, u_), "Produk": NAMA_PRODUK.get(p_, p_), "Nama di surat jalan": g_["n_cus"].iloc[0],
                                               "Jumlah SJ": len(g_), "SJ terakhir": str(g_["tgl_do"].max())[:10],
                                               "Usulan nama di pelanggan": nama_master_[mirip_[0]] if mirip_ else ""})
                    if not hasil_:
                        st.success("Semua nama customer di surat jalan sudah terdaftar di data pelanggan.")
                    else:
                        tb_ = pd.DataFrame(hasil_).sort_values(["Unit", "Produk", "Jumlah SJ"], ascending=[True, True, False])
                        st.warning(f"{len(tb_)} nama customer di surat jalan belum ada di data pelanggan.")
                        st.dataframe(tb_, hide_index=True, width="stretch")
                        st.download_button("Unduh CSV", tb_.to_csv(index=False).encode("utf-8"), "customer_sj_belum_terdaftar.csv", "text/csv", key="cek_nama_unduh")
            with st.expander("Pemetaan nama marketing (n_mkt di permohonan kwitansi)"):
                st.caption("Nama marketing di data keuangan (n_mkt) kadang ditulis berbeda. Bawaannya setiap penulisan dianggap marketing sendiri. "
                           "Isi kolom 'Nama baku' hanya untuk menggabungkan penulisan yang memang orang yang sama (kosongkan atau samakan dengan nama asli = tidak digabung). "
                           "Kemiripan ejaan hanya petunjuk, bukan bukti orang yang sama.")
                if st.button("Muat nama marketing dari semua unit dan produk", key="mm_muat"):
                    jml_ = {}
                    with st.spinner("Membaca permohonan semua unit dan produk..."):
                        for u_, p_ in dict.fromkeys((u0_, p0_) for u0_, p0_, j0_, _ in SUMBER if j0_ in ("surat_jalan", "piutang")):
                            try:
                                mh_ = pd.DataFrame(baca_pen(_sambung_pen("Permohonan", u_, p_)))
                            except Exception:   # noqa: BLE001
                                continue
                            if mh_.empty or "n_mkt" not in mh_.columns:
                                continue
                            for n_, c_ in mh_["n_mkt"].map(mm.kunci).value_counts().items():
                                a_ = jml_.setdefault(n_ or "(kosong)", {"baris": 0, "unit": set()})
                                a_["baris"] += int(c_)
                                a_["unit"].add(u_)
                    st.session_state["mm_data"] = jml_
                jml_ = st.session_state.get("mm_data")
                if jml_:
                    peta_m_ = _peta_marketing()
                    nama_m_ = [n_ for n_ in jml_ if n_ != "(kosong)"]
                    tb_m_ = pd.DataFrame([{"Nama di data": n_, "Baris": jml_[n_]["baris"], "Unit": ", ".join(sorted(jml_[n_]["unit"])),
                                           "Nama baku": peta_m_.get(n_, n_)}
                                          for n_ in sorted(nama_m_, key=lambda x: -jml_[x]["baris"])])
                    mirip_m_ = mm.petunjuk_mirip(nama_m_)
                    if mirip_m_:
                        st.info("Petunjuk ejaan mirip (belum tentu orang yang sama): " + "; ".join(f"{a_} ~ {b_}" for a_, b_, _ in mirip_m_[:40]))
                    ed_m_ = st.data_editor(tb_m_, hide_index=True, width="stretch", key="mm_edit", num_rows="fixed",
                                           disabled=["Nama di data", "Baris", "Unit"])
                    if jml_.get("(kosong)"):
                        st.caption(f"{jml_['(kosong)']['baris']} baris permohonan tanpa n_mkt memakai marketing dari data pelanggan.")
                    if st.button("Simpan pemetaan", type="primary", key="mm_simpan"):
                        try:
                            baru_m_ = mm.gabung_edit(peta_m_, dict(zip(ed_m_["Nama di data"], ed_m_["Nama baku"])))
                            ws_m_ = mm.ws_map(buka_sheet())
                            ws_m_.ganti_isi(mm.baris_tabel(baru_m_))   # header tabel tetap; hanya baris data diganti
                        except Exception as e:   # noqa: BLE001
                            st.error(f"Gagal menyimpan: {e}")
                        else:
                            _peta_marketing.clear()
                            st.success(f"Pemetaan tersimpan ({len(baru_m_)} penggabungan).")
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
            f[["id", "nama_customer", "nama_jobsite", "kota", "unit", "marketing", "cara_bayar", "plafon", "jt_tempo",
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

            kunci_r = kunci_nama(r["nama_customer"])
            serumpun_df = df[df["nama_customer"].map(kunci_nama) == kunci_r]
            inter = muat_interaksi()
            riwayat = inter[inter["kunci"] == kunci_r]
            bagian_dokumen(kunci_r, f"d{r['id']}")
            st.caption("Interaksi, tugas, keluhan, kontak, dan peluang customer ini ada di menu **Aktivitas**.")

            with st.expander("Ubah status / catatan"):
                ws = sambung()
                if not bisa_edit:
                    st.info("Anda tidak memiliki hak edit data.")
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

@st.fragment
def _tugas_lintas_customer():
    """Daftar tugas customer yang terbuka (lintas customer). Tombol Selesai hanya menjalankan ulang bagian ini."""
    kunci_ok_a = set(df["nama_customer"].map(kunci_nama))
    hari_a = pd.Timestamp(hari_ini())
    try:
        tg_a = muat_tugas() if sambung_tugas() is not None else pd.DataFrame()
    except Exception as e:
        tg_a = pd.DataFrame()
        st.warning(f"Tugas gagal dimuat: {e}")
    if tg_a.empty:
        st.caption("Belum ada tugas.")
        return
    tg_a = tg_a[(tg_a["status"] != "selesai") & tg_a["kunci"].isin(kunci_ok_a)]
    saya_a = st.checkbox("Hanya tugas saya", value=True, key="akt_tg_saya")
    if saya_a:
        tg_a = tg_a[(tg_a["ditugaskan_ke"] == pengguna["username"]) | (tg_a["dibuat_oleh"] == pengguna["username"])]
    tg_a = tg_a.sort_values("tempo", na_position="last")
    if tg_a.empty:
        st.success("Tidak ada tugas customer yang terbuka.")
        return
    tt_a = pd.DataFrame({"Customer": tg_a["nama_customer"], "Tugas": tg_a["judul"], "Jatuh tempo": tg_a["jatuh_tempo"],
                         "Terlambat (hari)": [max((hari_a - t_).days, 0) if pd.notna(t_) else None for t_ in tg_a["tempo"]],
                         "Ditugaskan ke": tg_a["ditugaskan_ke"]})
    n_tbl = st.session_state.get("akt_tbl_tugas_n", 0)   # naik tiap Selesai agar pilihan baris direset
    sel_t = st.dataframe(tt_a, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key=f"akt_tbl_tugas_{n_tbl}")
    if not sel_t.selection.rows:
        return
    _t_pilih = tg_a.iloc[sel_t.selection.rows[0]]
    st.caption(f"Terpilih: {_t_pilih['judul']} · {_t_pilih['nama_customer']}")
    bt_a, bt_b, _ = st.columns([1, 1, 4])
    if bt_a.button("Buka customer", key="akt_tg_buka"):
        st.session_state["akt_buka"] = _t_pilih["kunci"]
        st.session_state["akt_sub"] = "Tugas"
        st.rerun()   # pindah customer = muat ulang seluruh halaman
    if bisa_edit and bt_b.button("Selesai", key="akt_tg_selesai", type="primary"):
        try:
            selesaikan(sambung_tugas(), _t_pilih["id"])
        except Exception as e_:
            st.error(f"Gagal menyimpan: {e_}")
        else:
            muat_tugas.clear()
            st.session_state["akt_tbl_tugas_n"] = n_tbl + 1
            st.rerun(scope="fragment")


@st.fragment
def _tugas_internal_tabel(ws_t):
    """Metrik dan tabel tugas internal terbuka. Tombol Selesai hanya menjalankan ulang bagian ini (tanpa memuat ulang halaman).
    Memilih baris tetap memuat ulang halaman satu kali supaya form ubah di bawah ikut menyesuaikan.
    Mengembalikan True bila ada baris terpilih (form ubah dibuka)."""
    hari = pd.Timestamp(hari_ini())
    tg = muat_tugas()
    if pengguna["peran"] != "admin":  # tugas customer yang boleh dilihat + tugas internal milik/untuk sendiri
        internal_ = (tg["nama_customer"].str.strip() == "") & ((tg["dibuat_oleh"] == pengguna["username"]) | (tg["ditugaskan_ke"] == pengguna["username"]))
        tg = tg[tg["kunci"].isin(set(df["nama_customer"].map(kunci_nama))) | internal_]
    saya = st.checkbox("Hanya tugas saya", value=True)
    buka = tg[tg["status"] != "selesai"]
    buka = buka[buka["nama_customer"].astype(str).str.strip() == ""]   # tugas customer ada di Aktivitas > Per customer
    if saya:
        buka = buka[buka["ditugaskan_ke"] == pengguna["username"]]
    buka = buka.assign(selisih=(buka["tempo"] - hari).dt.days).sort_values(["tempo", "id"])

    m1, m2, m3 = st.columns(3)
    m1.metric("Terlambat", int((buka["selisih"] < 0).sum()))
    m2.metric("Hari ini", int((buka["selisih"] == 0).sum()))
    m3.metric("7 hari ke depan", int(((buka["selisih"] > 0) & (buka["selisih"] <= 7)).sum()))
    if buka.empty:
        st.caption("Tidak ada tugas internal yang terbuka. Tugas internal dibuat di bawah; tugas customer ada di Aktivitas > Per customer.")
        return False
    tt_i = pd.DataFrame({"Tugas": buka["judul"], "Kategori": buka["kategori"].replace("", "Umum"),
                         "Jatuh tempo": buka["jatuh_tempo"].replace("", "tanpa tanggal"),
                         "Terlambat (hari)": [max(-int(s_), 0) if pd.notna(s_) else None for s_ in buka["selisih"]],
                         "Ditugaskan ke": buka["ditugaskan_ke"]})
    n_tbl = st.session_state.get("tbl_tugas_int_n", 0)   # naik tiap Selesai agar pilihan baris direset
    sel_i = st.dataframe(tt_i, hide_index=True, width="stretch", on_select="rerun",
                         selection_mode="single-row", key=f"tbl_tugas_internal_{n_tbl}")
    if not sel_i.selection.rows:
        return False
    _ti = buka.iloc[sel_i.selection.rows[0]]
    st.caption(f"Terpilih: {_ti['judul']} (form ubah ada di bawah)")
    if st.session_state.get("_ti_last") != _ti["id"]:
        st.session_state["_ti_last"] = _ti["id"]
        st.session_state["pilih_tugas_tab"] = _ti["id"]
        st.rerun()   # sekali, agar form ubah di bawah memuat tugas yang dipilih
    if bisa_edit and st.button("Selesai", key="tg_int_selesai", type="primary"):
        try:
            selesaikan(ws_t, _ti["id"])
        except Exception as e_:
            st.error(f"Gagal menyimpan: {e_}")
        else:
            muat_tugas.clear()
            st.session_state["tbl_tugas_int_n"] = n_tbl + 1
            st.session_state.pop("_ti_last", None)
            st.rerun(scope="fragment")
    return bisa_edit


def _tugas_terbuka_customer():
    """Tabel tugas terbuka yang berkaitan dengan customer (tugas internal ada di Aktivitas > Tugas Internal)."""
    ws_t = sambung_tugas()
    if ws_t is None:
        st.info("Mode lokal: tugas aktif setelah aplikasi terhubung ke Google Sheets.")
        return
    hari = pd.Timestamp(hari_ini())
    tg = muat_tugas()
    tg = tg[tg["nama_customer"].astype(str).str.strip() != ""]
    if pengguna["peran"] != "admin":
        tg = tg[tg["kunci"].isin(set(df["nama_customer"].map(kunci_nama)))]
    saya = st.checkbox("Hanya tugas saya", value=True, key="tugas_cust_saya")
    buka = tg[tg["status"] != "selesai"]
    if saya:
        buka = buka[buka["ditugaskan_ke"] == pengguna["username"]]
    buka = buka.assign(selisih=(buka["tempo"] - hari).dt.days).sort_values(["tempo", "id"])
    m1, m2, m3 = st.columns(3)
    m1.metric("Terlambat", int((buka["selisih"] < 0).sum()))
    m2.metric("Hari ini", int((buka["selisih"] == 0).sum()))
    m3.metric("7 hari ke depan", int(((buka["selisih"] > 0) & (buka["selisih"] <= 7)).sum()))



def _tabel_data_aktivitas(d, kolom_filter, key, urut=(), edit=None):
    """Tabel semua data satu jenis aktivitas: pencarian bebas + filter per kolom."""
    d = d.drop(columns=[c for c in ("kunci", "_rank", "_n", "tempo", "nilai_n") if c in d.columns])
    _u = [c for c in urut if c in d.columns]
    if _u:   # bawaan: tanggal terbaru di paling atas (tanggal ISO urut sebagai teks; yang kosong di bawah)
        d = d.assign(**{c: d[c].astype(str) for c in _u}).sort_values(_u, ascending=False, kind="stable")
    cari = st.text_input("Cari", key=f"da_cari_{key}", placeholder="Ketik untuk mencari di semua kolom...").strip().lower()
    kolom_filter = [c for c in kolom_filter if c in d.columns]
    if kolom_filter:
        cols_ = st.columns(len(kolom_filter))
        for c_, k_ in zip(cols_, kolom_filter):
            opsi_ = sorted({str(v).strip() for v in d[k_] if str(v).strip()})
            pilih_ = c_.multiselect(k_.replace("_", " ").capitalize(), opsi_, key=f"da_f_{key}_{k_}")
            if pilih_:
                d = d[d[k_].astype(str).str.strip().isin(pilih_)]
    if cari:
        gabung = d.astype(str).apply(lambda r_: " ".join(r_.values).lower(), axis=1)
        d = d[gabung.str.contains(cari, regex=False)]
    st.caption(f"{len(d)} data")
    if edit is None:
        st.dataframe(d, hide_index=True, width="stretch")
        return
    # kolom yang boleh diubah langsung di tabel; simpan lewat tombol agar tidak menulis tiap ketikan
    ed_ = st.data_editor(d, hide_index=True, width="stretch", disabled=[c for c in d.columns if c != edit["kolom"]], key=f"da_ed_{key}")
    ubah_ = [(i_, str(n_)) for i_, o_, n_ in zip(d["id"], d[edit["kolom"]], ed_[edit["kolom"]]) if str(o_).strip() != str(n_ if n_ is not None else "").strip()]
    if ubah_ and st.button(f"Simpan perubahan {edit['kolom']} ({len(ubah_)} baris)", type="primary", key=f"da_simpan_{key}"):
        try:
            ws_ = edit["ws"]()
            for i_, n_ in ubah_:
                edit["simpan"](ws_, i_, {edit["kolom"]: n_}, pengguna["username"])
        except Exception as e_:
            st.error(f"Gagal menyimpan: {e_}")
        else:
            edit["muat"].clear()
            st.session_state["pesan"] = f"{len(ubah_)} {edit['kolom']} diperbarui."
            st.rerun()


def _data_aktivitas():
    """Bagian 'Data aktivitas': tabel semua interaksi, tugas, kontak, keluhan, dan peluang."""
    kunci_boleh = set(df["nama_customer"].map(kunci_nama))
    admin_ = pengguna["peran"] == "admin"

    def _batasi(d, boleh_internal=False):
        if admin_ or "kunci" not in d.columns:
            return d
        ok_ = d["kunci"].isin(kunci_boleh)
        if boleh_internal:
            ok_ = ok_ | (d["nama_customer"].astype(str).str.strip() == "")
        return d[ok_]

    t_int, t_tgs, t_kon, t_kel, t_pel = st.tabs(["Interaksi", "Tugas", "Kontak", "Keluhan", "Peluang"])
    for tab_, nama_, muat_, interna_, filter_, urut_ in (
        (t_int, "interaksi", muat_interaksi, False, ["nama_customer", "jenis", "dicatat_oleh"], ("tanggal", "dibuat")),
        (t_tgs, "tugas", muat_tugas, "Tugas Internal" in menu_ok, ["nama_customer", "status", "ditugaskan_ke"], ("dibuat",)),
        (t_kon, "kontak", muat_kontak, False, ["nama_customer", "jabatan", "aktif"], ("dibuat",)),
        (t_kel, "keluhan", muat_keluhan, False, ["nama_customer", "status", "prioritas"], ("tanggal", "dibuat")),
        (t_pel, "peluang", muat_deal, False, ["nama_customer", "tahap"], ("tgl_diperbarui", "dibuat")),
    ):
        with tab_:
            try:
                d_ = _batasi(muat_(), interna_)
            except Exception as e_:
                st.warning(f"Data {nama_} gagal dimuat: {e_}")
                continue
            if nama_ == "tugas" and not (admin_ or interna_):
                d_ = d_[d_["nama_customer"].astype(str).str.strip() != ""]
            _tabel_data_aktivitas(d_, filter_, nama_, urut_, edit=(
                {"kolom": "catatan", "ws": sambung_kontak, "simpan": ubah_kontak, "muat": muat_kontak}
                if nama_ == "kontak" and bisa_edit and "id" in d_.columns else None))


_akt_utama = "Per customer"
if tab_akt is not None:
    _opsi_akt = (["Per customer"] if ("Aktivitas" in menu_ok or "Catat Cepat Interaksi" in menu_ok) else []) + (["Tugas Internal"] if "Tugas Internal" in menu_ok else []) + (["Keluhan"] if "Keluhan" in menu_ok else []) + ["Harga kompetitor", "Data aktivitas", "Peta lokasi"]
    with tab_akt:
        if len(_opsi_akt) > 1:
            _akt_utama = st.radio("Bagian aktivitas", _opsi_akt, horizontal=True, label_visibility="collapsed", key="akt_utama")
        else:
            _akt_utama = _opsi_akt[0]
        if _akt_utama == "Tugas Internal":
            tab_tugas = st.container()   # isi halaman Tugas Internal (blok di bawah) tampil di sini
        if _akt_utama == "Keluhan":
            tab_keluhan = st.container()   # isi halaman Keluhan (blok di bawah) tampil di sini
        if _akt_utama == "Harga kompetitor":
            _harga_kompetitor()
        if _akt_utama == "Data aktivitas":
            _data_aktivitas()
        if _akt_utama == "Peta lokasi":
            _sh_pl = buka_sheet()
            if _sh_pl is None:
                st.caption("Mode lokal: peta lokasi aktif setelah aplikasi terhubung ke database.")
            else:
                lok.tampil_gabungan(st, _sh_pl, str(_rahasia("google_maps_api_key", "")))

if tab_akt is not None and _akt_utama == "Per customer":
    with tab_akt:
        with st.expander("Tugas terbuka dengan customer", expanded=True):
            _tugas_terbuka_customer()
        cus_a = (df.assign(kunci=df["nama_customer"].map(kunci_nama)).drop_duplicates("kunci")
                   .sort_values("nama_customer", key=lambda s_: s_.str.upper()))
        nama_a = dict(zip(cus_a["kunci"], cus_a["nama_customer"]))
        if st.session_state.get("akt_buka") in nama_a:   # dipilih dari daftar lintas customer di bawah
            st.session_state["akt_cus"] = st.session_state.pop("akt_buka")
        st.session_state.pop("akt_buka", None)
        kunci_a = st.selectbox("Customer", list(nama_a), format_func=lambda k_: nama_a[k_], index=None,
                               placeholder="Ketik untuk mencari customer...", key="akt_cus")
        if kunci_a is None:
            st.info("Pilih customer untuk mengelola tugas, interaksi, keluhan, kontak, dan peluang penjualannya, atau lihat daftar terbuka lintas customer di bawah (klik satu baris untuk membuka customernya).")
            kunci_ok_a = set(cus_a["kunci"])
            hari_a = pd.Timestamp(hari_ini())
            tab_lt, tab_lk = st.tabs(["Tugas terbuka", "Keluhan terbuka"])
            with tab_lt:
                _tugas_lintas_customer()
            with tab_lk:
                try:
                    kl_a = muat_keluhan() if sambung_keluhan() is not None else pd.DataFrame()
                except Exception as e:
                    kl_a = pd.DataFrame()
                    st.warning(f"Keluhan gagal dimuat: {e}")
                if kl_a.empty:
                    st.caption("Belum ada keluhan.")
                else:
                    kl_a = kl_a[(kl_a["status"] != "Selesai") & kl_a["kunci"].isin(kunci_ok_a)].sort_values(["_rank", "tanggal"])
                    if kl_a.empty:
                        st.success("Tidak ada keluhan yang terbuka.")
                    else:
                        kk_a = pd.DataFrame({"Customer": kl_a["nama_customer"], "Keluhan": kl_a["judul"], "Prioritas": kl_a["prioritas"],
                                             "Status": kl_a["status"], "Tanggal": kl_a["tanggal"], "Penanggung jawab": kl_a["penanggung_jawab"]})
                        sel_k = st.dataframe(kk_a, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="akt_tbl_keluhan")
                        if sel_k.selection.rows:
                            st.session_state["akt_buka"] = kl_a.iloc[sel_k.selection.rows[0]]["kunci"]
                            st.session_state["akt_sub"] = "Keluhan"
                            st.rerun()
        else:
            r_a = cus_a[cus_a["kunci"] == kunci_a].iloc[0]
            serumpun_a = df[df["nama_customer"].map(kunci_nama) == kunci_a]
            inter_a = muat_interaksi()
            riwayat_a = inter_a[inter_a["kunci"] == kunci_a]
            st.caption(f"{r_a['nama_customer']} · marketing {r_a['marketing'] or '-'} · {len(serumpun_a)} jobsite")
            st.session_state.setdefault("akt_sub", "Interaksi")   # bagian yang dibuka pertama kali
            sub_a = st.radio("Bagian", ["Interaksi", "Tugas", "Keluhan", "Kontak", "Lokasi", "Peluang"], horizontal=True,
                             label_visibility="collapsed", key="akt_sub")
            if sub_a == "Tugas":
                bagian_tugas(r_a, kunci_a)
            elif sub_a == "Interaksi":
                bagian_interaksi(r_a, kunci_a, inter_a, riwayat_a)
            elif sub_a == "Keluhan":
                bagian_keluhan(kunci_a, r_a["nama_customer"], serumpun_a, riwayat_a, f"a{r_a['id']}")
            elif sub_a == "Kontak":
                bagian_kontak(kunci_a, r_a["nama_customer"], riwayat_a, f"a{r_a['id']}", serumpun_a)
            elif sub_a == "Lokasi":
                # PIC: kontak customer ini + semua kontak customer lain di grup yang sama
                _grp_a = {str(g_).strip() for g_ in serumpun_a["kd_group"] if str(g_).strip()}
                _kunci_grp = ({kunci_nama(n_) for n_ in df[df["kd_group"].astype(str).str.strip().isin(_grp_a)]["nama_customer"]}
                              if _grp_a else set()) | {kunci_a}
                _kt_all = muat_kontak()
                _kt_a = pd.concat([kontak_berlaku(kunci_a, serumpun_a), _kt_all[_kt_all["kunci"].isin(_kunci_grp)]])
                _pic_a = sorted({n_ for n_ in _kt_a[_kt_a["aktif"].str.strip().str.lower() != "tidak"]["nama_pic"] if str(n_).strip()},
                                key=str.lower)
                _sh_a = buka_sheet()
                lok.pakai_kunci_google(_rahasia("google_geocoding_key", "") or _rahasia("google_maps_api_key", ""))
                if _sh_a is None:
                    st.caption("Mode lokal: lokasi aktif setelah aplikasi terhubung ke database.")
                else:
                    lok.tampil(st, _sh_a, r_a["nama_customer"], kunci_a, _pic_a, pengguna,
                               boleh_ubah=bisa_input or bisa_edit)
            else:
                bagian_peluang(r_a, kunci_a)

if tab2 is not None:
    with tab2:
        cg = st.text_input("Cari grup", key="cg")
        g = grup[grup["nama_grup"].str.contains(cg, case=False, regex=False)] if cg else grup
        st.dataframe(g, hide_index=True, width="stretch",
                     column_config={"total_plafon": st.column_config.NumberColumn(
                         "Total plafon", format="localized")})
        if len(g):
            nama = g.set_index("kd_group")["nama_grup"]
            pilih = st.selectbox("Lihat anggota grup", g["kd_group"],
                                 format_func=lambda k: f"{k} — {nama[k]}")
            st.dataframe(cust[cust["kd_group"] == pilih][["nama_customer", "cara_bayar", "jumlah_jobsite", "plafon"]],
                         hide_index=True, width="stretch", column_config=PLAFON)

if tab3 is not None:
    with tab3:
        ws = sambung()
        if not bisa_input:
            st.info("Anda tidak memiliki hak input data.")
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

if tab_pengguna is not None:  # tab khusus admin
    with tab_pengguna:
        if st.toggle("Tampilkan riwayat login dan pemakaian CRM", key="riw_tampil"):
            tampil_riwayat_web()
            st.divider()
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
                                    [""] + sorted({x for x in df_semua["marketing"].unique() if x} | set(nama_marketing_permohonan())))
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
                opsi_mkb = [""] + sorted({x for x in df_semua["marketing"].unique() if x} | set(nama_marketing_permohonan()))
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

if tab_tugas is not None:
    with tab_tugas:
        ws_t = sambung_tugas()
        hari = pd.Timestamp(hari_ini())
        if ws_t is None:
            st.info("Mode lokal: tugas aktif setelah aplikasi terhubung ke Google Sheets.")
        else:
            tg = muat_tugas()
            if pengguna["peran"] != "admin":  # tugas customer yang boleh dilihat + tugas internal milik/untuk sendiri
                internal_ = (tg["nama_customer"].str.strip() == "") & ((tg["dibuat_oleh"] == pengguna["username"]) | (tg["ditugaskan_ke"] == pengguna["username"]))
                tg = tg[tg["kunci"].isin(set(df["nama_customer"].map(kunci_nama))) | internal_]
            tg_semua_t = tg
            _ti_edit = _tugas_internal_tabel(ws_t)

            if bisa_input:
                with st.expander("Buat tugas internal (tanpa customer)"):
                    peta_user_i = muat_user_aktif()
                    opsi_user_i = (sorted(peta_user_i) if pengguna["peran"] == "admin" else []) or [pengguna["username"]]
                    n_ti = st.session_state.get("n_tugas_int", 0)
                    with st.form(f"tugas_internal_{n_ti}"):
                        judul_i = st.text_input("Judul tugas (misalnya: rekap biaya bulan ini)")
                        i1_, i2_, i3_ = st.columns(3)
                        kat_i = i1_.selectbox("Kategori", KATEGORI_INTERNAL)
                        tempo_i = i2_.date_input("Jatuh tempo", value=hari_ini() + timedelta(days=3))
                        pemilik_i = i3_.selectbox("Ditugaskan ke", opsi_user_i,
                                                  index=opsi_user_i.index(pengguna["username"]) if pengguna["username"] in opsi_user_i else 0)
                        pencatat_ti = pilih_pencatat(st, f"pencatat_ti_{n_ti}")
                        lamp_i = st.file_uploader(f"Lampiran (opsional): PDF, JPG, atau PNG, maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file, hingga {MAKS_LAMPIRAN_TUGAS} file",
                                                  type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True, key=f"lamp_ti_{n_ti}")
                        if st.form_submit_button("Simpan tugas internal"):
                            tersimpan_i = []
                            try:
                                files_i = [(b.name, b.getvalue()) for b in (lamp_i or [])]
                                galat_i = galat_lampiran(files_i, untuk="tugas")
                                if galat_i:
                                    raise ValueError(" ".join(galat_i))
                                if not judul_i.strip():
                                    raise ValueError("Judul tugas wajib diisi.")
                                if files_i:
                                    tersimpan_i = unggah_lampiran(files_i, tempo_i.isoformat(), "tugas", f"Internal {kat_i}", kategori="Tugas")
                                tambah_tugas(ws_t, {"id_pelanggan": "", "nama_customer": "", "kategori": kat_i, "judul": judul_i.strip(),
                                                    "jatuh_tempo": tempo_i.isoformat(), "ditugaskan_ke": pemilik_i, "dibuat_oleh": pencatat_ti,
                                                    "lampiran": gabung_lampiran({}, tersimpan_i)})
                            except ValueError as e:
                                st.error(str(e))
                            except Exception as e:
                                if tersimpan_i:
                                    batalkan_unggahan(sesi_drive(), tersimpan_i)
                                st.error(f"Gagal menyimpan: {e}")
                            else:
                                muat_tugas.clear()
                                st.session_state["n_tugas_int"] = n_ti + 1
                                st.session_state["pesan"] = "Tugas internal tersimpan."
                                st.rerun()

            if bisa_edit and not tg_semua_t.empty:
                tg_bisa_t = tg_semua_t if pengguna["peran"] == "admin" else tg_semua_t[
                    (tg_semua_t["dibuat_oleh"] == pengguna["username"]) | (tg_semua_t["ditugaskan_ke"] == pengguna["username"])]
                if not tg_bisa_t.empty:
                    tg_bisa_t = tg_bisa_t.assign(_selesai=tg_bisa_t["status"] == "selesai").sort_values(["_selesai", "tempo"])
                    with st.expander("Ubah tugas (termasuk tugas internal)", expanded=_ti_edit):
                        label_tt = {i_: ("✓ " if s_ == "selesai" else "") + f"{j_ or 'tanpa tanggal'} · {(c_ or 'Internal ' + (k_ or 'Umum'))[:25]} · {u_[:40]}"
                                    for i_, j_, u_, s_, c_, k_ in zip(tg_bisa_t["id"], tg_bisa_t["jatuh_tempo"], tg_bisa_t["judul"], tg_bisa_t["status"],
                                                                      tg_bisa_t["nama_customer"], tg_bisa_t["kategori"])}
                        id_tt = st.selectbox("Pilih tugas", list(label_tt), format_func=lambda i_: label_tt[i_], key="pilih_tugas_tab")
                        t_x = tg_bisa_t[tg_bisa_t["id"] == id_tt].iloc[0]
                        interna_ = not t_x["nama_customer"].strip()
                        opsi_x = sorted(muat_user_aktif()) if pengguna["peran"] == "admin" else [pengguna["username"]]
                        if t_x["ditugaskan_ke"] and t_x["ditugaskan_ke"] not in opsi_x:
                            opsi_x.append(t_x["ditugaskan_ke"])
                        opsi_x = opsi_x or [pengguna["username"]]
                        tempo_x0 = pd.to_datetime(t_x["jatuh_tempo"], errors="coerce")
                        ada_lx = daftar_lampiran(t_x)
                        if ada_lx:
                            st.caption("Lampiran saat ini")
                            tombol_unduh_dokumen({"id": t_x["id"], "berkas": t_x["lampiran"]}, "tugas_ex")
                        with st.form(f"ubah_tugas_tab_{id_tt}"):
                            judul_x = st.text_input("Judul tugas", value=t_x["judul"])
                            x1_, x2_, x3_ = st.columns(3)
                            tempo_x = x1_.date_input("Jatuh tempo", value=hari_ini() if pd.isna(tempo_x0) else tempo_x0.date())
                            pemilik_x = x2_.selectbox("Ditugaskan ke", opsi_x, index=opsi_x.index(t_x["ditugaskan_ke"]) if t_x["ditugaskan_ke"] in opsi_x else 0)
                            status_x = x3_.selectbox("Status", ["belum", "selesai"], index=1 if t_x["status"] == "selesai" else 0)
                            if interna_:
                                kat_opsi = KATEGORI_INTERNAL + ([t_x["kategori"]] if t_x["kategori"] and t_x["kategori"] not in KATEGORI_INTERNAL else [])
                                kat_x = st.selectbox("Kategori", kat_opsi, index=kat_opsi.index(t_x["kategori"]) if t_x["kategori"] in kat_opsi else kat_opsi.index("Umum"))
                            lamp_x = st.file_uploader(f"Tambah lampiran (opsional): PDF, JPG, atau PNG, maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file, hingga {MAKS_LAMPIRAN_TUGAS} file",
                                                      type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True,
                                                      key=f"lamp_tx_{id_tt}_{st.session_state.get('n_lamp_tx', 0)}")
                            if st.form_submit_button("Simpan perubahan"):
                                tersimpan_x = []
                                try:
                                    files_x = [(b.name, b.getvalue()) for b in (lamp_x or [])]
                                    galat_x = galat_lampiran(files_x, sudah=len(ada_lx), untuk="tugas")
                                    if galat_x:
                                        raise ValueError(" ".join(galat_x))
                                    isi_x = {"judul": judul_x.strip(), "jatuh_tempo": tempo_x.isoformat(), "ditugaskan_ke": pemilik_x}
                                    if interna_:
                                        isi_x["kategori"] = kat_x
                                    if status_x != t_x["status"]:
                                        isi_x["status"] = status_x
                                    if files_x:
                                        folder_x = t_x["nama_customer"] if not interna_ else f"Internal {kat_x}"
                                        tersimpan_x = unggah_lampiran(files_x, tempo_x.isoformat(), "tugas", folder_x, sudah=len(ada_lx), kategori="Tugas")
                                        isi_x["lampiran"] = gabung_lampiran(t_x, tersimpan_x)
                                    ubah_tugas(ws_t, id_tt, isi_x, pengguna["username"])
                                except ValueError as e:
                                    if tersimpan_x:
                                        batalkan_unggahan(sesi_drive(), tersimpan_x)
                                    st.error(str(e))
                                except Exception as e:
                                    if tersimpan_x:
                                        batalkan_unggahan(sesi_drive(), tersimpan_x)
                                    st.error(f"Gagal menyimpan: {e}")
                                else:
                                    muat_tugas.clear()
                                    st.session_state["n_lamp_tx"] = st.session_state.get("n_lamp_tx", 0) + 1
                                    st.session_state["pesan"] = "Tugas diperbarui."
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

if tab2 is not None:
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
                                 "Total plafon", format="localized")})

if tab_sj is not None:
    with tab_sj:
        ws_sj = sambung_sj()
        if ws_sj is None:
            st.info("Mode lokal: menu Penjualan & Pengiriman aktif setelah aplikasi terhubung ke Google Sheets.")
        else:
            sj_df = muat_sj()
            dok_po = muat_dokumen()
            kunci_boleh = set(df["nama_customer"].map(kunci_nama))
            if pengguna["peran"] != "admin":  # non-admin hanya melihat customer yang boleh ia lihat
                sj_df = sj_df[sj_df["n_cus"].map(kunci_nama).isin(kunci_boleh)]
                dok_po = dok_po[dok_po["kunci"].isin(kunci_boleh)]
            sj_list = sj_df.to_dict("records")
            pos = daftar_po(dok_po.to_dict("records"))
            peta_po = {p["id"]: p for p in pos}
            terk = terkirim_per_po(sj_list)
            mhn_l = muat_pen("Permohonan").to_dict("records")
            cocok_ref, po_hilang, bentrok_ref = tautan_nomor_po(sj_list, mhn_l, pos)
            peta_mk_sj = df.assign(kunci=df["nama_customer"].map(kunci_nama)).drop_duplicates("kunci").set_index("kunci")["marketing"]
            peta_mkt = _peta_marketing()   # pemetaan nama marketing (admin); bawaan: nama apa adanya
            mkt_kwt = {}   # marketing per kwitansi = n_mkt permohonan pertama (nomor urut terkecil) yang terisi
            for m_ in sorted(mhn_l, key=lambda x: (str(x.get("no_kwt", "")), str(x.get("nourut", "")).zfill(8))):
                if str(m_.get("no_kwt", "")).strip() and mm.baku(m_.get("n_mkt"), peta_mkt):
                    mkt_kwt.setdefault(str(m_["no_kwt"]).strip(), mm.baku(m_.get("n_mkt"), peta_mkt))
            mk_kw = lambda no_, nama_: mkt_kwt.get(str(no_).strip(), "") or mm.baku(peta_mk_sj.get(kunci_nama(nama_), ""), peta_mkt)

            def label_po(p):
                sisa = "" if p["kg"] is None else f" · sisa {fmt_angka_id(p['kg'] - terk.get(p['id'], 0.0))} kg"
                return f"#{p['id']} {p['no_po'] or '(tanpa nomor)'} · {p['customer']}{sisa}"

            n_batal = sum(1 for s in sj_list if sj_batal(s))
            n_belum = sum(1 for s in sj_list if not s["id_po_dok"].strip() and not sj_batal(s))
            tombol_muat_ulang("sj_muat_ulang")
            tampil = pilih_menu if pilih_menu in MENU_PISAH else st.session_state["nav_sub"]   # dipilih lewat submenu di sidebar
            if tampil not in ("Piutang", "Rekap Hutang", "Stok harian", "Isi Kilang", "Rencana vs realisasi", "Kinerja marketing"):
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Surat jalan", len(sj_list) - n_batal)
                m2.metric("Belum dicocokkan", n_belum)
                m3.metric("PO tercatat", len(pos))
                m4.metric("Batal", n_batal)
            if tampil not in ("Rekap Hutang", "Isi Kilang"):   # Isi Kilang: judul halaman sudah cukup
                st.subheader(tampil)

            if tampil == "Cocokkan":
                if po_hilang:
                    with st.expander(f"⚠ {len(po_hilang)} nomor PO di permohonan kwitansi belum ada di menu Dokumen"):
                        st.caption("Unggah PO ini di menu Dokumen (jenis PO) agar surat jalannya bisa ditautkan otomatis.")
                        st.dataframe(pd.DataFrame([{"Nomor PO": r_, "Customer": c_, "Surat jalan": len(n_), "No. SJ": ", ".join(n_)}
                                                   for r_, c_, n_ in po_hilang]), hide_index=True, width="stretch")
                if bentrok_ref:
                    with st.expander(f"⚠ {len(bentrok_ref)} tautan manual berbeda dengan nomor PO di permohonan"):
                        st.dataframe(pd.DataFrame([{"No. SJ": n_, "PO tertaut": label_po(peta_po[a_]) if a_ in peta_po else a_,
                                                    "PO menurut permohonan": label_po(peta_po[b_])} for n_, a_, b_ in bentrok_ref]),
                                     hide_index=True, width="stretch")
                belum = [s for s in sj_list if not s["id_po_dok"].strip() and not sj_batal(s)]
                if not belum:
                    st.success("Semua surat jalan sudah dicocokkan dengan PO." if sj_list else "Belum ada surat jalan. Buka tampilan Impor.")
                elif not pos:
                    st.warning("Belum ada dokumen PO di menu Dokumen, jadi belum ada yang bisa dicocokkan.")
                else:
                    terk_a = dict(terk)
                    for s_ in belum:
                        if s_["no_do"] in cocok_ref:
                            terk_a[cocok_ref[s_["no_do"]]] = terk_a.get(cocok_ref[s_["no_do"]], 0.0) + kg_hitung(s_)
                    saran = saran_massal([s_ for s_ in belum if s_["no_do"] not in cocok_ref], pos, terk_a)
                    if cocok_ref:
                        st.success(f"{len(cocok_ref)} surat jalan sudah pasti cocok lewat nomor PO di permohonan kwitansi.")
                    st.caption("Kolom PO sudah terisi untuk yang pasti (nomor PO sama) dan saran yang yakin (customer dan harga sama, "
                               "atau PO satu-satunya). Periksa, ganti bila perlu, isi baris yang kosong, lalu simpan sekaligus.")
                    cust = st.multiselect("Customer", sorted({s["n_cus"] for s in belum}), key="sj_f_cust")
                    peta_label = {label_po(p): p["id"] for p in pos}
                    baris = []
                    for s in sorted(belum, key=lambda x: (x["tgl_do"], x["no_do"])):
                        if cust and s["n_cus"] not in cust:
                            continue
                        sr = saran.get(s["no_do"])
                        pasti = cocok_ref.get(s["no_do"])
                        baris.append({"PO": label_po(peta_po[pasti]) if pasti else (label_po(peta_po[sr[0]]) if sr and sr[1] else None),
                                      "No. SJ": s["no_do"],
                                      "Tgl kirim": s["tgl_do"], "Customer": s["n_cus"], "Jobsite": s["njobsite"],
                                      "Kg": kg_hitung(s), label_harga(): angka_sj(s["harga_po"]),
                                      **({"Harga per kg": harga_kg(s["harga_po"])} if kg_per_satuan(produk_aktif()) != 1 else {}),
                                      "Saran": "Pasti (nomor PO)" if pasti else (("Yakin" if sr and sr[1] else f"Periksa ({sr[2]} PO)")
                                                                              if sr else "Tidak ada PO customer ini")})
                    tabel = pd.DataFrame(baris)
                    if tabel.empty:
                        st.info("Tidak ada surat jalan untuk filter ini.")
                    else:
                        n_e = st.session_state.get("n_sj_ed", 0)
                        edit = st.data_editor(
                            tabel, hide_index=True, width="stretch", key=f"sj_ed_{n_e}", num_rows="fixed",
                            disabled=[c for c in tabel.columns if c != "PO"] if bisa_edit else True,
                            column_config={"PO": st.column_config.SelectboxColumn("Tautkan ke PO", options=list(peta_label), width="large"),
                                           "Kg": st.column_config.NumberColumn(format="localized"),
                                           label_harga(): st.column_config.NumberColumn(format="localized"),
                                           "Harga per kg": st.column_config.NumberColumn(format="localized")})
                        pilih_sj = {r["No. SJ"]: peta_label[r["PO"]] for _, r in edit.iterrows() if r["PO"] in peta_label}
                        if bisa_edit:
                            if st.button(f"Simpan {len(pilih_sj)} tautan", type="primary", disabled=not pilih_sj):
                                try:
                                    atur_tautan(ws_sj, pilih_sj, pengguna["username"])
                                except Exception as e:
                                    st.error(f"Gagal menyimpan: {e}")
                                else:
                                    muat_sj.clear()
                                    st.session_state["n_sj_ed"] = n_e + 1
                                    st.session_state["pesan"] = f"{len(pilih_sj)} surat jalan ditautkan ke PO."
                                    st.rerun()
                        else:
                            st.info("Akun Anda hanya boleh melihat. Tautan disimpan oleh pengguna dengan hak edit.")

            elif tampil == "Siklus penagihan":
                kwt_l, byr_l, ttk_l = (muat_pen(j_).to_dict("records") for j_ in ("Kwitansi", "Pembayaran", "TandaTerima"))
                if not (mhn_l or kwt_l):
                    st.info("Data permohonan kwitansi, kwitansi, pembayaran, dan tanda terima belum diimpor. Buka tampilan Impor "
                            "dan unggah DBT002_mhn, DBT003, DBT004, dan DBT005.")
                sik = bangun_siklus(sj_list, mhn_l, kwt_l, byr_l, ttk_l, hari_ini(), mkt_sj=mkt_sj_dari(sj_list, unit_aktif(), produk_aktif()))
                if not sik:
                    st.info("Belum ada surat jalan. Buka tampilan Impor.")
                else:
                    hit = hitung_tahap(sik)
                    for c_, t_ in zip(st.columns(len(TAHAP_SIKLUS)), TAHAP_SIKLUS):
                        c_.metric(f"Tunggu {t_.lower()}", hit[t_])
                    st.caption(f"Selesai (kwitansi lunas dan tanda terima ada): {hit['Selesai']} · tanpa kwitansi: {hit['Tanpa kwitansi']}")
                    for r_ in sik:
                        r_["mkt"] = mm.baku(r_["n_mkt"], peta_mkt) or mm.baku(peta_mk_sj.get(kunci_nama(r_["n_cus"]), ""), peta_mkt)
                    g1, g2, g3 = st.columns([3, 3, 2])
                    tahap_p = g1.multiselect("Sedang menunggu", TAHAP_SIKLUS, default=TAHAP_SIKLUS, key="sk_tahap")
                    mk_opsi = sorted({r_["mkt"] for r_ in sik if r_["mkt"]})
                    mk_p = g2.multiselect("Marketing", mk_opsi, key="sk_mk")
                    batas = g3.number_input("Tertahan lebih dari (hari)", 0, 90, 3, key="sk_batas")
                    cari_sk = st.text_input("Cari nomor SJ, customer, jobsite, nomor kwitansi", key="sk_cari")
                    cek = lambda b_: "✅" if b_ else "⏳"
                    baris = []
                    for r_ in sik:
                        if r_["menunggu"] not in tahap_p or (mk_p and r_["mkt"] not in mk_p):
                            continue
                        if cari_sk and cari_sk.lower() not in " ".join([r_["no_do"], r_["n_cus"], r_["njobsite"], r_["no_kwt"]]).lower():
                            continue
                        po_ = peta_po.get(r_["id_po_dok"])
                        baris.append({"⚠": "⚠" if (r_["hari"] or 0) > batas else "", "No. SJ": r_["no_do"], "Customer": r_["n_cus"],
                                      "Jobsite": r_["njobsite"], "Tgl kirim": r_["tgl_do"], "Kg": r_["kg"],
                                      "PO": (po_["no_po"] or f"#{po_['id']}") if po_ else "",
                                      "Bongkar": cek(r_["bongkar"]), "Permohonan": cek(r_["permohonan"]), "Kwitansi": cek(r_["kwitansi"]),
                                      "Tanda terima": cek(r_["tanda_terima"]), "Bayar": r_["bayar"],
                                      "Menunggu": r_["menunggu"], "Hari": r_["hari"], "No. kwitansi": r_["no_kwt"],
                                      "Nilai kwitansi": r_["nilai_kwt"], "Terbayar": r_["terbayar"], "Marketing": r_["mkt"]})
                    tsk = pd.DataFrame(baris)
                    if tsk.empty:
                        st.info("Tidak ada surat jalan untuk filter ini.")
                    else:
                        tsk = tsk.sort_values("Hari", ascending=False, na_position="last")
                        st.caption(f"{len(tsk)} surat jalan · ⚠ = tertahan lebih dari {batas} hari di tahap yang sedang ditunggu")
                        st.dataframe(tsk, hide_index=True, width="stretch",
                                     column_config={"Kg": st.column_config.NumberColumn(format="localized"),
                                                    "Nilai kwitansi": st.column_config.NumberColumn(format="localized"),
                                                    "Terbayar": st.column_config.NumberColumn(format="localized")})
                        st.download_button("Unduh CSV", tsk.to_csv(index=False).encode("utf-8-sig"), "siklus_penagihan.csv", "text/csv")

            elif tampil == "Rekap Hutang":
                import rekap_hutang as rh_
                kwt_l, byr_l, ttk_l = (muat_pen(j_).to_dict("records") for j_ in ("Kwitansi", "Pembayaran", "TandaTerima"))
                sik_rh = bangun_siklus(sj_list, mhn_l, kwt_l, byr_l, ttk_l, hari_ini(), mkt_sj=mkt_sj_dari(sj_list, unit_aktif(), produk_aktif()))
                plf_rh = dict(zip(df["nama_customer"].map(kunci_nama), df["plafon"]))
                # limit dari DBM001 unit+produk ini menang, termasuk limit 0 (customer uang muka); data pelanggan hanya cadangan
                limit_rh, _ = limit_pada(muat_pen("LimitCus").to_dict("records"), hari_ini())
                um_rh, _ = limit_pada(muat_pen("LimitCus").to_dict("records"), hari_ini(), "u_muka")
                rh_.tampil(st, pd, buka_sheet(), sik_rh, mhn_l, kwt_l, byr_l, kunci_nama,
                           lambda i_: label_po(peta_po[i_]) if i_ in peta_po else "",
                           lambda k_: limit_rh[k_] if k_ in limit_rh else plf_rh.get(k_, 0), pengguna, bisa_edit, hari_ini(),
                           uang_muka_dari=lambda k_: um_rh.get(k_, 0.0),
                           tambahan={kunci_nama(n_): n_ for n_ in df["nama_customer"] if _nama_up and kunci_nama(n_) in _nama_up},
                           unit=unit_aktif(), produk=produk_aktif())
            elif tampil == "Piutang":
                kwt_l, byr_l, ttk_l = (muat_pen(j_).to_dict("records") for j_ in ("Kwitansi", "Pembayaran", "TandaTerima"))
                if not kwt_l:
                    st.info("Data kwitansi belum diimpor. Buka tampilan Impor dan unggah DBT003, DBT004, dan DBT005.")
                else:
                    nama_kcus = {**{str(r_["k_cus"]): r_["n_cus"] for r_ in sj_list if r_["k_cus"]},
                                 **dict(zip(df["id"].astype(str), df["nama_customer"]))}
                    jt_num = pd.to_numeric(df["jt_tempo"], errors="coerce")
                    jt_kcus = {str(i_): int(j_) for i_, j_ in zip(df["id"], jt_num) if pd.notna(j_) and j_ > 0}
                    limit_k = df.assign(k_=df["nama_customer"].map(kunci_nama), p_=pd.to_numeric(df["plafon"], errors="coerce")).groupby("k_")["p_"].max()
                    bag_pi = st.radio("Bagian", ["Piutang", "Pemakaian plafon"], horizontal=True, key="pi_bagian",
                                      label_visibility="collapsed")
                    n1, n2, n3, n4 = st.columns([2, 2, 3, 3])
                    sd = n1.date_input("Sampai tanggal", value=hari_ini(), key="pi_sd")
                    limit_k, bln_limit = limit_pada(muat_pen("LimitCus").to_dict("records"), sd)
                    um_k, _ = limit_pada(muat_pen("LimitCus").to_dict("records"), sd, "u_muka")
                    mode_pi = (n2.radio("Tampilan piutang", ["Rekap", "Detail"], horizontal=True, key="pi_mode")
                               if bag_pi == "Piutang" else "Plafon & piutang")
                    dasar_pi = n3.radio("Umur piutang dihitung dari", ["Tanggal kwitansi", "Tanggal tanda terima"], horizontal=True, key="pi_dasar",
                                        help="Tanggal kwitansi = sama seperti laporan Analisa Posisi Piutang di sistem internal.")
                    tampil_lunas = True   # baris yang sudah lunas sebelum bulan ini sudah disaring di bangun_piutang; sisanya (ada saldo awal atau kwitansi dibuka bulan ini) selalu tampil
                    piu, um_l = bangun_piutang(tambah_piutang_lama(kwt_l, unit_aktif(), produk_aktif()), byr_l, ttk_l, nama_kcus, jt_kcus, sd)
                    if pengguna["peran"] != "admin":
                        piu = [p_ for p_ in piu if kunci_nama(p_["customer"]) in kunci_boleh]
                        um_l = [u_ for u_ in um_l if kunci_nama(u_["customer"]) in kunci_boleh]
                    q1, q2, q3 = st.columns([3, 3, 2])
                    cari_pi = q1.text_input("Cari customer atau nomor kwitansi", key="pi_cari")
                    mk_pi = q2.multiselect("Marketing", sorted({mk_kw(p_["no_kwt"], p_["customer"]) for p_ in piu} - {""}), key="pi_mk",
                                           help="Marketing yang melakukan transaksi (n_mkt di permohonan kwitansi); bila kosong, marketing di data pelanggan.")
                    q3.write("")
                    hanya_90 = q3.checkbox("Hanya umur > 90 hari", key="pi_90", help="Hanya kwitansi belum lunas yang umurnya lebih dari 90 hari sejak tanggal kwitansi. Angka ringkasan di bawah ikut menyesuaikan.")
                    def lolos(nama_, no_=""):
                        if cari_pi and cari_pi.lower() not in f"{nama_} {no_}".lower():
                            return False
                        return not mk_pi or mk_kw(no_, nama_) in mk_pi
                    piu = [p_ for p_ in piu if lolos(p_["customer"], p_["no_kwt"])]
                    if hanya_90:
                        piu = [p_ for p_ in piu if not p_["lunas"] and p_["umur_kwt"] > 90]
                        st.warning("Filter aktif: hanya kwitansi belum lunas dengan umur lebih dari 90 hari sejak tanggal kwitansi. Matikan centang \"Hanya umur > 90 hari\" untuk melihat semua piutang.")
                    um_l = [u_ for u_ in um_l if lolos(u_["customer"], u_["no_kwt"])]
                    bel = [p_ for p_ in piu if not p_["lunas"]]
                    um_belum = [u_ for u_ in um_l if u_["status"] != "Penuh"]
                    awal_b = sd.replace(day=1)
                    sw, sdb, stb = (sum(p_[k_] for p_ in piu) for k_ in ("awal", "dibuka", "total_bayar"))
                    if bag_pi == "Piutang":
                        m1_, m2_, m3_, m4_, m5_ = st.columns(5)
                        m1_.metric("Total penjualan", rp(sdb))
                        m2_.metric("Total pembayaran", rp(stb))
                        m3_.metric("Total piutang (saldo akhir)", rp(sum(p_["sisa"] for p_ in bel)))
                        m4_.metric("Piutang > 90 hari", rp(sum(p_["sisa"] for p_ in bel if p_["umur_kwt"] > 90)))
                        m5_.metric("Kwitansi belum lunas", len(bel))
                        st.caption(f"Periode {awal_b.strftime('%d-%m-%Y')} s.d. {sd.strftime('%d-%m-%Y')}: saldo awal {rp(sw)} + kwitansi dibuka {rp(sdb)} "
                                   f"- total bayar {rp(stb)} = saldo akhir {rp(sw + sdb - stb)}. Saldo awal = sisa kwitansi sebelum {awal_b.strftime('%d-%m-%Y')}; "
                                   "kwitansi dibuka = kwitansi bertanggal dalam bulan ini sampai tanggal di atas; pembayaran dihitung dari tanggal bayar. "
                                   "Jatuh tempo = tanggal tanda terima + jt_tempo customer di data pelanggan (tanpa jt_tempo tidak dihitung lewat tempo).")
                        st.caption("Kelebihan bayar pada sebuah kwitansi (saldo awal negatif) dikurangkan dari kwitansi customer yang sama bernomor berurutan, "
                                   "mis. KKJC2512036/I kelebihan bayar Rp39.710.961 menutup sisa KKJC2512037/I. Kelebihan yang tidak punya pasangan tidak ditampilkan.")
                        st.caption(f"Piutang menghitung semua kwitansi sejak {TAHUN_PIUTANG} yang masih punya saldo pada tanggal laporan (kwitansi lama yang sudah lunas tidak tampil).")
                    bk_cols = ([BELUM_TTK_UMUR] if dasar_pi == "Tanggal tanda terima" else []) + BUCKET_UMUR
                    nm_ang = ["Saldo awal", "Kwitansi dibuka", "Pembayaran", "Adm biaya", "Total bayar", "Saldo akhir"]
                    tampil_pi = piu if tampil_lunas else bel
                    if mode_pi == "Plafon & piutang":
                        # satu tabel: customer yang masih punya piutang di atas, customer berplafon tanpa piutang di bawahnya
                        detail, ringkas_u = [], []
                        plf_crm = df.assign(k_=df["nama_customer"].map(kunci_nama),
                                            p_=pd.to_numeric(df["plafon"], errors="coerce")).groupby("k_")["p_"].max()
                        kol_umur = "umur_kwt" if dasar_pi == "Tanggal kwitansi" else "umur"
                        rk_ = {}
                        for p_ in bel:
                            if p_["sisa"] <= 1000:
                                continue
                            g_ = rk_.setdefault(p_["customer"], {"piutang": 0.0, "kwitansi": 0, "terlama": None, "kwt_terlama": ""})
                            g_["piutang"] += p_["sisa"]
                            g_["kwitansi"] += 1
                            u_ = p_.get(kol_umur)
                            if u_ is not None and (g_["terlama"] is None or u_ > g_["terlama"]):
                                g_["terlama"], g_["kwt_terlama"] = u_, p_["no_kwt"]

                        def _plafon(k_):
                            if k_ in limit_k:   # limit DBM001 menang walau 0 (customer uang muka tanpa plafon)
                                return float(limit_k[k_] or 0)
                            return float(plf_crm.get(k_, 0) or 0)
                        br_ = []
                        for c_, g_ in rk_.items():
                            plf_ = _plafon(kunci_nama(c_))
                            sisa_ = plf_ - g_["piutang"] if plf_ > 0 else None
                            status_ = ("Tanpa plafon" if plf_ <= 0 else "Melebihi plafon" if sisa_ < 0
                                       else "Hampir habis (< 10%)" if sisa_ < 0.1 * plf_ else "Aman")
                            br_.append({"customer": c_, "plafon": plf_, "piutang": g_["piutang"], "sisa_plafon": sisa_,
                                        "pakai": (100 * g_["piutang"] / plf_) if plf_ > 0 else None,
                                        "terlama": int(g_["terlama"]) if g_["terlama"] is not None else None,
                                        "kwt_terlama": g_["kwt_terlama"], "kwitansi": g_["kwitansi"], "status": status_,
                                        "uang_muka": float(um_k.get(kunci_nama(c_), 0) or 0)})
                        nama_k_ = {}
                        for n_ in df["nama_customer"]:
                            nama_k_.setdefault(kunci_nama(n_), n_)
                        sudah_ = {kunci_nama(c_) for c_ in rk_}
                        tanpa_ = []
                        for k_ in set(limit_k) | set(plf_crm.index):
                            if not k_ or k_ in sudah_:
                                continue
                            plf_, nm_ = _plafon(k_), nama_k_.get(k_, k_)
                            if plf_ <= 0 or (pengguna["peran"] != "admin" and k_ not in kunci_boleh) or not lolos(nm_):
                                continue
                            tanpa_.append({"customer": nm_, "plafon": plf_, "piutang": 0.0, "sisa_plafon": plf_, "pakai": 0.0,
                                           "terlama": None, "kwt_terlama": "", "kwitansi": 0, "status": "Tanpa piutang",
                                           "uang_muka": float(um_k.get(k_, 0) or 0)})
                        if not br_ and not tanpa_:
                            st.success("Tidak ada customer berpiutang atau berplafon untuk filter ini.")
                        else:
                            ur_pp = st.radio("Urutkan customer berpiutang", ["Sisa plafon terkecil", "Piutang terbesar", "Umur terlama", "Nama customer"],
                                             horizontal=True, key="pi_pp_urut")
                            tp_ = pd.DataFrame(br_, columns=list(tanpa_[0]) if tanpa_ else None)
                            if len(tp_):
                                tp_ = {"Sisa plafon terkecil": lambda d_: d_.sort_values("sisa_plafon", na_position="last"),
                                       "Piutang terbesar": lambda d_: d_.sort_values("piutang", ascending=False),
                                       "Umur terlama": lambda d_: d_.sort_values("terlama", ascending=False, na_position="last"),
                                       "Nama customer": lambda d_: d_.sort_values("customer", key=lambda x_: x_.str.upper())}[ur_pp](tp_)
                            tn_ = pd.DataFrame(tanpa_).sort_values("plafon", ascending=False) if tanpa_ else pd.DataFrame(columns=tp_.columns)
                            semua_ = pd.concat([tp_, tn_], ignore_index=True)
                            pp1, pp2, pp3, pp4, pp5 = st.columns(5)
                            pp1.metric("Total plafon", rp_ringkas(float(semua_["plafon"].sum())))
                            pp2.metric("Total piutang", rp_ringkas(float(tp_["piutang"].sum()) if len(tp_) else 0))
                            pp3.metric("Sisa plafon", rp_ringkas(float(pd.to_numeric(semua_["sisa_plafon"], errors="coerce").sum())),
                                       help="Jumlah sisa plafon semua customer berplafon (plafon dikurangi piutangnya). "
                                            "Piutang customer tanpa plafon tidak ikut dikurangkan.")
                            pp4.metric("Customer berpiutang", len(tp_))
                            pp5.metric("Berplafon, tanpa piutang", len(tn_))

                            def _warna_pp(r_):
                                w_ = {"Melebihi plafon": "background-color:#fde2e1", "Hampir habis (< 10%)": "background-color:#fff4d6",
                                      "Tanpa piutang": "color:#6b7280"}.get(r_["status"], "")
                                return [w_] * len(r_)
                            semua_.insert(0, "no", range(1, len(semua_) + 1))
                            rp_cfg = lambda judul: st.column_config.NumberColumn(judul, format="localized")
                            st.dataframe(semua_.style.apply(_warna_pp, axis=1), hide_index=True, width="stretch",
                                         column_config={"no": st.column_config.NumberColumn("No", width="small"), "customer": "Customer",
                                                        "plafon": rp_cfg("Plafon"), "piutang": rp_cfg("Piutang"),
                                                        "sisa_plafon": rp_cfg("Sisa plafon"),
                                                        "pakai": st.column_config.NumberColumn("Terpakai (%)", format="%.0f%%"),
                                                        "terlama": st.column_config.NumberColumn("Umur terlama (hari)", format="%d"),
                                                        "kwt_terlama": "Kwitansi terlama", "kwitansi": "Kwitansi belum lunas", "status": "Status",
                                                        "uang_muka": rp_cfg("Uang muka")})
                            st.caption(f"Urutan: {len(tp_)} customer berpiutang di atas (urut {ur_pp.lower()}), lalu {len(tn_)} customer berplafon "
                                       f"tanpa piutang (abu-abu, urut plafon terbesar). Piutang = sisa kwitansi belum lunas s.d. {sd.strftime('%d-%m-%Y')}; "
                                       f"umur terlama dihitung dari {dasar_pi.lower()}. Plafon dari limit kredit sistem (dbm001"
                                       + (f", bulan {bln_limit[4:]}-{bln_limit[:4]}" if bln_limit else "") + "); bila kosong, dari plafon di data pelanggan CRM. "
                                       "Merah = melebihi plafon; kuning = sisa kurang dari 10% plafon.")
                    elif mode_pi == "Rekap":
                        ringkas_u = [g_ for g_ in ringkas_umur_piutang(piu, dasar_pi) if tampil_lunas or g_["total"] > 1000]
                        if not ringkas_u:
                            st.success("Tidak ada piutang yang belum lunas untuk filter ini.")
                        else:
                            tu = pd.DataFrame(sorted(ringkas_u, key=lambda g_: g_["customer"].upper()))   # urut nama seperti laporan sistem (huruf besar, spasi sebelum titik)
                            tu["limit"] = tu["customer"].map(lambda n_: limit_k.get(kunci_nama(n_), 0.0))
                            st.caption(f"Limit kredit dari master customer (dbm001) folder bulan {bln_limit[4:]}-{bln_limit[:4]}." if bln_limit else
                                       "Limit kredit kosong: impor folder bulan yang berisi dbm001.dbf (menu Impor) supaya terisi.")
                            tot_baris = {"customer": "GRAND TOTAL", **{k_: tu[k_].sum() for k_ in ["limit", "awal", "dibuka", "pembayaran", "adm", "total_bayar", "total", "lewat_tempo", "kwitansi", *bk_cols]},
                                         "terlama": None}
                            kol_u = ["customer", "limit", "awal", "dibuka", "pembayaran", "adm", "total_bayar", "total", *bk_cols, "kwitansi", "terlama", "lewat_tempo"]
                            tampil_u = pd.concat([tu[kol_u], pd.DataFrame([tot_baris])[kol_u]], ignore_index=True)
                            tampil_u.insert(0, "no", [str(i_ + 1) for i_ in range(len(tu))] + [""])
                            rp_cfg = lambda judul: st.column_config.NumberColumn(judul, format="localized")
                            selp = st.dataframe(
                                tampil_u.style.apply(_sorot_gt, axis=1).format(na_rep="", subset=["terlama"]), hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="pi_tbl",
                                column_config={"no": st.column_config.TextColumn("No", width="small"), "customer": "Customer", "limit": rp_cfg("Limit kredit"), "awal": rp_cfg("Saldo awal"),
                                               "dibuka": rp_cfg("Kwitansi dibuka"), "pembayaran": rp_cfg("Pembayaran"), "adm": rp_cfg("Adm biaya"),
                                               "total_bayar": rp_cfg("Total bayar"), "total": rp_cfg("Saldo akhir"),
                                               "kwitansi": "Kwitansi belum lunas", "terlama": "Terlama (hari sejak tanda terima)",
                                               "lewat_tempo": rp_cfg("Lewat tempo"), **{b_: rp_cfg(b_) for b_ in bk_cols}})
                            pilih_c = tu.iloc[selp.selection.rows[0]]["customer"] if selp.selection.rows and selp.selection.rows[0] < len(tu) else None
                            st.markdown("**Rincian kwitansi**" + (f" · {pilih_c}" if pilih_c else " (semua; klik satu baris customer untuk menyaring)"))
                            detail = [p_ for p_ in tampil_pi if not pilih_c or p_["customer"] == pilih_c]
                    else:
                        detail = tampil_pi
                        if not detail:
                            st.success("Tidak ada piutang yang belum lunas untuk filter ini.")
                    if detail and (mode_pi == "Detail" or (mode_pi == "Rekap" and ringkas_u)):
                        kunci_b = "bucket" if dasar_pi == "Tanggal kwitansi" else "bucket_ttk"
                        angka_cols = ["nilai", "terbayar", "awal", "dibuka", "pembayaran", "adm", "total_bayar", "sisa"]
                        baris_d, grup = [], {}
                        for p_ in sorted(detail, key=lambda x: (x["customer"], x["tgl_kwt"], x["no_kwt"])):
                            grup.setdefault(p_["customer"], []).append(p_)
                        for no_g, (nama_g, ps_) in enumerate(grup.items(), 1):
                            for i_p, p_ in enumerate(ps_):
                                baris_d.append({"No": str(no_g) if i_p == 0 else "", "Customer": p_["customer"], "Marketing": mk_kw(p_["no_kwt"], p_["customer"]),
                                                "No. kwitansi": p_["no_kwt"], "Jenis": p_["jenis"], "Tgl kwitansi": p_["tgl_kwt"],
                                                "Tgl tanda terima": p_["tgl_ttk"], "Nilai": p_["nilai"], "Terbayar": p_["terbayar"],
                                                "Saldo awal": p_["awal"], "Kwitansi dibuka": p_["dibuka"], "Tgl bayar": p_["tgl_bayar"],
                                                "Pembayaran": p_["pembayaran"], "Adm biaya": p_["adm"], "Total bayar": p_["total_bayar"],
                                                "Saldo akhir": p_["sisa"], "Jatuh tempo (hari)": p_["jt_hari"], "Jatuh tempo": p_["jatuh_tempo"],
                                                "Lewat (hari)": p_["lewat"], "Umur TTK (hari)": p_["umur"],
                                                **{b_: (p_["sisa"] if p_[kunci_b] == b_ else 0.0) for b_ in bk_cols},
                                                "Umur bayar": p_["umur_bayar"], "Umur piutang": p_["umur_kwt"]})
                            if mode_pi == "Detail":
                                sub_ = {"No": "", "Customer": nama_g, "No. kwitansi": "Sub total"}
                                for k_, lab_ in (("nilai", "Nilai"), ("terbayar", "Terbayar"), ("awal", "Saldo awal"), ("dibuka", "Kwitansi dibuka"),
                                                 ("pembayaran", "Pembayaran"), ("adm", "Adm biaya"), ("total_bayar", "Total bayar"), ("sisa", "Saldo akhir")):
                                    sub_[lab_] = sum(x_[k_] for x_ in ps_)
                                for b_ in bk_cols:
                                    sub_[b_] = sum(x_["sisa"] for x_ in ps_ if x_[kunci_b] == b_)
                                baris_d.append(sub_)
                        td = pd.DataFrame(baris_d)
                        if mode_pi == "Detail":
                            tot_d = {"No": "", "Customer": "GRAND TOTAL", "No. kwitansi": ""}
                            for lab_ in ["Nilai", "Terbayar", *nm_ang, *bk_cols]:
                                tot_d[lab_] = sum(x_[lab_] for x_ in baris_d if x_.get("No. kwitansi") != "Sub total")
                            td = pd.concat([td, pd.DataFrame([tot_d])], ignore_index=True)
                            st.caption(f"{len(detail)} kwitansi · {len(grup)} customer")
                        st.dataframe(td.style.apply(_sorot_gt, axis=1), hide_index=True, width="stretch",
                                     column_config={c_: st.column_config.NumberColumn(format="localized")
                                                    for c_ in ["Nilai", "Terbayar", *nm_ang, *bk_cols]})
                        st.download_button("Unduh CSV " + ("detail" if mode_pi == "Detail" else "rincian"), td.to_csv(index=False).encode("utf-8-sig"),
                                           "piutang.csv", "text/csv")
                    if piu and bag_pi == "Piutang":
                        import piutang_pdf
                        _sd_txt, _kini = sd.strftime("%d-%m-%Y"), __import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Jakarta")).strftime("%d-%m-%Y %H:%M:%S")
                        _kb = "bucket" if dasar_pi == "Tanggal kwitansi" else "bucket_ttk"
                        _grup_pdf = {}
                        for p_ in sorted(piu, key=lambda x: (x["customer"].upper(), x["tgl_kwt"], x["no_kwt"])):
                            _grup_pdf.setdefault(p_["customer"], []).append(p_)
                        _rekap_pdf = [g_ | {"limit": limit_k.get(kunci_nama(g_["customer"]), 0.0)}
                                      for g_ in sorted(ringkas_umur_piutang(piu, dasar_pi), key=lambda g_: g_["customer"].upper())]
                        st.markdown("**Cetak PDF** (mengikuti filter di atas)")
                        pc1, pc2 = st.columns(2)
                        pc1.download_button("Cetak PDF rekap piutang", piutang_pdf.pdf_rekap(_rekap_pdf, bk_cols, _sd_txt, _kini),
                                            f"Rekap_Piutang_{sd.strftime('%d%m%y')}.pdf", "application/pdf", key="pi_pdf_rekap")
                        pc2.download_button("Cetak PDF detail piutang", piutang_pdf.pdf_detail(
                            [(n_, limit_k.get(kunci_nama(n_), 0.0), ps_) for n_, ps_ in _grup_pdf.items()], bk_cols, _kb, _sd_txt, _kini),
                                            f"Piutang_Detail_{sd.strftime('%d%m%y')}.pdf", "application/pdf", key="pi_pdf_detail")
                    with st.expander(f"Uang muka (kwitansi pembayaran dimuka) · {len(um_belum)} belum direalisasi penuh"):
                        st.caption("Sisa = nilai kwitansi uang muka dikurangi nilai kwitansi realisasinya. Pembayaran uang muka tercatat pada kwitansi "
                                   "realisasi (bukan pada kwitansi uang muka), jadi status bayar uang muka dilihat di rincian piutang di atas.")
                        st_um = st.multiselect("Status", ["Belum ada realisasi", "Sebagian", "Penuh"], default=["Belum ada realisasi", "Sebagian"], key="um_status")
                        tum = pd.DataFrame([{"No. kwitansi": u_["no_kwt"], "Customer": u_["customer"], "Tgl": u_["tgl_kwt"], "Umur (hari)": u_["umur"],
                                             "Nilai": u_["nilai"], "Direalisasi": u_["direalisasi"], "Sisa": u_["sisa"],
                                             "Jumlah realisasi": u_["jumlah_realisasi"], "Status": u_["status"]}
                                            for u_ in sorted(um_l, key=lambda x: -(x["umur"] or 0)) if u_["status"] in st_um])
                        if tum.empty:
                            st.info("Tidak ada uang muka untuk status ini.")
                        else:
                            st.dataframe(tum, hide_index=True, width="stretch",
                                         column_config={c_: st.column_config.NumberColumn(format="localized") for c_ in ("Nilai", "Direalisasi", "Sisa")})

            elif tampil == "Kinerja marketing":
                tampil_kinerja_marketing()

            elif tampil == "Rencana vs realisasi":
                _ru1, _ru2 = st.columns([2, 2])
                _ru_unit = _ru1.selectbox("Unit", list(NAMA_UNIT), key="rv_unit", index=list(NAMA_UNIT).index(unit_aktif()) if unit_aktif() in NAMA_UNIT else 0,
                                          format_func=lambda k_: NAMA_UNIT.get(k_, k_))
                _ru_prod = list(dict.fromkeys(p_ for u_, p_, j_, _ in sorted(SUMBER, key=lambda r_: r_[2] != "surat_jalan") if u_ == _ru_unit)) or [PRODUK_BAWAAN]
                if st.session_state.get("rv_produk") not in _ru_prod:
                    st.session_state["rv_produk"] = produk_aktif() if _ru_unit == unit_aktif() and produk_aktif() in _ru_prod else _ru_prod[0]
                _ru_produk = _ru2.selectbox("Produk", _ru_prod, key="rv_produk", format_func=lambda k_: NAMA_PRODUK.get(k_, k_))
                _dt_ru = data_rencana(_ru_unit, _ru_produk)
                tampil_rencana_pilihan(_ru_unit, _ru_produk, _dt_ru)
                if pengguna["peran"] == "admin":
                    with st.expander("Bagikan tautan baca-saja (tanpa login)"):
                        _alamat_rv = str(_rahasia("alamat_aplikasi", "https://crm-cilacap.streamlit.app")).rstrip("/")
                        st.code(f"{_alamat_rv}/?rencana={_token_rencana()}", language=None)
                        st.caption("Siapa pun yang memegang tautan ini bisa melihat (bukan mengubah) Rencana vs realisasi semua unit dan produk, "
                                   "tanpa menu lain dan tanpa editor rencana/keterangan. "
                                   "Untuk mencabut tautan lama: ubah nilai `tautan_rencana_versi` di Secrets (mis. dari 1 menjadi 2), lalu bagikan tautan baru.")
                        tampil_riwayat_akses("rencana", "rencana")
            elif tampil == "Cek bukti bayar":
                byr_l = muat_pen("Pembayaran").to_dict("records")
                bukti_l = [b_ for b_ in dok_po[dok_po["jenis"] == BUKTI].to_dict("records")
                           if b_["tanggal_dokumen"][:4].isdigit() and int(b_["tanggal_dokumen"][:4]) >= TAHUN_AWAL]
                if not byr_l:
                    st.info("Data pembayaran belum diimpor. Buka tampilan Impor dan unggah DBT004.")
                elif not bukti_l:
                    st.info(f"Belum ada Bukti Pembayaran sejak {TAHUN_AWAL} di menu Dokumen.")
                else:
                    peta_kcus = {**{str(r_["k_cus"]): kunci_nama(r_["n_cus"]) for r_ in sj_list if r_["k_cus"]},
                                 **dict(zip(df["id"].astype(str), df["nama_customer"].map(kunci_nama)))}
                    st.caption("Bukti pembayaran yang diunggah di menu Dokumen dicocokkan dengan pembayaran di sistem internal (DBT004): "
                               "customer sama, tanggal uang masuk (tgl_rk) dalam rentang di bawah, dan total pembayaran sama dengan nilai bukti "
                               "(atau nilai + biaya admin, toleransi Rp1.000).")
                    h1, h2, h3 = st.columns([2, 2, 4])
                    sblm = h1.number_input("Hari sebelum tanggal bukti", 0, 30, 3, key="bk_sblm")
                    ssdh = h2.number_input("Hari sesudah tanggal bukti", 0, 60, 7, key="bk_ssdh")
                    st_bk = h3.multiselect("Status", [BUKTI_COCOK, BUKTI_BEDA, "Belum dibukukan"], default=[BUKTI_BEDA, "Belum dibukukan"], key="bk_status")
                    hasil_bk, tanpa_bk = cocokkan_bukti(bukti_l, byr_l, peta_kcus, int(sblm), int(ssdh))
                    cnt = {k_: sum(1 for r_ in hasil_bk if r_["status"] == k_) for k_ in (BUKTI_COCOK, BUKTI_BEDA, "Belum dibukukan")}
                    for c_, k_ in zip(st.columns(3), cnt):
                        c_.metric(k_, cnt[k_])
                    ikon = {BUKTI_COCOK: "✅", BUKTI_BEDA: "⚠", "Belum dibukukan": "⏳"}
                    tb = pd.DataFrame([{"Status": f"{ikon[r_['status']]} {r_['status']}", "Tgl bukti": r_["tanggal"], "Customer": r_["customer"],
                                        "Nilai bukti": r_["nilai"], "No. referensi": r_["no_referensi"], "Tgl uang masuk": r_["tgl_rk"],
                                        "Total dibukukan": r_["total_byr"], "Selisih": r_["selisih"], "Kwitansi": r_["kwitansi"]}
                                       for r_ in sorted(hasil_bk, key=lambda x: x["tanggal"], reverse=True) if r_["status"] in st_bk])
                    if tb.empty:
                        st.info("Tidak ada bukti untuk status ini.")
                    else:
                        st.dataframe(tb, hide_index=True, width="stretch",
                                     column_config={"Nilai bukti": st.column_config.NumberColumn(format="localized"),
                                                    "Total dibukukan": st.column_config.NumberColumn(format="localized"),
                                                    "Selisih": st.column_config.NumberColumn(format="localized")})
                    if tanpa_bk:
                        with st.expander(f"Pembayaran masuk di sistem internal tanpa bukti yang cocok ({len(tanpa_bk)})"):
                            st.caption("Total pembayaran per customer per tanggal uang masuk yang belum cocok dengan bukti mana pun di menu Dokumen.")
                            st.dataframe(pd.DataFrame([{"Customer": g_["customer"], "Tgl uang masuk": g_["tgl_rk"],
                                                        "Total": g_["total_byr"], "Kwitansi": g_["kwitansi"]} for g_ in tanpa_bk]),
                                         hide_index=True, width="stretch",
                                         column_config={"Total": st.column_config.NumberColumn(format="localized")})

            elif tampil == "Per PO":
                if not pos:
                    st.info("Belum ada dokumen PO di menu Dokumen.")
                else:
                    ringkas_p = pd.DataFrame(ringkas_po(pos, sj_list))
                    kwt_l, byr_l, ttk_l = (muat_pen(j_).to_dict("records") for j_ in ("Kwitansi", "Pembayaran", "TandaTerima"))
                    tag = tagihan_per_po(bangun_siklus(sj_list, mhn_l, kwt_l, byr_l, ttk_l, hari_ini()))
                    for kol_ in ("kg_tagih", "nilai_kwt", "terbayar", "sisa_tagih"):
                        ringkas_p[kol_] = ringkas_p["id"].map(lambda i_, k_=kol_: tag.get(i_, {}).get(k_, 0.0))
                    ringkas_p["belum_tagih"] = ringkas_p["kg_terkirim"] - ringkas_p["kg_tagih"]
                    k1_, k2_ = st.columns([2, 3])
                    cari_po = k1_.text_input("Cari customer atau nomor PO", key="sj_cari_po")
                    st_po = k2_.multiselect("Status", ["Belum kirim", "Berjalan", "Selesai", "Lebih kirim", "Qty PO belum terbaca"],
                                            default=["Belum kirim", "Berjalan", "Lebih kirim", "Qty PO belum terbaca"], key="sj_st_po")
                    if cari_po:
                        t_ = cari_po.lower()
                        ringkas_p = ringkas_p[ringkas_p["customer"].str.lower().str.contains(t_, regex=False) | ringkas_p["no_po"].str.lower().str.contains(t_, regex=False)]
                    ringkas_p = ringkas_p[ringkas_p["status"].isin(st_po)].reset_index(drop=True)
                    sel = st.dataframe(
                        ringkas_p[["no_po", "customer", "tanggal", "kg_po", "kg_terkirim", "sisa_kg", "persen", "rit", "kg_tagih", "belum_tagih",
                                   "nilai_kwt", "terbayar", "sisa_tagih", "status"]],
                        hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="sj_tbl_po",
                        column_config={"no_po": "No. PO", "customer": "Customer", "tanggal": "Tgl PO",
                                       "kg_po": st.column_config.NumberColumn("Qty PO (kg)", format="%d"),
                                       "kg_terkirim": st.column_config.NumberColumn("Terkirim (kg)", format="%d"),
                                       "sisa_kg": st.column_config.NumberColumn("Sisa (kg)", format="%d"),
                                       "persen": st.column_config.ProgressColumn("Progres", format="%.0f%%", min_value=0, max_value=100),
                                       "rit": "Rit", "status": "Status",
                                       "kg_tagih": st.column_config.NumberColumn("Ditagih (kg)", format="%d"),
                                       "belum_tagih": st.column_config.NumberColumn("Belum ditagih (kg)", format="%d"),
                                       "nilai_kwt": st.column_config.NumberColumn("Nilai kwitansi", format="localized"),
                                       "terbayar": st.column_config.NumberColumn("Terbayar", format="localized"),
                                       "sisa_tagih": st.column_config.NumberColumn("Sisa tagihan", format="localized")})
                    st.caption("Ditagih, kwitansi, dan terbayar dihitung dari surat jalan yang sudah ditautkan ke PO ini, "
                               "lewat permohonan kwitansi, kwitansi, dan pembayaran yang diimpor.")
                    if sel.selection.rows:
                        pr = ringkas_p.iloc[sel.selection.rows[0]]
                        st.markdown(f"**Surat jalan untuk PO {pr['no_po'] or pr['id']} · {pr['customer']}**")
                        d_po = sj_df[sj_df["id_po_dok"] == pr["id"]]
                        if d_po.empty:
                            st.caption("Belum ada surat jalan yang ditautkan.")
                        else:
                            d_po_t = d_po[["no_do", "tgl_do", "no_mobil", "njobsite", "qbersih_m", "qbersih_b", "harga_po", "tgl_terima", "flag_real"]].copy()
                            if kg_per_satuan(produk_aktif()) != 1:
                                d_po_t["harga_kg"] = d_po_t["harga_po"].map(harga_kg)
                            st.dataframe(d_po_t,
                                         hide_index=True, width="stretch",
                                         column_config={"no_do": "No. SJ", "tgl_do": "Tgl kirim", "no_mobil": "Nopol", "njobsite": "Jobsite",
                                                        "qbersih_m": "Kg kirim", "qbersih_b": "Kg bongkar", "harga_po": label_harga(),
                                                        "harga_kg": "Harga per kg", "tgl_terima": "Tgl bongkar", "flag_real": "Realisasi"})
                            if bisa_edit:
                                lepas = st.multiselect("Lepas tautan surat jalan", list(d_po["no_do"]), key=f"sj_lepas_{pr['id']}")
                                if st.button("Lepas tautan", disabled=not lepas):
                                    try:
                                        atur_tautan(ws_sj, {n: "" for n in lepas}, pengguna["username"])
                                    except Exception as e:
                                        st.error(f"Gagal: {e}")
                                    else:
                                        muat_sj.clear()
                                        st.session_state["pesan"] = f"{len(lepas)} tautan dilepas."
                                        st.rerun()
                    else:
                        st.caption("Klik satu baris PO untuk melihat surat jalannya.")

            elif tampil == "Semua surat jalan":
                f1, f2, f3 = st.columns([3, 3, 2])
                cari_sj = f1.text_input("Cari nomor SJ, customer, nopol, supir, jobsite", key="sj_cari")
                saring = f2.selectbox("Perlu perhatian", ["Semua", "Belum ditautkan ke PO", "Belum realisasi bongkar",
                                                          "Selisih kirim-bongkar besar", "Harga beda dengan PO", "Harus dibuat kwitansi", "Batal"],
                                      key="sj_saring")
                ambang = f3.number_input("Ambang selisih (%)", 0.0, 10.0, 0.5, 0.1, key="sj_ambang")
                baris = []
                for s in sj_list:
                    p = peta_po.get(s["id_po_dok"].strip())
                    sp = selisih_persen(s)
                    hp = angka_sj(s["harga_po"])
                    beda = bool(p and p["harga"] and hp and abs(hp - p["harga"]) >= 1)
                    baris.append({**s, "kg": kg_hitung(s), "selisih_persen": sp, "po": (p["no_po"] or f"#{p['id']}") if p else "",
                                  "_beda": beda, "_batal": sj_batal(s)})
                dsj = pd.DataFrame(baris)
                if not dsj.empty:
                    dsj["selisih_persen"] = pd.to_numeric(dsj["selisih_persen"], errors="coerce")
                if dsj.empty:
                    st.info("Belum ada surat jalan. Buka tampilan Impor.")
                else:
                    ganda_sj = ganda_sj_unit()
                    if ganda_sj:
                        n_lebih = sum(len(h) for _, _, h in ganda_sj)
                        st.warning(f"{len(ganda_sj)} nomor SJ tercatat lebih dari satu baris ({n_lebih} baris berlebih): "
                                   + ", ".join(n for n, _, _ in ganda_sj[:10]) + (" ..." if len(ganda_sj) > 10 else ""))
                        if pengguna["peran"] == "admin":
                            with st.expander("Rapikan SJ ganda"):
                                st.caption("Per nomor SJ dipertahankan satu baris: yang sudah ditautkan ke PO, lalu yang paling lengkap, lalu yang paling atas. "
                                           "Baris lain dihapus permanen dari tabel surat jalan.")
                                if not st.session_state.get("sj_rapi_minta"):
                                    if st.button(f"Rapikan {n_lebih} baris berlebih...", key="sj_rapi_btn"):
                                        st.session_state["sj_rapi_minta"] = True
                                        st.rerun()
                                else:
                                    st.warning(f"Hapus permanen {n_lebih} baris berlebih? Tidak bisa dikembalikan.")
                                    k1_, k2_ = st.columns(2)
                                    if k2_.button("Batal", key="sj_rapi_batal"):
                                        st.session_state["sj_rapi_minta"] = False
                                        st.rerun()
                                    if k1_.button("Ya, hapus sekarang", type="primary", key="sj_rapi_ya"):
                                        st.session_state["sj_rapi_minta"] = False
                                        try:
                                            n_ = rapikan_ganda_sj(sambung_sj())
                                        except Exception as e:  # noqa: BLE001
                                            st.error(f"Gagal merapikan: {e}")
                                        else:
                                            muat_sj.clear()
                                            ganda_sj_unit.clear()
                                            st.session_state["pesan"] = f"{n_} baris ganda dihapus."
                                            st.rerun()
                    if cari_sj:
                        t_ = cari_sj.lower()
                        cols_ = ["no_do", "n_cus", "no_mobil", "n_sales", "n_kenek", "njobsite", "po"]
                        dsj = dsj[dsj[cols_].astype(str).agg(" ".join, axis=1).str.lower().str.contains(t_, regex=False)]
                    if saring == "Belum ditautkan ke PO":
                        dsj = dsj[(dsj["id_po_dok"].str.strip() == "") & ~dsj["_batal"]]
                    elif saring == "Belum realisasi bongkar":
                        dsj = dsj[(dsj["flag_real"].str.upper() != "Y") & ~dsj["_batal"]]
                    elif saring == "Selisih kirim-bongkar besar":
                        dsj = dsj[dsj["selisih_persen"].abs().fillna(0) > ambang]
                    elif saring == "Harga beda dengan PO":
                        dsj = dsj[dsj["_beda"]]
                    elif saring == "Harus dibuat kwitansi":
                        dsj = dsj[(dsj["tdk_kwt"].str.upper() == "T") & ~dsj["_batal"]]
                    elif saring == "Batal":
                        dsj = dsj[dsj["_batal"]]
                    dsj = dsj.sort_values(["tgl_do", "no_do"], ascending=False)
                    st.caption(f"{len(dsj)} surat jalan")
                    tamp = ["no_do", "tgl_do", "n_cus", "njobsite", "no_mobil", "n_sales", "n_kenek", "eks_brg", "qbersih_m", "qbersih_b",
                            "selisih_persen", "harga_po", "po", "tgl_terima", "tgl_balik", "flag_real", "tdk_kwt", "jns_spb", "nomor_do"]
                    dsj_t = dsj[tamp].copy()
                    if kg_per_satuan(produk_aktif()) != 1:
                        dsj_t["harga_kg"] = dsj_t["harga_po"].map(harga_kg)
                    st.dataframe(dsj_t, hide_index=True, width="stretch",
                                 column_config={"no_do": "No. SJ", "tgl_do": "Tgl kirim", "n_cus": "Customer", "njobsite": "Jobsite",
                                                "no_mobil": "Nopol", "n_sales": "Supir", "n_kenek": "Kenek", "eks_brg": "Aspal",
                                                "qbersih_m": "Kg kirim", "qbersih_b": "Kg bongkar",
                                                "selisih_persen": st.column_config.NumberColumn("Selisih %", format="%.2f"),
                                                "harga_po": label_harga(), "harga_kg": "Harga per kg", "po": "PO", "tgl_terima": "Tgl bongkar", "tgl_balik": "Tgl balik",
                                                "flag_real": "Realisasi", "tdk_kwt": "Kwitansi (T=harus)", "jns_spb": "Jenis SPB",
                                                "nomor_do": "No. SPM"})
                    st.download_button("Unduh CSV", dsj[KOLOM_SJ_DBF].to_csv(index=False).encode("utf-8-sig"),
                                       "surat_jalan.csv", "text/csv")

            elif tampil == "Penjualan tunai & kredit":
                kwt_l, byr_l, ttk_l = (muat_pen(j_).to_dict("records") for j_ in ("Kwitansi", "Pembayaran", "TandaTerima"))
                dasar_pj = pjl.rekap(bangun_siklus(sj_list, mhn_l, kwt_l, byr_l, ttk_l, hari_ini(), mkt_sj=mkt_sj_dari(sj_list, unit_aktif(), produk_aktif())), sj_list, kwt_l, byr_l)
                if not dasar_pj:
                    st.info("Belum ada surat jalan yang bisa direkap. Buka tampilan Impor.")
                else:
                    d_pj = pd.DataFrame(dasar_pj)
                    _pm_ = _peta_marketing()
                    d_pj["marketing"] = [mm.baku(x_, _pm_) or mm.baku(peta_mk_sj.get(kunci_nama(c_), ""), _pm_) or "(tanpa marketing)"
                                         for x_, c_ in zip(d_pj["marketing"], d_pj["customer"])]
                    bulan_pj = sorted(d_pj["bulan"].unique(), reverse=True)
                    p1_, p2_, p3_ = st.columns([2, 3, 2])
                    pil_bl = p1_.multiselect("Bulan (tanggal surat jalan)", bulan_pj, default=bulan_pj[:1], key="pj_bulan")
                    cus_pj = p2_.multiselect("Customer (kosong = semua)", sorted(d_pj["customer"].unique(), key=str.upper), key="pj_cus")
                    mk_pj = p3_.multiselect("Marketing", sorted(d_pj["marketing"].unique()), key="pj_mk",
                                            help="Marketing yang melakukan transaksi (n_mkt di permohonan kwitansi); bila kosong, marketing di data pelanggan.")
                    d_pj = d_pj[d_pj["bulan"].isin(pil_bl)]
                    if cus_pj:
                        d_pj = d_pj[d_pj["customer"].isin(cus_pj)]
                    if mk_pj:
                        d_pj = d_pj[d_pj["marketing"].isin(mk_pj)]
                    ton_ = lambda v_: f"{v_ / 1000:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + " ton"
                    ring = d_pj.groupby("kategori")[["kg", "nilai"]].sum()
                    g_ = lambda k_, c_: float(ring.loc[k_, c_]) if k_ in ring.index else 0.0
                    kg_tot = float(d_pj["kg"].sum())
                    nilai_tt = g_(pjl.TUNAI, "nilai") + g_(pjl.KREDIT, "nilai")
                    m1_, m2_, m3_, m4_ = st.columns(4)
                    m1_.metric("Total volume", ton_(kg_tot))
                    m2_.metric("Total penjualan (kwitansi)", rp(nilai_tt))
                    m3_.metric("Tunai", rp(g_(pjl.TUNAI, "nilai")), ton_(g_(pjl.TUNAI, "kg")), delta_color="off")
                    m4_.metric("Kredit", rp(g_(pjl.KREDIT, "nilai")), ton_(g_(pjl.KREDIT, "kg")), delta_color="off")
                    kg_kw = g_(pjl.TUNAI, "kg") + g_(pjl.KREDIT, "kg")
                    st.caption(f"Porsi tunai: {g_(pjl.TUNAI, 'kg') / kg_kw:.1%} dari volume, {g_(pjl.TUNAI, 'nilai') / nilai_tt:.1%} dari nilai. " if kg_kw and nilai_tt else "")
                    if g_(pjl.BELUM_KWT, "kg") or g_(pjl.TANPA_KWT, "kg"):
                        st.warning(f"Belum masuk hitungan tunai/kredit: {ton_(g_(pjl.BELUM_KWT, 'kg'))} surat jalan belum punya kwitansi "
                                   f"(estimasi nilai {rp(g_(pjl.BELUM_KWT, 'nilai'))} dari harga PO) dan {ton_(g_(pjl.TANPA_KWT, 'kg'))} ditandai tanpa kwitansi.")
                    pv_ = d_pj.pivot_table(index="customer", columns="kategori", values=["kg", "nilai"], aggfunc="sum", fill_value=0.0)
                    kol_ = lambda j_, k_: pv_[(j_, k_)] if (j_, k_) in pv_.columns else 0.0
                    tb_pj = pd.DataFrame({"Customer": pv_.index,
                                          "Volume tunai (ton)": (kol_("kg", pjl.TUNAI) / 1000).values if hasattr(kol_("kg", pjl.TUNAI), "values") else 0.0,
                                          "Volume kredit (ton)": (kol_("kg", pjl.KREDIT) / 1000).values if hasattr(kol_("kg", pjl.KREDIT), "values") else 0.0,
                                          "Penjualan tunai": kol_("nilai", pjl.TUNAI).values if hasattr(kol_("nilai", pjl.TUNAI), "values") else 0.0,
                                          "Penjualan kredit": kol_("nilai", pjl.KREDIT).values if hasattr(kol_("nilai", pjl.KREDIT), "values") else 0.0,
                                          "Belum dikwitansi (ton)": (kol_("kg", pjl.BELUM_KWT) / 1000).values if hasattr(kol_("kg", pjl.BELUM_KWT), "values") else 0.0})
                    tb_pj["Total volume (ton)"] = tb_pj["Volume tunai (ton)"] + tb_pj["Volume kredit (ton)"] + tb_pj["Belum dikwitansi (ton)"]
                    tb_pj["Total penjualan"] = tb_pj["Penjualan tunai"] + tb_pj["Penjualan kredit"]
                    tb_pj = tb_pj.sort_values("Total penjualan", ascending=False)
                    tot_row = {"Customer": "TOTAL", **{c_: tb_pj[c_].sum() for c_ in tb_pj.columns[1:]}}
                    tb_pj = pd.concat([pd.DataFrame([tot_row]), tb_pj], ignore_index=True)
                    fmt_t = st.column_config.NumberColumn(format="%.1f")
                    fmt_r = st.column_config.NumberColumn(format="localized")
                    st.dataframe(tb_pj, hide_index=True, width="stretch",
                                 column_config={"Volume tunai (ton)": fmt_t, "Volume kredit (ton)": fmt_t, "Belum dikwitansi (ton)": fmt_t, "Total volume (ton)": fmt_t,
                                                "Penjualan tunai": fmt_r, "Penjualan kredit": fmt_r, "Total penjualan": fmt_r})
                    with st.expander("Rekap per marketing", expanded=bool(mk_pj)):
                        _kj_ = d_pj["kategori"].isin([pjl.TUNAI, pjl.KREDIT])
                        tm_ = pd.DataFrame({"Volume (ton)": d_pj.groupby("marketing")["kg"].sum() / 1000,
                                            "Penjualan": d_pj[_kj_].groupby("marketing")["nilai"].sum(),
                                            "Jumlah customer": d_pj.groupby("marketing")["customer"].nunique()}).fillna(0.0).sort_values("Penjualan", ascending=False)
                        st.dataframe(tm_.reset_index().rename(columns={"marketing": "Marketing"}), hide_index=True, width="stretch",
                                     column_config={"Volume (ton)": fmt_t, "Penjualan": fmt_r})
                    if len(pil_bl) > 1:
                        pb_ = d_pj.pivot_table(index="bulan", columns="kategori", values=["kg", "nilai"], aggfunc="sum", fill_value=0.0)
                        tb_b = pd.DataFrame({"Bulan": pb_.index})
                        for lab_, j_, k_, bagi_ in (("Volume tunai (ton)", "kg", pjl.TUNAI, 1000), ("Volume kredit (ton)", "kg", pjl.KREDIT, 1000),
                                                    ("Penjualan tunai", "nilai", pjl.TUNAI, 1), ("Penjualan kredit", "nilai", pjl.KREDIT, 1)):
                            tb_b[lab_] = (pb_[(j_, k_)].values / bagi_) if (j_, k_) in pb_.columns else 0.0
                        st.markdown("**Per bulan**")
                        st.dataframe(tb_b.sort_values("Bulan"), hide_index=True, width="stretch",
                                     column_config={"Volume tunai (ton)": fmt_t, "Volume kredit (ton)": fmt_t, "Penjualan tunai": fmt_r, "Penjualan kredit": fmt_r})
                    st.caption("Volume dari surat jalan (hasil bongkar bila sudah direalisasi, selain itu tonase kirim), menurut tanggal surat jalan. "
                               "Nilai penjualan dari kwitansi, dihitung sekali per kwitansi pada bulan surat jalan pertamanya. "
                               "Tunai = pembayaran pertama paling lama 1 hari setelah tanggal kwitansi; kredit = selain itu, termasuk kwitansi yang belum ada pembayarannya. "
                               "Karena bergantung pada pembayaran, kwitansi yang baru terbit bisa pindah dari kredit ke tunai setelah dibayar.")

            elif tampil == "Stok keluar harian":
                bulan_sk = sorted({str(s_.get("tgl_do", ""))[:7] for s_ in sj_list
                                   if len(str(s_.get("tgl_do", ""))) >= 7 and str(s_.get("tgl_do", ""))[:4].isdigit() and not sj_batal(s_)}, reverse=True)
                if not bulan_sk:
                    st.info("Belum ada surat jalan.")
                else:
                    c1_, c2_ = st.columns(2)
                    pil_b = c1_.selectbox("Bulan", bulan_sk, key="sk_bulan")
                    nama_cus_sk = sorted({str(s_.get("n_cus", "")).strip() for s_ in sj_list if str(s_.get("n_cus", "")).strip()}, key=str.upper)
                    pil_c = c2_.selectbox("Customer", ["Semua customer"] + nama_cus_sk, key="sk_cus")
                    harian_sk, detail_sk = stk.susun_laporan(
                        sj_list, muat_pen("Permohonan").to_dict("records"), muat_pen("Kwitansi").to_dict("records"),
                        int(pil_b[:4]), int(pil_b[5:7]), None if pil_c == "Semua customer" else kunci_nama(pil_c))
                    tot_k = sum(h_["kirim"] for h_ in harian_sk)
                    tot_b = sum(h_["bongkar"] for h_ in harian_sk)
                    tot_s = sum(h_["selisih"] for h_ in harian_sk)
                    tot_u = sum(h_["keu"] for h_ in harian_sk)
                    kg_ = lambda v_: f"{int(round(v_)):,}".replace(",", ".") + " kg"
                    m1_, m2_, m3_, m4_, m5_ = st.columns(5)
                    m1_.metric("Surat jalan", len(detail_sk))
                    m2_.metric("Qty kirim", kg_(tot_k))
                    m3_.metric("Qty bongkar", kg_(tot_b))
                    m4_.metric("Selisih kirim - bongkar", kg_(tot_s))
                    m5_.metric("Qty keu", kg_(tot_u))
                    th_ = pd.DataFrame([{"Tanggal": h_["tanggal"], "Jumlah SJ": h_["jumlah_sj"], "Qty kirim": h_["kirim"], "Qty bongkar": h_["bongkar"],
                                         "Selisih (kirim - bongkar)": h_["selisih"], "Kirim belum bongkar": h_["kirim_belum_bongkar"], "Qty keu": h_["keu"]}
                                        for h_ in harian_sk])
                    th_ = pd.concat([th_, pd.DataFrame([{"Tanggal": "TOTAL", "Jumlah SJ": th_["Jumlah SJ"].sum(), **{c_: th_[c_].sum() for c_ in th_.columns[2:]}}])],
                                    ignore_index=True)
                    def warna_baris(bb_, kk_):
                        """Kuning = ada surat jalan belum bongkar, merah muda = ada yang belum punya qty keu, oranye = keduanya."""
                        if bb_ and kk_:
                            return "background-color: rgba(255, 140, 0, 0.45)"
                        if bb_:
                            return "background-color: rgba(255, 213, 0, 0.40)"
                        if kk_:
                            return "background-color: rgba(255, 82, 82, 0.35)"
                        return ""
                    fmt_kg = lambda v_: f"{int(round(v_)):,}".replace(",", ".") + " kg" if pd.notna(v_) else ""
                    flag_h = [(h_["sj_belum_bongkar"] > 0, h_["sj_tanpa_keu"] > 0) for h_ in harian_sk] + [(False, False)]
                    gaya_h = (th_.style.format({c_: fmt_kg for c_ in th_.columns[2:]})
                              .apply(lambda r_: [warna_baris(*flag_h[r_.name])] * len(r_), axis=1))
                    st.dataframe(gaya_h, hide_index=True, width="stretch")
                    st.markdown(":orange-background[Kuning] ada surat jalan belum bongkar · :red-background[Merah] ada surat jalan belum punya qty keu · "
                                "Oranye: kedua-duanya")
                    st.download_button("Unduh CSV harian", th_.to_csv(index=False).encode("utf-8-sig"), f"stok_keluar_{pil_b}.csv", "text/csv")
                    st.caption("Tanggal = tanggal DO; surat jalan batal tidak dihitung. Qty kirim = qty bersih muat, qty bongkar = qty bersih bongkar. "
                               "Qty bongkar dan selisih hanya dari surat jalan yang sudah dibongkar; yang belum dibongkar masuk kolom 'Kirim belum bongkar'. "
                               "Qty keu = qty keuangan pada permohonan kwitansi (DBT002_mhn) untuk surat jalan itu.")
                    with st.expander(f"Rincian per surat jalan ({len(detail_sk)})"):
                        td_ = pd.DataFrame([{"Tanggal": r_["tanggal"], "No. DO": r_["no_do"], "Customer": r_["customer"], "No. mobil": r_["mobil"],
                                             "Barang": r_["barang"], "Qty kirim": r_["kirim"], "Qty bongkar": r_["bongkar"],
                                             "Selisih": r_["selisih"], "Qty keu": r_["keu"]} for r_ in detail_sk])
                        if td_.empty:
                            st.info("Tidak ada surat jalan pada bulan dan customer ini.")
                        else:
                            flag_d = [(not r_["sudah_bongkar"], not r_["keu"]) for r_ in detail_sk]
                            gaya_d = (td_.style.format({c_: fmt_kg for c_ in ("Qty kirim", "Qty bongkar", "Selisih", "Qty keu")})
                                      .apply(lambda r_: [warna_baris(*flag_d[r_.name])] * len(r_), axis=1))
                            st.dataframe(gaya_d, hide_index=True, width="stretch")
                            st.download_button("Unduh CSV rincian", td_.to_csv(index=False).encode("utf-8-sig"), f"stok_keluar_rincian_{pil_b}.csv", "text/csv")

            elif tampil == "Stok harian":
                sh_sk = buka_sheet()
                admin_sk = pengguna["peran"] == "admin"
                if sh_sk is None:
                    st.info("Laporan stok harian butuh database (belum tersambung).")
                else:
                    @st.cache_data(ttl=300, show_spinner="Membaca isi kilang dari Google Sheet...")
                    def muat_kilang_sk(sid):
                        return skh.baca_kilang(drive_io.buat_sesi(st.secrets), sid)
                    try:
                        manual_sk = skh.baca_manual(sh_sk)
                        kend_sk = kendaraan.baca(sh_sk)
                    except Exception as e_:
                        st.error(f"Gagal membaca data stok: {e_}")
                        manual_sk, kend_sk = [], []
                    kilang_sk, galat_kilang = [], ""
                    if not _rahasia("sheet_kilang_id"):
                        galat_kilang = ("`sheet_kilang_id` belum diisi di Secrets (alamat atau ID Google Sheet Data Isi Kilang & AMU Pertamina Cilacap). "
                                        "Baris By Kilang Pertamina kosong sampai diisi.")
                    else:
                        try:
                            kilang_sk = muat_kilang_sk(skh.id_sheet(_rahasia("sheet_kilang_id")))
                        except Exception as e_:
                            galat_kilang = (f"Sheet Kilang belum terbaca ({e_}). Pastikan Sheet dibagikan (Viewer) ke email service account di Secrets, "
                                            "lalu klik Segarkan.")
                    if galat_kilang:
                        st.warning(galat_kilang)
                    bulan_ada = {str(s_.get("tgl_do", ""))[:7] for s_ in sj_list if not sj_batal(s_)}
                    bulan_ada |= {skh.tanggal_iso(m_["tanggal"])[:7] for m_ in manual_sk if skh.tanggal_iso(m_["tanggal"])}
                    bulan_ada |= {k_["tanggal"][:7] for k_ in kilang_sk}
                    bulan_ada.add(hari_ini().strftime("%Y-%m"))
                    bulan_opsi = sorted((b_ for b_ in bulan_ada if len(b_) == 7 and b_[:4].isdigit()), reverse=True)
                    pil_sh = st.selectbox("Bulan", bulan_opsi, key="sh_bulan")
                    th_sh, bl_sh = int(pil_sh[:4]), int(pil_sh[5:7])
                    lap_sh = skh.susun_bulan(sj_list, kend_sk, kilang_sk, manual_sk, th_sh, bl_sh)
                    if lap_sh["seed"] is None:
                        st.warning("Saldo awal belum diisi, jadi saldo dihitung dari 0. Admin: tambahkan 'Saldo awal' (tanggal 1 bulan pertama) di bawah.")
                    fk_ = lambda v_: f"{int(round(v_)):,}".replace(",", ".") if v_ not in (None, "") and pd.notna(v_) else ""
                    kepala_sh, baris_sh = skh.ke_tabel(lap_sh)
                    df_sh = pd.DataFrame(baris_sh, columns=kepala_sh)
                    n_sh = len(lap_sh["hari"])
                    m1_, m2_, m3_, m5_, m4_ = st.columns(5)
                    m1_.metric("Stok awal bulan", fk_(lap_sh["saldo_awal"]) + " kg")
                    m2_.metric("Penerimaan", fk_(sum(skh.jumlah(v_, 1, n_sh) for v_ in lap_sh["terima"].values())) + " kg")
                    m3_.metric("Pengeluaran", fk_(sum(skh.jumlah(v_, 1, n_sh) for v_ in lap_sh["keluar"].values())) + " kg")
                    m5_.metric("Penjualan kontraktor", fk_(skh.jumlah(lap_sh["keluar"].get("Penjualan (Kontraktor)", {}), 1, n_sh)) + " kg")
                    m4_.metric("Stok akhir", fk_(lap_sh["saldo"][n_sh]) + " kg")
                    tampil_sh = df_sh.copy()
                    for c_ in kepala_sh[1:]:
                        tampil_sh[c_] = [("-" if v_ is None or pd.isna(v_) or v_ == 0 else fk_(v_)) for v_ in df_sh[c_]]
                    kg_sh = [skh.gaya_baris(i_, u_) for i_, u_ in enumerate(df_sh["Uraian"])]
                    def warna_sh(r_):
                        kel_, tebal_ = kg_sh[r_.name]
                        return [f"background-color: {skh.WARNA[kel_][0]}" + ("; font-weight: 700" if tebal_ else "")] * len(r_)
                    cfg_sh = {"Uraian": st.column_config.TextColumn("Uraian", width=185, pinned=True)}
                    for c_ in kepala_sh[1:]:
                        cfg_sh[c_] = st.column_config.TextColumn(c_, width=68 if c_.isdigit() else 90)
                    try:
                        st.dataframe(tampil_sh.style.apply(warna_sh, axis=1), hide_index=True, width="stretch",
                                     height=27 * (len(tampil_sh) + 1) + 3, row_height=27, column_config=cfg_sh)
                    except Exception:
                        st.dataframe(tampil_sh.style.apply(warna_sh, axis=1), hide_index=True, width="stretch", height=36 * (len(tampil_sh) + 1) + 3)
                    st.download_button("Unduh Excel", skh.ke_excel(lap_sh, pil_sh), f"stok_harian_{pil_sh}.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                    if st.button("Segarkan data kilang", key="sh_segar"):
                        muat_kilang_sk.clear()
                        st.rerun()
                    st.caption("Penjualan = qty kirim surat jalan (tanggal DO, tidak batal). JTI Cirebon (penerimaan) = surat jalan yang mobilnya bukan armada "
                               "Cilacap dan bukan plat AA; ikut tercatat di penjualan sehingga saldo tidak berubah. By Kilang = Sheet Isi Kilang dengan "
                               "'Stok Masuk ke' Cilacap (tanggal 'isi tgl'; hanya tab yang punya kolom itu). Baris lain input manual.")
                    st.markdown("**Input manual**")
                    if not admin_sk:
                        st.caption("Hanya admin yang dapat mengubah input manual.")
                    else:
                        with st.form("sh_form", clear_on_submit=True):
                            f1_, f2_, f3_ = st.columns(3)
                            tgl_m = f1_.date_input("Tanggal", value=hari_ini(), key="sh_tgl")
                            jns_m = f2_.selectbox("Jenis", [skh.SALDO_AWAL] + list(skh.JENIS_MANUAL), key="sh_jenis")
                            qty_m = f3_.number_input("Qty (kg)", min_value=0, step=1000, key="sh_qty")
                            ket_m = st.text_input("Keterangan", key="sh_ket")
                            if st.form_submit_button("Tambah"):
                                if qty_m <= 0:
                                    st.error("Qty harus lebih dari 0.")
                                else:
                                    skh.ws_manual(sh_sk).append_rows([[tgl_m.isoformat(), jns_m, int(qty_m), ket_m, pengguna.get("username", "")]],
                                                                     value_input_option="RAW")
                                    st.session_state["pesan"] = "Input stok disimpan."
                                    st.rerun()
                        if manual_sk:
                            ed_sh = st.data_editor(pd.DataFrame(manual_sk).sort_values("tanggal"), num_rows="dynamic", hide_index=True,
                                                   key="sh_editor", width="stretch",
                                                   column_config={"jenis": st.column_config.SelectboxColumn("jenis", options=[skh.SALDO_AWAL] + list(skh.JENIS_MANUAL))})
                            if st.button("Simpan perubahan tabel", key="sh_simpan"):
                                import kalkulasi_db as kdb
                                kdb.simpan_tabel(skh.ws_manual(sh_sk), skh.KOLOM_MANUAL, ed_sh.fillna("").to_dict("records"))
                                st.session_state["pesan"] = "Tabel input stok diperbarui."
                                st.rerun()

            elif tampil == "Isi Kilang":
                @st.cache_data(ttl=300, show_spinner="Membaca data isi kilang dari Google Sheet...")
                def muat_isi_kilang(sid):
                    return isi_kilang.baca_semua(drive_io.buat_sesi(st.secrets), sid)
                daftar_ik, galat_ik = [], ""
                if not _rahasia("sheet_kilang_id"):
                    galat_ik = ("`sheet_kilang_id` belum diisi di Secrets (alamat atau ID Google Sheet Data Isi Kilang & AMU Pertamina Cilacap).")
                else:
                    try:
                        daftar_ik = muat_isi_kilang(skh.id_sheet(_rahasia("sheet_kilang_id")))
                    except Exception as e_:
                        galat_ik = (f"Sheet Kilang belum terbaca ({e_}). Pastikan Sheet dibagikan (Viewer) ke email service account di Secrets, "
                                    "lalu klik Segarkan.")
                if galat_ik:
                    st.warning(galat_ik)
                if st.button("Segarkan data kilang", key="ik_segar"):
                    muat_isi_kilang.clear()
                    st.rerun()
                if bisa_input and _rahasia("sheet_kilang_id"):
                    if st.toggle("Buka form input data pengisian (langsung tertulis ke Google Sheet)", key="ik_buka_form"):
                        with st.container(border=True):
                            _fid_ik = skh.id_sheet(_rahasia("sheet_kilang_id"))
                            mode_ik = st.radio("Yang diinput", ["Rit baru", "Tambahan nota", "Tab / SO baru"], horizontal=True, key="ik_mode")

                            def _simpan_ik(aksi_):
                                try:
                                    hasil_ik_ = aksi_()
                                except Exception as e_:
                                    st.error(f"Gagal menulis ke Google Sheet: {e_}")
                                    return
                                muat_isi_kilang.clear()
                                st.session_state["pesan"] = hasil_ik_ if isinstance(hasil_ik_, str) else "Tersimpan ke Google Sheet."
                                st.rerun()
                            try:
                                sesi_ik = drive_io.buat_sesi(st.secrets)
                                tab_ik = [(n_, i_) for n_, i_ in isi_kilang.daftar_tab(sesi_ik, _fid_ik) if n_.strip().upper() != "REKAP"][::-1]
                            except Exception as e_:
                                tab_ik = []
                                st.error(f"Daftar tab belum terbaca: {e_}")
                            if mode_ik != "Tab / SO baru" and tab_ik:
                                usul_tab_ = st.session_state.pop("ik_tab_usul", None)   # dari nota yang baru diunggah (bulan tanggal nota)
                                if usul_tab_ in [n_ for n_, _ in tab_ik]:
                                    st.session_state["ik_tab"] = usul_tab_
                                nama_tab_ik = st.selectbox("Tab (nota) tujuan", [n_ for n_, _ in tab_ik], key="ik_tab")
                                id_tab_ik = dict(tab_ik)[nama_tab_ik]
                            if mode_ik == "Rit baru" and tab_ik:
                                mobil_lama = {}
                                for t_ in daftar_ik:
                                    for b_ in t_["baris"]:
                                        mobil_lama[b_["mobil"]] = b_
                                f1_, f2_ = st.columns(2)
                                tgl_ik = f1_.date_input("Tanggal isi", value=hari_ini(), key="ik_tgl")
                                mobil_ik = f2_.selectbox("No. mobil", sorted(mobil_lama), index=None, accept_new_options=True,
                                                         placeholder="Pilih atau ketik nomor mobil", key="ik_mobil")
                                lama_ = mobil_lama.get((mobil_ik or "").upper().strip(), {})
                                g1_, g2_, g3_, g4_ = st.columns(4)
                                supir_ik = g1_.text_input("Supir", value=str(lama_.get("supir", "")).upper(), key=f"ik_supir_{mobil_ik}")
                                kg_ik = g2_.number_input("Volume (kg)", min_value=0, step=10, value=0, key="ik_kg")
                                unit_ik = g3_.selectbox("Unit", ["Cirebon", "Cilacap"], index=0 if (lama_.get("unit") or "Cirebon").strip().lower() != "cilacap" else 1,
                                                        key=f"ik_unit_{mobil_ik}")
                                masuk_ik = g4_.selectbox("Stok masuk ke", ["Cirebon", "Cilacap"], key="ik_masuk")
                                lokasi_ik = st.radio("Pengisian di", ["Kilang", "AMU"], horizontal=True, key="ik_lokasi")
                                if st.button("Simpan rit ke Sheet", key="ik_simpan_rit", type="primary"):
                                    if not mobil_ik or not re.match(r"^[A-Za-z]{1,2}\s*\d{1,4}\s*[A-Za-z]{0,3}$", mobil_ik.strip()):
                                        st.error("Isi nomor mobil dengan benar, mis. B 9372 PFA.")
                                    elif kg_ik <= 0:
                                        st.error("Volume harus lebih dari 0.")
                                    else:
                                        def _tulis_rit():
                                            nilai_ = isi_kilang.baca_tab(sesi_ik, _fid_ik, nama_tab_ik)
                                            if isi_kilang.rit_sudah_ada(nilai_, mobil_ik, kg_ik, tgl_ik):
                                                raise ValueError("Rit dengan mobil, volume, dan tanggal yang sama sudah ada di tab ini (tidak ditulis ulang).")
                                            baris_, isi_ = isi_kilang.rencana_rit(nilai_, mobil_ik, supir_ik, kg_ik, unit_ik, tgl_ik, masuk_ik, lokasi_ik)
                                            isi_kilang.pastikan_kolom_lokasi(sesi_ik, _fid_ik, nama_tab_ik, nilai_)
                                            isi_kilang.tulis_baris(sesi_ik, _fid_ik, nama_tab_ik, id_tab_ik, baris_, isi_)
                                        _simpan_ik(_tulis_rit)
                            elif mode_ik == "Tambahan nota" and tab_ik:
                                n_nota_ = st.session_state.get("ik_nota_n", 0)   # naik setelah tersimpan: mengosongkan unggahan dan isian

                                def _baca_nota_unggah():
                                    f_ = st.session_state.get(f"ik_nota_file_{st.session_state.get('ik_nota_n', 0)}")
                                    nn_ = st.session_state.get("ik_nota_n", 0)
                                    st.session_state.pop("ik_nota_info", None)
                                    if f_ is None:
                                        return
                                    data_ = f_.getvalue()
                                    try:
                                        periksa_berkas(f_.name, data_)
                                        teks_ = nota_pertamina.teks_pdf(data_) if f_.name.lower().endswith(".pdf") else ""
                                    except ValueError as e_:
                                        st.session_state["ik_nota_info"] = ("error", str(e_))
                                        return
                                    h_ = nota_pertamina.baca_nota(teks_)
                                    if h_["no_nota"]:
                                        st.session_state[f"ik_nota_tamb_{nn_}"] = h_["no_nota"]
                                    if h_["tanggal"]:
                                        st.session_state[f"ik_tgl_tamb_{nn_}"] = h_["tanggal"]
                                        st.session_state["ik_tab_usul"] = nota_pertamina.nama_tab_bulan(h_["tanggal"])
                                    if h_["volume_kg"]:
                                        st.session_state[f"ik_kg_tamb_{nn_}"] = h_["volume_kg"]
                                    if h_["no_nota"] and h_["tanggal"] and h_["volume_kg"]:
                                        st.session_state["ik_nota_info"] = ("ok", "Isian terbaca dari nota. Periksa dulu, lalu simpan.")
                                    else:
                                        st.session_state["ik_nota_info"] = ("warn", "Sebagian isian tidak terbaca otomatis. Lengkapi yang kosong secara manual; file tetap ikut diunggah.")
                                file_nota_ = st.file_uploader("Unggah nota (PDF/JPG/PNG) untuk mengisi otomatis dan disimpan ke Drive", type=["pdf", "jpg", "jpeg", "png"],
                                                              key=f"ik_nota_file_{n_nota_}", on_change=_baca_nota_unggah)
                                info_nota_ = st.session_state.get("ik_nota_info") if file_nota_ is not None else None
                                if info_nota_:
                                    {"ok": st.success, "warn": st.warning, "error": st.error}[info_nota_[0]](info_nota_[1])
                                f1_, f2_, f3_ = st.columns(3)
                                nota_ik = f1_.text_input("Nomor nota tambahan", placeholder="316/XI/TRUK/2026", key=f"ik_nota_tamb_{n_nota_}")
                                tglnota_ik = f2_.date_input("Tanggal nota", key=f"ik_tgl_tamb_{n_nota_}")
                                kgtamb_ik = f3_.number_input("Volume tambahan (kg)", min_value=0, step=1000, key=f"ik_kg_tamb_{n_nota_}")
                                if st.button("Simpan tambahan nota ke Sheet", key="ik_simpan_tamb", type="primary"):
                                    if not nota_ik.strip() or kgtamb_ik <= 0:
                                        st.error("Isi nomor nota dan volume tambahan.")
                                    else:
                                        def _tulis_tamb():
                                            nilai_ = isi_kilang.baca_tab(sesi_ik, _fid_ik, nama_tab_ik)
                                            if nota_pertamina.nota_sudah_ada(nilai_, nota_ik):
                                                raise ValueError(f"Nota {nota_ik.strip()} sudah ada di tab {nama_tab_ik} (tidak ditulis ulang).")
                                            sesi_d_, tersimpan_ = None, []
                                            if file_nota_ is not None:   # file nota ke Drive dulu; bila menulis Sheet gagal, file dibatalkan
                                                sesi_d_ = sesi_drive()
                                                ext_ = file_nota_.name.rsplit(".", 1)[-1].lower()
                                                nm_d_ = f"Nota {re.sub(r'[^A-Za-z0-9]+', '-', nota_ik.strip()).strip('-')} {tglnota_ik:%Y-%m-%d}.{ext_}"
                                                hd_ = drive_io.simpan_dokumen(sesi_d_, drive_io.id_folder(_rahasia("drive_folder_id")), ["Nota Pertamina", str(tglnota_ik.year)],
                                                                              nm_d_, drive_io.mime_dari_nama(nm_d_), file_nota_.getvalue(), cache_folder_drive())
                                                tersimpan_.append({"drive_file_id": hd_["id"]})
                                            try:
                                                baris_, isi_ = isi_kilang.rencana_tambahan(
                                                    nilai_, kgtamb_ik, f"tambahan no nota {nota_ik.strip()} tgl {tglnota_ik.strftime('%d-%m-%Y')}")
                                                isi_kilang.tulis_baris(sesi_ik, _fid_ik, nama_tab_ik, id_tab_ik, baris_, isi_)
                                            except Exception:
                                                batalkan_unggahan(sesi_d_, tersimpan_)
                                                raise
                                            st.session_state["ik_nota_n"] = n_nota_ + 1
                                            st.session_state.pop("ik_nota_info", None)
                                            return "Tersimpan ke Google Sheet" + (f" dan file nota diunggah ke Drive (Nota Pertamina/{tglnota_ik.year})." if tersimpan_ else ".")
                                        _simpan_ik(_tulis_tamb)
                            elif mode_ik == "Tab / SO baru":
                                f1_, f2_ = st.columns(2)
                                nama_baru = f1_.text_input("Nama tab", value=("Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split()[hari_ini().month - 1] + f" {hari_ini().year}"), key="ik_nama_baru")
                                nota_baru = f2_.text_input("Nomor nota", placeholder="302/XI/TRUK/2026", key="ik_nota_baru")
                                f3_, f4_ = st.columns(2)
                                tglmulai_ik = f3_.date_input("Tanggal mulai isi", value=hari_ini(), key="ik_tgl_mulai")
                                kgso_ik = f4_.number_input("Volume SO (kg)", min_value=0, step=1000, value=0, key="ik_kg_so")
                                if st.button("Buat tab baru di Sheet", key="ik_simpan_tab", type="primary"):
                                    if not nama_baru.strip() or not nota_baru.strip() or kgso_ik <= 0:
                                        st.error("Isi nama tab, nomor nota, dan volume SO.")
                                    elif nama_baru.strip() in {n_ for n_, _ in tab_ik}:
                                        st.error("Nama tab itu sudah ada. Pakai nama lain.")
                                    else:
                                        _simpan_ik(lambda: isi_kilang.buat_tab(sesi_ik, _fid_ik, nama_baru.strip(),
                                                                               isi_kilang.judul_nota(tglmulai_ik, nota_baru, kgso_ik), kgso_ik))
                            st.caption("Baris ditulis di bawah data terakhir tab, dengan rumus No dan Sisa seperti kebiasaan di Sheet. "
                                       "Akun aplikasi (service account) harus berstatus Editor di Sheet ini.")
                if pengguna["peran"] == "admin" and _rahasia("sheet_kilang_id"):
                    with st.expander("Bagikan tautan baca-saja (tanpa login)"):
                        _alamat = str(_rahasia("alamat_aplikasi", "https://crm-cilacap.streamlit.app")).rstrip("/")
                        st.code(f"{_alamat}/?kilang={_token_kilang()}", language=None)
                        st.caption("Siapa pun yang memegang tautan ini bisa melihat (bukan mengubah) data Isi Kilang saja, tanpa menu lain. "
                                   "Untuk mencabut tautan lama: ubah nilai `tautan_kilang_versi` di Secrets (mis. dari 1 menjadi 2), lalu bagikan tautan baru.")
                        tampil_riwayat_akses("kilang", "kilang")
                tampil_data_isi_kilang(daftar_ik)

            elif tampil == "Selisih tonase bongkar":
                st.caption("Selisih = tonase muat (kirim) dikurangi tonase bongkar; persen dihitung dari tonase muat. Hanya surat jalan yang sudah "
                           "direalisasi, tidak batal, dan muat serta bongkarnya terisi. Bag/Drum sudah dalam kg.")
                tol_ = st.number_input("Toleransi susut (% dari tonase muat)", 0.0, 10.0, float(TOLERANSI_PERSEN), 0.1, key="st_tol")
                bs_ = baris_susut(sj_list, tol_)
                if not bs_:
                    st.info("Belum ada surat jalan yang punya tonase muat dan bongkar.")
                else:
                    ds_ = pd.DataFrame(bs_)
                    ds_["tgl"] = pd.to_datetime(ds_["tgl"], errors="coerce")
                    ds_ = ds_.dropna(subset=["tgl"])
                    a_, b_ = ds_["tgl"].min().date(), ds_["tgl"].max().date()
                    f1_, f2_ = st.columns([2, 3])
                    rn_ = f1_.date_input("Periode tgl kirim", (a_, b_), min_value=a_, max_value=b_, key="st_rentang")
                    if isinstance(rn_, tuple) and len(rn_) == 2:
                        ds_ = ds_[(ds_["tgl"].dt.date >= rn_[0]) & (ds_["tgl"].dt.date <= rn_[1])]
                    pil_cus_ = f2_.multiselect("Customer", sorted(ds_["customer"].dropna().unique()), key="st_cus")
                    if pil_cus_:
                        ds_ = ds_[ds_["customer"].isin(pil_cus_)]
                    pil_sup_ = st.multiselect("Supir", sorted(ds_["supir"].unique()), key="st_sup")
                    if pil_sup_:
                        ds_ = ds_[ds_["supir"].isin(pil_sup_)]
                    if ds_.empty:
                        st.info("Tidak ada data pada filter ini.")
                    else:
                        ds_["tgl"] = ds_["tgl"].dt.strftime("%Y-%m-%d")
                        tot_m_, tot_s_ = ds_["muat"].sum(), ds_["selisih"].sum()
                        n_lw_ = int(ds_["lewat"].sum())
                        k1_, k2_, k3_, k4_ = st.columns(4)
                        k1_.metric("Surat jalan", len(ds_))
                        k2_.metric("Total muat (kg)", fmt_angka_id(tot_m_))
                        k3_.metric("Total susut (kg)", fmt_angka_id(tot_s_))
                        k4_.metric("Susut / muat", f"{tot_s_ / tot_m_ * 100:.2f}%".replace(".", ","))
                        st.caption(f"{n_lw_} dari {len(ds_)} surat jalan ({n_lw_ / len(ds_) * 100:.1f}%) susutnya di atas toleransi {str(tol_).replace('.', ',')}%.")
                        cfg_ = {"muat": st.column_config.NumberColumn("Muat (kg)", format="localized"),
                                "bongkar": st.column_config.NumberColumn("Bongkar (kg)", format="localized"),
                                "selisih": st.column_config.NumberColumn("Selisih (kg)", format="localized"),
                                "persen": st.column_config.NumberColumn("Susut % dari muat", format="%.2f"),
                                "rit": "Rit", "rit_lewat": "Rit > toleransi",
                                "persen_rit_lewat": st.column_config.NumberColumn("% rit > toleransi", format="%.1f"),
                                "terburuk": st.column_config.NumberColumn("Susut terburuk %", format="%.2f"),
                                "kg_lewat": st.column_config.NumberColumn("Susut di atas toleransi (kg)", format="localized")}
                        st.markdown("**Track record supir** (urut susut % tertinggi)")
                        rs_ = pd.DataFrame(rekap_supir(ds_.to_dict("records")))[["supir", "rit", "muat", "bongkar", "selisih", "persen", "rit_lewat", "persen_rit_lewat", "kg_lewat", "terburuk"]]
                        st.dataframe(rs_.rename(columns={"supir": "Supir"}), hide_index=True, width="stretch", column_config=cfg_)
                        st.download_button("Unduh CSV track record supir", rs_.to_csv(index=False).encode("utf-8-sig"), "track_record_supir_susut.csv", "text/csv")
                        st.markdown("**Rincian per surat jalan**")
                        urut_ = st.radio("Urutkan", ["Susut % tertinggi", "Tanggal terbaru"], horizontal=True, key="st_urut")
                        dt_ = ds_.sort_values("persen", ascending=False) if urut_ == "Susut % tertinggi" else ds_.sort_values("tgl", ascending=False)
                        dt_ = dt_[["tgl", "no_do", "customer", "supir", "kenek", "no_mobil", "muat", "bongkar", "selisih", "persen", "lewat"]]
                        st.dataframe(dt_.rename(columns={"tgl": "Tgl", "no_do": "No DO", "customer": "Customer", "supir": "Supir", "kenek": "Kenek",
                                                         "no_mobil": "Mobil", "lewat": "> toleransi"}), hide_index=True, width="stretch", column_config=cfg_)
                        st.download_button("Unduh CSV rincian", dt_.to_csv(index=False).encode("utf-8-sig"), "selisih_tonase_bongkar.csv", "text/csv")

            elif tampil == "Rekap supir & kenek":
                if not sj_list:
                    st.info("Belum ada surat jalan.")
                else:
                    rk = pd.DataFrame([s for s in sj_list if not sj_batal(s)])
                    rk["tgl"] = pd.to_datetime(rk["tgl_do"], errors="coerce")
                    for c_ in ["kas_jalan", "fee_sales", "fee_kenek"]:
                        rk[c_] = rk[c_].map(angka_sj)
                    rk["kg"] = [kg_hitung(s) for s in rk.to_dict("records")]
                    rk = rk.dropna(subset=["tgl"])
                    a_, b_ = rk["tgl"].min().date(), rk["tgl"].max().date()
                    rentang = st.date_input("Periode tgl kirim", (a_, b_), min_value=a_, max_value=b_, key="sj_rentang")
                    if isinstance(rentang, tuple) and len(rentang) == 2:
                        rk = rk[(rk["tgl"].dt.date >= rentang[0]) & (rk["tgl"].dt.date <= rentang[1])]
                    sup = rk.groupby("n_sales").agg(rit=("no_do", "count"), kg=("kg", "sum"), kas_jalan=("kas_jalan", "sum"),
                                                    komisi=("fee_sales", "sum")).reset_index().sort_values("rit", ascending=False)
                    ken = rk.groupby("n_kenek").agg(rit=("no_do", "count"), kg=("kg", "sum"), komisi=("fee_kenek", "sum")
                                                    ).reset_index().sort_values("rit", ascending=False)
                    cfg = {"rit": "Rit", "kg": st.column_config.NumberColumn("Kg", format="localized"),
                           "kas_jalan": st.column_config.NumberColumn("Kas jalan", format="localized"),
                           "komisi": st.column_config.NumberColumn("Komisi", format="localized")}
                    st.markdown("**Supir**")
                    st.dataframe(sup.rename(columns={"n_sales": "Supir"}), hide_index=True, width="stretch", column_config=cfg)
                    st.markdown("**Kenek**")
                    st.dataframe(ken.rename(columns={"n_kenek": "Kenek"}), hide_index=True, width="stretch", column_config=cfg)

            else:  # Impor
                if not bisa_input:
                    st.info("Akun Anda tidak punya hak input, jadi tidak bisa mengimpor data.")
                else:
                    st.caption("Unggah berkas DBF dari sistem internal, boleh sekaligus: DBT002 (surat jalan), DBT002_mhn (permohonan kwitansi), "
                               "DBT003 (kwitansi), DBT004 (pembayaran), DBT005 (tanda terima). Jenis berkas dikenali dari isinya. "
                               "Surat jalan: nomor yang sudah ada diperbarui, yang baru ditambahkan, tautan PO tidak berubah. "
                               "Keempat tabel lain: baris dengan nomor yang sama diperbarui, yang baru ditambahkan, data bulan lain tidak dihapus (pembayaran: semua pembayaran sebuah kwitansi diganti oleh yang ada di berkas). Data yang ditandai terhapus di DBF dilewati.")
                    st.markdown("**Baca otomatis dari Google Drive**")
                    if not folder_data_unit():
                        st.caption("Belum diatur. Letakkan folder tiap bulan (berisi dbt002, dbt002_mhn, dbt003, dbt004, dbt005) di satu folder "
                                   "'data' di Google Drive, lalu isi `drive_folder_data` di Secrets dengan ID atau alamat folder itu "
                                   "(akun yang dipakai aplikasi harus bisa membukanya).")
                    else:
                        tahun_dr = int(st.number_input("Ambil data mulai tahun", 2000, 2100, TAHUN_AWAL, key="sj_tahun_drive"))
                        if st.button("Baca semua folder bulan dari Drive", key="sj_baca_drive"):
                            try:
                                with st.status("Membaca folder data di Google Drive...", expanded=True) as stt:
                                    sesi_dd = sesi_drive_data()
                                    induk_dd = drive_io.id_folder(folder_data_unit())
                                    nama_induk = drive_io.cek_folder(sesi_dd, induk_dd)
                                    berkas_dd = drive_io.cari_berkas(sesi_dd, induk_dd, lambda n_: nama_dbt(n_) or nama_arsip(n_))
                                    if not berkas_dd:
                                        stt.update(label="Tidak ada berkas DBT yang ditemukan", state="error")
                                        st.warning(f"Folder '{nama_induk}' tidak berisi arsip .7z/.zip, dbt002, dbt002_mhn, dbt003, dbt004, atau dbt005 (di folder itu "
                                                   "maupun subfoldernya).")
                                    else:
                                        hasil_dd, ringkas_dd, per_folder = [], [], {}
                                        def proses_dd(jalur_, nama_f, raw_f, label_):
                                            try:
                                                jn_, rc_, jml_, lw_ = baca_berkas(raw_f, tahun_dr, jalur_)
                                            except Exception as e:
                                                ringkas_dd.append(f":red[{label_}: dilewati ({e})]")
                                                return
                                            hasil_dd.append((jalur_, nama_f, jn_, rc_))
                                            per_folder.setdefault(jalur_, []).append(f"{nama_f} = {jn_} {len(rc_)}/{jml_}")
                                        for n_, (jalur_, f_) in enumerate(berkas_dd, 1):
                                            if nama_arsip(f_["name"]):
                                                ukuran_mb = int(f_.get("size") or 0) / 1048576
                                                st.write(f"({n_}/{len(berkas_dd)}) {f_['name']}: mengunduh arsip ({ukuran_mb:,.0f} MB), lalu mengekstrak berkas DBT saja. Tahap ini bisa beberapa menit.")
                                                with tempfile.TemporaryDirectory() as tmp_:
                                                    lokal_ = os.path.join(tmp_, "arsip" + os.path.splitext(f_["name"])[1].lower())
                                                    try:
                                                        drive_io.unduh_ke_berkas(sesi_dd, f_["id"], lokal_)
                                                        isi_ = keluarkan_dbt(lokal_, os.path.join(tmp_, "isi"))
                                                    except Exception as e:
                                                        ringkas_dd.append(f":red[{f_['name']}: gagal ({e})]")
                                                        continue
                                                    os.remove(lokal_)
                                                    if not isi_:
                                                        ringkas_dd.append(f":red[{f_['name']}: tidak ada dbt002, dbt002_mhn, dbt003, dbt004, atau dbt005 di dalamnya]")
                                                    for jalur_a, path_a in isi_:
                                                        st.write(f"{f_['name']}/{jalur_a}/{os.path.basename(path_a)}")
                                                        with open(path_a, "rb") as fh_:
                                                            proses_dd(f"{f_['name']}/{jalur_a}", os.path.basename(path_a), fh_.read(),
                                                                      f"{f_['name']}/{jalur_a}/{os.path.basename(path_a)}")
                                            else:
                                                st.write(f"({n_}/{len(berkas_dd)}) {jalur_}/{f_['name']}")
                                                try:
                                                    raw_f = drive_io.unduh_file(sesi_dd, f_["id"])
                                                except Exception as e:
                                                    ringkas_dd.append(f":red[{jalur_}/{f_['name']}: gagal diunduh ({e})]")
                                                    continue
                                                proses_dd(jalur_, f_["name"], raw_f, f"{jalur_}/{f_['name']}")
                                        hasil_dd.sort(key=lambda x_: (x_[0].lower(), x_[1].lower()))
                                        for jalur_, daftar_ in per_folder.items():
                                            ringkas_dd.insert(0, f"**{jalur_}**: " + " · ".join(daftar_))
                                        paket_dd = gabung_folder(hasil_dd)
                                        ringkas_dd.append("**Setelah digabung dari semua folder:** " + ", ".join(
                                            f"{j_} {len(r_)} baris" for j_, r_ in paket_dd.items()))
                                        if "SuratJalan" in paket_dd:
                                            b_, u_, s_ = bandingkan(sj_df.to_dict("records"), paket_dd["SuratJalan"])
                                            ringkas_dd.append(f"Surat jalan dibandingkan dengan Sheet: baru {b_}, berubah {u_}, tidak berubah {s_}")
                                        st.session_state["sj_paket"] = {"paket": paket_dd, "ringkas": ringkas_dd, "tahun": tahun_dr, "ganti": False}
                                        stt.update(label=f"Selesai: {len(hasil_dd)} berkas dari {len(per_folder)} folder", state="complete")
                            except drive_io.DriveError as e:
                                st.error(str(e))
                    st.markdown("**Atau unggah manual**")
                    with st.form("sj_form_impor", clear_on_submit=False):
                        tahun_i = int(st.number_input("Impor data mulai tahun", 2000, 2100, TAHUN_AWAL, key="sj_tahun"))
                        f_list = st.file_uploader("Berkas DBF", type=["dbf"], accept_multiple_files=True, key="sj_dbf")
                        baca_klik = st.form_submit_button("Baca berkas")
                    if baca_klik:
                        paket, ringkas_i = {}, []
                        for f_dbf in f_list or []:
                            try:
                                raw_d = f_dbf.getvalue()
                                info_d = info_dbf(raw_d)
                                jenis_d = jenis_berkas([c["nama"] for c in info_d["kolom"]])
                                if jenis_d is None:
                                    raise ValueError("jenis berkas tidak dikenali (bukan DBT002, DBT002_mhn, DBT003, DBT004, DBT005, atau DBM001)")
                                if jenis_d == "SuratJalan":
                                    b_d, _ = baca_dbf(raw_d, kolom=SUMBER_SJ)
                                    semua_d = dari_dbf(b_d)
                                    recs_d = [r_ for r_ in semua_d if r_["tgl_do"][:4].isdigit() and int(r_["tgl_do"][:4]) >= tahun_i]
                                    lewat_d = len(b_d) - len(recs_d)
                                elif jenis_d == "LimitCus":
                                    b_d, _ = baca_dbf(raw_d, kolom=TABEL_PEN[jenis_d]["sumber"])
                                    bln_d = hari_ini().strftime("%Y%m")   # unggah manual: dicatat sebagai master bulan ini
                                    recs_d, lewat_d = siapkan_limit(b_d, bln_d, tahun_i)
                                else:
                                    b_d, _ = baca_dbf(raw_d, kolom=TABEL_PEN[jenis_d]["kolom"])
                                    recs_d, lewat_d = siapkan_pen(jenis_d, b_d, tahun_i)
                            except Exception as e:
                                st.error(f"{f_dbf.name}: tidak bisa dibaca ({e})")
                                continue
                            paket[jenis_d] = recs_d
                            nama_d = "Surat jalan (DBT002)" if jenis_d == "SuratJalan" else TABEL_PEN[jenis_d]["nama"]
                            if jenis_d == "SuratJalan":
                                b_, u_, s_ = bandingkan(sj_df.to_dict("records"), recs_d)
                                ringkas_i.append(f"**{nama_d}** ({f_dbf.name}): record {info_d['jumlah_record']}, dipakai {len(recs_d)}, "
                                         f"dilewati {lewat_d} · baru {b_}, berubah {u_}, tidak berubah {s_}")
                            else:
                                ringkas_i.append(f"**{nama_d}** ({f_dbf.name}): record {info_d['jumlah_record']}, dipakai {len(recs_d)}, "
                                         f"dilewati {lewat_d} (sebelum {tahun_i} atau tanpa tanggal) · ditambahkan atau diperbarui per nomor, data lain di tab '{jenis_d}' tidak dihapus")
                        st.session_state["sj_paket"] = {"paket": paket, "ringkas": ringkas_i, "tahun": tahun_i, "ganti": False}
                    simpan = st.session_state.get("sj_paket") or {}
                    paket, tahun_i = simpan.get("paket", {}), simpan.get("tahun", tahun_i)
                    ganti_dr = bool(simpan.get("ganti"))
                    if paket and ganti_dr:
                        st.info("Hasil dari Drive memuat seluruh data sejak tahun yang dipilih, jadi isi tab Permohonan, Kwitansi, Pembayaran, dan "
                                "TandaTerima akan **diganti seluruhnya** (disusun ulang dari semua folder di Drive). "
                                "Surat jalan tetap ditambah dan diperbarui per nomor supaya tautan PO tidak hilang.")
                    for t_ in simpan.get("ringkas", []):
                        st.write(t_)
                    if paket and st.button(f"Impor {len(paket)} berkas", type="primary"):
                        hasil_i, galat_i = [], []
                        for jenis_d, recs_d in paket.items():
                            if not recs_d:
                                galat_i.append(f"{jenis_d}: tidak ada data sejak {tahun_i}, dilewati")
                                continue
                            try:
                                if jenis_d == "SuratJalan":
                                    h_ = impor_sj(ws_sj, recs_d)
                                    hasil_i.append(f"surat jalan {h_[0]} baru, {h_[1]} diperbarui")
                                else:
                                    if ganti_dr:
                                        n_g = ganti_isi(sambung_pen(jenis_d), jenis_d, recs_d)
                                        hasil_i.append(f"{jenis_d}: diganti seluruhnya, {n_g} baris")
                                    else:
                                        b_n, u_n, s_n, t_n = gabung_isi(sambung_pen(jenis_d), jenis_d, recs_d)
                                        hasil_i.append(f"{jenis_d}: {b_n} baru, {u_n} diperbarui, {s_n} tidak berubah (total {t_n} baris)")
                            except Exception as e:
                                galat_i.append(f"{jenis_d}: gagal ({e})")
                        st.session_state.pop("sj_paket", None)
                        muat_sj.clear()
                        muat_pen.clear()
                        for g_ in galat_i:
                            st.error(g_)
                        if hasil_i:
                            st.session_state["pesan"] = "Impor selesai: " + "; ".join(hasil_i) + "."
                            if not galat_i:
                                st.rerun()

def _ctrl_ket(syarat, tempo, amp, cek):
    """Kunci pengaturan penyusun teks Ketentuan (untuk tahu apakah teks tersimpan masih sesuai pengaturan)."""
    k = syarat == "Kredit"
    return (syarat, int(tempo) if k else 0, str(amp).strip(), bool(cek) if k else True)


def mulai_ubah_surat(rec, isi):
    """Callback tombol 'Ubah surat ini': isi form dengan data surat tersimpan (nomor dan tanggal surat tidak diubah)."""
    ss = st.session_state
    syarat = isi.get("syarat") or "Cash before delivery"
    tempo = int(isi.get("tempo") or 30)
    amp = isi.get("amp") or ""
    cek = bool(isi.get("cek", True))
    ss["sk_tgl"] = date.fromisoformat(isi["tanggal"]) if isinstance(isi["tanggal"], str) else isi["tanggal"]
    ss["sk_kepada"] = isi.get("kepada", "")
    for k_, v_, d_ in (("sk_kota", "kota", "Cilacap"), ("sk_lamp", "lampiran", "-"), ("sk_perihal", "perihal", "Penawaran Harga"),
                       ("sk_di", "di", "Tempat"), ("sk_up", "up", ""), ("sk_pembuka", "pembuka", surat_pdf.PEMBUKA_BAWAAN),
                       ("sk_penutup", "penutup", surat_pdf.PENUTUP_BAWAAN), ("sk_cpn", "cp_nama", ""), ("sk_cph", "cp_hp", "")):
        ss[k_] = isi.get(v_) or d_
    ss["sk_syarat"], ss["sk_tempo"], ss["sk_amp"], ss["sk_cek"] = syarat, tempo, amp, cek
    ss["sk_pic"] = isi.get("pic") or isi.get("cp_nama") or ""
    try:
        daftar = muat_ttd()
    except Exception:
        daftar = []
    idx = next((i_ + 1 for i_, t_ in enumerate(daftar) if str(t_["id"]) == str(isi.get("ttd_id", ""))), 0)
    ss["sk_ttd_pil"] = idx
    kid = str(daftar[idx - 1]["id"]) if idx else "0"
    ss[f"sk_ttd_{kid}"] = isi.get("ttd_nama", "")
    ss[f"sk_jab_{kid}"] = isi.get("ttd_jabatan", "")
    ss["pesan"] = "Surat dimuat ke form. Buka tab Input surat penawaran untuk mengubahnya."
    ss["sk_edit"] = {"nomor": rec["nomor"], "baris": rec.get("baris_register", ""), "isi": isi, "ket": isi.get("ketentuan", ""),
                     "ctrl": _ctrl_ket(syarat, tempo, amp, cek), "customer_lama": rec.get("customer", "")}
    ss.pop("sk_hasil", None)


def batal_ubah_surat():
    st.session_state.pop("sk_edit", None)


if tab_surat is not None:
    with tab_surat:
        _sk_jenis = st.radio("Jenis surat", ["Surat penawaran harga", "Surat tugas perjalanan dinas"], horizontal=True, key="sk_jenis",
                             label_visibility="collapsed")
        id_reg = _rahasia("drive_file_nomor_surat")
        if _sk_jenis == "Surat tugas perjalanan dinas":
            import perdin
            perdin.tampil(st, buka_sheet(), pengguna, hari_ini())
        elif not id_reg:
            st.info("Belum diatur. Isi `drive_file_nomor_surat` di Secrets dengan alamat berkas register nomor surat (NOMOR SURAT KELUAR.xlsx) di Google Drive. "
                    "Akun Google Drive yang dipakai aplikasi harus bisa mengubah berkas itu.")
        else:
            id_reg = nsr.id_berkas(id_reg)
            _sk_tab_in, _sk_tab_data = st.tabs(["Input surat penawaran", "Data surat penawaran"])
            with _sk_tab_in:
                edit_s = st.session_state.get("sk_edit")
                if edit_s:
                    st.warning(f"Mode ubah surat **{edit_s['nomor']}**. Nomor dan tanggal surat tetap. Perubahan disimpan ke riwayat dan nama customer di register "
                               "ikut diperbarui.")
                    st.button("Batal ubah", on_click=batal_ubah_surat, key="sk_batal_ubah")
                sk1, sk2 = st.columns(2)
                tgl_s = sk1.date_input("Tanggal surat", value=hari_ini(), key="sk_tgl", disabled=bool(edit_s))
                opsi_cus = [""] + sorted({str(n_).strip() for n_ in df["nama_customer"] if str(n_).strip()}, key=str.upper)
                kepada_s = sk2.selectbox("Kepada Yth (pilih customer atau ketik nama baru)", opsi_cus, accept_new_options=True, key="sk_kepada")
                slot_s = None
                try:
                    slot_s = intip_nomor(id_reg, tgl_s.year)
                    if not edit_s:
                        st.info(f"Nomor surat berikutnya: **{nsr.format_nomor(slot_s['nomor'], nsr.KODE_PENAWARAN, tgl_s)}** "
                                f"(baris {slot_s['baris']} di sheet {tgl_s.year}). Nomor baru dipastikan saat tombol Buat surat ditekan.")
                except (nsr.RegisterError, drive_io.DriveError) as e:
                    st.error(str(e))
                except Exception as e:
                    st.error(f"Register nomor surat tidak bisa dibaca: {e}")
                f1, f2, f3 = st.columns(3)
                kota_s = f1.text_input("Kota", "Cilacap", key="sk_kota")
                lamp_s = f2.text_input("Lampiran", "-", key="sk_lamp")
                perihal_s = f3.text_input("Perihal", "Penawaran Harga", key="sk_perihal")
                di_s, up_s = st.columns(2)
                di_s = di_s.text_input("Di", "Tempat", key="sk_di")
                up_s = up_s.text_input("Up (opsional)", "", key="sk_up", placeholder="mis. Bapak Deddy",
                                       help="Bila diisi, muncul baris 'Up : ...' di bawah 'Di Tempat'.")
                pembuka_s = st.text_area("Kalimat pembuka", surat_pdf.PEMBUKA_BAWAAN, height=90, key="sk_pembuka")
                st.markdown("**Produk dan harga**")
                if edit_s:
                    produk_awal = pd.DataFrame([{"Jenis produk": p_[0], "Harga (Rp)": int(round(float(p_[1]))),
                                                 "Satuan": "Drum 200 kg" if surat_pdf.satuan_produk(p_[0], p_[2] if len(p_) > 2 else "ton") == "drum" else "Ton"}
                                                for p_ in edit_s["isi"].get("produk", [])]
                                               or {"Jenis produk": [""], "Harga (Rp)": [0], "Satuan": ["Ton"]})
                else:
                    produk_awal = pd.DataFrame({"Jenis produk": ["Aspal Curah Pen 60/70"], "Harga (Rp)": [0], "Satuan": ["Ton"]})
                produk_s = st.data_editor(produk_awal, num_rows="dynamic",
                                          hide_index=True, width="stretch", key=f"sk_produk_{edit_s['nomor']}" if edit_s else "sk_produk",
                                          column_config={"Harga (Rp)": st.column_config.NumberColumn(min_value=0, step=1000, format="localized"),
                                                         "Satuan": st.column_config.SelectboxColumn(options=["Ton", "Drum 200 kg"], default="Ton", width=120)})
                st.caption("Satuan Ton = Harga/Ton; Drum 200 kg = Harga/Drum @200Kg. Bila ada produk per drum (mis. aspal emulsi), surat memakai tabel dua kolom harga. "
                           "Satuan yang dikosongkan otomatis Drum untuk nama yang memuat \"emulsi\", selain itu Ton.")
                h1, h2, h3, h4 = st.columns([2, 1, 2, 2])
                syarat_s = h1.radio("Syarat pembayaran", ["Cash before delivery", "Kredit"], horizontal=True, key="sk_syarat")
                tempo_s = h2.number_input("Tempo (hari)", min_value=1, max_value=365, value=30, step=1, key="sk_tempo",
                                          disabled=syarat_s != "Kredit")
                amp_s = h3.text_input("Lokasi AMP tujuan", "", key="sk_amp", placeholder="mis. Sleman")
                cek_s = h4.checkbox("Jaminan cek", value=True, key="sk_cek", disabled=syarat_s != "Kredit",
                                    help="Kredit tanpa jaminan cek: kalimatnya menjadi 'di transfer ke :'.")
                st.caption("Teks Ketentuan di bawah mengikuti pilihan ini. Mengubah syarat, tempo, atau lokasi AMP akan menyusun ulang teksnya.")
                ket_bawaan_s = surat_pdf.ketentuan_bawaan(syarat_s, tempo_s if syarat_s == "Kredit" else 0, amp_s, cek_s)
                ctrl_s = _ctrl_ket(syarat_s, tempo_s, amp_s, cek_s)
                if edit_s and ctrl_s == edit_s["ctrl"]:
                    ket_bawaan_s = edit_s["ket"]      # teks Ketentuan tersimpan (selama pengaturan di atas belum diubah)
                ket_s = st.text_area("Ketentuan (satu baris satu poin; awali dengan > untuk baris tebal tanpa tanda strip)", ket_bawaan_s,
                                     height=190, key=("sk_ket_e" + str(edit_s["nomor"]) + "_" if edit_s else "sk_ket_")
                                     + f"{syarat_s}_{tempo_s if syarat_s == 'Kredit' else 0}_{amp_s.strip()}_{int(bool(cek_s))}")
                penutup_s = st.text_area("Kalimat penutup", surat_pdf.PENUTUP_BAWAAN, height=70, key="sk_penutup")
                try:
                    daftar_ttd = muat_ttd()
                except Exception as e:
                    daftar_ttd = []
                    st.warning(f"Daftar tanda tangan tidak bisa dibaca: {e}")
                pil_ttd = st.selectbox("Tanda tangan digital", range(len(daftar_ttd) + 1), key="sk_ttd_pil",
                                       format_func=lambda i_: "(tanpa tanda tangan digital)" if i_ == 0
                                       else f"{daftar_ttd[i_ - 1]['nama']} - {daftar_ttd[i_ - 1]['jabatan']}")
                ent_ttd = daftar_ttd[pil_ttd - 1] if pil_ttd else None
                kid_ttd = ent_ttd["id"] if ent_ttd else "0"
                g1, g2, g3, g4 = st.columns(4)
                ttd_n = g1.text_input("Penandatangan", ent_ttd["nama"] if ent_ttd else "Junior S", key=f"sk_ttd_{kid_ttd}")
                ttd_j = g2.text_input("Jabatan", ent_ttd["jabatan"] if ent_ttd else "Marketing Manager", key=f"sk_jab_{kid_ttd}")
                cp_n = g3.text_input("Contact person", "Junior", key="sk_cpn")
                cp_h = g4.text_input("No. HP contact person", "081211112504", key="sk_cph")
                pic_s = st.text_input("PIC di register", cp_n, key="sk_pic", help="Kolom PIC di register nomor surat.")
                if edit_s:
                    simpan_ubah = st.button(f"Simpan perubahan surat {edit_s['nomor']}", type="primary", disabled=not bisa_input, key="sk_simpan_ubah")
                if edit_s and simpan_ubah:
                    produk_ok = surat_pdf.produk_dari_editor(produk_s.to_dict("records"))
                    if not str(kepada_s).strip():
                        st.error("Isi nama customer (Kepada Yth).")
                    elif not produk_ok or any(p_[1] <= 0 for p_ in produk_ok):
                        st.error("Isi minimal satu produk dan harganya harus lebih dari 0.")
                    else:
                        lama = edit_s["isi"]
                        isi_s = {**lama, "kota": kota_s, "lampiran": lamp_s, "perihal": perihal_s, "kepada": str(kepada_s).strip(), "di": di_s,
                                 "up": up_s.strip(), "pembuka": pembuka_s, "produk": produk_ok, "ketentuan": ket_s, "penutup": penutup_s,
                                 "ttd_nama": ttd_n, "ttd_jabatan": ttd_j, "cp_nama": cp_n, "cp_hp": cp_h, "ttd_id": str(kid_ttd), "pic": pic_s.strip(),
                                 "syarat": syarat_s, "tempo": int(tempo_s), "amp": amp_s.strip(), "cek": bool(cek_s)}
                        tgl_lama = date.fromisoformat(lama["tanggal"]) if isinstance(lama["tanggal"], str) else lama["tanggal"]
                        try:
                            nsr.ubah_riwayat(sambung_surat(), edit_s["nomor"], str(kepada_s).strip(), perihal_s, isi_s, pengguna["username"],
                                             sekarang().strftime("%Y-%m-%d %H:%M"))
                        except Exception as e:
                            st.error(f"Perubahan gagal disimpan: {e}")
                        else:
                            peringatan = ""
                            if str(kepada_s).strip() != str(edit_s.get("customer_lama", "")).strip():
                                try:
                                    ok_reg = nsr.ubah_customer_register(sesi_drive(), id_reg, tgl_lama.year, int(edit_s["baris"]),
                                                                        int(edit_s["nomor"].split("/")[0]), str(kepada_s).strip())
                                    if not ok_reg:
                                        peringatan = "Nama customer di register tidak diubah (baris register berbeda atau register bukan Google Sheet asli); ubah manual bila perlu."
                                except Exception as e:
                                    peringatan = f"Nama customer di register gagal diperbarui: {e}"
                            pdf_s = surat_pdf.buat_pdf({**isi_s, "tanggal": tgl_lama, "produk": [tuple(p_) for p_ in produk_ok],
                                                        "ttd_gambar": gambar_ttd(ent_ttd)})
                            nama_file_s = "Penawaran_" + re.sub(r"[^A-Za-z0-9]+", "_", str(kepada_s).strip()).strip("_")[:40] + f"_{tgl_lama:%d%m%y}.pdf"
                            muat_riwayat_surat.clear()
                            st.session_state["sk_hasil"] = {"nomor": edit_s["nomor"], "pdf": pdf_s, "nama": nama_file_s, "baris": edit_s["baris"], "ubah": True,
                                                            "peringatan": peringatan}
                            st.session_state.pop("sk_edit", None)
                            st.rerun()
                if not edit_s and st.button("Buat surat dan catat nomor", type="primary", disabled=not bisa_input or slot_s is None, key="sk_buat"):
                    produk_ok = surat_pdf.produk_dari_editor(produk_s.to_dict("records"))
                    if not str(kepada_s).strip():
                        st.error("Isi nama customer (Kepada Yth).")
                    elif not produk_ok or any(p_[1] <= 0 for p_ in produk_ok):
                        st.error("Isi minimal satu produk dan harganya harus lebih dari 0.")
                    else:
                        try:
                            nomor_s, n_s, baris_s = nsr.ambil_nomor(sesi_drive(), id_reg, tgl_s, nsr.KODE_PENAWARAN, str(kepada_s).strip(),
                                                                    nsr.KETERANGAN_PENAWARAN, pic_s.strip())
                        except (nsr.RegisterError, drive_io.DriveError) as e:
                            st.error(f"Nomor surat gagal dicatat di register, surat tidak dibuat: {e}")
                        else:
                            isi_s = {"tanggal": tgl_s.isoformat(), "kota": kota_s, "nomor": nomor_s, "lampiran": lamp_s, "perihal": perihal_s,
                                     "kepada": str(kepada_s).strip(), "di": di_s, "up": up_s.strip(), "pembuka": pembuka_s, "produk": produk_ok, "ketentuan": ket_s,
                                     "penutup": penutup_s, "ttd_nama": ttd_n, "ttd_jabatan": ttd_j, "cp_nama": cp_n, "cp_hp": cp_h,
                                     "ttd_id": str(kid_ttd), "pic": pic_s.strip(), "syarat": syarat_s, "tempo": int(tempo_s), "amp": amp_s.strip(),
                                     "cek": bool(cek_s)}
                            pdf_s = surat_pdf.buat_pdf({**isi_s, "tanggal": tgl_s, "ttd_gambar": gambar_ttd(ent_ttd)})
                            nama_file_s = "Penawaran_" + re.sub(r"[^A-Za-z0-9]+", "_", str(kepada_s).strip()).strip("_")[:40] + f"_{tgl_s:%d%m%y}.pdf"
                            try:
                                ws_sr = sambung_surat()
                                if ws_sr is not None:
                                    nsr.simpan_riwayat(ws_sr, nomor_s, tgl_s, str(kepada_s).strip(), perihal_s, nsr.KODE_PENAWARAN, baris_s, isi_s,
                                                       pengguna["username"], sekarang().strftime("%Y-%m-%d %H:%M"))
                            except Exception as e:
                                st.warning(f"Nomor sudah tercatat di register, tetapi riwayat di aplikasi gagal disimpan: {e}")
                            muat_riwayat_surat.clear()
                            intip_nomor.clear()
                            st.session_state["sk_hasil"] = {"nomor": nomor_s, "pdf": pdf_s, "nama": nama_file_s, "baris": baris_s}
                hasil_s = st.session_state.get("sk_hasil")
                if hasil_s:
                    if hasil_s.get("ubah"):
                        st.success(f"Perubahan surat {hasil_s['nomor']} disimpan. Unduh PDF yang sudah diperbarui di bawah.")
                        if hasil_s.get("peringatan"):
                            st.warning(hasil_s["peringatan"])
                    else:
                        st.success(f"Surat {hasil_s['nomor']} dibuat dan nomornya tercatat di register (baris {hasil_s['baris']}).")
                    st.download_button("Unduh PDF surat", hasil_s["pdf"], hasil_s["nama"], "application/pdf", key="sk_unduh")
                if slot_s and slot_s["terakhir"]:
                    with st.expander("Nomor terakhir di register"):
                        st.dataframe(pd.DataFrame([{"Nomor": r_["nomor"], "Tanggal": r_["tanggal"], "Customer": r_["customer"],
                                                    "Keterangan": r_["keterangan"], "PIC": r_["pic"]} for r_ in reversed(slot_s["terakhir"])]),
                                     hide_index=True, width="stretch")
                if pengguna["peran"] == "admin":
                    with st.expander("Kelola daftar tanda tangan digital (admin)"):
                        st.caption("Gambar tanda tangan disimpan di tab TandaTangan pada Google Sheet CRM, dan hanya bisa dipilih oleh pengguna yang punya "
                                   "menu Surat Keluar. Pakai foto/scan tanda tangan di kertas putih; latar putih otomatis dibuat transparan.")
                        t1, t2 = st.columns(2)
                        ttd_nama_b = t1.text_input("Nama penandatangan", key="ttd_baru_nama")
                        ttd_jab_b = t2.text_input("Jabatan", key="ttd_baru_jab")
                        st.markdown("**Gambar tanda tangan di sini** (mouse, jari, atau pena), lalu klik *Gunakan gambar ini*")
                        gambar_pad = ttd_pad.kanvas_tanda_tangan("ttd_pad")
                        if gambar_pad:
                            st.image(gambar_pad, width=180, caption="Gambar yang akan disimpan")
                        ttd_file_b = st.file_uploader("Atau unggah gambar tanda tangan (PNG/JPG)", type=["png", "jpg", "jpeg"], key="ttd_baru_file")
                        if ttd_file_b is not None and not gambar_pad:
                            st.image(ttd_file_b.getvalue(), width=180)
                        if st.button("Simpan tanda tangan", key="ttd_baru_simpan", disabled=not bisa_input):
                            sumber_ttd = gambar_pad or (ttd_file_b.getvalue() if ttd_file_b is not None else None)
                            if not ttd_nama_b.strip() or not ttd_jab_b.strip() or sumber_ttd is None:
                                st.error("Isi nama, jabatan, dan gambar tanda tangan (gambar di kanvas atau unggah file).")
                            else:
                                try:
                                    b64_t = nsr.kecilkan_gambar(sumber_ttd)
                                    nsr.simpan_ttd(sambung_ttd(), ttd_nama_b.strip(), ttd_jab_b.strip(), b64_t, pengguna["username"],
                                                   sekarang().strftime("%Y-%m-%d %H:%M"))
                                    muat_ttd.clear()
                                    st.success("Tanda tangan disimpan.")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Gagal menyimpan: {e}")
                        for t_ in muat_ttd():
                            c1_, c2_, c3_ = st.columns([1, 3, 1])
                            img_t = gambar_ttd(t_)
                            if img_t:
                                c1_.image(img_t, width=110)
                            c2_.markdown(f"**{t_['nama']}**  \n{t_['jabatan']}")
                            if c3_.button("Hapus", key=f"ttd_hapus_{t_['id']}", disabled=not bisa_input):
                                nsr.hapus_ttd(sambung_ttd(), t_["id"])
                                muat_ttd.clear()
                                st.rerun()
            with _sk_tab_data:
                st.markdown("**Data surat penawaran**")
                riw = muat_riwayat_surat()
                if not riw:
                    st.caption("Belum ada.")
                else:
                    riw = sorted(riw, key=lambda r_: str(r_.get("dibuat_pada", "")), reverse=True)
                    tr_s = pd.DataFrame([{"Nomor": r_["nomor"], "Tanggal": r_["tanggal"], "Customer": r_["customer"], "Perihal": r_["perihal"],
                                          "Dibuat oleh": r_["dibuat_oleh"]} for r_ in riw])
                    if bisa_input:
                        with st.expander("Sinkronkan ke register (Google Drive)"):
                            st.caption("Surat yang ada di riwayat aplikasi tetapi barisnya belum terisi di register nomor surat akan ditulis ke register. "
                                       "Baris register yang sudah terisi tidak pernah ditimpa.")
                            _tahun_sk = st.selectbox("Tahun", sorted({str(r_["tanggal"])[:4] for r_ in riw}, reverse=True), key="sk_sync_tahun")
                            _entri_sk = []
                            for r_ in riw:
                                try:
                                    if str(r_["tanggal"])[:4] != _tahun_sk or f"/{nsr.KODE_PENAWARAN}/" not in str(r_["nomor"]):
                                        continue
                                    _isi_sk = json.loads(r_["isi"]) if r_.get("isi") else {}
                                    _entri_sk.append({"n": int(str(r_["nomor"]).split("/")[0]), "tgl": date.fromisoformat(str(r_["tanggal"])[:10]),
                                                      "customer": str(r_["customer"]).strip(), "ket": nsr.KETERANGAN_PENAWARAN,
                                                      "pic": str(_isi_sk.get("pic") or _isi_sk.get("cp_nama") or "").strip()})
                                except Exception:
                                    continue
                            try:
                                _tulis_sk, _lewati_sk = nsr.sinkron_register(sesi_drive(), id_reg, int(_tahun_sk), _entri_sk, tulis_nyata=False)
                            except Exception as e_:
                                _tulis_sk, _lewati_sk = [], []
                                st.error(f"Register tidak bisa dibaca: {e_}")
                            if _tulis_sk:
                                st.write(f"Akan ditulis ke register ({len(_tulis_sk)} surat):")
                                st.dataframe(pd.DataFrame([{"Baris": b_, "Nomor": e_["n"], "Tanggal": e_["tgl"], "Customer": e_["customer"], "PIC": e_["pic"]}
                                                           for b_, e_ in _tulis_sk]), hide_index=True, width="stretch")
                                if st.button(f"Tulis {len(_tulis_sk)} surat ke register", type="primary", key="sk_sync_tulis"):
                                    try:
                                        _t2, _ = nsr.sinkron_register(sesi_drive(), id_reg, int(_tahun_sk), _entri_sk)
                                        st.session_state["pesan"] = f"{len(_t2)} surat ditulis ke register."
                                        st.rerun()
                                    except Exception as e_:
                                        st.error(f"Gagal menulis ke register: {e_}")
                            elif not _lewati_sk:
                                st.caption("Tidak ada surat penawaran tahun ini di riwayat.")
                            else:
                                st.success("Semua surat di riwayat sudah ada di register.")
                            for e_, alasan in _lewati_sk:
                                if "sudah ada" not in alasan or "atas nama" in alasan:
                                    st.warning(f"Nomor {e_['n']:03d} ({e_['customer']}): {alasan}")
                    pil_s = st.dataframe(tr_s, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="sk_riwayat")
                    if pil_s.selection.rows:
                        r_pilih = riw[pil_s.selection.rows[0]]
                        try:
                            isi_r = json.loads(r_pilih["isi"])
                            isi_r["tanggal"] = date.fromisoformat(isi_r["tanggal"])
                            isi_r["produk"] = [tuple(p_) for p_ in isi_r["produk"]]
                            isi_r["ttd_gambar"] = gambar_ttd(next((t_ for t_ in muat_ttd() if str(t_["id"]) == str(isi_r.get("ttd_id", ""))), None))
                            st.button(f"Ubah surat {r_pilih['nomor']}", on_click=mulai_ubah_surat, args=(r_pilih, json.loads(r_pilih["isi"])),
                                      key="sk_ubah_mulai", disabled=not bisa_input,
                                      help="Buka surat ini di bagian Input surat penawaran. Nomor dan tanggal tidak berubah.")
                            st.download_button(f"Unduh ulang PDF {r_pilih['nomor']}", surat_pdf.buat_pdf(isi_r),
                                               "Penawaran_" + re.sub(r"[^A-Za-z0-9]+", "_", r_pilih["nomor"]).strip("_") + ".pdf", "application/pdf",
                                               key="sk_unduh_ulang")
                        except Exception as e:
                            st.warning(f"Isi surat ini tidak bisa dibuka ulang: {e}")

tab_biaya = _tab_menu.get("Data Biaya")
if tab_biaya is not None:
    with tab_biaya:
        _tb1, _tb_ban, _tb_bk, _tb2 = st.tabs(["Laporan armada", "Pembelian ban", "Biaya kendaraan", "Data biaya"])
        with _tb1:
            try:
                _sj_lap = muat_sj()
            except Exception:
                _sj_lap = pd.DataFrame()
            laporan_armada.panel_laporan(buka_sheet(), _sj_lap, unit_aktif(), pengguna["peran"] == "admin")
        with _tb_ban:
            ban.panel_ban(buka_sheet(), pengguna["peran"] == "admin", _sj_lap)
        with _tb_bk:
            biaya_kendaraan.panel_biaya_kendaraan(buka_sheet(), pengguna["peran"] == "admin")
        with _tb2:
            biaya_kas.panel_biaya(buka_sheet(), pengguna["peran"] == "admin")

tab_kendaraan = _tab_menu.get("Kendaraan & Supir - Kernet")
if tab_kendaraan is not None:
    with tab_kendaraan:
        kendaraan.panel_kendaraan_menu(buka_sheet(), pengguna["peran"] == "admin")

if tab_kalk is not None:
    with tab_kalk:
        st.subheader("Kalkulasi harga jual")
        id_kal = _rahasia("drive_file_kalkulasi")
        if not id_kal:
            st.info("Belum diatur. Isi `drive_file_kalkulasi` di Secrets dengan alamat Google Sheet 'Kalkulasi CILACAP'. Akun Google Drive yang dipakai "
                    "aplikasi harus bisa membuka sheet itu. Sheet harus punya sheet bernama `harga aspal`, `biaya`, dan `kasjalanbaru`.")
        else:
            id_kal = nsr.id_berkas(id_kal)
            src = None
            try:
                src = muat_sumber_kalk(id_kal)
            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                st.error(f"Sheet kalkulasi tidak bisa dibaca: {e}")
            tk1, tk2b, tk3, tk2, tk_biaya, tk_ong, tk_lain, tk_pert = st.tabs(["Kalkulasi", "Kas jalan", "Data kalkulasi", "Harga aspal", "Biaya per ton", "Ongkos angkut per rit", "Pengaturan lain", "Harga publish Pertamina"])
            with tk2b:
                kalk_ui.panel_kas_jalan(buka_sheet(), klk, muat_sumber_kalk.clear, pengguna["peran"] == "admin",
                                        nama_pelanggan=sorted({str(n_).strip() for n_ in list(muat()["nama_customer"]) + list(df["nama_customer"]) if str(n_).strip()}, key=str.upper))
            if src:
                try:
                    param_app = muat_param_kalk()
                except Exception:
                    param_app = []
                P = klk.param_dict(param_app, src["param"])
                harga_l = sorted(src["harga"], key=lambda r_: r_["tgl_masuk"], reverse=True)
                ongkos_l = src["ongkos"]
                fm_ = lambda v_: f"{int(round(v_)):,}".replace(",", ".")

                with tk1:
                    ed = st.session_state.get("kl_edit")
                    E = dict(ed["isi"]) if ed else {}
                    if ed:       # lengkapi data riwayat lama yang belum menyimpan semua isian
                        E["nama"] = E.get("nama") or ed["customer"]
                        if not E.get("pilih_customer"):
                            cocok_ = next((o_ for o_ in ongkos_l if str(o_["customer"]).strip().lower() == str(E["nama"]).strip().lower()), None)
                            if cocok_:
                                E["pilih_customer"], E["pilih_amp"] = cocok_["customer"], cocok_["amp"]
                        if not E.get("cab") and E.get("stok"):
                            bag_ = str(E["stok"]).rsplit(" ", 1)
                            E["cab"], E["stok_tgl"] = (bag_[0], bag_[1]) if len(bag_) == 2 else (E["stok"], "")
                        if not E.get("band_key"):
                            E["band_key"] = next((k_ for k_, v_ in klk.BAND_LABEL.items() if v_ == E.get("band")), "rit_1718")
                    sfx = f"_e{ed['id']}" if ed else ""
                    if ed:
                        be1, be2 = st.columns([5, 1])
                        be1.warning(f"Mengubah kalkulasi #{ed['id']} ({ed['customer']}). Simpan perubahan di bagian bawah.")
                        if be2.button("Batal ubah", key="kl_batal_ubah"):
                            st.session_state.pop("kl_edit", None)
                            st.rerun()
                    kb1, kb2 = st.columns([5, 1])
                    _sb = src.get("sumber") or ("Google Sheet",) * 3
                    kb1.caption(f"USD dan kurs dari {_sb[0]} (stok masuk dari kantor pusat, pembelian Pertamina); biaya per ton dari {_sb[1]}; "
                                f"ongkos angkut dari {_sb[2]} (kas jalan otomatis dari harga Dexlite). Tersimpan sementara 5 menit; klik Muat ulang setelah mengubah data.")
                    if kb2.button("Muat ulang", key="kl_muat"):
                        muat_sumber_kalk.clear()
                        st.rerun()
                    cabang_l = sorted({r_["stok_cabang"] for r_ in harga_l if r_["stok_cabang"]})
                    a1, a2, a3 = st.columns([3, 2, 2])
                    idx_c0 = next((i_ + 1 for i_, o_ in enumerate(ongkos_l) if E and o_["customer"] == E.get("pilih_customer") and o_["amp"] == E.get("pilih_amp")), 0)
                    pil_c = a1.selectbox("Customer / jobsite (dari sheet kas jalan)", range(len(ongkos_l) + 1), index=idx_c0, key="kl_pil" + sfx,
                                         format_func=lambda i_: "(isi manual)" if i_ == 0
                                         else f"{ongkos_l[i_ - 1]['customer']} - {ongkos_l[i_ - 1]['amp']} ({ongkos_l[i_ - 1]['jarak_km']} km)")
                    oc_ = ongkos_l[pil_c - 1] if pil_c else None
                    nama_k = a2.text_input("Nama customer (untuk riwayat dan cetak)", E.get("nama", "") if (E and pil_c == idx_c0) else (oc_["customer"] if oc_ else ""), key=f"kl_nama_{pil_c}{sfx}")
                    lok_bawaan = str(oc_["amp"]).strip().title() if oc_ and oc_.get("amp") else ""
                    lok_k = a3.text_input("Jobsite (tampil di cetak)", E["lokasi"] if E and pil_c == idx_c0 and E.get("lokasi") else lok_bawaan,
                                           key=f"kl_lok_{pil_c}{sfx}", help="Otomatis dari jobsite customer yang dipilih; bisa diubah manual.")
                    s1, s2 = st.columns(2)
                    ya_ = next((r_ for r_ in harga_l if r_.get("dipakai", "").strip().upper() == "YA"), None)
                    cab_awal = ya_["stok_cabang"] if ya_ and ya_["stok_cabang"] in cabang_l else ("Cilacap" if "Cilacap" in cabang_l else None)
                    cab = s1.selectbox("Stok cabang", cabang_l or [""], index=cabang_l.index(E["cab"]) if E.get("cab") in cabang_l else (cabang_l.index(cab_awal) if cab_awal else 0), key="kl_cab" + sfx)
                    hc = list(harga_l)  # semua harga aspal, tidak disaring menurut cabang
                    idx_ya = next((i_ for i_, r_ in enumerate(hc) if r_.get("dipakai", "").strip().upper() == "YA"), 0)
                    if E and cab == E.get("cab"):
                        idx_ya = next((i_ for i_, r_ in enumerate(hc) if str(r_["tgl_masuk"]) == str(E.get("stok_tgl"))), idx_ya)
                    pil_h = s2.selectbox("Stok masuk yang dipakai (baris bertanda YA di sheet)", range(len(hc)), index=idx_ya, key=f"kl_stok_{cab}{sfx}",
                                         format_func=lambda i_: ("[DIPAKAI] " if hc[i_].get("dipakai", "").strip().upper() == "YA" else "") + f"{hc[i_]['tgl_masuk']} [{hc[i_]['stok_cabang'] or '-'}] - {hc[i_]['usd']:g} USD x {fm_(hc[i_]['kurs'])} - {hc[i_]['keterangan']}")
                    hsel = hc[pil_h] if hc else {"usd": 0.0, "kurs": 0.0, "tgl_masuk": ""}
                    n1, n2, n3 = st.columns(3)
                    usd_k = n1.number_input("USD per ton", min_value=0.0, value=float(E["usd"]) if E and "usd" in E and cab == E.get("cab") and str(hsel["tgl_masuk"]) == str(E.get("stok_tgl")) else float(hsel["usd"]), step=0.5, format="%.2f", key=f"kl_usd_{cab}_{hsel['tgl_masuk']}{sfx}")
                    kurs_k = n2.number_input("Kurs (Rp per USD)", min_value=0.0, value=float(E["kurs"]) if E and "kurs" in E and cab == E.get("cab") and str(hsel["tgl_masuk"]) == str(E.get("stok_tgl")) else float(hsel["kurs"]), step=1.0, format="%.0f", key=f"kl_kurs_{cab}_{hsel['tgl_masuk']}{sfx}")
                    n3.metric("HPP aspal per ton", "Rp " + fm_(usd_k * kurs_k))
                    m1_, m2_, m3_ = st.columns(3)
                    harga_k = m1_.number_input("Harga jual per ton, include PPN (Rp)", min_value=0, value=int(E.get("harga_incl_ppn", 17500000)), step=50000, key="kl_harga" + sfx)
                    bulan_k = m2_.number_input("Lama pembayaran (bulan, 0 = tunai)", min_value=0.0, max_value=12.0, value=float(E.get("bulan_bayar", 0.0)), step=0.5, key="kl_bulan" + sfx)
                    tonase_k = m3_.number_input("Tonase muatan (kg) - menentukan kas jalan", min_value=0.0, value=float(E.get("tonase", 0.0)), step=500.0, format="%.0f", key="kl_tonase" + sfx)
                    o1, o2, o3, o4 = st.columns(4)
                    band_oto = "rit_1516" if tonase_k <= 16500 else ("rit_1718" if tonase_k <= 18500 else "rit_1920")
                    band_l = list(klk.BAND_LABEL)
                    band_k = o1.selectbox("Kas jalan (otomatis dari tonase)" if tonase_k else "Muatan per rit", band_l,
                                          format_func=lambda k_: klk.BAND_LABEL[k_], index=band_l.index(band_oto) if tonase_k else band_l.index(E.get("band_key", "rit_1718")),
                                          key=f"kl_band_{band_oto if tonase_k else 'm'}{sfx}")
                    rit_awal = float(oc_[band_k]) if oc_ and oc_[band_k] != "" else 0.0
                    rit_k = o2.number_input("Ongkos angkut per rit (Rp)", min_value=0.0, value=float(E["ongkos_rit"]) if E and "ongkos_rit" in E and band_k == E.get("band_key") and pil_c == idx_c0 else rit_awal, step=1000.0, format="%.0f", key=f"kl_rit_{pil_c}_{band_k}{sfx}")
                    muatan_k = o3.number_input("Pembagi muatan (ton)", min_value=1.0, value=float(E.get("muatan", P["muatan_ton"])), step=1.0, key="kl_muatan")
                    tambah_k = o4.number_input("Tambahan angkutan per ton (Rp)", min_value=0.0, value=float(E.get("tambahan", P["tambahan_angkut"])), step=5000.0, format="%.0f", key="kl_tambah" + sfx)
                    q1, q2, q3 = st.columns(3)
                    bunga_k = q1.number_input("Bunga modal kerja per bulan (%)", min_value=0.0, value=float(E.get("bunga_persen", float(P["bunga_bulanan"]) * 100)), step=0.05, format="%.2f", key="kl_bunga" + sfx)
                    prov_k = q2.number_input("Provisi bank (% dari HPP aspal)", min_value=0.0, value=float(E.get("provisi_persen", 0.0)), step=0.05, format="%.2f", key="kl_prov" + sfx)
                    bea_k = q3.number_input("Bea masuk per ton (Rp)", min_value=0.0, value=float(E.get("bea_masuk", 0.0)), step=1000.0, format="%.0f", key="kl_bea" + sfx)
                    Pk = {**P, "bunga_bulanan": bunga_k / 100, "muatan_ton": muatan_k, "tambahan_angkut": tambah_k}
                    angk_k = rit_k / muatan_k + tambah_k if rit_k else 0.0
                    if oc_ is None and not rit_k:
                        st.caption("Customer manual: isi ongkos angkut per rit bila ada (angkutan 0 jika dikosongkan).")
                    hs_ = klk.hitung(float(harga_k), usd_k, kurs_k, bulan_k, angk_k, Pk, prov_k / 100, bea_k)
                    st.divider()
                    r1, r2, r3, r4 = st.columns(4)
                    r1.metric("Laba kotor per ton", "Rp " + fm_(hs_["laba_kotor"]), f"{hs_['laba_kotor'] / hs_['penjualan']:.2%}" if hs_["penjualan"] else None)
                    r2.metric("Laba operasi per ton", "Rp " + fm_(hs_["laba_operasi"]), f"{hs_['persen_laba_operasi']:.2%}" if hs_["penjualan"] else None)
                    impas = klk.harga_minimum(0.0, usd_k, kurs_k, bulan_k, angk_k, Pk, prov_k / 100, bea_k)
                    r3.metric("Harga impas (include PPN)", "Rp " + fm_(impas))
                    target_k = r4.number_input("Target laba operasi (%)", min_value=0.0, max_value=90.0, value=float(E.get("target_persen", 10.0)), step=0.5, key="kl_target" + sfx)
                    hmin = klk.harga_minimum(target_k / 100, usd_k, kurs_k, bulan_k, angk_k, Pk, prov_k / 100, bea_k)
                    st.success(f"Agar laba operasi {target_k:g}%, harga jual include PPN minimal **Rp {fm_(hmin)}** per ton.")
                    if hs_["laba_operasi"] < 0:
                        st.error("Harga ini rugi di tingkat laba operasi.")
                    tb_k = pd.DataFrame([{"Kelompok": g_, "Uraian": u_, "Rp per ton": v_, "%": p_ * 100} for g_, u_, v_, p_ in hs_["baris"]])
                    st.dataframe(tb_k, hide_index=True, width="stretch",
                                 column_config={"Rp per ton": st.column_config.NumberColumn(format="localized"), "%": st.column_config.NumberColumn(format="%.2f%%")})
                    if tonase_k:
                        tn_ = tonase_k / 1000
                        st.caption(f"Untuk {tn_:g} ton: penjualan Rp {fm_(hs_['penjualan'] * tn_)} (tanpa PPN), laba kotor Rp {fm_(hs_['laba_kotor'] * tn_)}, "
                                   f"laba operasi Rp {fm_(hs_['laba_operasi'] * tn_)}.")
                    st.markdown("**Pengaruh lama pembayaran**")
                    skn = []
                    for b_ in (0, 0.5, 1, 1.5, 2, 3):
                        h_ = klk.hitung(float(harga_k), usd_k, kurs_k, b_, angk_k, Pk, prov_k / 100, bea_k)
                        skn.append({"Lama bayar (bulan)": b_, "Bunga modal kerja": h_["bunga"], "Laba operasi per ton": h_["laba_operasi"],
                                    "% laba operasi": h_["persen_laba_operasi"] * 100,
                                    "Harga impas (include PPN)": klk.harga_minimum(0.0, usd_k, kurs_k, b_, angk_k, Pk, prov_k / 100, bea_k)})
                    st.dataframe(pd.DataFrame(skn), hide_index=True, width="stretch",
                                 column_config={"Bunga modal kerja": st.column_config.NumberColumn(format="localized"),
                                                "Laba operasi per ton": st.column_config.NumberColumn(format="localized"),
                                                "% laba operasi": st.column_config.NumberColumn(format="%.2f%%"),
                                                "Harga impas (include PPN)": st.column_config.NumberColumn(format="localized")})
                    st.caption("Rumus: penjualan = harga include PPN / (1 + PPN); HPP aspal = USD x kurs; angkutan = ongkos rit / muatan + tambahan; "
                               "bunga modal kerja = HPP aspal x bunga per bulan x lama bayar; laba operasi = penjualan - HPP, angkutan & inklaring - biaya lain-lain - overhead.")
                    with st.expander("Cetak lembar kalkulasi (untuk ditandatangani dan dikirim ke pusat)", expanded=bool(ed)):
                        c1_, c3_ = st.columns(2)
                        ket_k = c1_.text_input("Keterangan", E.get("ket", "JTI-C"), key="kl_ket" + sfx)

                        try:
                            tgl_awal = date.fromisoformat(E["tanggal_cetak"]) if E.get("tanggal_cetak") else hari_ini()
                        except ValueError:
                            tgl_awal = hari_ini()
                        tgl_cetak = c3_.date_input("Tanggal cetak", tgl_awal, key="kl_tgl_cetak" + sfx)
                        try:
                            daftar_ttd = muat_ttd()
                        except Exception:
                            daftar_ttd = []
                        opsi_ttd = [None] + list(daftar_ttd)
                        fmt_ttd = lambda t_: "(tanpa tanda tangan digital, ditandatangani basah)" if t_ is None else f"{t_['nama']} - {t_['jabatan']}"
                        idx_ttd = lambda kid_: next((i_ for i_, t_ in enumerate(opsi_ttd) if t_ is not None and str(t_["id"]) == str(kid_)), 0)
                        g1, g2 = st.columns(2)
                        nm_m = g1.text_input("Mengetahui - nama", E.get("m_nama", "Ika Fitriana"), key="kl_nm_m" + sfx)
                        jb_m = g1.text_input("Mengetahui - jabatan", E.get("m_jabatan", "General Manager"), key="kl_jb_m" + sfx)
                        ttd_m = g1.selectbox("Tanda tangan digital (mengetahui)", opsi_ttd, index=idx_ttd(E.get("m_ttd")), format_func=fmt_ttd, key="kl_ttd_m" + sfx)
                        nm_d = g2.text_input("Dibuat oleh - nama", E.get("d_nama", pengguna.get("nama") or pengguna["username"]), key="kl_nm_d" + sfx)
                        jb_d = g2.text_input("Dibuat oleh - jabatan", E.get("d_jabatan", "Marketing"), key="kl_jb_d" + sfx)
                        ttd_d = g2.selectbox("Tanda tangan digital (dibuat oleh)", opsi_ttd, index=idx_ttd(E.get("d_ttd")), format_func=fmt_ttd, key="kl_ttd_d" + sfx)

                    isi_kl = {"nama": nama_k.strip(), "pilih_customer": oc_["customer"] if oc_ else "", "pilih_amp": oc_["amp"] if oc_ else "",
                              "cab": cab, "stok_tgl": str(hsel["tgl_masuk"]), "usd": usd_k, "kurs": kurs_k, "stok": f"{cab} {hsel['tgl_masuk']}",
                              "harga_incl_ppn": harga_k, "bulan_bayar": bulan_k, "ongkos_rit": rit_k, "muatan": muatan_k, "tambahan": tambah_k,
                              "band": klk.BAND_LABEL[band_k], "band_key": band_k, "bunga_persen": bunga_k, "provisi_persen": prov_k, "bea_masuk": bea_k,
                              "angkutan_per_ton": round(angk_k), "angk": angk_k, "tonase": tonase_k, "param": {k_: float(v_) for k_, v_ in Pk.items()},
                              "hpp_aspal": round(hs_["hpp_aspal"]), "laba_kotor": round(hs_["laba_kotor"]), "laba_operasi": round(hs_["laba_operasi"]),
                              "harga_impas": round(impas), "harga_target": round(hmin), "target_persen": target_k,
                              "ket": ket_k, "lokasi": lok_k, "tanggal_cetak": tgl_cetak.isoformat(),
                              "m_nama": nm_m, "m_jabatan": jb_m, "m_ttd": str(ttd_m["id"]) if ttd_m else "",
                              "d_nama": nm_d, "d_jabatan": jb_d, "d_ttd": str(ttd_d["id"]) if ttd_d else ""}
                    nama_riw = nama_k.strip() or "(tanpa nama)"
                    tgl_riw = date.fromisoformat(ed["tanggal"]) if ed and ed.get("tanggal") else hari_ini()

                    def _simpan_kl(isi_, nama_, harga_, persen_, edit_id_, tgl_):
                        try:
                            nomor_ = klk.simpan_atau_ubah(sambung_kalk("riwayat"), edit_id_, tgl_, nama_, harga_, persen_, isi_, pengguna["username"],
                                                          sekarang().strftime("%Y-%m-%d %H:%M"))
                            muat_riwayat_kalk.clear()
                            st.session_state["kl_info"] = ("ok", f"Tersimpan di riwayat (#{nomor_})." if not edit_id_ else f"Perubahan kalkulasi #{nomor_} disimpan.")
                            if edit_id_:
                                st.session_state.pop("kl_edit", None)
                        except Exception as e_:
                            st.session_state["kl_info"] = ("err", f"Gagal menyimpan: {e_}")

                    argumen = (isi_kl, nama_riw, harga_k, hs_["persen_laba_operasi"] * 100, ed["id"] if ed else None, tgl_riw)
                    pdf_kl = klk_pdf_dari_isi(isi_kl, hs_)
                    nama_pdf = "Kalkulasi_" + re.sub(r"[^A-Za-z0-9]+", "_", nama_riw).strip("_")[:40] + f"_{tgl_cetak:%d%m%y}.pdf"
                    t1_, t2_ = st.columns(2)
                    t1_.button("Simpan perubahan" if ed else "Simpan ke riwayat", key="kl_simpan" + sfx, disabled=not bisa_input,
                               on_click=_simpan_kl, args=argumen, type="primary" if ed else "secondary")
                    t2_.download_button("Unduh PDF dan simpan ke riwayat", pdf_kl, file_name=nama_pdf, mime="application/pdf", key="kl_unduh" + sfx,
                                        on_click=_simpan_kl if bisa_input else "ignore", args=argumen if bisa_input else None)
                    if "kl_info" in st.session_state:
                        jenis_, pesan_ = st.session_state.pop("kl_info")
                        (st.success if jenis_ == "ok" else st.error)(pesan_)

                with tk2:
                    kalk_ui.panel_harga_aspal(buka_sheet(), klk, muat_sumber_kalk.clear, src, pengguna["peran"] == "admin")
                    st.markdown("**Stok masuk (harga aspal)**")
                    st.dataframe(pd.DataFrame([{"Tanggal masuk": r_["tgl_masuk"], "USD per ton": r_["usd"], "Kurs": r_["kurs"],
                                                "Harga rupiah per ton": r_["usd"] * r_["kurs"], "Dipakai": r_.get("dipakai", ""), "Stok cabang": r_["stok_cabang"], "Keterangan": r_["keterangan"]}
                                               for r_ in harga_l]), hide_index=True, width="stretch",
                                 column_config={"Kurs": st.column_config.NumberColumn(format="localized"),
                                                "Harga rupiah per ton": st.column_config.NumberColumn(format="localized")})
                with tk_biaya:
                    st.markdown("**Biaya per ton**")
                    kalk_ui.panel_biaya_ton(buka_sheet(), klk, muat_sumber_kalk.clear, P, pengguna["peran"] == "admin")
                with tk_ong:
                    st.markdown("**Ongkos angkut per rit**")
                    st.caption(src["judul_kas"])
                    cari_o = st.text_input("Cari customer atau AMP", key="kl_cari_o")
                    to_ = pd.DataFrame([{"Customer": o_["customer"], "AMP": o_["amp"], "Jarak (km)": o_["jarak_km"],
                                         "15-16 ton": o_["rit_1516"] or None, "17-18 ton": o_["rit_1718"] or None, "19-20 ton": o_["rit_1920"] or None}
                                        for o_ in ongkos_l])
                    if cari_o and not to_.empty:
                        to_ = to_[to_[["Customer", "AMP"]].astype(str).agg(" ".join, axis=1).str.lower().str.contains(cari_o.lower(), regex=False)]
                    st.dataframe(to_, hide_index=True, width="stretch",
                                 column_config={c_: st.column_config.NumberColumn(format="localized") for c_ in ("15-16 ton", "17-18 ton", "19-20 ton")})
                with tk_lain:
                    st.markdown("**Pengaturan lain (disimpan di aplikasi)**")
                    kode_app = [("ppn", "PPN (0,11 = 11%)"), ("rc", "R/C per ton"), ("oc", "O/C per ton"), ("bunga_bulanan", "Bunga modal kerja per bulan (0,0075 = 0,75%)"),
                                ("muatan_ton", "Pembagi muatan per rit (ton)"), ("tambahan_angkut", "Tambahan angkutan per ton")]
                    ed_p = st.data_editor(pd.DataFrame([{"kode": k_, "Pengaturan": n_, "Nilai": P[k_]} for k_, n_ in kode_app]), hide_index=True, width="stretch",
                                          disabled=["kode", "Pengaturan"] if pengguna["peran"] == "admin" else True, key="kl_param_ed",
                                          column_config={"kode": None, "Nilai": st.column_config.NumberColumn(format="%g")})
                    if pengguna["peran"] == "admin":
                        if st.button("Simpan pengaturan", key="kl_param_simpan"):
                            try:
                                klk.simpan_param(sambung_kalk("param"), {r_["kode"]: float(r_["Nilai"]) for r_ in ed_p.to_dict("records")})
                                muat_param_kalk.clear()
                                st.success("Pengaturan disimpan.")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Gagal menyimpan: {e}")
                    else:
                        st.caption("Hanya admin yang bisa mengubah pengaturan ini.")
            with tk_pert:
                kalk_ui.panel_harga_pertamina(buka_sheet(), klk, pengguna["peran"] == "admin")
            with tk3:
                try:
                    riw_k = muat_riwayat_kalk()
                except Exception as e:
                    riw_k = []
                    st.warning(f"Riwayat tidak bisa dibaca: {e}")
                if "kl_info" in st.session_state:
                    jenis_, pesan_ = st.session_state.pop("kl_info")
                    (st.success if jenis_ == "ok" else st.error)(pesan_)
                if not riw_k:
                    st.caption("Belum ada kalkulasi yang disimpan.")
                else:
                    urut_k = sorted(riw_k, key=lambda x_: str(x_.get("dibuat_pada", "")), reverse=True)
                    isi_map = {}
                    rows_k = []
                    for r_ in urut_k:
                        try:
                            i_ = json.loads(r_["isi"])
                        except ValueError:
                            i_ = {}
                        isi_map[str(r_["id"])] = i_
                        rows_k.append({"No": r_["id"], "Tanggal": r_["tanggal"], "Customer": r_["customer"], "Harga include PPN": i_.get("harga_incl_ppn"),
                                       "Bayar (bulan)": i_.get("bulan_bayar"), "USD": i_.get("usd"), "Kurs": i_.get("kurs"),
                                       "Laba operasi per ton": i_.get("laba_operasi"), "% laba operasi": klk.angka(r_.get("laba_operasi_persen")),
                                       "Dibuat oleh": r_["dibuat_oleh"], "Diubah": i_.get("diubah_pada", "")})
                    st.dataframe(pd.DataFrame(rows_k), hide_index=True, width="stretch",
                                 column_config={"Harga include PPN": st.column_config.NumberColumn(format="localized"),
                                                "Kurs": st.column_config.NumberColumn(format="localized"),
                                                "Laba operasi per ton": st.column_config.NumberColumn(format="localized"),
                                                "% laba operasi": st.column_config.NumberColumn(format="%.2f%%")})
                    pilih_r = st.selectbox("Pilih kalkulasi", urut_k, key="kl_riw_pil",
                                           format_func=lambda r_: f"#{r_['id']} - {r_['tanggal']} - {r_['customer']}")
                    isi_p = isi_map.get(str(pilih_r["id"]), {})
                    b1_, b2_ = st.columns(2)
                    try:
                        param_p = klk.param_dict(muat_param_kalk(), {})
                        b1_.download_button("Unduh PDF kalkulasi ini", klk_pdf_dari_isi(isi_p, None, param_p),
                                            file_name="Kalkulasi_" + re.sub(r"[^A-Za-z0-9]+", "_", str(pilih_r["customer"])).strip("_")[:40] + f"_{pilih_r['tanggal']}.pdf",
                                            mime="application/pdf", key="kl_riw_unduh")
                    except Exception as e:
                        b1_.error(f"PDF tidak bisa dibuat: {e}")

                    def _mulai_ubah_kl(r_, i_):
                        st.session_state["kl_edit"] = {"id": str(r_["id"]), "isi": i_, "customer": r_["customer"], "tanggal": str(r_["tanggal"])}

                    b2_.button("Ubah kalkulasi ini", key="kl_riw_ubah", disabled=not bisa_input, on_click=_mulai_ubah_kl, args=(pilih_r, isi_p))
                    with st.expander("Hapus kalkulasi ini"):
                        ok_h = st.checkbox(f"Ya, hapus #{pilih_r['id']} - {pilih_r['customer']} dari riwayat (tidak bisa dikembalikan)", key=f"kl_hapus_ok_{pilih_r['id']}")

                        def _hapus_kl(nomor_):
                            try:
                                if klk.hapus_riwayat(sambung_kalk("riwayat"), nomor_):
                                    ed_ = st.session_state.get("kl_edit")
                                    if ed_ and str(ed_["id"]) == str(nomor_):
                                        st.session_state.pop("kl_edit", None)
                                    muat_riwayat_kalk.clear()
                                    st.session_state["kl_info"] = ("ok", f"Kalkulasi #{nomor_} dihapus.")
                                else:
                                    st.session_state["kl_info"] = ("err", "Baris tidak ditemukan di sheet.")
                            except Exception as e_:
                                st.session_state["kl_info"] = ("err", f"Gagal menghapus: {e_}")

                        st.button("Hapus", key="kl_riw_hapus", disabled=not (ok_h and bisa_hapus), on_click=_hapus_kl, args=(pilih_r["id"],))
                        if not bisa_hapus:
                            st.caption("Akun Anda tidak punya hak hapus.")
                    if st.session_state.get("kl_edit"):
                        st.info("Kalkulasi dimuat. Buka tab Kalkulasi untuk mengubah dan menyimpan.")


if tab_pipeline is not None:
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
                st.caption("Belum ada peluang penjualan. Buat dari menu Aktivitas (bagian Peluang).")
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
                                     disabled=not bisa_edit, on_change=pindah_tahap_cb, args=(d_["id"],))
                if not semua_k and len(g) > 10:
                    kol.caption(f"+{len(g) - 10} lainnya")


# ---------------- Catat cepat (layar ringkas untuk ponsel) ----------------
def _cepat_pill():  # memilih dari tombol "sering dikunjungi" mengosongkan pencarian
    st.session_state[f"cepat_sel_{st.session_state.get('n_cepat', 0)}"] = None


def _cepat_sel():  # memilih dari pencarian mengosongkan tombol
    st.session_state[f"cepat_pill_{st.session_state.get('n_cepat', 0)}"] = None


if tab_beranda is not None:
    with tab_beranda:
        if _galat_hdr:
            st.warning("Sebagian angka ringkasan gagal dihitung, bukan berarti nol. Coba klik Muat ulang semua data; bila berulang, laporkan pesan ini ke admin: " + " | ".join(_galat_hdr))
        elif tgl_data_hdr:
            _n = ("surat jalan", "kwitansi", "pembayaran")
            st.caption("Data terakhir: " + ", ".join(f"{n_} s.d. {t_:%d-%m-%Y}" for n_, t_ in zip(_n, tgl_data_hdr) if t_)
                       + ". Data diimpor dari DBF; bila tanggalnya sudah lama, cek unggahan otomatis di komputer kantor.")
        try:
            peringatan_unggah_lama(24)   # hanya muncul bila ada komputer pengunggah > 24 jam tanpa unggahan berhasil
        except Exception:   # noqa: BLE001
            pass
        if "Pelanggan dan Grup" in menu_ok:   # ringkasan per unit dan produk (angka sama dengan kartu di atas bila unit/produk dipilih)
            with st.expander("🏭 Ringkasan per unit & produk", expanded=True):
                try:
                    _rg1, _rg2 = st.columns(2)
                    _rg_a = _rg1.date_input("Periode dari", value=date(hari_ini().year, 1, 1), format="DD/MM/YYYY", key="rg_dari")
                    _rg_z = _rg2.date_input("Sampai", value=hari_ini(), format="DD/MM/YYYY", key="rg_sampai")
                    if _rg_a > _rg_z:
                        _rg_a, _rg_z = _rg_z, _rg_a
                    rg_ = ringkasan_unit_produk(pengguna["peran"] == "admin", tuple(sorted(set(df["nama_customer"].map(kunci_nama)))), hari_ini(), _rg_a, _rg_z)
                    st.markdown(tabel_ringkasan_html(rg_, _rg_z.year), unsafe_allow_html=True)
                    gl_rg = [f"{NAMA_UNIT.get(d_['unit'], d_['unit'])} {NAMA_PRODUK.get(d_['produk'], d_['produk'])}: {d_['galat']}" for d_ in rg_ if d_.get("galat")]
                    if gl_rg:
                        st.warning("Sebagian baris gagal dihitung (bukan berarti nol): " + " | ".join(gl_rg))
                    st.caption("Rupiah penuh (volume dalam ton). Saldo awal = piutang per akhir hari sebelum tanggal 'dari'; saldo akhir = piutang per tanggal 'sampai' (sama dengan menu Piutang), "
                               "dibagi menurut umur sejak tanggal kwitansi; pembayaran = yang diterima dalam periode. Penjualan = surat jalan yang tanggal DO-nya dalam periode "
                               "(nilai kwitansi tunai + kredit), jadi tidak harus pas dengan saldo awal + penjualan − pembayaran = saldo akhir. Total volume mencampur produk berbeda.")
                except Exception as e_:
                    st.warning(f"Ringkasan per unit gagal dihitung: {type(e_).__name__}: {e_}")
        if "Pelanggan dan Grup" in menu_ok:   # grafik harga jual rata-rata per bulan / per tahun, satu garis per unit+produk
            try:
                import altair as alt
                _adm_b, _kb_b = pengguna["peran"] == "admin", tuple(sorted(set(df["nama_customer"].map(kunci_nama))))
                _baris_b = []
                for _u_b, _p_b in (x_ for x_ in RINGKAS_BERANDA if x_[0] != "JTE"):   # grafik harga tanpa unit emulsi
                    for r_ in penjualan_harian(_u_b, _p_b, _adm_b, _kb_b):
                        if r_["kategori"] in (pjl.TUNAI, pjl.KREDIT):
                            _baris_b.append({"seri": {("JTC", "CURAH"): "Cilacap", ("JTI", "CURAH"): "JTI-Crbn Curah", ("JTI", "JAP"): "JAP", ("GBU", "CURAH"): "GBU-C"}.get((_u_b, _p_b), f"{_u_b} {_p_b}"), "bulan": r_["bulan"],
                                             "tgl": str(r_.get("tgl") or r_["bulan"] + "-01")[:10], "kategori": r_["kategori"], "nilai": r_["nilai"], "kg": r_["kg"]})
                _pj_b = pd.DataFrame(_baris_b, columns=["seri", "bulan", "tgl", "kategori", "nilai", "kg"])
                if len(_pj_b):
                    with st.expander("📈 Rata-rata harga jual", expanded=True):
                        _c1_b, _c2_b = st.columns(2)
                        _kat_b = _c1_b.radio("Jenis penjualan", ["Semua", "Tunai", "Kredit"], horizontal=True, key="hdr_harga_kat")
                        _per_b = _c2_b.radio("Periode", ["Per bulan", "Per tahun"], horizontal=True, key="hdr_harga_per")
                        _thn_b = _per_b == "Per tahun"
                        _hr_b = hari_ini()
                        _awal_b = (date.fromisoformat(_pj_b["tgl"].min()) if _thn_b and len(_pj_b) else date(_hr_b.year, 1, 1))
                        _d1_b, _d2_b = st.columns(2)
                        _sfx_b = "th" if _thn_b else "bl"   # bawaan berbeda: per bulan dari 1 Jan tahun ini, per tahun dari data pertama
                        _a_b = _d1_b.date_input("Periode dari", value=_awal_b, format="DD/MM/YYYY", key=f"hdr_harga_dari_{_sfx_b}")
                        _z_b = _d2_b.date_input("Sampai", value=_hr_b, format="DD/MM/YYYY", key=f"hdr_harga_sampai_{_sfx_b}")
                        if _a_b > _z_b:
                            _a_b, _z_b = _z_b, _a_b
                        _pj_b = _pj_b[(_pj_b["tgl"] >= _a_b.isoformat()) & (_pj_b["tgl"] <= _z_b.isoformat())]
                        if _kat_b != "Semua":
                            _pj_b = _pj_b[_pj_b["kategori"] == (pjl.TUNAI if _kat_b == "Tunai" else pjl.KREDIT)]
                        _pj_b["periode"] = _pj_b["bulan"].str[:4] if _thn_b else _pj_b["bulan"]
                        _g_b = _pj_b.groupby(["seri", "periode"], as_index=False).agg(nilai=("nilai", "sum"), kg=("kg", "sum"))
                        _g_b = _g_b[(_g_b["kg"] > 0) & (_g_b["nilai"] > 0)].sort_values(["seri", "periode"]).copy()
                        if len(_g_b):
                            _g_b["harga_ton"] = _g_b["nilai"] / _g_b["kg"] * 1000
                            _g_b["ton"] = _g_b["kg"] / 1000
                            _g_b["tgl"] = pd.to_datetime(_g_b["periode"] + ("-01-01" if _thn_b else "-01"))
                            _sb_lbl = "Tahun" if _thn_b else "Bulan"
                            _grf_b = alt.Chart(_g_b).mark_line(point=True)
                            _grf_b = (_grf_b.encode(x=alt.X("tgl:T", title=None, axis=alt.Axis(format="%Y" if _thn_b else "%b %Y", labelAngle=0 if _thn_b else -45, tickCount="year" if _thn_b else "month")),
                                                   y=alt.Y("harga_ton:Q", title="Rp per ton (termasuk PPN)", scale=alt.Scale(zero=False)),
                                                   color=alt.Color("seri:N", title=None, legend=alt.Legend(orient="bottom")),
                                                   tooltip=[alt.Tooltip("seri:N", title="Seri"), alt.Tooltip("tgl:T", title=_sb_lbl, format="%Y" if _thn_b else "%B %Y"), alt.Tooltip("harga_ton:Q", title="Harga rata-rata incl. PPN (Rp/ton)", format=",.0f"),
                                                            alt.Tooltip("ton:Q", title="Volume (ton)", format=",.0f")])
                                      .properties(height=300))
                            st.altair_chart(_grf_b, width="stretch")
                            _ring_b = []
                            for _s_b, _x_b in _g_b.groupby("seri"):
                                _x_b = _x_b.sort_values("tgl")
                                _t_b = _x_b.iloc[-1]
                                _ring_b.append({"Seri": _s_b, f"{_sb_lbl} terakhir": f"{_t_b['tgl']:%Y}" if _thn_b else f"{_t_b['tgl']:%m-%Y}",
                                                "Rp/ton": float(_t_b["harga_ton"]), "Volume (ton)": float(_t_b["ton"]),
                                                "Δ vs sebelumnya (%)": (float((_t_b["harga_ton"] / _x_b.iloc[-2]["harga_ton"] - 1) * 100) if len(_x_b) > 1 else None)})
                            st.dataframe(pd.DataFrame(_ring_b), hide_index=True, width="stretch",
                                         column_config={"Rp/ton": st.column_config.NumberColumn(format="localized"), "Volume (ton)": st.column_config.NumberColumn(format="localized"),
                                                        "Δ vs sebelumnya (%)": st.column_config.NumberColumn(format="%.1f")})
                            _tambah_b = " Tahun berjalan baru sampai data terakhir." if _thn_b else ""
                            st.caption("Harga termasuk PPN. Rata-rata tertimbang: total nilai kwitansi dibagi total kg surat jalan yang sudah berkwitansi pada " + ("tahun" if _thn_b else "bulan")
                                       + " itu (tanggal DO), per unit dan produk. Drum/Bag dihitung per kg." + _tambah_b)
                        else:
                            st.caption("Belum ada penjualan berkwitansi pada periode ini.")
            except Exception as e_:   # noqa: BLE001  grafik tidak boleh merusak Beranda
                st.caption(f"Grafik harga jual belum bisa ditampilkan: {type(e_).__name__}")

        st.subheader(f"Selamat datang, {pengguna['nama'] or pengguna['username']}")
        st.caption(f"{hari_ini():%d-%m-%Y} · pilih menu di samping kiri.")
        tombol_muat_ulang("bt_muat_ulang", ringkas=True)
        hari_b = pd.Timestamp(hari_ini())
        n_cus_b = int(df["nama_customer"].map(kunci_nama).nunique())
        blok_tugas_beranda("Aktivitas" in menu_ok, bisa_edit)
        if dasar_hdr:
            d_all = pd.DataFrame(dasar_hdr)
            d_all["kategori"] = d_all["kategori"].replace({pjl.BELUM_KWT: "Belum dikwitansi", pjl.TANPA_KWT: "Belum dikwitansi"})
            if "tgl" not in d_all.columns:   # data cache lama tanpa tanggal: pakai tanggal 1 bulan itu
                d_all["tgl"] = d_all["bulan"] + "-01"
            d_all["tgl"] = d_all["tgl"].astype(str).str[:10]
            _hr = hari_ini()
            nama_bln = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

            def pilih_periode(kunci, wadah):
                """Dua isian tanggal (bawaan 1 Jan tahun berjalan s/d hari ini) -> (data periode, daftar bulan, label bulan, teks)."""
                k1_, k2_ = wadah.columns(2)
                a_ = k1_.date_input("Periode dari", value=date(_hr.year, 1, 1), format="DD/MM/YYYY", key=f"{kunci}_dari")
                b_ = k2_.date_input("Sampai", value=_hr, format="DD/MM/YYYY", key=f"{kunci}_sampai")
                if a_ > b_:
                    a_, b_ = b_, a_
                dt_ = d_all[(d_all["tgl"] >= a_.isoformat()) & (d_all["tgl"] <= b_.isoformat())]
                bl_, (y_, m_) = [], (a_.year, a_.month)
                while (y_, m_) <= (b_.year, b_.month):
                    bl_.append(f"{y_}-{m_:02d}")
                    y_, m_ = (y_ + 1, 1) if m_ == 12 else (y_, m_ + 1)
                lab_ = [f"{x_[5:]} {nama_bln[int(x_[5:]) - 1]}" if a_.year == b_.year else f"{nama_bln[int(x_[5:]) - 1]} {x_[2:4]}"
                        for x_ in bl_]
                return dt_, bl_, lab_, f"{a_.strftime('%d/%m/%Y')} – {b_.strftime('%d/%m/%Y')}"

            TINGGI_BAWAH = 330   # tinggi sama untuk dua grafik bawah supaya rata
            warna_tk = ["#E42328", "#8E8A8B"]

            def _id(x, d=0):
                return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")

            def ringkasan_tk(pv, satuan, d, awal=""):
                """Teks di bawah grafik: total periode, lalu tunai dan kredit beserta persentasenya."""
                tot = float(pv.sum().sum())
                bag = [f"{k_} {awal}{_id(float(pv[k_].sum()), d)} {satuan} ({_id(100 * float(pv[k_].sum()) / tot if tot else 0, 0)}%)"
                       for k_ in ["Tunai", "Kredit"]]
                return f"**Total periode: {awal}{_id(tot, d)} {satuan}**  \n:red[■] {bag[0]}  ·  :gray[■] {bag[1]}"

            def tabel_bulanan(dt_, bl_, lab_, kolom, bagi):
                pv = dt_.pivot_table(index="bulan", columns="kategori", values=kolom, aggfunc="sum", fill_value=0.0) / bagi
                pv = pv.reindex(columns=["Tunai", "Kredit"], fill_value=0.0)
                pv = pv.reindex(bl_, fill_value=0.0)
                pv.index = lab_
                pv.index.name = "bulan"
                return pv

            def grafik_tk(pv, nama, judul_y, fmt_y, fmt_tip):
                lg_ = pv.reset_index().melt("bulan", var_name="jenis", value_name=nama)
                return alt.Chart(lg_).mark_bar().encode(
                    x=alt.X("bulan:N", sort=list(pv.index), title=None, axis=alt.Axis(labelAngle=-90)),
                    y=alt.Y(f"{nama}:Q", title=judul_y, axis=alt.Axis(format=fmt_y)),
                    color=alt.Color("jenis:N", scale=alt.Scale(domain=["Tunai", "Kredit"], range=warna_tk), title=None),
                    tooltip=[alt.Tooltip("bulan:N", title="Bulan"), alt.Tooltip("jenis:N", title="Jenis"),
                             alt.Tooltip(f"{nama}:Q", title=judul_y, format=fmt_tip)]).properties(height=TINGGI_BAWAH)

            g1_, g2_ = st.columns(2)
            with g1_:
                st.markdown("**Volume tunai vs kredit per bulan (ton)**")
                _vm = tabel_bulanan(*pilih_periode("bt_vtk", st)[:3], "kg", 1000.0)
                st.altair_chart(grafik_tk(_vm, "ton", "Ton", ",.0f", ",.1f"), use_container_width=True)
                st.markdown(ringkasan_tk(_vm, "ton", 0))
            with g2_:
                st.markdown("**Penjualan tunai vs kredit per bulan (Rp miliar)**")
                _pm = tabel_bulanan(*pilih_periode("bt_ptk", st)[:3], "nilai", 1e9)
                st.altair_chart(grafik_tk(_pm, "miliar", "Rp miliar", ",.1f", ",.2f"), use_container_width=True)
                st.markdown(ringkasan_tk(_pm, "miliar", 2, "Rp "))
            st.caption("Tunai = dibayar paling lama 1 hari setelah kwitansi; kredit = selain itu. Rincian per customer ada di menu Penjualan & Pengiriman, tampilan Penjualan tunai & kredit.")
            h1_, h2_ = st.columns(2)
            with h1_:
                st.markdown("**10 customer penjualan terbesar (Rp miliar)**")
                d_tp, _, _, _ = pilih_periode("bt_top", st)
                top_ = d_tp.groupby("customer")["nilai"].sum()
                top_ = top_[top_ > 0].sort_values(ascending=False).head(10)
                if top_.empty:
                    st.caption("Belum ada penjualan berkwitansi pada periode ini.")
                else:
                    _tp = (top_ / 1e9).rename("miliar").reset_index()
                    _tp["label"] = [_id(v_, 2) for v_ in _tp["miliar"]]
                    _dt = alt.Chart(_tp).encode(
                        y=alt.Y("customer:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
                        x=alt.X("miliar:Q", title="Rp miliar", axis=alt.Axis(format=",.1f"),
                                scale=alt.Scale(domain=[0, float(_tp["miliar"].max()) * 1.18])),
                        tooltip=[alt.Tooltip("customer:N", title="Customer"),
                                 alt.Tooltip("miliar:Q", title="Rp miliar", format=",.2f")])
                    st.altair_chart((_dt.mark_bar(color="#E42328")
                                     + _dt.mark_text(align="left", dx=4, fontSize=11, color="#444").encode(text="label:N")
                                     ).properties(height=TINGGI_BAWAH),
                                    use_container_width=True)
                    st.caption(f"Total 10 customer: Rp {_id(float(_tp['miliar'].sum()), 2)} miliar")
            with h2_:
                st.markdown("**Volume pengiriman per bulan (ton)**")
                d_vp, bln_vp, lab_vp, _ = pilih_periode("bt_vol", st)
                vol_t = d_vp.groupby("bulan")["kg"].sum() / 1000.0
                vol_t = vol_t.reindex(bln_vp, fill_value=0.0)
                vol_t.index = lab_vp
                _vt = vol_t.rename("ton").rename_axis("bulan").reset_index()
                _vt["label"] = [_id(v_, 0) if v_ > 0 else "" for v_ in _vt["ton"]]
                _dv = alt.Chart(_vt).encode(
                    # label bulan mendatar + judul sumbu, sama seperti grafik kiri -> tinggi dan dasar grafik rata
                    x=alt.X("bulan:N", sort=list(vol_t.index), title="Bulan",
                            axis=alt.Axis(labelAngle=0, labelOverlap=True, labelFontSize=10)),
                    y=alt.Y("ton:Q", title="Ton", axis=alt.Axis(format=",.0f"),
                            scale=alt.Scale(domain=[0, max(float(_vt["ton"].max()), 1.0) * 1.12])),
                    tooltip=[alt.Tooltip("bulan:N", title="Bulan"), alt.Tooltip("ton:Q", title="Ton", format=",.1f")])
                st.altair_chart((_dv.mark_bar(color="#E42328")
                                 + _dv.mark_text(baseline="bottom", dy=-3, fontSize=11, color="#444").encode(text="label:N")
                                 ).properties(height=TINGGI_BAWAH),
                                use_container_width=True)
                st.caption(f"Total periode: {_id(float(_vt['ton'].sum()), 0)} ton")

if tab_cepat is not None:
    with tab_cepat:
        ws_ic = sambung_interaksi()
        if "pesan_cepat" in st.session_state:
            st.success(st.session_state.pop("pesan_cepat"))
        if not bisa_input:
            st.info("Anda tidak memiliki hak input data, jadi tidak dapat mencatat interaksi.")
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
                    pencatat_c = pilih_pencatat(st, f"pencatat_c_{n_c}")
                    ringkasan_c = st.text_area("Ringkasan", height=100)
                    hasil_c = st.text_input("Hasil / tindak lanjut (opsional)")
                    lamp_c = st.file_uploader(f"Lampiran bukti (opsional): PDF, JPG, atau PNG, maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file, hingga {MAKS_LAMPIRAN} file", type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True, key=f"lamp_c_{n_c}")
                    if st.form_submit_button("Simpan interaksi", type="primary"):
                        try:
                            files_l = [(b.name, b.getvalue()) for b in (lamp_c or [])]
                            galat_l = galat_lampiran(files_l)
                            if galat_l:
                                raise ValueError(" ".join(galat_l))
                            if not ringkasan_c.strip():
                                raise ValueError("Ringkasan wajib diisi.")
                            tersimpan_l = unggah_lampiran(files_l, tgl_c.isoformat(), jenis_c, nama_c) if files_l else []
                            try:
                                tambah_interaksi(ws_ic, {
                                    "tanggal": tgl_c.isoformat(), "id_pelanggan": site_c, "nama_customer": nama_c,
                                    "jenis": jenis_c, "nama_pic": kanonik(pic_c, opsi_pic_c),
                                    "jabatan_pic": kanonik(jab_c, opsi_jab_c), "lokasi": " ".join(lokasi_c.split()),
                                    "ringkasan": ringkasan_c.strip(), "hasil": hasil_c.strip(),
                                    "lampiran": gabung_lampiran({}, tersimpan_l),
                                    "dicatat_oleh": pencatat_c})
                            except Exception:
                                if tersimpan_l:
                                    batalkan_unggahan(sesi_drive(), tersimpan_l)
                                raise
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


# ---------------- Tab Keluhan (ringkasan semua keluhan) ----------------
if tab_keluhan is not None:
    with tab_keluhan:
        if sambung_keluhan() is None:
            st.info("Mode lokal: keluhan aktif setelah aplikasi terhubung ke Google Sheets.")
        else:
            kl_a = muat_keluhan()
            if pengguna["peran"] != "admin":  # hanya keluhan customer yang boleh dilihat akun ini
                kl_a = kl_a[kl_a["kunci"].isin(set(df["nama_customer"].map(kunci_nama)))]
            terbuka_a = kl_a[kl_a["status"].isin(TERBUKA)]
            umur_a = pd.to_numeric(terbuka_a["tanggal"].map(umur_hari), errors="coerce")
            m1, m2, m3 = st.columns(3)
            m1.metric("Keluhan terbuka", len(terbuka_a))
            m2.metric("Prioritas tinggi", int((terbuka_a["prioritas"] == "Tinggi").sum()))
            m3.metric("Terbuka > 7 hari", int((umur_a > 7).sum()))

            f1, f2, f3 = st.columns([2, 2, 2])
            pilih_status = f1.multiselect("Status", STATUS_KELUHAN, default=list(TERBUKA))
            pilih_kat = f2.multiselect("Kategori", KATEGORI)
            saya_k = f3.checkbox("Hanya tanggung jawab saya")
            v = kl_a[kl_a["status"].isin(pilih_status)] if pilih_status else kl_a
            if pilih_kat:
                v = v[v["kategori"].isin(pilih_kat)]
            if saya_k:
                v = v[v["penanggung_jawab"] == pengguna["username"]]
            v = v.sort_values(["_rank", "tanggal"]).reset_index(drop=True)
            v = v.assign(umur_hari=pd.to_numeric(v["tanggal"].map(umur_hari), errors="coerce"))
            if v.empty:
                st.caption("Tidak ada keluhan yang cocok. Catat keluhan baru di bawah atau dari menu Aktivitas.")
            else:
                st.caption(f"{len(v)} keluhan, prioritas tertinggi dan terlama di atas. Klik satu baris untuk membuka.")
                sel_k = st.dataframe(
                    v[["id", "tanggal", "nama_customer", "judul", "kategori", "prioritas", "status",
                       "penanggung_jawab", "umur_hari"]],
                    hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                    key="tabel_keluhan")
                if sel_k.selection.rows:
                    baris_k = v.iloc[sel_k.selection.rows[0]]
                    st.divider()
                    st.subheader(baris_k["nama_customer"])
                    kartu_keluhan(baris_k)
                    if bisa_edit:
                        with st.expander("Perbarui keluhan ini", expanded=True):
                            panel_ubah_keluhan(kl_a[kl_a["id"] == baris_k["id"]], "tk")

            if bisa_input:
                with st.expander("Catat keluhan baru"):
                    pel_k = (df.assign(kunci=df["nama_customer"].map(kunci_nama))
                               .groupby("kunci", as_index=False).agg(nama=("nama_customer", "first")))
                    peta_nama = dict(zip(pel_k["kunci"], pel_k["nama"]))
                    kc = st.selectbox("Customer", sorted(peta_nama, key=lambda k: peta_nama[k]), index=None,
                                      format_func=lambda k: peta_nama[k], placeholder="Ketik untuk mencari customer",
                                      key=f"kl_cust_{st.session_state.get('n_keluhan', 0)}")
                    if kc:
                        sites_k = df[df["nama_customer"].map(kunci_nama) == kc]
                        riw_k = muat_interaksi()
                        riw_k = riw_k[riw_k["kunci"] == kc]
                        form_keluhan_baru(peta_nama[kc], sites_k, riw_k, "tk")


# ---------------- Tab Dokumen (unggah ke Google Drive, daftar, ubah, hapus) ----------------
def galat_unggahan(files):
    """Daftar pesan kesalahan untuk sekelompok file unggahan (kosong = semua file sah)."""
    galat = []
    if len(files) > MAKS_BERKAS_BUKTI:
        galat.append(f"Maksimal {MAKS_BERKAS_BUKTI} file sekaligus.")
    for nama_b, isi_b in files:
        try:
            periksa_berkas(nama_b, isi_b)
        except ValueError as e:
            galat.append(f"{nama_b}: {e}")
    shas_ = [sha256_hex(isi) for _, isi in files]
    if len(set(shas_)) < len(shas_):
        galat.append("Ada file yang sama terunggah dua kali. Hapus salah satunya.")
    return galat


def siapkan_ai():
    """(mode pembaca, klien Claude atau None, model). Mode: otomatis (bawaan) | lokal | claude."""
    mode = (_rahasia("pembaca") or "otomatis").lower()
    ai = None
    if mode in ("claude", "otomatis") and _rahasia("anthropic_api_key"):
        try:
            ai = klien_anthropic()
        except Exception as e:
            if mode == "claude":
                st.warning(f"Pembacaan dengan Claude belum bisa dipakai: library 'anthropic' belum terpasang ({e}). "
                           "Tambahkan 'anthropic' di requirements.txt.")
    elif mode == "claude":
        st.info("pembaca = 'claude' tetapi anthropic_api_key belum diisi di Secrets. Isi manual dulu.")
    return mode, ai, _rahasia("anthropic_model") or MODEL_BAWAAN


def dasar_dokumen(jenis, cust, no, tgl_iso, nilai, ref, ket, kuantitas="", satuan="", cara="", bank="", rek="",
                  biaya=0, sumber="", jtrx="", jenis_aspal="", harga_per_kg="", pj=""):
    return {"penanggung_jawab": pj, "jenis": jenis, "nama_customer": cust, "no_dokumen": no, "tanggal_dokumen": tgl_iso,
            "nilai": int(nilai) if nilai else "", "no_referensi": ref.strip(), "keterangan": ket.strip(),
            "kuantitas": kuantitas, "satuan": satuan, "cara_bayar": cara, "bank_tujuan": bank.strip(),
            "no_rekening_tujuan": rek.strip(), "biaya_admin": int(biaya) if biaya else "",
            "rekening_sumber": sumber.strip(), "jenis_transaksi": jtrx.strip(), "jenis_aspal": jenis_aspal.strip(),
            "harga_per_kg": harga_per_kg if harga_per_kg is not None else ""}


if tab_dokumen is not None:
    with tab_dokumen:
        ws_dk = sambung_dokumen()
        if ws_dk is None:
            st.info("Mode lokal: arsip dokumen aktif setelah aplikasi terhubung ke Google Sheets dan Google Drive.")
        else:
            sesi, drive_pesan = None, ""
            try:
                sesi = sesi_drive()
            except Exception as e:
                drive_pesan = str(e)
            unik_c = {}
            for n in df["nama_customer"]:
                unik_c.setdefault(kunci_nama(n), n)
            nama_opsi = sorted(unik_c.values())

            blok_wa()
            _opsi_dok = (["Unggah dokumen"] if bisa_input else []) + ["Data dokumen"]
            if len(_opsi_dok) > 1:
                _dok_bagian = st.radio("Bagian dokumen", _opsi_dok, horizontal=True, label_visibility="collapsed", key="dok_bagian")
            else:
                _dok_bagian = _opsi_dok[0]
            if bisa_input and _dok_bagian == "Unggah dokumen":
                st.subheader("Unggah dokumen")
                if sesi is None:
                    st.warning(f"Google Drive belum siap: {drive_pesan} Ikuti langkah di PANDUAN_DRIVE.md, lalu Reboot aplikasi.")
                else:
                    n_d = st.session_state.get("n_dok", 0)
                    if _rahasia("anthropic_api_key"):
                        st.radio("Model pembaca dokumen", ["Haiku (lebih hemat)", "Sonnet (lebih akurat)"], horizontal=True, key="dok_model",
                                 help="Haiku jauh lebih murah per dokumen, tetapi lebih mudah keliru membaca angka atau nomor pada dokumen yang buram. "
                                      "Selalu periksa isian sebelum disimpan.")
                    berkas_list = st.file_uploader(
                        f"Pilih file dokumen (PDF, JPG, atau PNG; maks. {MAKS_MB} MB dan {MAKS_HALAMAN} halaman per file). "
                        f"Beberapa file sekaligus (maks. {MAKS_BERKAS_BUKTI}) hanya untuk Bukti Pembayaran.",
                        type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True, key=f"dok_file_{n_d}")
                    files = [(b.name, b.getvalue()) for b in (berkas_list or [])]
                    shas = [sha256_hex(isi) for _, isi in files]
                    galat_berkas = galat_unggahan(files) if files else []
                    if not files:
                        st.caption(f"PDF (maksimal {MAKS_HALAMAN} halaman), JPG, atau PNG; ukuran maksimal {MAKS_MB} MB per file. "
                                   "Isiannya dibaca otomatis dari dokumen, lalu bisa Anda koreksi sebelum disimpan.")
                    elif galat_berkas:
                        for g in galat_berkas:
                            st.error(g)
                    else:
                        banyak = len(files) > 1
                        tok = sha256_hex("".join(sorted(shas)).encode())[:10]
                        mode_baca, ai, model_ai = siapkan_ai()
                        if not str(st.session_state.get("dok_model", "Haiku")).startswith("Sonnet"):
                            model_ai = "claude-haiku-5-5"
                            tok += "h"   # hasil baca disimpan terpisah per model
                        if banyak:
                            st.caption(f"{len(files)} file digabung menjadi satu Bukti Pembayaran: tanggal diambil dari yang "
                                       "terlama, nilai dan biaya admin dijumlahkan, data yang berbeda-beda dirinci di keterangan.")
                        hasil, cache_baca = ambil_hasil(files, tok, None, ai, model_ai, mode_baca, nama_opsi,
                                                        (f"Membaca {len(files)} file" + (", bisa memakan beberapa menit..." if len(files) > 5 else "..."))
                                                        if banyak else "Membaca dokumen...")
                        tampil_status_baca(hasil)
                        ver = st.session_state.get(f"dok_ver_{tok}", 0)
                        tk = f"{tok}_{ver}"

                        jenis_aw = BUKTI if banyak else (hasil.get("jenis") if hasil.get("jenis") in JENIS_DOKUMEN else None)
                        c1, c2 = st.columns(2)
                        jenis_f = c1.selectbox("Jenis dokumen", JENIS_DOKUMEN, index=_idx(JENIS_DOKUMEN, jenis_aw, None),
                                               placeholder="Pilih jenis dokumen", disabled=banyak, key=f"dok_j_{tk}")
                        tgl_aw = date.fromisoformat(hasil["tanggal_dokumen"]) if hasil.get("tanggal_dokumen") else hari_ini()
                        tgl_f = c2.date_input("Tanggal dokumen", value=tgl_aw, key=f"dok_t_{tk}")
                        terbaca = hasil.get("nama_customer", "")
                        cocok, skor = cocokkan_customer(terbaca, nama_opsi) if terbaca else ("", 0.0)
                        awal_c = cocok if skor >= 0.8 else None
                        cust_f = st.selectbox("Nama customer", nama_opsi, index=_idx(nama_opsi, awal_c, None),
                                              accept_new_options=pengguna["peran"] == "admin",
                                              placeholder="Ketik untuk mencari customer", key=f"dok_c_{tk}")
                        if terbaca:
                            st.caption(f"{'Pembayar' if jenis_f == BUKTI else 'Customer'} terbaca di dokumen: {terbaca}"
                                       + (f" · cocok {int(skor * 100)}% dengan daftar customer, pastikan sudah benar"
                                          if awal_c and skor < 1 else "")
                                       + ("" if awal_c else " · tidak ada yang cocok di daftar customer, pilih manual"))
                        cust_final = (unik_c.get(kunci_nama(cust_f)) or " ".join(str(cust_f).split())) if cust_f else ""
                        kc_final = kunci_nama(cust_final)
                        peta_pj_d, opsi_pj_d = _opsi_pj()
                        _mk_c = next(iter(df.loc[df["nama_customer"].map(kunci_nama) == kc_final, "marketing"]), "") if kc_final else ""
                        _awal_pj = next((u_ for u_, m_ in peta_pj_d.items() if _mk_c and m_.strip().lower() == str(_mk_c).strip().lower()),
                                        pengguna["username"])
                        pj_f = st.selectbox("Penanggung jawab", opsi_pj_d, index=_idx(opsi_pj_d, _awal_pj),
                                            key=f"dok_pj_{tk}_{kc_final}",
                                            help="Default: marketing customer ini; admin bisa memilih pengguna lain.")

                        bank_f = rek_f = sumber_f = jtrx_f = satuan_f = cara_f = aspal_f = ""
                        biaya_f, kuantitas_f, kuantitas_ok, harga_f = 0, "", True, ""
                        if jenis_f == BUKTI:
                            hb0 = form_bukti(hasil, tk, "Nomor dokumen (untuk bukti pembayaran: ID transaksi, boleh kosong)")
                            no_f, nilai_f, ref_f, ket_f = hb0["no"], hb0["nilai"], hb0["ref"], hb0["ket"]
                            bank_f, rek_f, biaya_f, jtrx_f, sumber_f = hb0["bank"], hb0["rek"], hb0["biaya"], hb0["jtrx"], hb0["sumber"]
                        else:
                            no_f = st.text_input("Nomor dokumen", value=hasil.get("no_dokumen", ""), key=f"dok_n_{tk}")
                            d1, d2 = st.columns(2)
                            nilai_f = d1.number_input("Total nilai PO (Rp), biarkan 0 bila tidak ada" if jenis_f == "PO"
                                                      else "Nilai (Rp), biarkan 0 bila tidak ada", min_value=0,
                                                      value=int(hasil.get("nilai") or 0), step=1000, format="%d", key=f"dok_v_{tk}")
                            ref_f = d2.text_input("Nomor referensi (PO / penawaran / faktur terkait)",
                                                  value=hasil.get("no_referensi", ""), key=f"dok_r_{tk}")
                            if jenis_f == "PO":
                                cara_cust = ""
                                if cust_final:
                                    baris_c = df[df["nama_customer"].map(kunci_nama) == kc_final]
                                    cara_cust = baris_c["cara_bayar"].iloc[0] if not baris_c.empty else ""
                                cara_aw = hasil.get("cara_bayar") or (cara_cust if cara_cust in CARA_BAYAR_DOK else "")
                                q1, q2, q3 = st.columns([2, 1, 2])
                                kuantitas_t = q1.text_input("Kuantitas / tonase PO (contoh 36.000 atau 12,5)",
                                                            value=fmt_angka_id(hasil.get("kuantitas")), key=f"dok_q_{tk}")
                                ops = list(dict.fromkeys(OPSI_SATUAN + ([hasil["satuan"]] if hasil.get("satuan") else [])))
                                satuan_f = q2.selectbox("Satuan", ops, index=_idx(ops, hasil.get("satuan"), None),
                                                        accept_new_options=True, placeholder="ton, kg, ...",
                                                        key=f"dok_s_{tk}") or ""
                                cara_f = q3.selectbox("Cara pembayaran", CARA_BAYAR_DOK, index=_idx(CARA_BAYAR_DOK, cara_aw, None),
                                                      format_func=lambda c: "CBD (Cash Before Delivery)" if c == "CBD" else c,
                                                      placeholder="Pilih cara pembayaran",
                                                      key=f"dok_cb_{tk}_{kc_final}") or ""
                                if not hasil.get("cara_bayar") and cara_cust in CARA_BAYAR_DOK:
                                    st.caption(f"Cara bayar customer ini di data pelanggan: {cara_cust}.")
                                opsi_a = list(dict.fromkeys(OPSI_ASPAL + ([hasil["jenis_aspal"]] if hasil.get("jenis_aspal") else [])))
                                aspal_f = st.selectbox("Jenis aspal", opsi_a, index=_idx(opsi_a, hasil.get("jenis_aspal"), None),
                                                       accept_new_options=True, placeholder="Ketik atau pilih jenis aspal",
                                                       key=f"dok_ja_{tk}") or ""
                                if kuantitas_t.strip():
                                    kuantitas_f = parse_kuantitas(kuantitas_t)
                                    if kuantitas_f is None:
                                        kuantitas_ok = False
                                        st.error("Kuantitas tidak terbaca sebagai angka. Contoh: 36.000 atau 12,5.")
                                harga_t = st.text_input("Harga per kg (Rp, contoh 17.500 atau 17.250,5)",
                                                        value=fmt_angka_id(hasil.get("harga_per_kg")), key=f"dok_h_{tk}")
                                if harga_t.strip():
                                    harga_f = parse_kuantitas(harga_t)
                                    if harga_f is None:
                                        kuantitas_ok = False
                                        st.error("Harga per kg tidak terbaca sebagai angka. Contoh: 17.500 atau 17.250,5.")
                                # periksa kewajaran: total nilai kira-kira kuantitas (kg) x harga per kg (+ PPN)
                                kg_ = kuantitas_f * (1000 if satuan_f == "ton" else 1) if kuantitas_f and satuan_f in ("kg", "ton") else None
                                if kg_ and harga_f and nilai_f:
                                    dasar_ = kg_ * harga_f
                                    if abs(nilai_f - dasar_) <= 0.01 * nilai_f:
                                        st.caption(f"Total nilai sesuai kuantitas × harga per kg ({rp(round(dasar_))}, belum termasuk PPN).")
                                    elif any(abs(nilai_f - dasar_ * (1 + t_)) <= 0.01 * nilai_f for t_ in (0.11, 0.12)):
                                        st.caption(f"Total nilai sesuai kuantitas × harga per kg ditambah PPN ({rp(round(dasar_))} + PPN).")
                                    else:
                                        st.warning(f"Total nilai {rp(nilai_f)} tidak sama dengan kuantitas × harga per kg ({rp(round(dasar_))}). "
                                                   "Periksa kuantitas, harga per kg, atau total nilai.")
                                elif kg_ and harga_f and not nilai_f:
                                    st.caption(f"Perkiraan total nilai = kuantitas × harga per kg = {rp(round(kg_ * harga_f))} (belum termasuk PPN).")
                                elif kg_ and nilai_f and not harga_f:
                                    st.caption(f"Perkiraan harga per kg = total nilai ÷ kuantitas = Rp{fmt_angka_id(round(nilai_f / kg_, 2))} "
                                               "(bila total belum termasuk PPN).")
                            ket_f = st.text_area("Keterangan (proyek / lokasi / barang)", value=hasil.get("keterangan", ""),
                                                 height=120, key=f"dok_k_{tk}")
                        if st.button("Baca ulang sesuai jenis dokumen yang dipilih", key=f"dok_ulang_{tk}"):
                            if not jenis_f:
                                st.warning("Pilih jenis dokumen dulu.")
                            else:
                                with st.spinner("Membaca ulang..."):
                                    try:
                                        cache_baca[tok] = baca_banyak(files, jenis_f, ai, model_ai, mode_baca, nama_opsi)
                                    except Exception as e:
                                        cache_baca[tok] = {"_error": str(e)[:300]}
                                st.session_state[f"dok_ver_{tok}"] = ver + 1  # isian dimuat ulang dari hasil baru
                                st.rerun()

                        # --- PO dengan cara bayar Tunai / CBD: bukti pembayaran boleh dilampirkan sekaligus
                        files_b, hb, galat_b, shas_b = [], None, [], []
                        if jenis_f == "PO" and cara_f in ("Tunai", "CBD"):
                            st.markdown("**Bukti pembayaran (opsional)**")
                            st.caption(f"Cara pembayaran {cara_f}: bukti pembayarannya bisa langsung diunggah di sini "
                                       "(boleh beberapa file). Disimpan sebagai Bukti Pembayaran dengan referensi nomor PO ini.")
                            berkas_b = st.file_uploader("Unggah bukti pembayaran (PDF, JPG, atau PNG)",
                                                        type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True,
                                                        key=f"dok_bukti_{n_d}")
                            files_b = [(b.name, b.getvalue()) for b in (berkas_b or [])]
                            shas_b = [sha256_hex(isi) for _, isi in files_b]
                            galat_b = galat_unggahan(files_b) if files_b else []
                            if files_b and galat_b:
                                for g in galat_b:
                                    st.error(g)
                            elif files_b:
                                tok_b = sha256_hex("".join(sorted(shas_b)).encode())[:10]
                                if model_ai == "claude-haiku-5-5":
                                    tok_b += "h"
                                hasil_b, cache_b = ambil_hasil(files_b, tok_b, BUKTI, ai, model_ai, mode_baca, nama_opsi,
                                                               f"Membaca {len(files_b)} bukti pembayaran...")
                                tampil_status_baca(hasil_b)
                                ver_b = st.session_state.get(f"dok_verb_{tok_b}", 0)
                                tkb = f"{tok_b}_{ver_b}"
                                pembayar = hasil_b.get("nama_customer", "")
                                if pembayar and cust_final and cocokkan_customer(pembayar, [cust_final])[1] < 0.8:
                                    st.warning(f"Pembayar di bukti ({pembayar}) tampak berbeda dari customer PO ({cust_final}). "
                                               "Pastikan bukti ini milik PO ini.")
                                hb = form_bukti(hasil_b, tkb, "ID transaksi bukti pembayaran (boleh kosong bila tidak terbaca)",
                                                tampil_ref=False, dengan_tanggal=True)
                                if nilai_f and hb["nilai"]:
                                    st.caption(f"Nilai PO {rp(nilai_f)} · bukti pembayaran {rp(hb['nilai'])}"
                                               + (" · lunas" if hb["nilai"] >= nilai_f else f" · kurang {rp(nilai_f - hb['nilai'])}"))
                                if st.button("Baca ulang bukti pembayaran", key=f"dok_ulangb_{tkb}"):
                                    with st.spinner("Membaca ulang..."):
                                        try:
                                            cache_b[tok_b] = baca_banyak(files_b, BUKTI, ai, model_ai, mode_baca, nama_opsi)
                                        except Exception as e:
                                            cache_b[tok_b] = {"_error": str(e)[:300]}
                                    st.session_state[f"dok_verb_{tok_b}"] = ver_b + 1
                                    st.rerun()

                        # --- kirim WhatsApp otomatis ke staf admin (minta dibuatkan Surat Perintah Kirim)
                        kirim_wa, nomor_wa, label_wa = False, "", ""
                        if jenis_f in ("PO", BUKTI):
                            kirim_wa = st.checkbox("Kirim WhatsApp otomatis ke staf (file beserta keterangannya) untuk pembuatan Surat Perintah Kirim",
                                                   value=True, key=f"dok_wa_{tk}")
                            if kirim_wa:
                                st.caption(("Dikirim otomatis" if _rahasia("fonnte_token") else
                                            "Pengiriman otomatis belum aktif (isi fonnte_token di Secrets); pesan akan disiapkan untuk dikirim manual")
                                           + ". Isinya file yang diunggah beserta keterangannya. Agar bisa dikirim, file dibuat bisa dibuka lewat link "
                                           "(tanpa login Google); bisa dicabut dari Daftar dokumen.")
                                nomor_wa, label_wa = pilih_staf_wa(tk)
                        siap, lanjut = bool(jenis_f and cust_final and (no_f.strip() or jenis_f == BUKTI)), False
                        if siap and not kuantitas_ok:
                            siap = False
                        if siap and kirim_wa and not nomor_wa:
                            siap = False
                            st.caption("Pilih staf penerima WhatsApp, atau hilangkan centang Kirim WhatsApp.")
                        if siap and files_b and galat_b:
                            siap = False
                        if siap:
                            nm = nama_file_dokumen(jenis_f, tgl_f.isoformat(), no_f, cust_final,
                                                   files[0][0].rsplit(".", 1)[-1], 1, len(files))
                            st.caption("Akan disimpan di: folder utama / " + " / ".join(jalur_folder(jenis_f, cust_final))
                                       + " / " + nm + (f" (dan {len(files) - 1} file lain)" if banyak else "")
                                       + (f" · bukti pembayaran ({len(files_b)} file) ke folder {BUKTI} / {cust_final}" if hb else ""))
                            baris_dok = muat_dokumen().to_dict("records")
                            semua_sha = shas + shas_b
                            dup_file = next((d_ for s_ in semua_sha for d_ in [cari_duplikat(baris_dok, s_, jenis_f, cust_final, "")]
                                             if d_ and d_[0] == "file"), None)
                            dup_no = cari_duplikat(baris_dok, "", jenis_f, cust_final, no_f)
                            lanjut = True
                            if dup_file:
                                st.error(f"Ada file yang sudah pernah diunggah ({dup_file[1]['jenis']} {dup_file[1]['no_dokumen']}, "
                                         f"{dup_file[1]['nama_customer']}). Hapus file itu dari daftar unggahan.")
                                lanjut = False
                            elif dup_no:
                                st.warning(f"Sudah ada {jenis_f} dengan nomor yang sama untuk customer ini "
                                           f"(diunggah {dup_no[1]['diunggah_pada'][:10]} oleh {dup_no[1]['diunggah_oleh']}).")
                                lanjut = st.checkbox("Tetap simpan sebagai dokumen baru", key=f"dok_dup_{tk}")
                        else:
                            st.caption("Lengkapi jenis dokumen dan nama customer" + ("" if jenis_f == BUKTI else ", serta nomor dokumen")
                                       + " untuk menyimpan.")
                        if st.button("Simpan ke Google Drive", type="primary", disabled=not (siap and lanjut),
                                     key=f"dok_simpan_{tk}"):
                            tersimpan_b, folder_b = [], ""
                            try:
                                with st.spinner("Menyimpan ke Google Drive..."):
                                    tersimpan, folder = simpan_ke_drive(sesi, files, jenis_f, tgl_f.isoformat(),
                                                                        no_f.strip() or "-", cust_final)
                                    if hb is not None and files_b:
                                        try:
                                            tersimpan_b, folder_b = simpan_ke_drive(sesi, files_b, BUKTI, hb["tgl"].isoformat(),
                                                                                    hb["no"].strip() or "-", cust_final)
                                        except Exception:
                                            batalkan_unggahan(sesi, tersimpan)  # PO dan bukti disimpan bersama atau tidak sama sekali
                                            raise
                            except Exception as e:
                                st.error((str(e) if isinstance(e, drive_io.DriveError) else f"Gagal menyimpan ke Drive: {e}")
                                         + " Tidak ada file yang tersimpan.")
                            else:
                                try:
                                    id_utama = catat_dokumen(ws_dk, dasar_dokumen(jenis_f, cust_final, no_f.strip() or "-", tgl_f.isoformat(),
                                                                                  nilai_f, ref_f, ket_f, kuantitas_f, satuan_f, cara_f,
                                                                                  bank_f, rek_f, biaya_f, sumber_f, jtrx_f, aspal_f, harga_f or "", pj_f),
                                                             tersimpan, folder)
                                except Exception as e:
                                    batalkan_dok = "File sudah tersimpan di Google Drive (" + ", ".join(b_["drive_url"] for b_ in tersimpan)
                                    st.warning(f"{batalkan_dok}), tetapi gagal dicatat di daftar: {e}")
                                else:
                                    pesan = (f"Tersimpan: {jenis_f} {no_f.strip() or '-'} ({cust_final}), {len(files)} file, di {folder}.")
                                    id_bukti = None
                                    if tersimpan_b:
                                        try:
                                            id_bukti = catat_dokumen(ws_dk, dasar_dokumen(
                                                BUKTI, cust_final, hb["no"].strip() or "-", hb["tgl"].isoformat(), hb["nilai"],
                                                no_f.strip(), hb["ket"], bank=hb["bank"], rek=hb["rek"], biaya=hb["biaya"],
                                                sumber=hb["sumber"], jtrx=hb["jtrx"], pj=pj_f), tersimpan_b, folder_b)
                                            pesan += f" Bukti pembayaran ({len(tersimpan_b)} file) juga tersimpan."
                                        except Exception as e:
                                            pesan += (" PERHATIAN: bukti pembayaran sudah di Google Drive ("
                                                      + ", ".join(b_["drive_url"] for b_ in tersimpan_b)
                                                      + f") tetapi gagal dicatat di daftar: {e}")
                                    if kirim_wa and nomor_wa:
                                        info_utama = {"nama_customer": cust_final, "no_dokumen": no_f.strip() or "-",
                                                      "tanggal_dokumen": tgl_f.isoformat(), "jenis_aspal": aspal_f,
                                                      "kuantitas": kuantitas_f, "satuan": satuan_f, "cara_bayar": cara_f,
                                                      "harga_per_kg": harga_f or "",
                                                      "nilai": int(nilai_f) if nilai_f else "", "keterangan": ket_f}
                                        if jenis_f == "PO":
                                            po_wa = (id_utama, info_utama, tersimpan)
                                            bukti_wa = ([(id_bukti, {"nama_customer": cust_final, "tanggal_dokumen": hb["tgl"].isoformat(),
                                                                     "nilai": int(hb["nilai"]) if hb["nilai"] else "",
                                                                     "bank_tujuan": hb["bank"], "no_rekening_tujuan": hb["rek"]},
                                                         tersimpan_b)] if tersimpan_b else [])
                                            ref_wa = ""
                                        else:  # bukti pembayaran berdiri sendiri: hanya bukti yang dikirim, nomor PO (bila ada) dicantumkan di keterangan
                                            po_wa = None
                                            bukti_wa = [(id_utama, {"nama_customer": cust_final, "tanggal_dokumen": tgl_f.isoformat(),
                                                                    "nilai": int(nilai_f) if nilai_f else "", "bank_tujuan": bank_f,
                                                                    "no_rekening_tujuan": rek_f}, tersimpan)]
                                            ref_wa = ref_f.strip()
                                        with st.spinner(f"Mengirim WhatsApp ke {label_wa}..."):
                                            st.session_state["wa_spk"] = kirim_dokumen_wa(sesi, ws_dk, po_wa, bukti_wa, nomor_wa, label_wa, ref_wa)
                                    muat_dokumen.clear()
                                    cache_baca.pop(tok, None)
                                    st.session_state["n_dok"] = n_d + 1
                                    st.session_state["pesan"] = pesan
                                    st.rerun()

            if _dok_bagian == "Data dokumen":
                st.subheader("Daftar dokumen")
                dk = muat_dokumen()
                if pengguna["peran"] != "admin":  # hanya dokumen customer yang boleh dilihat akun ini
                    dk = dk[dk["kunci"].isin(set(df["nama_customer"].map(kunci_nama)))]
                g1, g2 = st.columns([2, 3])
                pilih_j = g1.multiselect("Jenis", JENIS_DOKUMEN, key="dok_filter_jenis")
                cari_d = g2.text_input("Cari (customer, nomor, referensi, keterangan)", key="dok_cari")
                v = dk
                if pilih_j:
                    v = v[v["jenis"].isin(pilih_j)]
                if cari_d.strip():
                    gabung = (v["nama_customer"] + " " + v["no_dokumen"] + " " + v["no_referensi"] + " " + v["keterangan"]).str.lower()
                    v = v[gabung.str.contains(cari_d.strip().lower(), regex=False)]
                v = v.sort_values("tanggal_dokumen", ascending=False).reset_index(drop=True)
                if v.empty:
                    st.caption("Belum ada dokumen yang cocok.")
                else:
                    st.caption(f"{len(v)} dokumen. Klik satu baris untuk membuka.")
                    tampil = v[["tanggal_dokumen", "jenis", "nama_customer", "no_dokumen"]].assign(
                        nilai=pd.to_numeric(v["nilai"], errors="coerce"),
                        jenis_aspal=v["jenis_aspal"], harga_per_kg=[fmt_angka_id(h) for h in v["harga_per_kg"]],
                        kuantitas=[fmt_kuantitas(k, s) for k, s in zip(v["kuantitas"], v["satuan"])],
                        cara_bayar=v["cara_bayar"], no_referensi=v["no_referensi"], penanggung_jawab=v["penanggung_jawab"], diunggah_oleh=v["diunggah_oleh"])
                    sel_d = st.dataframe(tampil, hide_index=True, width="stretch", on_select="rerun",
                                         selection_mode="single-row", key="tabel_dokumen",
                                         column_config={"nilai": st.column_config.NumberColumn("Nilai", format="localized")})
                    if sel_d.selection.rows:
                        bd_ = v.iloc[sel_d.selection.rows[0]]
                        st.divider()
                        st.markdown(f"**{bd_['jenis']} · {bd_['no_dokumen']}**")
                        st.caption(ringkas_dokumen(bd_) + f" · diunggah {bd_['diunggah_pada'][:10]} oleh {bd_['diunggah_oleh']}"
                                   + (f" · diubah {bd_['diubah_pada'][:10]} oleh {bd_['diubah_oleh']}" if bd_["diubah_oleh"] else ""))
                        rinci = rincian_dokumen(bd_)
                        if rinci:
                            st.markdown("  \n".join(rinci))
                        if bd_["keterangan"]:
                            st.text(bd_["keterangan"])
                        # dokumen terkait: yang merujuk nomor ini, atau yang nomornya dirujuk dokumen ini
                        lain = dk[(dk["kunci"] == bd_["kunci"]) & (dk["id"] != bd_["id"])]
                        no_ini, ref_ini = str(bd_["no_dokumen"]).lower(), str(bd_["no_referensi"]).lower()
                        terkait = lain[((lain["no_referensi"].str.lower() == no_ini) & (no_ini not in ("", "-")))
                                       | ((lain["no_dokumen"].str.lower() == ref_ini) & (ref_ini != ""))]
                        if not terkait.empty:
                            st.caption("Dokumen terkait: " + "; ".join(f"{r_['jenis']} {r_['no_dokumen']} ({r_['tanggal_dokumen']})"
                                                                       for _, r_ in terkait.iterrows()))
                            if bd_["jenis"] == "PO":
                                bayar = pd.to_numeric(terkait[terkait["jenis"] == BUKTI]["nilai"], errors="coerce").fillna(0).sum()
                                if bayar:
                                    st.caption(f"Bukti pembayaran terkait: total {rp(int(bayar))}"
                                               + (f" dari nilai PO {rp(bd_['nilai'])}" if str(bd_["nilai"]).isdigit() else ""))
                        tombol_unduh_dokumen(bd_, "tab")
                        if bd_["tautan_publik"] == "ya":
                            st.caption("Tautan unduh file ini aktif: bisa dibuka siapa saja yang memegang link.")
                        if bd_["wa_terkirim"]:
                            st.caption(f"Terkirim lewat WhatsApp: {bd_['wa_terkirim']}")
                        if bisa_edit and bd_["jenis"] in ("PO", BUKTI) and sesi is not None:
                            with st.expander("Kirim ke WhatsApp staf (minta Surat Perintah Kirim)"):
                                nomor_k, label_k = pilih_staf_wa(f"kartu{bd_['id']}")
                                if st.button("Kirim WhatsApp sekarang", disabled=not nomor_k, key=f"wa_kartu_{bd_['id']}"):
                                    po_k, bukti_k, ref_k = data_wa_dari_baris(bd_, dk)
                                    with st.spinner(f"Mengirim WhatsApp ke {label_k}..."):
                                        st.session_state["wa_spk"] = kirim_dokumen_wa(sesi, ws_dk, po_k, bukti_k, nomor_k, label_k, ref_k)
                                    st.rerun()
                        if bd_["tautan_publik"] == "ya" and sesi is not None and bisa_edit and (pengguna["peran"] == "admin" or bd_["diunggah_oleh"] == pengguna["username"]):
                            if st.button("Cabut tautan unduh (tidak bisa dibuka lewat link lagi)", key=f"cabut_{bd_['id']}"):
                                gagal_c = []
                                for b_ in daftar_berkas(bd_):
                                    try:
                                        drive_io.cabut_tautan(sesi, b_["drive_file_id"])
                                    except Exception as e:
                                        gagal_c.append(f"{b_.get('nama_file')} ({str(e)[:60]})")
                                if not gagal_c:
                                    set_tautan_publik(ws_dk, bd_["id"], False)
                                muat_dokumen.clear()
                                st.session_state["pesan"] = ("Tautan unduh dicabut." if not gagal_c
                                                             else "Sebagian tautan belum bisa dicabut: " + "; ".join(gagal_c))
                                st.rerun()
                        if pengguna["peran"] == "admin":
                            for i_b, b_ in enumerate(daftar_berkas(bd_), 1):
                                if b_.get("drive_url"):
                                    st.link_button("Buka di Google Drive" if len(daftar_berkas(bd_)) == 1
                                                   else f"Buka file {i_b} di Google Drive", b_["drive_url"])
                        if bisa_edit:
                            with st.expander("Ubah data dokumen"):
                                panel_ubah_dokumen(bd_, sesi, ws_dk, nama_opsi, unik_c)
                        if hak["hapus_semua"] or (hak["hapus_sendiri"] and bd_["diunggah_oleh"] == pengguna["username"]):
                            with st.expander("Hapus dokumen"):
                                panel_hapus_dokumen(bd_, sesi, ws_dk)

                if pengguna["peran"] == "admin":
                    with st.expander("Pengaturan dan tes koneksi (admin)"):
                        st.markdown(f"- Folder utama Drive (`drive_folder_id`): {'terisi' if _rahasia('drive_folder_id') else 'BELUM diisi'}\n"
                                    f"- Akses pribadi (OAuth): {'dipakai' if _rahasia('drive_refresh_token') else 'tidak dipakai (memakai service account / Shared Drive)'}\n"
                                    f"- Pembaca dokumen (`pembaca`): {(_rahasia('pembaca') or 'otomatis')} "
                                    "(otomatis = Claude bila ada, jika tidak pembacaan lokal; lokal = tanpa AI)\n"
                                    f"- Kunci Claude (`anthropic_api_key`): {'terisi' if _rahasia('anthropic_api_key') else 'belum diisi'}\n"
                                    f"- OCR lokal (Tesseract) untuk foto/scan: {'terpasang' if shutil.which('tesseract') else 'BELUM terpasang (butuh packages.txt)'}")
                        if st.button("Tes koneksi Google Drive", key="dok_tes"):
                            try:
                                nama_akar = drive_io.cek_folder(sesi_drive(), drive_io.id_folder(_rahasia("drive_folder_id")))
                                st.success(f"Terhubung. Folder utama: {nama_akar}")
                            except Exception as e:
                                st.error(str(e))


# Menu Wawasan (khusus admin): data pasar eksternal + info internal. Ditaruh di akhir agar siapkan_ai() sudah terdefinisi.
tab_wawasan = _tab_menu.get("Wawasan")
if tab_wawasan is not None:
    with tab_wawasan:
        import wawasan
        _mode_w, _ai_w, _model_w = siapkan_ai()
        wawasan.tampil(pengguna, _ai_w, _model_w)


# Menu Konten (khusus admin): tautan ke dashboard konten media sosial (data disimpan di dashboard itu).
tab_konten = _tab_menu.get("Konten")
if tab_konten is not None:
    with tab_konten:
        import konten_ui
        konten_ui.tampil()


# Menu Asisten (khusus admin): chatbot yang menjawab dari seluruh data di database.
tab_asisten = _tab_menu.get("Asisten")
if tab_asisten is not None:
    with tab_asisten:
        import chatbot
        _mode_b, _ai_b, _model_b = siapkan_ai()
        chatbot.tampil(pengguna, _ai_b, _model_b)
