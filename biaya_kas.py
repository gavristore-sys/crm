"""Data biaya kas unit Cilacap (Lampiran Kas dari sistem akuntansi): tampung semua baris, kategorikan, kaitkan ke nopol.
Dasar untuk laporan biaya per mobil / per kg / per rit / per km. Tanpa Streamlit di bagian parser agar mudah diuji."""
import datetime
import json
import os
import re

KOLOM = ["id", "tgl", "bukti", "akun", "keterangan", "jumlah", "kategori", "no_pol", "sumber"]
KATEGORI = ["Kas jalan", "Tol", "Retribusi & pass pelabuhan", "Ban", "Sparepart", "Servis & jasa", "Perizinan",
            "Bongkar kapal", "Operasional lain", "Umum"]
_RX_BARIS = re.compile(r"^(\d+) (.+?) (\S+/JTI\S+) (\d\d-\d\d-\d{4}) (.*)$")
_RX_JML = re.compile(r"^(.*?)\s*([\d]{1,3}(?:,\d{3})*)$")
_RX_AKUN = re.compile(r"^(\d+)\s+(.+?)\s*\(\s*(\d{7})\s*\)\s*$")
_RX_POL = re.compile(r"\b([bdeghk])\s?-?\s?(\d{3,4})\s?-?\s?([a-z]{2,3})\b", re.I)


def norm_pol(s):
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


def cari_nopol(ket):
    m = _RX_POL.search(str(ket))
    return f"{m[1].upper()} {m[2]} {m[3].upper()}" if m else ""


def kategori(akun_kode, ket):
    k = str(ket).lower()
    if akun_kode == "5115005":
        return "Bongkar kapal"
    if re.search(r"\btol\b", k):
        return "Tol"
    if akun_kode == "5115002":
        if re.search(r"kas jal", k):
            return "Kas jalan"
        if re.search(r"retribusi|iuran|pass pelabuhan|keamanan", k):
            return "Retribusi & pass pelabuhan"
        return "Operasional lain"
    if akun_kode in ("5115003", "6221003"):
        if re.search(r"pajak|stnk|\bkir\b|keur|\bibm\b|sipa|izin|perpanjang", k):
            return "Perizinan"
        if re.search(r"\bban\b|vulkanisir|slendang|spooring|balancing|bongkar pasang ban|gantungan ban", k):
            return "Ban"
        if re.search(r"jasa|service|servis|las\b|pengelasan|cuci|tune up|storing|biaya ganti|biaya perbaikan|perbaikan", k):
            return "Servis & jasa"
        return "Sparepart"
    return "Umum"


def parse_kas(teks):
    """teks: seluruh teks PDF Lampiran Kas. Mengembalikan (baris, cek): baris = list dict KOLOM tanpa id;
    cek = {akun: (jumlah_dibaca, total_di_pdf)} untuk memastikan tidak ada baris terlewat."""
    baris, akun, kode, cur = [], "", "", None
    total_pdf, jumlah = {}, {}

    def tutup():
        nonlocal cur
        if cur is not None and cur.get("jumlah") is not None:
            baris.append(cur)
            jumlah[cur["kode"]] = jumlah.get(cur["kode"], 0) + cur["jumlah"]
        cur = None

    for l in str(teks).replace("\r", "").split("\n"):
        l = l.strip()
        if not l or l.startswith(("No Seksi", "Lampiran Kas", "PT JAYA", "PERIODE", "Tanggal :", "Jam :")) or l.startswith("====="):
            continue
        m = _RX_AKUN.match(l)
        if m and not _RX_BARIS.match(l):
            tutup()
            akun, kode = m[2].strip(), m[3]
            continue
        if l.startswith("Total "):
            tutup()
            total_pdf[kode] = int(re.sub(r"\D", "", l[6:]) or 0)
            continue
        m = _RX_BARIS.match(l)
        if m:
            tutup()
            sisa = m[5]
            mj = _RX_JML.match(sisa)
            ket, jml = (mj[1].strip(), int(mj[2].replace(",", ""))) if mj and "," in mj[2] or (mj and mj[2].isdigit() and len(mj[2]) <= 3 and mj[1]) else (sisa.strip(), None)
            d, b, t = m[4][:2], m[4][3:5], m[4][6:]
            cur = {"tgl": f"{t}-{b}-{d}", "bukti": m[3], "akun": akun, "kode": kode, "keterangan": ket, "jumlah": jml}
            continue
        if cur is not None:   # baris lanjutan (keterangan terpotong ke baris berikutnya) atau jumlah di baris sendiri
            if re.fullmatch(r"\d{1,3}(?:,\d{3})*", l):
                if cur.get("jumlah") is None:
                    cur["jumlah"] = int(l.replace(",", ""))   # jumlah jatuh di baris sendiri; selain itu ini subtotal seksi, abaikan
            else:
                cur["keterangan"] = (cur["keterangan"] + " " + l).strip()
    tutup()
    for r in baris:
        r["kategori"] = kategori(r["kode"], r["keterangan"])
        r["no_pol"] = cari_nopol(r["keterangan"])
    nama = {}
    for r in baris:
        nama[r["kode"]] = r["akun"]
    cek = {f"{nama.get(k, k)} ({k})": (jumlah.get(k, 0), t) for k, t in total_pdf.items()}
    for r in baris:
        r.pop("kode", None)
    return baris, cek


