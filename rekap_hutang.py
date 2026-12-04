"""Rekap Hutang customer: buku besar per customer dengan urutan PO - SJ - kwitansi - pembayaran - info cek - nama paket.
Data otomatis (SJ, kwitansi, pembayaran) dari siklus penagihan; TOP, batas cek, plafon, info cek dan nama paket
diisi manual dan disimpan di tab 'HutangCustomer' dan 'HutangSJ'. Logika hitung tanpa Streamlit agar mudah diuji."""
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import re

import gspread
from sheets_io import pastikan_kolom
from unit import PRODUK_BAWAAN, UNIT_BAWAAN, produk_dari, unit_dari

WIB = timezone(timedelta(hours=7))
KOL_CUS = ["kunci", "customer", "top_hari", "cek_hari", "plafon", "diubah_oleh", "diubah_pada"]
KOL_SJ = ["no_do", "jenis", "no_cek", "tgl_cek", "nilai_cek", "paket", "diubah_oleh", "diubah_pada"]
TOP_BAWAAN, CEK_BAWAAN, KG_TANGKI = 60, 70, 18000
# Kompensasi manual atas permintaan: kelebihan bayar kwitansi kiri dipindahkan ke kwitansi kanan (hanya pasangan ini)
KOMPENSASI_MANUAL = {"KKJC2512036/I": "KKJC2512037/I"}


def _s(x):
    return str(x or "").strip()


def _tgl(x):
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    try:
        return date.fromisoformat(_s(x)[:10])
    except ValueError:
        return None


