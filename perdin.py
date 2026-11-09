"""Surat Tugas Perjalanan Dinas Dalam Negeri: simpan di tab 'PerjalananDinas' (Sheet/PgSheet) dan cetak PDF (format FORM_PERDIN.xlsx)."""
import io
import json
from datetime import date, datetime, timedelta, timezone

from sheets_io import pastikan_kolom

WIB = timezone(timedelta(hours=7))
KOLOM = ["id", "nama", "kota", "tgl_berangkat", "tgl_kembali", "keperluan", "total", "dibuat_oleh", "dibuat_pada", "isi"]
TRANSPORT = ["Transport rumah ke bandara/stasiun/terminal/pelabuhan (PP)", "Transport ke kota tujuan (PP)",
             "Transport bandara/stasiun/terminal ke hotel/pelabuhan (PP)"]
LAIN = ["Telephone, Fax, Pos", "Entertainment", "Suami / Istri", "Cadangan", "Lain-lain"]
GOLONGAN_BAWAAN = ""


def _n(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if v != v else v


def rp(x):
    return f"{round(float(x or 0)):,}".replace(",", ".")


def tgl_id(s):
    try:
        return date.fromisoformat(str(s)[:10]).strftime("%d-%m-%Y")
    except ValueError:
        return "-"


def ws_perdin(sh):
    try:
        ws = sh.worksheet("PerjalananDinas")
    except Exception:   # noqa: BLE001  (WorksheetNotFound pada gspread / PgSheet)
        ws = sh.add_worksheet("PerjalananDinas", rows=500, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return [r for r in ws.get_all_records(numericise_ignore=["all"]) if str(r.get("id", "")).strip()]


def lama(tgl_a, tgl_b):
    hari = max((tgl_b - tgl_a).days + 1, 1)
    return hari, hari - 1


def hitung(d):
    """d: dict isi surat -> baris komponen (label, rencana, realisasi) dan jumlah per bagian, untuk rencana (r) dan realisasi (b)."""
    hari, malam = d["hari"], d["malam"]
    def pasang(qty, tarif):
        return qty * tarif
    trans = [(TRANSPORT[i], d["rencana"]["transport"][i], d["realisasi"]["transport"][i]) for i in range(3)]
    akom = [(f"Hotel : {malam} Mlm X Rp {rp(d['tarif_hotel'])}/Mlm", pasang(malam, d["tarif_hotel"]) if d["isi_rencana"] else 0, pasang(malam, d["tarif_hotel"])),
            ("Transport Lokal", d["rencana"]["lokal"], d["realisasi"]["lokal"])]
    lain = [(LAIN[i] if i < 4 else d["label_lain"] or LAIN[4], d["rencana"]["lain"][i], d["realisasi"]["lain"][i]) for i in range(5)]
    makan = [(f"Uang Makan : {hari} Hari X Rp {rp(d['tarif_makan'])} / Hari", pasang(hari, d["tarif_makan"]) if d["isi_rencana"] else 0, pasang(hari, d["tarif_makan"])),
             (f"Uang Saku : {hari} Hari X Rp {rp(d['tarif_saku'])} / Hari", pasang(hari, d["tarif_saku"]) if d["isi_rencana"] else 0, pasang(hari, d["tarif_saku"]))]
    s = lambda rows, k: sum(float(r[k] or 0) for r in rows)
    jml = {"transport": (s(trans, 1), s(trans, 2)), "akom": (s(akom, 1), s(akom, 2)), "lain": (s(lain, 1), s(lain, 2)), "makan": (s(makan, 1), s(makan, 2))}
    sub = (jml["transport"][0] + jml["akom"][0] + jml["lain"][0], jml["transport"][1] + jml["akom"][1] + jml["lain"][1])
    grand = (sub[0] + jml["makan"][0], sub[1] + jml["makan"][1])
    return {"trans": trans, "akom": akom, "lain": lain, "makan": makan, "jml": jml, "sub": sub, "grand": grand}


def simpan(ws, d, oleh):
    h = ws.row_values(1)
    ids = ws.col_values(h.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {"id": nomor, "nama": d["nama"], "kota": d["kota"], "tgl_berangkat": d["tgl_berangkat"], "tgl_kembali": d["tgl_kembali"],
           "keperluan": d["keperluan"], "total": hitung(d)["grand"][1], "dibuat_oleh": oleh,
           "dibuat_pada": datetime.now(WIB).isoformat(timespec="seconds"), "isi": json.dumps(d, ensure_ascii=False)}
    ws.append_row([rec.get(k, "") for k in h], value_input_option="RAW")
    return nomor


TRANSPORT_CETAK = [["Transport Rumah ke Bandara /Stasiun KA /", "terminal bis / pelabuhan (PP)"], ["Transport ke kota tujuan (PP)"],
                   ["Transport Bandara / Stasiun KA / terminal bis", "ke hotel / pelabuhan (PP)"]]


def _gambar(d, S):
    """Gambar surat dengan skala huruf dan jarak S; kembalikan (pdf, posisi y paling bawah)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    h = hitung(d)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    L, R = 14 * mm, W - 14 * mm
    y = H - 12 * mm
    B, N = "Times-Bold", "Times-Roman"
    c.setTitle("Surat Tugas Perjalanan Dinas")
    c.setFont(B, 10.5 * S); c.drawString(L, y, "PT JAYA TRADE INDONESIA"); y -= 4.2 * mm * S
    c.setFont(B, 7 * S); c.drawString(L, y, "DAN PERUSAHAAN ANAK"); y -= 8 * mm * S
    c.setFont(B, 11 * S); c.drawCentredString(W / 2, y, "SURAT TUGAS"); y -= 5.2 * mm * S
    c.drawCentredString(W / 2, y, "PERJALANAN DINAS DALAM NEGERI"); y -= 6 * mm * S
    XI = L + 52 * mm
    PH = 4.9 * mm * S
    FI = 10.5 * S

    def baris(label, isi, tebal=True, extra=None, geser=0):
        nonlocal y
        c.setFont(B if tebal else N, FI); c.drawString(L, y, label)
        c.setFont(N, FI); c.drawString(XI - 3 * mm, y, ":"); c.drawString(XI + geser, y, str(isi))
        if extra:
            c.drawString(L + 128 * mm, y, "Golongan :"); c.setFont(B, FI); c.drawString(L + 146 * mm, y, extra)
        y -= PH
    hari, malam = d["hari"], d["malam"]
    baris("1. Nama", d["nama"].upper())
    baris("2. Jabatan", d["jabatan"].upper(), extra=d["golongan"].upper() if d.get("golongan") else None)
    baris("3. Seksi / Unit", d["unit"].upper())
    baris("4. Kota Tujuan", d["kota"].upper())
    baris("Kota", f"{tgl_id(d['tgl_berangkat'])}            S/d          {tgl_id(d['tgl_kembali'])}", tebal=False)
    baris("5. Tanggal Berangkat", tgl_id(d["tgl_berangkat"]))
    baris("6. Tanggal Kembali", tgl_id(d["tgl_kembali"]))
    baris("7. Lama Perjalanan", f"{hari}")
    c.setFont(N, FI); c.drawString(XI + 28 * mm, y + PH, "Hari"); c.drawString(XI + 41 * mm, y + PH, f"{malam}"); c.drawString(XI + 50 * mm, y + PH, "Malam")
    baris("8. Keperluan", d["keperluan"])
    baris("", "", tebal=False)
    baris("9. Transportasi", d["transportasi"].upper(), geser=4 * mm)
    baris("10. Biaya ini menjadi beban", d["beban"])
    c.setFont(B, FI); c.drawString(L, y, "11. Keterangan Tambahan")
    if d.get("keterangan"):
        c.setFont(N, FI); c.drawString(XI - 3 * mm, y, ": " + d["keterangan"])
    y -= 3 * mm * S
    x1 = L + 86 * mm
    x2 = x1 + 38 * mm
    top = y
    c.setFont(B, 9.6 * S); c.drawString(L + 1.2 * mm, y - 4.6 * mm * S, "12. KOMPONEN BIAYA PERJALANAN DINAS")
    c.drawCentredString((x1 + x2) / 2, y - 4.4 * mm * S, "RENCANA")
    c.setFont(B, 8.6 * S); c.drawCentredString((x2 + R) / 2, y - 4.4 * mm * S, "REALISASI PERJALANAN DINAS")
    c.setFont(N, 7 * S); c.drawCentredString((x1 + x2) / 2, y - 8.6 * mm * S, "Dari Tgl   -  -     S/d   -  -")
    c.setFont(B, 7 * S); c.drawCentredString((x2 + R) / 2, y - 8.6 * mm * S, f"Dari Tgl {tgl_id(d['tgl_berangkat'])} S/d {tgl_id(d['tgl_kembali'])}")
    y -= 9.6 * mm * S
    c.line(L, y, R, y)
    P2 = 4.7 * mm * S
    FT = 9.2 * S

    def judul(t):
        nonlocal y
        y -= P2; c.setFont(B, 9.6 * S); c.drawString(L + 1.2 * mm, y, t)

    def nilai(a, b, tebal=False):
        c.setFont(B if tebal else N, FT + 1.2 * S)
        for x0, x1_, v in ((x1, x2, a), (x2, R, b)):
            c.drawString(x0 + 7 * mm, y, "Rp."); c.drawRightString(x1_ - 2 * mm, y, rp(v))

    def item(label, a, b, awal=""):
        nonlocal y
        baris_ = label if isinstance(label, list) else [label]
        y -= P2
        c.setFont(N, FT)
        c.drawString(L + 1.2 * mm, y, (awal + "  " if awal else "") + baris_[0])
        nilai(a, b)
        for ekor in baris_[1:]:
            y -= P2 * 0.92
            c.setFont(N, FT); c.drawString(L + 6 * mm, y, ekor)

    def jumlah(a, b, label="JUMLAH", x=None):
        nonlocal y
        y -= P2 + 0.6 * mm * S
        c.setFont(B, 9.6 * S); c.drawString(x or L + 50 * mm, y, label)
        nilai(a, b, True)
    judul("Transport")
    for i, (lb, a, b) in enumerate(h["trans"]):
        item(TRANSPORT_CETAK[i], a, b, "abc"[i] + ".")
    jumlah(*h["jml"]["transport"])
    y -= 1.6 * mm * S; judul("Akomodasi")
    for i, (lb, a, b) in enumerate(h["akom"]):
        item(lb, a, b, "ab"[i] + ".")
    jumlah(*h["jml"]["akom"])
    y -= 1.6 * mm * S; judul("Lain-lain")
    for lb, a, b in h["lain"]:
        item(lb, a, b, "-")
    jumlah(*h["jml"]["lain"])
    y -= 1.8 * mm * S
    jumlah(*h["sub"], "SUB. TOTAL", L + 1.2 * mm)
    y -= 2 * mm * S; judul("Uang Makan dan Uang Saku")
    for i, (lb, a, b) in enumerate(h["makan"]):
        item(lb, a, b, "ab"[i] + ".")
    jumlah(*h["jml"]["makan"], "SUB. TOTAL", L + 42 * mm)
    y -= 2 * mm * S
    jumlah(*h["grand"], "GRAND.  TOTAL", L + 38 * mm)
    yg = y
    y -= 2.4 * mm * S
    ttd = [("Tempat / Tanggal,", d.get("tempat_tanggal", "")), ("Penerima Tugas,", d["nama"]), ("Pemberi Tugas,", d.get("pemberi", "")),
           ("Mengetahui Bagian Umum,", d.get("mengetahui", ""))]
    TH = 13 * mm * S
    bawah = y - TH * len(ttd)
    c.line(L, y, R, y)
    c.setLineWidth(0.9); c.rect(L, bawah, R - L, top - bawah); c.setLineWidth(0.5)
    c.line(x1, top, x1, bawah); c.line(x2, top, x2, bawah)
    # grand total diberi kotak tebal seperti di form Excel
    c.setLineWidth(1.1); c.rect(x1, yg - 1.5 * mm, R - x1, 5.6 * mm, stroke=1, fill=0); c.setLineWidth(0.5)
    ty = y
    for lb, nm in ttd:
        ty -= TH
        c.line(L, ty, R, ty)
        c.setFont(N, FI + 0.4); c.drawString(L + 6 * mm, ty + TH - 5 * mm * S, lb)
        if nm and lb.startswith("Tempat"):
            c.setFont(N, 10.8 * S)
            c.drawCentredString((x1 + x2) / 2, ty + TH - 5 * mm * S, nm)
            c.drawCentredString((x2 + R) / 2, ty + TH - 5 * mm * S, nm)
        elif nm and lb.startswith("Penerima"):
            c.setFont(B, 9 * S)
            c.drawCentredString((x1 + x2) / 2, ty + 2.4 * mm, nm.upper())
            c.drawCentredString((x2 + R) / 2, ty + 2.4 * mm, nm.upper())
        elif nm:
            c.setFont(B, 9 * S); c.drawString(L + 6 * mm, ty + 2.4 * mm, nm.upper())
    c.save()
    return buf.getvalue(), bawah


def pdf(d, logo=None):
    """Huruf dan jarak diperbesar semaksimal mungkin selama surat tetap satu halaman A4."""
    for S in [1.1 - 0.02 * i for i in range(16)]:
        data, bawah = _gambar(d, S)
        if bawah >= 12 * 2.8346:   # sisa tepi bawah >= 12 mm
            return data
    return data


def _data(st, ws):
    data = baca(ws)
    if not data:
        st.info("Belum ada surat tugas yang disimpan.")
        return
    cari = st.text_input("Cari nama atau kota tujuan", key="pd_cari")
    data = [r for r in reversed(data) if not cari or cari.lower() in (str(r["nama"]) + " " + str(r["kota"])).lower()]
    st.dataframe([{"No": r["id"], "Nama": r["nama"], "Kota tujuan": r["kota"], "Berangkat": tgl_id(r["tgl_berangkat"]), "Kembali": tgl_id(r["tgl_kembali"]),
                   "Keperluan": r["keperluan"], "Total realisasi (Rp)": float(r["total"] or 0), "Dibuat oleh": r["dibuat_oleh"]} for r in data],
                 hide_index=True, width="stretch", column_config={"Total realisasi (Rp)": st.column_config.NumberColumn(format="localized")})
    pilih = st.selectbox("Pilih surat tugas", [r["id"] for r in data],
                         format_func=lambda i: next(f"{r['id']} · {r['nama']} · {r['kota']} · {tgl_id(r['tgl_berangkat'])}" for r in data if r["id"] == i), key="pd_pilih")
    rec = next(r for r in data if r["id"] == pilih)
    d = json.loads(rec["isi"])
    b1, b2 = st.columns(2)
    b1.download_button("Cetak surat tugas (PDF)", pdf(d), f"Surat_Tugas_{str(rec['nama']).replace(' ', '_')}_{rec['tgl_berangkat']}.pdf", "application/pdf", key="pd_unduh_lama")

    def _pakai():
        st.session_state["pd_isi"] = d
        st.session_state["pesan"] = "Surat dimuat ke form. Buka tab Input surat tugas untuk mengubahnya."
    b2.button("Pakai ulang di form input", on_click=_pakai, key="pd_pakai")
    return


def _input(st, ws, pengguna, hari_ini):
    p = st.session_state.get("pd_isi") or {}
    # pilihan dari surat tugas yang pernah disimpan (terbaru dulu); bisa juga mengetik isian baru
    _riwayat = []
    for r_ in reversed(baca(ws)):
        try:
            _riwayat.append(json.loads(r_["isi"]))
        except (ValueError, TypeError):
            pass

    def opsi(kunci_, *tambahan):
        out = []
        for x in [p.get(kunci_, "")] + [d_.get(kunci_, "") for d_ in _riwayat] + list(tambahan):
            x = str(x or "").strip()
            if x and x not in out:
                out.append(x)
        return out

    def pilih(label, kunci_, key_, bawaan="", wadah=None):
        daftar = opsi(kunci_, bawaan)
        awal = str(p.get(kunci_, "") or bawaan)
        return ((wadah or st).selectbox(label, daftar, index=daftar.index(awal) if awal in daftar else None, accept_new_options=True, key=key_,
                             placeholder="Pilih dari data sebelumnya atau ketik baru") or "")

    g = lambda k, v="": p.get(k, v)
    kunci = st.session_state.setdefault("pd_ver", 0)
    k = lambda n: f"pd_{n}_{kunci}"
    if p:
        st.info("Form terisi dari surat tugas sebelumnya. Ubah tanggal dan biayanya.")
    c1, c2 = st.columns(2)
    nama = pilih("Nama", "nama", k("nama"), wadah=c1)
    jabatan = pilih("Jabatan", "jabatan", k("jabatan"), wadah=c2)
    c1, c2, c3 = st.columns(3)
    golongan = pilih("Golongan", "golongan", k("gol"), wadah=c1)
    unit = pilih("Seksi / Unit", "unit", k("unit"), "Aspal Curah", wadah=c2)
    kota = pilih("Kota tujuan", "kota", k("kota"), wadah=c3)
    c1, c2, c3 = st.columns(3)
    def _d(x, dflt):
        try:
            return date.fromisoformat(str(x)[:10])
        except ValueError:
            return dflt
    tb = c1.date_input("Tanggal berangkat", _d(g("tgl_berangkat"), hari_ini), key=k("tb"))
    tk = c2.date_input("Tanggal kembali", _d(g("tgl_kembali"), hari_ini), key=k("tk"))
    hari, malam = lama(tb, tk)
    c3.metric("Lama perjalanan", f"{hari} hari {malam} malam")
    if tk < tb:
        st.error("Tanggal kembali tidak boleh sebelum tanggal berangkat.")
    keperluan = pilih("Keperluan", "keperluan", k("kep"))
    c1, c2 = st.columns(2)
    transportasi = pilih("Transportasi", "transportasi", k("trp"), "Mobil", wadah=c1)
    beban = pilih("Biaya ini menjadi beban", "beban", k("beban"), "PT JAYA TRADE INDONESIA", wadah=c2)
    keterangan = pilih("Keterangan tambahan (opsional)", "keterangan", k("ket"))
    st.markdown("**Komponen biaya perjalanan dinas**")
    isi_rencana = st.checkbox("Isi juga kolom Rencana", bool(g("isi_rencana", False)), key=k("rcn"),
                              help="Bila tidak dicentang, kolom Rencana di surat tertulis 0 (kolom Realisasi tetap terisi).")
    kolom = ["Komponen", "Rencana (Rp)", "Realisasi (Rp)"]
    rn, rl = g("rencana", {}), g("realisasi", {})
    def ambil(dct, kunci_, i=None):
        x = dct.get(kunci_, 0)
        try:
            return float(x[i] if i is not None else x)
        except (TypeError, ValueError, IndexError):
            return 0.0
    baris = [(TRANSPORT[i], ambil(rn, "transport", i), ambil(rl, "transport", i)) for i in range(3)] + [("Transport lokal", ambil(rn, "lokal"), ambil(rl, "lokal"))] \
        + [(LAIN[i], ambil(rn, "lain", i), ambil(rl, "lain", i)) for i in range(5)]
    ed = st.data_editor([{kolom[0]: a, kolom[1]: b, kolom[2]: c} for a, b, c in baris], hide_index=True, width="stretch", disabled=[kolom[0]],
                        column_config={kolom[1]: st.column_config.NumberColumn(min_value=0, step=1000, format="localized"),
                                       kolom[2]: st.column_config.NumberColumn(min_value=0, step=1000, format="localized")}, key=k("ed"))
    label_lain = pilih("Nama biaya 'Lain-lain' (mis. Cuci Mobil)", "label_lain", k("ll"))
    c1, c2, c3 = st.columns(3)
    tarif_hotel = c1.number_input(f"Hotel per malam (Rp) × {malam} malam", min_value=0, value=int(g("tarif_hotel", 0)), step=1000, key=k("th"))
    tarif_makan = c2.number_input(f"Uang makan per hari (Rp) × {hari} hari", min_value=0, value=int(g("tarif_makan", 200000)), step=1000, key=k("tm"))
    tarif_saku = c3.number_input(f"Uang saku per hari (Rp) × {hari} hari", min_value=0, value=int(g("tarif_saku", 200000)), step=1000, key=k("ts"))
    st.markdown("**Penandatangan**")
    c1, c2, c3 = st.columns(3)
    tempat_tanggal = c1.text_input("Tempat / tanggal", g("tempat_tanggal", f"Cilacap, {hari_ini.strftime('%d-%m-%Y')}"), key=k("tt"))
    pemberi = pilih("Pemberi tugas (nama, opsional)", "pemberi", k("pt"), wadah=c2)
    mengetahui = pilih("Mengetahui Bagian Umum (nama, opsional)", "mengetahui", k("mu"), wadah=c3)
    rows = ed if isinstance(ed, list) else ed.to_dict("records")
    d = {"nama": nama.strip(), "jabatan": jabatan.strip(), "golongan": golongan.strip(), "unit": unit.strip(), "kota": kota.strip(),
         "tgl_berangkat": tb.isoformat(), "tgl_kembali": tk.isoformat(), "hari": hari, "malam": malam, "keperluan": keperluan.strip(),
         "transportasi": transportasi.strip(), "beban": beban.strip(), "keterangan": keterangan.strip(), "tarif_hotel": tarif_hotel,
         "tarif_makan": tarif_makan, "tarif_saku": tarif_saku, "isi_rencana": isi_rencana, "label_lain": label_lain.strip(),
         "rencana": {"transport": [_n(r[kolom[1]]) if isi_rencana else 0 for r in rows[:3]], "lokal": _n(rows[3][kolom[1]]) if isi_rencana else 0,
                     "lain": [_n(r[kolom[1]]) if isi_rencana else 0 for r in rows[4:9]]},
         "realisasi": {"transport": [_n(r[kolom[2]]) for r in rows[:3]], "lokal": _n(rows[3][kolom[2]]), "lain": [_n(r[kolom[2]]) for r in rows[4:9]]},
         "tempat_tanggal": tempat_tanggal.strip(), "pemberi": pemberi.strip(), "mengetahui": mengetahui.strip()}
    h = hitung(d)
    m1, m2 = st.columns(2)
    m1.metric("Sub total (realisasi)", "Rp " + rp(h["sub"][1]))
    m2.metric("Grand total (realisasi)", "Rp " + rp(h["grand"][1]))
    if tk < tb or not (d["nama"] and d["kota"] and d["keperluan"]):
        st.caption("Isi nama, kota tujuan, dan keperluan untuk mencetak.")
        return
    c1, c2 = st.columns(2)
    nama_berkas = f"Surat_Tugas_{d['nama'].replace(' ', '_')}_{d['tgl_berangkat']}.pdf"
    if c1.download_button("Cetak surat tugas (PDF)", pdf(d), nama_berkas, "application/pdf", key=k("unduh"), type="primary"):
        pass
    if c2.button("Simpan ke data surat tugas", key=k("simpan")):
        no = simpan(ws, d, pengguna["username"])
        st.session_state.pop("pd_isi", None)
        st.session_state["pd_ver"] = kunci + 1
        st.session_state["pesan"] = f"Surat tugas No. {no} tersimpan di Data surat tugas."
        st.rerun()


def tampil(st, sh, pengguna, hari_ini):
    """Antarmuka Streamlit: tab 'Input surat tugas' dan 'Data surat tugas'."""
    ws = ws_perdin(sh) if sh is not None else None
    if ws is None:
        st.info("Surat tugas perjalanan dinas membutuhkan database CRM.")
        return
    t_in, t_data = st.tabs(["Input surat tugas", "Data surat tugas"])
    with t_in:
        _input(st, ws, pengguna, hari_ini)
    with t_data:
        _data(st, ws)