def teks_pdf(data):
    import io
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)


def _kunci(r):
    return (str(r["tgl"]), str(r["bukti"]), str(r["keterangan"]).strip().lower(), int(float(r["jumlah"] or 0)))


def gabung(lama, baru, sumber=""):
    """Tambahkan baris baru yang belum ada (kunci: tanggal, bukti, keterangan, jumlah; baris kembar sah dihitung per urutan).
    Mengembalikan (daftar_gabungan, jumlah_ditambah)."""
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
    hasil.sort(key=lambda r: (str(r["tgl"]), str(r["bukti"])))
    for i, r in enumerate(hasil, 1):
        r["id"] = str(i)
    return hasil, n


def data_awal():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "biaya_kas_awal.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# ---------- penyimpanan ----------
def ws_biaya(sh):
    from kalkulasi import _ws
    return _ws(sh, "BiayaKas", KOLOM, 2000)


def baca(sh):
    baris = ws_biaya(sh).get_all_records(numericise_ignore=["all"])
    out = []
    for r in baris:
        d = {k: ("" if r.get(k) is None else str(r.get(k))).strip() for k in KOLOM}
        if d["tgl"]:
            out.append(d)
    return out


def simpan(sh, baris):
    import kalkulasi_db as db
    db.simpan_tabel(ws_biaya(sh), KOLOM, baris)


def _rp(v):
    return f"{int(round(v)):,}".replace(",", ".")


def _angka(v):
    try:
        return int(float(str(v).replace(".", "").replace(",", ".") or 0))
    except ValueError:
        return 0