def _n(x):
    try:
        return float(str(x).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def _ws(sh, nama, kolom, unit=UNIT_BAWAAN, produk=PRODUK_BAWAAN):
    """Tab isian manual sebuah unit dan produk. Di database: satu tabel untuk semua unit (kolom unit dan produk) dan yang
    dikembalikan pandangan khusus unit+produk itu (baris lama tanpa unit dianggap JTC / CURAH). Tanpa database: tab per unit/produk."""
    u, pr = unit_dari(unit), produk_dari(produk)
    kolom = kolom + ["unit", "produk"]
    pg = hasattr(sh, "_tx")
    tab = nama
    if not pg and (u, pr) != (UNIT_BAWAAN, PRODUK_BAWAAN):
        from unit import nama_tab
        tab = nama_tab(nama, u, pr)
    try:
        ws = sh.worksheet(tab)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(tab, rows=500, cols=len(kolom))
        ws.update(range_name="A1", values=[kolom], value_input_option="RAW")
    else:
        pastikan_kolom(ws, kolom)
    if pg:
        from pgsheet import PgWorksheetUnit
        return PgWorksheetUnit(ws.sh, ws.tabel, ws.title, u, pr)
    return ws


def ws_customer(sh, unit=UNIT_BAWAAN, produk=PRODUK_BAWAAN):
    return _ws(sh, "HutangCustomer", KOL_CUS, unit, produk)


def ws_sj(sh, unit=UNIT_BAWAAN, produk=PRODUK_BAWAAN):
    return _ws(sh, "HutangSJ", KOL_SJ, unit, produk)


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def _simpan(ws, kolom, kunci_kol, perubahan, oleh):
    """perubahan: {kunci: {kolom: nilai}}; baris ada -> diperbarui, belum ada -> ditambah."""
    header = list(ws.row_values(1))
    ix = {k: i for i, k in enumerate(header)}
    ada = {str(v).strip(): i + 2 for i, v in enumerate(ws.col_values(ix[kunci_kol] + 1)[1:])}
    waktu = datetime.now(WIB).isoformat(timespec="seconds")
    baru, n = [], 0
    for kunci, isi in perubahan.items():
        isi = {**isi, "diubah_oleh": oleh, "diubah_pada": waktu}
        baris = ada.get(kunci)
        if baris:
            for k, v in isi.items():
                if k in ix:
                    ws.update_cell(baris, ix[k] + 1, "" if v is None else v)
        else:
            rec = {kunci_kol: kunci, **isi}
            baru.append([("" if rec.get(k) is None else rec.get(k, "")) for k in header])
        n += 1
    if baru:
        ws.append_rows(baru, value_input_option="RAW")
    return n


def simpan_customer(ws, perubahan, oleh):
    return _simpan(ws, KOL_CUS, "kunci", perubahan, oleh)


def simpan_sj(ws, perubahan, oleh):
    return _simpan(ws, KOL_SJ, "no_do", perubahan, oleh)


def bangun_rekap(siklus, mhn, kwt, byr, info_sj, top, cek_hari, hari_ini, label_po=None):
    """Baris buku besar untuk satu customer. siklus = hasil bangun_siklus yang sudah disaring ke satu customer.
    Satu baris per (surat jalan, kwitansi); kwitansi yang mencakup beberapa SJ dibagi menurut qty permohonan."""
    kw = {_s(k.get("no_kwt")): k for k in kwt if not _s(k.get("id_batal"))}
    qty = {}
    for m in mhn:
        qty[(_s(m.get("no_spb")), _s(m.get("no_kwt")))] = qty.get((_s(m.get("no_spb")), _s(m.get("no_kwt"))), 0.0) + _n(m.get("qty_keu"))
    ref = {}   # nomor PO = ref_no pada permohonan kwitansi
    for m in mhn:
        r_ = _s(m.get("ref_no"))
        if r_:
            ref.setdefault((_s(m.get("no_spb")), _s(m.get("no_kwt"))), r_)
            ref.setdefault(_s(m.get("no_spb")), r_)
    per_kwt = {}
    for (no_do, nk), q in qty.items():
        per_kwt.setdefault(nk, {})[no_do] = q
    bayar, tgl_bayar = {}, {}
    for b in byr:
        if _s(b.get("btl_byr")):
            continue
        nk = _s(b.get("no_kwt"))
        bayar[nk] = bayar.get(nk, 0.0) + _n(b.get("total_byr"))
        d = _tgl(b.get("tgl_rk")) or _tgl(b.get("tgl_bayar"))
        if d and (nk not in tgl_bayar or d > tgl_bayar[nk]):
            tgl_bayar[nk] = d
    manual = {}
    for dari, ke in KOMPENSASI_MANUAL.items():
        if dari in kw and ke in kw:
            lebih_ = bayar.get(dari, 0.0) - _n(kw[dari].get("nil_kwt"))
            kurang_ = _n(kw[ke].get("nil_kwt")) - bayar.get(ke, 0.0)
            if lebih_ > 0.5 and kurang_ > 0.5:
                manual[ke] = min(lebih_, kurang_)
    hasil = []
    for s in siklus:
        no = s["no_do"]
        inf = info_sj.get(no, {})
        po = ref.get(no) or (label_po(s.get("id_po_dok")) if label_po else "")
        dasar = {"po": po, "no_do": no, "tgl_do": _tgl(s.get("tgl_do")), "kg": s.get("kg") or s.get("kg_tagih") or 0.0,
                 "kg_kirim": s.get("kg_kirim") or None, "kg_bongkar": s.get("kg_bongkar"), "kg_kwt": None,
                 "jenis": _s(inf.get("jenis")), "no_cek": _s(inf.get("no_cek")), "tgl_cek": _tgl(inf.get("tgl_cek")),
                 "nilai_cek": _n(inf.get("nilai_cek")), "paket": _s(inf.get("paket"))}
        rinci = s.get("kwt_rinci") or []
        if not rinci:
            hasil.append({**dasar, "no_kwt": "", "tgl_kwt": None, "nilai_kwt": 0.0, "tgl_bayar": None, "bayar": 0.0,
                          "piutang": 0.0, "umur": None, "jatuh_tempo": None, "piutang_jt": 0.0, "sisa_cek": None,
                          "habis_cek": None, "status": "Belum ada kwitansi"})
            continue
        for nk, nilai, _ in rinci:
            peta = per_kwt.get(nk, {})
            tot = sum(peta.values())
            porsi = (peta.get(no, 0.0) / tot) if tot > 0 and no in peta else (1.0 / max(len(peta), 1) if peta else 1.0)
            nilai_sj = nilai * porsi
            bayar_sj = min((bayar.get(nk, 0.0) + manual.get(nk, 0.0)) * porsi, nilai_sj) if nilai_sj else 0.0
            tk = _tgl((kw.get(nk) or {}).get("tgl_kwt"))
            piutang = max(nilai_sj - bayar_sj, 0.0)
            tb = tgl_bayar.get(nk)
            if tk:
                umur = (hari_ini - tk).days if piutang > 1000 else ((tb - tk).days if tb else 0)
            else:
                umur = None
            jt = tk + timedelta(days=top) if tk else None
            lewat = piutang > 1000 and umur is not None and umur >= top
            habis = dasar["tgl_cek"] + timedelta(days=cek_hari) if dasar["tgl_cek"] else None
            hasil.append({**dasar, "kg_kwt": qty.get((no, nk)), "po": ref.get((no, nk)) or dasar["po"], "no_kwt": nk, "tgl_kwt": tk, "nilai_kwt": nilai_sj, "tgl_bayar": tb, "bayar": bayar_sj,
                          "piutang": piutang, "umur": umur, "jatuh_tempo": jt,
                          "piutang_jt": piutang if lewat else 0.0,
                          "sisa_cek": (habis - hari_ini).days if habis and piutang > 1000 else None, "habis_cek": habis,
                          "status": "Lunas" if piutang <= 1000 else ("Jatuh tempo" if lewat else "Belum jatuh tempo")})
    # Kwitansi lama yang surat jalannya tidak ada di data SJ (mis. sebelum 2026) tetapi masih ada piutang
    sudah = {r["no_kwt"] for r in hasil if r["no_kwt"]}
    kcus = {_s(kw[x_].get("k_cus")) for x_ in sudah if x_ in kw and _s(kw[x_].get("k_cus"))}
    def _no6(x_):
        m_ = re.search(r"(\d{6,})", x_)
        return int(m_.group(1)) if m_ else None
    lebih = {}   # kelebihan bayar suatu kwitansi dikompensasikan ke kwitansi customer yang sama bernomor berurutan
    for nk, k in kw.items():
        if _s(k.get("k_cus")) in kcus and _s(k.get("type_kwt")).upper() != "U":
            sel = bayar.get(nk, 0.0) - _n(k.get("nil_kwt"))
            if sel > 1000 and _no6(nk) is not None:
                for nk2, k2 in sorted(kw.items()):
                    if sel > 0.5 and _s(k2.get("k_cus")) == _s(k.get("k_cus")) and _no6(nk2) is not None and abs(_no6(nk2) - _no6(nk)) == 1:
                        sisa2 = _n(k2.get("nil_kwt")) - bayar.get(nk2, 0.0) - lebih.get(nk2, 0.0)
                        if sisa2 > 0.5:
                            ambil = min(sel, sisa2)
                            lebih[nk2] = lebih.get(nk2, 0.0) + ambil
                            sel -= ambil
    for nk, k in sorted(kw.items()):
        if nk in sudah or _s(k.get("k_cus")) not in kcus or _s(k.get("type_kwt")).upper() == "U":
            continue
        nilai, tk = _n(k.get("nil_kwt")), _tgl(k.get("tgl_kwt"))
        piutang = max(nilai - bayar.get(nk, 0.0) - lebih.get(nk, 0.0), 0.0)
        if not tk or piutang <= 1000:
            continue
        peta = per_kwt.get(nk, {})
        no = sorted(peta)[0] if peta else nk
        inf = info_sj.get(no, {})
        tb = tgl_bayar.get(nk)
        umur = (hari_ini - tk).days
        lewat = umur >= top
        habis = _tgl(inf.get("tgl_cek")) + timedelta(days=cek_hari) if _tgl(inf.get("tgl_cek")) else None
        hasil.append({"po": ref.get((no, nk)) or ref.get(no) or "", "no_do": no, "tgl_do": None, "kg": sum(peta.values()),
                      "kg_kirim": None, "kg_bongkar": None, "kg_kwt": sum(peta.values()) or None,
                      "jenis": _s(inf.get("jenis")), "no_cek": _s(inf.get("no_cek")), "tgl_cek": _tgl(inf.get("tgl_cek")),
                      "nilai_cek": _n(inf.get("nilai_cek")), "paket": _s(inf.get("paket")),
                      "no_kwt": nk, "tgl_kwt": tk, "nilai_kwt": nilai, "tgl_bayar": tb, "bayar": nilai - piutang,
                      "piutang": piutang, "umur": umur, "jatuh_tempo": tk + timedelta(days=top),
                      "piutang_jt": piutang if lewat else 0.0,
                      "sisa_cek": (habis - hari_ini).days if habis else None, "habis_cek": habis,
                      "status": "Jatuh tempo" if lewat else "Belum jatuh tempo"})
    hasil.sort(key=lambda r: (r["tgl_kwt"] or date.max, r["no_do"], r["no_kwt"]))
    return hasil


def umur_per_tahun(baris, hari_ini):
    """Umur rata-rata piutang per tahun kwitansi (tertimbang nilai), dari awal transaksi.
    - 'penagihan': rata-rata hari dari tgl kwitansi sampai dibayar; bagian yang sudah dibayar dihitung sampai tgl bayar,
      bagian yang masih piutang dihitung sampai hari ini.
    - 'sisa': umur rata-rata hanya sisa piutang yang belum dibayar (0 piutang = None).
    Mengembalikan {tahun: {"penagihan": hari|None, "sisa": hari|None}}."""
    acc = {}
    for r in baris:
        tk = r["tgl_kwt"]
        if not tk:
            continue
        a = acc.setdefault(tk.year, {"w": 0.0, "wd": 0.0, "p": 0.0, "pd": 0.0})
        if r["bayar"] > 0 and r["tgl_bayar"]:
            a["w"] += r["bayar"]
            a["wd"] += r["bayar"] * max((r["tgl_bayar"] - tk).days, 0)
        if r["piutang"] > 0:
            u = max((hari_ini - tk).days, 0)
            a["w"] += r["piutang"]
            a["wd"] += r["piutang"] * u
            a["p"] += r["piutang"]
            a["pd"] += r["piutang"] * u
    return {th: {"penagihan": (a["wd"] / a["w"]) if a["w"] else None, "sisa": (a["pd"] / a["p"]) if a["p"] else None}
            for th, a in sorted(acc.items())}


def ringkas(baris, plafon, hari_ini):
    """Total per tahun (menurut tanggal kwitansi), total piutang, jatuh tempo, sisa plafon, perkiraan tangki."""
    per_tahun = {}
    for r in baris:
        th = r["tgl_kwt"].year if r["tgl_kwt"] else None
        if th is None:
            continue
        t = per_tahun.setdefault(th, {"kg": 0.0, "nilai_kwt": 0.0, "bayar": 0.0, "piutang": 0.0})
        t["kg"] += r["kg"] if r["nilai_kwt"] else 0.0
        t["nilai_kwt"] += r["nilai_kwt"]
        t["bayar"] += r["bayar"]
        t["piutang"] += r["piutang"]
    tot = sum(r["piutang"] for r in baris)
    jt = sum(r["piutang_jt"] for r in baris)
    harga = 0.0
    for r in reversed(baris):
        if r["nilai_kwt"] and r["kg"]:
            harga = r["nilai_kwt"] / r["kg"]
            break
    sisa = (plafon - tot) if plafon else None
    tangki = (sisa / (harga * KG_TANGKI)) if sisa is not None and harga > 0 else None
    return {"per_tahun": per_tahun, "total_piutang": tot, "piutang_jt": jt, "plafon": plafon, "sisa_plafon": sisa,
            "harga_kg": harga, "tangki_sisa": tangki}


def ke_excel(nama, baris, rk, top, cek_hari, hari_ini):
    """Excel berformat mirip sheet customer di Rekap Hutang."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = nama[:30]
    ws["A1"] = f"REKAP HUTANG {nama}"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = f"Per {hari_ini:%d-%m-%Y} · TOP {top} hari · batas cek {cek_hari} hari"
    kep = ["No", "No PO", "No SJ", "Tgl kirim", "Kg", "Tgl kwitansi", "No kwitansi", "Nilai kwitansi", "Tgl bayar",
           "Nilai bayar", "Piutang", "Umur (hari)", "Jatuh tempo", "Piutang jatuh tempo", "Jenis", "No cek", "Tgl cek",
           "Nilai cek", "Batas cek", "Sisa hari cek", "Nama paket pekerjaan", "Status"]
    for j, h in enumerate(kep, 1):
        c = ws.cell(row=4, column=j, value=h)
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    r0 = 5
    for i, r in enumerate(baris):
        isi_w = (PatternFill("solid", fgColor="E5E7EB") if r["status"] == "Lunas"
                 else PatternFill("solid", fgColor="FBCFE8") if r["status"] == "Jatuh tempo" else None)
        v = [i + 1, r["po"], r["no_do"], r["tgl_do"], r["kg"], r["tgl_kwt"], r["no_kwt"], r["nilai_kwt"], r["tgl_bayar"],
             r["bayar"], r["piutang"], r["umur"], r["jatuh_tempo"], r["piutang_jt"], r["jenis"], r["no_cek"], r["tgl_cek"],
             r["nilai_cek"] or None, r["habis_cek"], r["sisa_cek"], r["paket"], r["status"]]
        for j, x in enumerate(v, 1):
            c = ws.cell(row=r0 + i, column=j, value=x)
            if isi_w:
                c.fill = isi_w
            if isinstance(x, date):
                c.number_format = "dd-mm-yyyy"
            elif j in (8, 10, 11, 14, 18):
                c.number_format = "#,##0"
    n = r0 + len(baris) + 1
    for th in sorted(rk["per_tahun"]):
        t = rk["per_tahun"][th]
        ws.cell(row=n, column=2, value=f"TOTAL {th}").font = Font(bold=True)
        for j, k in ((5, "kg"), (8, "nilai_kwt"), (10, "bayar"), (11, "piutang")):
            c = ws.cell(row=n, column=j, value=t[k])
            c.number_format = "#,##0"
            c.font = Font(bold=True)
        for jj in range(1, 23):
            ws.cell(row=n, column=jj).fill = PatternFill("solid", fgColor="DBEAFE")
            ws.cell(row=n, column=jj).font = Font(bold=True)
        n += 1
    ws.cell(row=n, column=2, value="GRAND TOTAL").font = Font(bold=True)
    for j, x_ in ((5, sum(r["kg"] for r in baris if r["nilai_kwt"])), (8, sum(r["nilai_kwt"] for r in baris)),
                  (10, sum(r["bayar"] for r in baris)), (11, sum(r["piutang"] for r in baris)),
                  (14, sum(r["piutang_jt"] for r in baris))):
        c = ws.cell(row=n, column=j, value=x_)
        c.number_format = "#,##0"
        c.font = Font(bold=True)
    for jj in range(1, 23):
        ws.cell(row=n, column=jj).fill = PatternFill("solid", fgColor="FDE68A")
        ws.cell(row=n, column=jj).font = Font(bold=True)
    n += 2
    for lab, val in (("Total piutang", rk["total_piutang"]), ("Piutang jatuh tempo", rk["piutang_jt"]),
                     ("Plafon", rk["plafon"]), ("Sisa plafon", rk["sisa_plafon"]),
                     (f"Perkiraan sisa tangki ({KG_TANGKI:,} kg)".replace(",", "."), rk["tangki_sisa"])):
        ws.cell(row=n, column=2, value=lab).font = Font(bold=True)
        c = ws.cell(row=n, column=8, value=val)
        c.number_format = "#,##0.0" if "tangki" in lab else "#,##0"
        n += 1
    for j, w in enumerate([5, 22, 16, 11, 9, 12, 16, 15, 11, 15, 15, 9, 12, 15, 8, 14, 11, 14, 11, 9, 30, 18], 1):
        ws.column_dimensions[chr(64 + j)].width = w
    ws.freeze_panes = "D5"
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def _mirip_cek(v):
    s = str(v).strip()
    return len(s) <= 22 and sum(c.isdigit() for c in s) >= 4 and len(s.split()) <= 3


def _tgl_x(x):
    if isinstance(x, (datetime, date)):
        return _tgl(x)
    s = _s(x)
    if len(s) >= 10 and s[4:5] == "-" and s[7:8] == "-":
        return _tgl(s)
    return None


def baca_excel(data):
    """Baca file Rekap Hutang customer (satu sheet per customer, header di baris 1). Hasil: [{nama, top, rows}], rows berisi
    sj, jenis, no_cek, tgl_cek, nilai_cek, paket. Teks pada kolom 'info cek' yang bukan nomor cek (asal dana, nama proyek)
    dimasukkan ke nama paket."""
    import openpyxl
    wb = openpyxl.load_workbook(BytesIO(data), data_only=True)
    hasil = []
    for ws in wb.worksheets:
        if ws.title.lower().startswith("copy of"):
            continue
        h = [_s(c.value).lower().replace("\n", " ") for c in ws[1]]

        def ix(f):
            return next((i for i, v in enumerate(h) if f(v)), None)
        isj, icek, ipk, inil = ix(lambda v: v == "no sj"), ix(lambda v: v == "info cek"), ix(lambda v: "paket" in v), ix(lambda v: v == "nilai cek")
        itk, itop = ix(lambda v: v == "tk"), ix(lambda v: v == "top")
        if isj is None:
            continue
        top = 0   # sheet tanpa TOP = tunai
        if itop is not None:
            tv = ws.cell(row=3, column=itop + 1).value
            top = int(tv) if isinstance(tv, (int, float)) and tv > 0 else 0
        rows = []
        for r in ws.iter_rows(min_row=3, values_only=True):
            def g(i):
                return r[i] if i is not None and i < len(r) else None
            sj = g(isj)
            if isinstance(sj, float):
                sj = int(sj)
            sj = _s(sj)
            if not sj.isdigit() or len(sj) < 6:
                continue
            v, t = g(icek), g(icek + 1 if icek is not None else None)
            no_cek, bagian = "", []
            if _s(v) and _s(v) != "-":
                if _mirip_cek(v):
                    no_cek = str(int(v)) if isinstance(v, float) else _s(v)
                else:
                    bagian.append(_s(v))
            tgl = _tgl_x(t)
            if tgl is None and isinstance(t, str) and _s(t) and _s(t) != "-":
                bagian.append(_s(t))
            if _s(g(ipk)):
                bagian.insert(0, _s(g(ipk)))
            nil = g(inil)
            nil = float(nil) if isinstance(nil, (int, float)) and not isinstance(nil, bool) else 0.0
            paket = " · ".join(dict.fromkeys(bagian))
            jenis = "Kredit" if (_s(g(itk)).upper() == "K" or no_cek) else ""
            if no_cek or tgl or nil or paket or jenis:
                rows.append({"sj": sj, "jenis": jenis, "no_cek": no_cek, "tgl_cek": tgl.isoformat() if tgl else "",
                             "nilai_cek": nil or "", "paket": paket})
        hasil.append({"nama": ws.title, "top": top, "rows": rows})
    return hasil


def impor_excel_ui(st, pd, siklus, kunci_nama, ws_c, ws_s, cfg_c, info_sj, pengguna):
    """Isi awal info cek, nama paket, dan TOP dari file Excel. Hanya mengisi yang masih kosong (tidak menimpa isian manual)."""
    with st.expander("Impor awal dari Excel Rekap Hutang (info cek, nama paket, TOP)"):
        up = st.file_uploader("File Excel (satu sheet per customer)", type=["xlsx"], key="rh_up")
        if not up:
            return
        data = up.getvalue()
        kunci_c = (up.name, len(data))
        if st.session_state.get("rh_up_k") != kunci_c:
            st.session_state["rh_up_k"], st.session_state["rh_up_h"] = kunci_c, baca_excel(data)
        sheets = st.session_state["rh_up_h"]
        sj_cus = {s["no_do"]: kunci_nama(s["n_cus"]) for s in siklus if s.get("n_cus")}
        nama_cus = {kunci_nama(s["n_cus"]): s["n_cus"] for s in siklus if s.get("n_cus")}
        ringkas_t, sj_baru, top_baru, sudah = [], {}, {}, 0
        for sh in sheets:
            suara = {}
            for r in sh["rows"]:
                k = sj_cus.get(r["sj"])
                if k:
                    suara[k] = suara.get(k, 0) + 1
            kc = max(suara, key=suara.get) if suara else None
            cocok = [r for r in sh["rows"] if r["sj"] in sj_cus]
            ringkas_t.append({"Sheet": sh["nama"], "Customer di sistem": nama_cus.get(kc, "(tidak ditemukan)"),
                              "TOP": sh["top"], "SJ berisi data": len(sh["rows"]), "SJ cocok dengan sistem": len(cocok)})
            if kc and not str(cfg_c.get(kc, {}).get("top_hari", "")).strip():
                top_baru[kc] = sh["top"]
            for r in cocok:
                if r["sj"] in sj_baru:
                    continue
                if not r["jenis"] and not sh["top"]:
                    r = {**r, "jenis": "Tunai"}
                lama = info_sj.get(r["sj"], {})
                isi = {k: r[k] for k in ("jenis", "no_cek", "tgl_cek", "nilai_cek", "paket") if r[k] != "" and not _s(lama.get(k))}
                if isi:
                    sj_baru[r["sj"]] = isi
                else:
                    sudah += 1
        st.dataframe(pd.DataFrame(ringkas_t), hide_index=True, width="stretch")
        st.caption(f"Akan diisi: {len(sj_baru)} surat jalan dan TOP untuk {len(top_baru)} customer. Isian yang sudah ada tidak ditimpa. "
                   "Teks di kolom info cek yang bukan nomor cek (asal dana, nama proyek) masuk ke Nama paket.")
        if (sj_baru or top_baru) and st.button("Terapkan ke database", type="primary", key="rh_terapkan"):
            if sj_baru:
                simpan_sj(ws_s, sj_baru, pengguna["username"])
            if top_baru:
                simpan_customer(ws_c, {k: {"customer": nama_cus.get(k, ""), "top_hari": v} for k, v in top_baru.items()},
                                pengguna["username"])
            st.session_state["pesan"] = f"Impor selesai: {len(sj_baru)} SJ, TOP {len(top_baru)} customer."
            st.rerun()


WARNA_LUNAS, WARNA_JT = "#e5e7eb", "#fbcfe8"   # abu-abu = lunas, merah muda = lewat TOP


def _warna(row):
    w = WARNA_LUNAS if row["Status"] == "Lunas" else (WARNA_JT if row["Status"] == "Jatuh tempo" else "")
    return [f"background-color: {w}; color: #111827" if w else ""] * len(row)


def ke_pdf(nama, baris, hari_ini):
    """PDF rekap piutang untuk diberikan ke customer (tanpa data internal: plafon, info cek, nama paket)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    fmt = lambda x: f"{x:,.0f}".replace(",", ".")
    tg = lambda d: d.strftime("%d-%m-%Y") if d else ""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm,
                            topMargin=10 * mm, bottomMargin=10 * mm, title=f"Rekap Piutang {nama}")
    h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=14, spaceAfter=2)
    h2 = ParagraphStyle("h2", fontName="Helvetica", fontSize=9.5, leading=13)
    el = [Paragraph("REKAP PIUTANG", h1),
          Paragraph(f"Customer: <b>{nama}</b><br/>Per tanggal: {tg(hari_ini)}", h2), Spacer(1, 4 * mm)]
    kop = ["No", "No SJ", "PO", "Tgl kirim", "Kg", "Tgl kwt", "No kwt", "Nilai kwt", "Tgl bayar", "Nilai bayar",
           "Piutang", "Umur", "Jatuh tempo", "Piutang JT"]
    data = [kop]
    for i, r in enumerate(baris, 1):
        data.append([i, r["no_do"], str(r["po"] or "")[:28], tg(r["tgl_do"]), fmt(r["kg"]) if r["kg"] else "",
                     tg(r["tgl_kwt"]), r["no_kwt"] or "", fmt(r["nilai_kwt"]) if r["nilai_kwt"] else "",
                     tg(r["tgl_bayar"]), fmt(r["bayar"]) if r["bayar"] else "", fmt(r["piutang"]),
                     (str(max(((r["tgl_bayar"] if r["piutang"] <= 1000 and r["tgl_bayar"] else hari_ini) - r["tgl_kwt"]).days, 0)) if r["tgl_kwt"] else ""), tg(r["jatuh_tempo"]),
                     fmt(r["piutang_jt"]) if r["piutang_jt"] else ""])
    n = len(data)
    data.append(["", "GRAND TOTAL", "", "", fmt(sum(r["kg"] for r in baris if r["nilai_kwt"])), "", "",
                 fmt(sum(r["nilai_kwt"] for r in baris)), "", fmt(sum(r["bayar"] for r in baris)),
                 fmt(sum(r["piutang"] for r in baris)), "", "", fmt(sum(r["piutang_jt"] for r in baris))])
    lebar = [8, 18, 36, 18, 14, 18, 24, 26, 18, 26, 26, 10, 18, 25]
    t = Table(data, colWidths=[w * mm for w in lebar], repeatRows=1)
    gaya = [("FONTNAME", (0, 0), (-1, -1), "Helvetica"), ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#9ca3af")),
            ("ALIGN", (4, 1), (4, -1), "RIGHT"), ("ALIGN", (7, 1), (7, -1), "RIGHT"), ("ALIGN", (9, 1), (11, -1), "RIGHT"),
            ("ALIGN", (13, 1), (13, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BACKGROUND", (0, n), (-1, n), colors.HexColor("#fde68a")), ("FONTNAME", (0, n), (-1, n), "Helvetica-Bold")]
    for i, r in enumerate(baris, 1):
        if r["piutang"] <= 1000:
            gaya.append(("TEXTCOLOR", (0, i), (-1, i), colors.HexColor("#6b7280")))
            if r["nilai_kwt"]:
                gaya.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#e5e7eb")))
        elif r["piutang_jt"] > 0:
            gaya.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#fce7f3")))
    t.setStyle(TableStyle(gaya))
    el += [t, Spacer(1, 4 * mm),
           Paragraph("Keterangan: baris merah muda = piutang sudah melewati jatuh tempo; abu-abu = sudah lunas. "
                     "Nilai dalam Rupiah.", h2)]
    doc.build(el)
    return buf.getvalue()


def tampil(st, pd, sh, siklus, mhn, kwt, byr, kunci_nama, label_po, plafon_dari, pengguna, bisa_edit, hari_ini, tambahan=None,
           unit=UNIT_BAWAAN, produk=PRODUK_BAWAAN, uang_muka_dari=None):
    """Halaman Streamlit. siklus sudah disaring sesuai hak akses pengguna; plafon_dari(kunci) memberi plafon bawaan."""
    st.markdown("<div style='font-size:11px;color:#888;line-height:1.2;margin:-6px 0 -6px 0'>Urutan: PO → surat jalan → kwitansi → pembayaran → info cek → nama paket. Info cek dan nama paket diisi manual di tabel.</div>", unsafe_allow_html=True)
    cus = {}
    for s in siklus:
        if s.get("n_cus"):
            cus.setdefault(kunci_nama(s["n_cus"]), s["n_cus"])
    for k_, n_ in (tambahan or {}).items():   # customer yang sudah terdaftar tetapi belum punya surat jalan tetap bisa dipilih
        cus.setdefault(k_, n_)
    if not cus:
        st.info("Belum ada surat jalan.")
        return
    ws_c, ws_s = ws_customer(sh, unit, produk), ws_sj(sh, unit, produk)
    cfg_c = {_s(r.get("kunci")): r for r in baca(ws_c)}
    info_sj = {_s(r.get("no_do")): r for r in baca(ws_s)}
    kunci = st.selectbox("Customer", sorted(cus, key=lambda k: cus[k]), format_func=lambda k: cus[k], key="rh_cus")
    nama = cus[kunci]
    cfg = cfg_c.get(kunci, {})
    top_txt = str(cfg.get("top_hari", "")).strip()   # kosong = bawaan; 0 = tunai
    top = int(_n(top_txt)) if top_txt != "" else TOP_BAWAAN
    cek_hari = int(_n(cfg.get("cek_hari")) or CEK_BAWAAN)
    plafon = plafon_dari(kunci) or 0.0   # plafon = data limit di tabel pelanggan

    with st.expander(f"Pengaturan {nama}: TOP {top} hari · batas cek {cek_hari} hari · plafon {plafon:,.0f} (dari data pelanggan)".replace(",", ".")):
        a, b = st.columns(2)
        n_top = a.number_input("TOP (hari, dari tanggal kwitansi; 0 = tunai)", 0, 365, top, key=f"rh_top_{kunci}",
                               disabled=not bisa_edit)
        n_cek = b.number_input("Batas berlaku cek (hari)", 0, 365, cek_hari, key=f"rh_cek_{kunci}", disabled=not bisa_edit)
        if bisa_edit and st.button("Simpan pengaturan", key=f"rh_simpan_c_{kunci}"):
            simpan_customer(ws_c, {kunci: {"customer": nama, "top_hari": int(n_top), "cek_hari": int(n_cek)}}, pengguna["username"])
            st.session_state["pesan"] = "Pengaturan disimpan."
            st.rerun()

    if bisa_edit:
        impor_excel_ui(st, pd, siklus, kunci_nama, ws_c, ws_s, cfg_c, info_sj, pengguna)

    sik = [s for s in siklus if s.get("n_cus") and kunci_nama(s["n_cus"]) == kunci]
    baris = bangun_rekap(sik, mhn, kwt, byr, info_sj, top, cek_hari, hari_ini, label_po)
    if not baris:
        st.info("Belum ada surat jalan untuk customer ini.")
        return
    f1, f2 = st.columns([2, 3])
    tahun = sorted({r["tgl_kwt"].year for r in baris if r["tgl_kwt"]}, reverse=True)
    # bawaan: tahun berjalan (tahun terbaru di data) + tahun-tahun yang kwitansinya masih ada piutang
    th_piutang = {r["tgl_kwt"].year for r in baris if r["tgl_kwt"] and r["piutang"] > 0.5}
    th_bawaan = sorted(({tahun[0]} | th_piutang) & set(tahun), reverse=True)
    pil_th = f1.multiselect("Tahun kwitansi", tahun, default=th_bawaan, key=f"rh_th2_{kunci}")
    hanya = f2.radio("Tampilkan", ["Semua", "Belum lunas", "Jatuh tempo"], horizontal=True, key=f"rh_f_{kunci}")
    tampil_b = [r for r in baris if (not pil_th or (r["tgl_kwt"] or r["tgl_do"] or date.today()).year in pil_th)]
    if hanya == "Belum lunas":
        tampil_b = [r for r in tampil_b if r["piutang"] > 1000]
    elif hanya == "Jatuh tempo":
        tampil_b = [r for r in tampil_b if r["piutang_jt"] > 0]

    rk = ringkas(baris, plafon, hari_ini)
    rp = lambda x: "-" if x is None else f"Rp {x:,.0f}".replace(",", ".")
    th_ini = hari_ini.year
    pj_ini = sum(r["piutang"] for r in baris if r["tgl_kwt"] and r["tgl_kwt"].year >= th_ini)
    pj_lama = sum(r["piutang"] for r in baris if r["tgl_kwt"] and r["tgl_kwt"].year < th_ini)
    pj_90 = sum(r["piutang"] for r in baris if r["piutang"] > 0 and (r["umur"] or 0) > 90)
    jual_t = sum(r["nilai_kwt"] for r in tampil_b)
    bayar_t = sum(r["bayar"] for r in tampil_b)
    pj_90_eq = sum(r["piutang"] for r in baris if r["piutang"] > 0 and (r["umur"] or 0) <= 90)
    m = st.columns(3)
    m[0].metric("Plafon", rp(plafon) if plafon else "plafon belum diisi")
    m[1].metric("Penjualan", rp(jual_t))
    m[2].metric("Pembayaran", rp(bayar_t))
    uang_muka = float((uang_muka_dari(kunci) if uang_muka_dari else 0) or 0)   # saldo pembayaran di muka (u_muka di DBM001)
    m2 = st.columns(4 if uang_muka else 3)
    if uang_muka:
        m2[3].metric("Uang muka", rp(uang_muka))
    m2[0].metric("Total piutang", rp(pj_ini + pj_lama))
    m2[0].caption(f"> 90 hari: {rp(pj_90)} · ≤ 90 hari: {rp(pj_90_eq)}")
    m2[1].metric("Sisa plafon", rp(rk["sisa_plafon"]) if plafon else "plafon belum diisi")
    m2[2].metric("Perkiraan sisa tangki pengiriman", "-" if rk["tangki_sisa"] is None else f"{rk['tangki_sisa']:.1f}")
    st.caption("Penjualan dan pembayaran mengikuti filter tahun kwitansi; piutang dihitung dari semua kwitansi customer.")

    df = pd.DataFrame([{"No": i_ + 1, "PO": r["po"], "No SJ": r["no_do"], "Tgl kirim": r["tgl_do"], "Kg": r["kg"],
                        "Qty kirim": r.get("kg_kirim"), "Qty bongkar": r.get("kg_bongkar"), "Qty kwitansi": r.get("kg_kwt"),
                        "Tgl kwt": r["tgl_kwt"], "No kwt": r["no_kwt"], "Nilai kwt": r["nilai_kwt"],
                        "Tgl bayar": r["tgl_bayar"], "Nilai bayar": r["bayar"], "Piutang": r["piutang"],
                        "Umur": r["umur"], "Jatuh tempo": r["jatuh_tempo"], "Piutang JT": r["piutang_jt"],
                        "Jenis": r["jenis"] or None, "No cek": r["no_cek"], "Tgl cek": r["tgl_cek"],
                        "Nilai cek": r["nilai_cek"] or None, "Sisa hari cek": r["sisa_cek"], "Nama paket": r["paket"],
                        "Status": r["status"]} for i_, r in enumerate(tampil_b)])
    st.caption("Abu-abu = sudah lunas · merah muda = piutang sudah lewat TOP")
    kc = st.column_config
    rpf = dict(format="localized", width=140)
    tg_ = dict(format="DD-MM-YYYY", width=110)
    cfg_kol = {"No": kc.NumberColumn(format="%d", width=55), "PO": kc.TextColumn(width=190), "No SJ": kc.TextColumn(width=100), "Tgl kirim": kc.DateColumn(**tg_),
               "Kg": kc.NumberColumn(format="localized", width=90, help="Tonase yang dihitung: hasil bongkar bila sudah direalisasi, selain itu tonase kirim."),
               "Qty kirim": kc.NumberColumn(format="localized", width=100, help="Tonase saat kirim (qty bersih muat) di surat jalan."),
               "Qty bongkar": kc.NumberColumn(format="localized", width=110, help="Tonase hasil bongkar di surat jalan; kosong bila belum direalisasi."),
               "Qty kwitansi": kc.NumberColumn(format="localized", width=115, help="Qty yang ditagihkan di kwitansi (qty keuangan pada permohonan kwitansi) untuk surat jalan ini."),
               "Tgl kwt": kc.DateColumn(**tg_),
               "No kwt": kc.TextColumn(width=200), "Nilai kwt": kc.NumberColumn(**rpf), "Tgl bayar": kc.DateColumn(**tg_),
               "Nilai bayar": kc.NumberColumn(**rpf), "Piutang": kc.NumberColumn(**rpf), "Umur": kc.NumberColumn(width=70),
               "Jatuh tempo": kc.DateColumn(**tg_), "Piutang JT": kc.NumberColumn(**rpf),
               "Jenis": kc.SelectboxColumn(options=["Tunai", "Kredit"], width=100), "No cek": kc.TextColumn(width=160),
               "Tgl cek": kc.DateColumn(**tg_), "Nilai cek": kc.NumberColumn(format="localized", min_value=0, width=140),
               "Sisa hari cek": kc.NumberColumn(width=120), "Nama paket": kc.TextColumn(width=380),
               "Status": kc.TextColumn(width=150)}
    ed = st.data_editor(
        df.style.apply(_warna, axis=1), hide_index=True, width="stretch", key=f"rh_ed_{kunci}_{hanya}_{len(tampil_b)}",
        disabled=True if not bisa_edit else [c for c in df.columns if c not in ("Jenis", "No cek", "Tgl cek", "Nilai cek", "Nama paket")],
        column_config=cfg_kol)
    gt = pd.DataFrame([{"PO": "GRAND TOTAL", "Kg": sum(r["kg"] for r in tampil_b if r["nilai_kwt"]),
                        "Qty kirim": sum(r.get("kg_kirim") or 0 for r in tampil_b if r["nilai_kwt"]),
                        "Qty bongkar": sum(r.get("kg_bongkar") or 0 for r in tampil_b if r["nilai_kwt"]),
                        "Qty kwitansi": sum(r.get("kg_kwt") or 0 for r in tampil_b),
                        "Nilai kwt": sum(r["nilai_kwt"] for r in tampil_b), "Nilai bayar": sum(r["bayar"] for r in tampil_b),
                        "Piutang": sum(r["piutang"] for r in tampil_b), "Piutang JT": sum(r["piutang_jt"] for r in tampil_b)}]).reindex(columns=df.columns)
    st.dataframe(gt.style.apply(lambda r_: ["background-color:#fde68a;color:#111827;font-weight:bold"] * len(r_), axis=1)
                 .format(na_rep="", subset=[c_ for c_ in gt.columns if gt[c_].isna().all()]), hide_index=True, width="stretch",
                 column_config=cfg_kol)
    if bisa_edit:
        ubah = {}
        for i in range(len(df)):
            if i >= len(ed):
                break
            baru = ed.iloc[i]
            lama = df.iloc[i]
            isi = {}
            for k_ui, k_db in (("Jenis", "jenis"), ("No cek", "no_cek"), ("Tgl cek", "tgl_cek"), ("Nilai cek", "nilai_cek"),
                               ("Nama paket", "paket")):
                a_, b_ = baru[k_ui], lama[k_ui]
                if (pd.isna(a_) and pd.isna(b_)) or a_ == b_:
                    continue
                isi[k_db] = "" if pd.isna(a_) else (a_.isoformat() if hasattr(a_, "isoformat") else (float(a_) if k_db == "nilai_cek" else str(a_)))
            if isi:
                ubah.setdefault(str(baru["No SJ"]), {}).update(isi)
        if ubah and st.button(f"Simpan perubahan ({len(ubah)} SJ)", type="primary", key=f"rh_simpan_s_{kunci}"):
            simpan_sj(ws_s, ubah, pengguna["username"])
            st.session_state["pesan"] = f"{len(ubah)} SJ disimpan."
            st.rerun()
    if rk["per_tahun"]:
        st.markdown("**Total per tahun (menurut tanggal kwitansi)**")
        st.dataframe(pd.DataFrame([{"Tahun": th, "Kg": t["kg"], "Nilai kwitansi": t["nilai_kwt"], "Terbayar": t["bayar"],
                                    "Piutang": t["piutang"]} for th, t in sorted(rk["per_tahun"].items())]),
                     hide_index=True, width="stretch",
                     column_config={k: kc.NumberColumn(format="localized") for k in ("Kg", "Nilai kwitansi", "Terbayar", "Piutang")})
    st.markdown("**Umur rata-rata piutang per tahun (hari)**")
    jns_u = st.radio("Jenis kwitansi", ["Kredit", "Tunai", "Semua"], horizontal=True, key=f"rh_umur_jenis_{kunci}", label_visibility="collapsed")
    jenis_bawaan = "Tunai" if top == 0 else "Kredit"   # Jenis kosong mengikuti TOP customer (TOP 0 = tunai)
    baris_u = baris if jns_u == "Semua" else [r for r in baris if (r["jenis"] or jenis_bawaan) == jns_u]
    n_kosong = sum(1 for r in baris_u if not r["jenis"])
    umur_th = umur_per_tahun(baris_u, hari_ini)
    if not any(v["penagihan"] is not None for v in umur_th.values()):
        st.caption(f"Tidak ada kwitansi berjenis {jns_u.lower()} untuk customer ini.")
    else:
        st.bar_chart(pd.DataFrame({"Rata-rata umur penagihan": [v["penagihan"] for v in umur_th.values()],
                                   "Umur sisa piutang (belum dibayar)": [v["sisa"] for v in umur_th.values()]},
                                  index=[str(t_) for t_ in umur_th]), stack=False)
        st.caption("Per tahun tanggal kwitansi, tertimbang nilai. Penagihan = hari dari kwitansi sampai dibayar (bagian belum dibayar dihitung sampai hari ini). "
                   "Sisa piutang = umur rata-rata nilai yang belum dibayar; kosong bila tahun itu sudah lunas.")
        if jns_u != "Semua" and n_kosong:
            st.caption(f"{n_kosong} baris belum diisi Jenis-nya; dianggap {jenis_bawaan.lower()} mengikuti TOP customer ({top} hari).")
    st.download_button("⬇ Unduh Excel", ke_excel(nama, tampil_b, rk, top, cek_hari, hari_ini),
                       file_name=f"Rekap_Hutang_{nama[:25].strip().replace(' ', '_')}_{hari_ini:%Y%m%d}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=f"rh_unduh_{kunci}")
    st.download_button("🖨 Cetak PDF (untuk customer)", ke_pdf(nama, tampil_b, hari_ini),
                       file_name=f"Rekap_Piutang_{nama[:25].strip().replace(' ', '_')}_{hari_ini:%Y%m%d}.pdf",
                       mime="application/pdf", key=f"rh_pdf_{kunci}")