def panel_biaya(sh, admin=False):
    import pandas as pd
    import streamlit as st
    import kendaraan as KD
    baris = baca(sh)
    if not baris:
        st.info("Data biaya masih kosong.")
        if admin:
            if st.button("Isi data awal (Lampiran Kas 1 Jan - 7 Nov 2026, 1.150 baris)", key="biaya_awal"):
                simpan(sh, gabung([], data_awal(), "Lampiran Kas 01-01-2026 s/d 07-11-2026")[0])
                st.rerun()
            _unggah(sh, [])
        return
    pol_ada = {norm_pol(r["no_pol"]) for r in KD.baca(sh)}
    df = pd.DataFrame(baris)
    df["jumlah"] = df["jumlah"].map(_angka)
    df["bulan"] = df["tgl"].str[:7]
    df["armada"] = df["no_pol"].map(lambda p: "-" if not p else ("Data kendaraan" if norm_pol(p) in pol_ada else "Di luar data kendaraan"))
    f1, f2, f3 = st.columns(3)
    bln = f1.multiselect("Bulan", sorted(df["bulan"].unique()), key="biaya_bln")
    kat = f2.multiselect("Kategori", sorted(df["kategori"].unique()), key="biaya_kat")
    pol = f3.multiselect("Nopol", sorted(p for p in df["no_pol"].unique() if p), key="biaya_pol")
    g1, g2 = st.columns([1, 2])
    arm = g1.selectbox("Armada", ["Semua", "Data kendaraan", "Di luar data kendaraan", "Tanpa nopol"], key="biaya_arm")
    cari = g2.text_input("Cari keterangan atau nomor bukti", key="biaya_cari")
    d = df
    if bln:
        d = d[d["bulan"].isin(bln)]
    if kat:
        d = d[d["kategori"].isin(kat)]
    if pol:
        d = d[d["no_pol"].isin(pol)]
    if arm == "Tanpa nopol":
        d = d[d["no_pol"] == ""]
    elif arm != "Semua":
        d = d[d["armada"] == arm]
    if cari:
        d = d[d["keterangan"].str.contains(cari, case=False, regex=False) | d["bukti"].str.contains(cari, case=False, regex=False)]
    luar = d[d["armada"] == "Di luar data kendaraan"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Total biaya", "Rp " + _rp(d["jumlah"].sum()))
    c2.metric("Jumlah baris", f"{len(d):,}".replace(",", "."))
    c3.metric("Di luar data kendaraan", "Rp " + _rp(luar["jumlah"].sum()))
    if len(luar):
        st.caption("Biaya di luar data kendaraan: " + ", ".join(f"{p} (Rp {_rp(v)})" for p, v in
                   luar.groupby("no_pol")["jumlah"].sum().sort_values(ascending=False).head(8).items())
                   + (" dan lainnya." if luar["no_pol"].nunique() > 8 else ".")
                   + " Nopol ini tidak ada di tabel Kendaraan, jadi tidak ikut hitungan per mobil.")
    if len(d):
        pv = d.pivot_table(index="kategori", columns="bulan", values="jumlah", aggfunc="sum", fill_value=0, margins=True, margins_name="Total")
        st.dataframe(pv.map(_rp) if hasattr(pv, "map") else pv.applymap(_rp), use_container_width=True)
    tampil = d[["tgl", "bukti", "kategori", "no_pol", "armada", "keterangan", "jumlah", "akun"]].rename(columns={
        "tgl": "Tanggal", "bukti": "No. bukti", "kategori": "Kategori", "no_pol": "Nopol", "armada": "Armada",
        "keterangan": "Keterangan", "jumlah": "Jumlah (Rp)", "akun": "Akun"})
    st.dataframe(tampil, use_container_width=True, hide_index=True, height=420)
    if not admin:
        return
    _unggah(sh, baris)
    with st.expander("Ubah kategori / nopol / keterangan (admin)"):
        st.caption("Mengubah seluruh data biaya. Kategori dan nopol bisa dikoreksi di sini; baris bisa dihapus atau ditambah.")
        ed = st.data_editor(pd.DataFrame(baris)[KOLOM[1:]], num_rows="dynamic", use_container_width=True, hide_index=True, key="biaya_editor",
                            column_config={"kategori": st.column_config.SelectboxColumn("kategori", options=KATEGORI)})
        if st.button("Simpan perubahan data biaya", type="primary", key="biaya_simpan"):
            baru = []
            for rr in ed.to_dict("records"):
                x = {k: ("" if rr.get(k) is None or str(rr.get(k)) == "nan" else str(rr.get(k)).strip()) for k in KOLOM[1:]}
                if not x["tgl"]:
                    continue
                x["jumlah"] = str(_angka(x["jumlah"]))
                baru.append(x)
            baru.sort(key=lambda r: (r["tgl"], r["bukti"]))
            for i, r in enumerate(baru, 1):
                r["id"] = str(i)
            simpan(sh, baru)
            st.success(f"Tersimpan: {len(baru)} baris.")
            st.rerun()


def _unggah(sh, lama):
    import streamlit as st
    with st.expander("Unggah Lampiran Kas (PDF) bulan berikutnya"):
        f = st.file_uploader("Lampiran Kas dari sistem (PDF)", type=["pdf"], key="biaya_pdf")
        if f is None:
            st.caption("Baris yang sudah ada (tanggal, bukti, keterangan, jumlah sama) dilewati, jadi aman mengunggah periode yang tumpang tindih.")
            return
        try:
            baris, cek = parse_kas(teks_pdf(f.getvalue()))
        except Exception as e:   # noqa: BLE001
            st.error(f"PDF tidak bisa dibaca: {e}")
            return
        salah = {a: v for a, v in cek.items() if v[0] != v[1]}
        gab, n = gabung(lama, baris, f.name)
        st.write(f"Terbaca {len(baris)} baris; {n} baris baru, {len(baris) - n} sudah ada.")
        if salah:
            st.warning("Jumlah hasil bacaan berbeda dengan total di PDF untuk: " + "; ".join(
                f"{a} (terbaca {_rp(v[0])}, PDF {_rp(v[1])})" for a, v in salah.items()) + ". Periksa sebelum menyimpan.")
        else:
            st.success("Semua total per akun cocok dengan total di PDF.")
        if n and st.button(f"Simpan {n} baris baru", type="primary", key="biaya_pdf_simpan"):
            simpan(sh, gab)
            st.rerun()
