"""Surat jalan (dari tabel DBT002 sistem internal) dan pencocokannya dengan PO di tab 'Dokumen'.
Datanya disimpan di tab 'SuratJalan' pada Google Sheet yang sama, satu baris per nomor surat jalan (no_do).
Kolom hanya yang dijelaskan pemilik sistem, ditambah 3 kolom milik CRM untuk tautan ke PO (id_po_dok,
ditautkan_oleh, ditautkan_pada) yang tidak pernah ditimpa saat impor ulang. Tanpa Streamlit di sini."""
import re
from datetime import date, datetime

from pgsheet import WorksheetNotFound   # tanpa modul gspread (PC uploader) tetap jalan
from crm_data import kunci_nama
from sheets_io import _huruf, pastikan_kolom
from tugas import sekarang
from unit import PRODUK_BAWAAN, UNIT_BAWAAN, nama_tab, produk_dari, unit_dari

# Kolom DBT002 yang dipakai (nama huruf kecil). Di DBF, kolom nama kenek bernama N_KERNET -> disimpan sebagai n_kenek.
KOLOM_DBF = ["no_do", "tgl_do", "k_cus", "n_cus", "no_mobil", "n_brg", "k_sales", "k_kenek", "kas_jalan", "fee_sales",
             "fee_kenek", "asal_brg", "tgl_terima", "tgl_balik", "flag_real", "qkotor_b", "qtera_b", "qbersih_b",
             "qkotor_m", "qtera_m", "qbersih_m", "jml_km", "tglinput", "flagkirim", "tglbatal", "jam_brg", "jam_balik",
             "eks_brg", "n_sales", "n_kenek", "njobsite", "temperatur", "segel_stat", "no_segel", "no_segel2",
             "user_timb", "n_kepala", "jns_spb", "nomor_do", "satpam", "gm", "user_kend", "tdk_kwt", "harga_po", "id_do"]
SUMBER_DBF = [("n_kernet" if k == "n_kenek" else k) for k in KOLOM_DBF]  # nama kolom di berkas DBF
TAUTAN = ["id_po_dok", "ditautkan_oleh", "ditautkan_pada"]
KOLOM = KOLOM_DBF + TAUTAN
ANGKA = {"kas_jalan", "fee_sales", "fee_kenek", "qkotor_b", "qtera_b", "qbersih_b", "qkotor_m", "qtera_m",
         "qbersih_m", "jml_km", "temperatur", "harga_po", "flagkirim"}


def ws_suratjalan(sh, unit=UNIT_BAWAAN, produk=PRODUK_BAWAAN):
    """Surat jalan sebuah unit dan produk. Di database: satu tabel 'SuratJalan' untuk semua unit (kolom unit dan produk), dan yang
    dikembalikan adalah pandangan khusus unit+produk itu. Tanpa database (Google Sheet lama): tab per unit/produk. Dibuat bila belum ada."""
    u, pr = unit_dari(unit), produk_dari(produk)
    kolom = KOLOM + ["unit", "produk"]
    if hasattr(sh, "_tx"):
        tab = "SuratJalan"
    else:
        tab = nama_tab("SuratJalan", u, pr)
    try:
        ws = sh.worksheet(tab)
    except WorksheetNotFound:
        ws = sh.add_worksheet(tab, rows=2000, cols=len(kolom))
        ws.update(range_name="A1", values=[kolom], value_input_option="RAW")
    else:
        pastikan_kolom(ws, kolom)
    if hasattr(sh, "_tx"):
        from pgsheet import PgWorksheetUnit
        return PgWorksheetUnit(ws.sh, ws.tabel, ws.title, u, pr)
    return ws


def baca(ws):
    # UNFORMATTED_VALUE: angka dibaca apa adanya (tidak terpengaruh pemisah desimal/ribuan bahasa Sheet); teks tetap teks.
    return ws.get_all_records(numericise_ignore=["all"], value_render_option="UNFORMATTED_VALUE")


def nilai_sel(kolom, v):
    """Nilai yang ditulis ke Sheet: kolom nominal/jumlah (ANGKA) ditulis sebagai angka sungguhan, kolom lain tetap teks
    (nomor dengan nol di depan seperti k_cus dan k_sales harus tetap teks)."""
    if kolom in ANGKA and str(v).strip() != "":
        try:
            f = float(str(v).strip())
            return int(f) if f == int(f) else f
        except ValueError:
            return v
    return v


def angka(x, bawaan=0.0):
    """'17500', '17500.0', 17500, '' -> float; tidak terbaca -> bawaan."""
    try:
        return float(str(x).strip().replace(",", "")) if str(x).strip() else bawaan
    except ValueError:
        return bawaan


def _teks(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Y" if v else "T"
    if isinstance(v, datetime):
        return v.isoformat(sep=" ", timespec="seconds")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return str(int(v)) if v == int(v) else repr(round(v, 6))
    return str(v).strip()


def dari_dbf(baris_dbf):
    """Baris hasil dbf.baca_dbf (kolom SUMBER_DBF) -> list {kolom CRM: teks}. Baris tanpa no_do dilewati."""
    hasil = []
    for b in baris_dbf:
        rec = {k: _teks(b.get(s)) for k, s in zip(KOLOM_DBF, SUMBER_DBF)}
        if rec["no_do"]:
            hasil.append(rec)
    return hasil


def pastikan_unik(ws):
    """Di database (PgSheet): indeks unik (unit, produk, no_do) agar nomor SJ ganda dalam satu unit+produk mustahil (unit/produk lain
    boleh memakai nomor yang sama). True bila terpasang. False bila bukan database atau masih ada nomor ganda (rapikan dulu);
    dicoba lagi di impor berikutnya."""
    sh, tabel = getattr(ws, "sh", None), getattr(ws, "tabel", None)
    if sh is None or tabel is None or not hasattr(sh, "_tx"):
        return False
    try:
        from psycopg2 import sql
        with sh._tx() as cur:
            cur.execute(sql.SQL("SELECT header, kolom FROM {} WHERE tabel = %s AND header IN ('no_do','unit','produk')").format(sh._t("_kolom")), (tabel,))
            kol = dict(cur.fetchall())
            if "no_do" not in kol:
                return False
            ifn = lambda h, d: sql.SQL("COALESCE(NULLIF(btrim({}), ''), {})").format(sql.Identifier(kol[h]), sql.Literal(d)) if h in kol else sql.Literal(d)
            # indeks lama (hanya no_do) bentrok dengan tabel gabungan: dibuang
            cur.execute(sql.SQL("DROP INDEX IF EXISTS {}").format(sql.Identifier(sh.schema, "uq_" + tabel + "_no_do")))
            cur.execute(sql.SQL("CREATE UNIQUE INDEX IF NOT EXISTS {} ON {} ({}, {}, {}) WHERE btrim({}::text) <> ''").format(
                sql.Identifier("uq_" + tabel + "_unit_no_do"), sh._t(tabel), ifn("unit", "JTC"), ifn("produk", "CURAH"),
                sql.Identifier(kol["no_do"]), sql.Identifier(kol["no_do"])))
        return True
    except Exception:  # noqa: BLE001  (mis. masih ada ganda): tidak boleh menggagalkan impor
        return False


def impor(ws, recs):
    """Upsert berdasar no_do (lihat _impor). Indeks unik dipasang bila bisa; bila dua impor bentrok, diulang sekali."""
    pastikan_unik(ws)
    try:
        return _impor(ws, recs)
    except Exception as e:  # noqa: BLE001
        if "uq_" not in str(e) and "duplicate key" not in str(e).lower():
            raise
        return _impor(ws, recs)


def _impor(ws, recs):
    """Upsert berdasar no_do: baris baru ditambahkan, baris yang berubah diperbarui (hanya kolom DBF; tautan PO
    tidak disentuh), baris yang sama dibiarkan. Mengembalikan (baru, diperbarui, sama)."""
    header = ws.row_values(1)
    ada = {}
    for i, r in enumerate(baca(ws), start=2):
        ada.setdefault(str(r.get("no_do", "")).strip(), (i, r))   # bila sudah ganda, yang diperbarui baris pertama
    recs = list({rec["no_do"]: rec for rec in recs}.values())      # nomor sama dalam satu kiriman: yang terakhir dipakai
    ubah, tambah, sama = [], [], 0
    for rec in recs:
        lama = ada.get(rec["no_do"])
        if lama is None:
            tambah.append([nilai_sel(k, rec.get(k, "")) for k in header])
            continue
        baris, r = lama
        # kolom angka yang masih tersimpan sebagai teks (impor lama) ikut ditulis ulang sebagai angka
        beda = {k: v for k, v in rec.items() if k in header and (_teks(r.get(k, "")) != v or (
            k in ANGKA and isinstance(r.get(k), str) and r.get(k).strip() != ""))}
        if not beda:
            sama += 1
            continue
        ubah += [{"range": f"{_huruf(header.index(k) + 1)}{baris}", "values": [[nilai_sel(k, v)]]} for k, v in beda.items()]
    if ubah:
        ws.batch_update(ubah, value_input_option="RAW")
    if tambah:
        ws.append_rows(tambah, value_input_option="RAW")
    n_ubah = len({u["range"][len(re.match(r"[A-Z]+", u["range"]).group()):] for u in ubah})
    return len(tambah), n_ubah, sama


def _isi(r):
    return sum(1 for k in KOLOM_DBF if str(r.get(k, "")).strip() not in ("", "0"))


def baris_ganda(rows):
    """Nomor SJ yang tercatat lebih dari satu baris. rows = hasil baca(ws) (baris pertama data = baris 2 di sheet).
    Mengembalikan [(no_do, baris_dipertahankan, [baris_dihapus])]. Yang dipertahankan: yang sudah ditautkan ke PO,
    lalu yang isinya paling lengkap, lalu yang paling atas."""
    per = {}
    for i, r in enumerate(rows, start=2):
        no = str(r.get("no_do", "")).strip()
        if no:
            per.setdefault(no, []).append((i, r))
    hasil = []
    for no, v in per.items():
        if len(v) > 1:
            urut = sorted(v, key=lambda x: (0 if str(x[1].get("id_po_dok", "")).strip() else 1, -_isi(x[1]), x[0]))
            hasil.append((no, urut[0][0], sorted(i for i, _ in urut[1:])))
    return sorted(hasil)


def rapikan_ganda(ws):
    """Hapus baris berlebih untuk nomor SJ ganda. Mengembalikan jumlah baris dihapus."""
    ganda = baris_ganda(baca(ws))
    hapus = sorted((i for _, _, h in ganda for i in h), reverse=True)   # dari bawah agar nomor baris lain tidak bergeser
    for i in hapus:
        ws.delete_rows(i)
    pastikan_unik(ws)   # setelah bersih, kunci di database
    return len(hapus)


def bandingkan(rows, recs):
    """Pratinjau impor tanpa menulis: (baru, berubah, sama) terhadap baris sheet `rows`."""
    ada = {str(r.get("no_do", "")).strip(): r for r in rows}
    baru = ubah = sama = 0
    for rec in recs:
        r = ada.get(rec["no_do"])
        if r is None:
            baru += 1
        elif any(_teks(r.get(k, "")) != v for k, v in rec.items()):
            ubah += 1
        else:
            sama += 1
    return baru, ubah, sama


def atur_tautan(ws, peta, oleh):
    """peta: {no_do: id dokumen PO}. Nilai kosong melepas tautan. Satu kali baca, satu kali tulis."""
    if not peta:
        return
    header = ws.row_values(1)
    posisi = {str(v): i + 1 for i, v in enumerate(ws.col_values(header.index("no_do") + 1))}
    hilang = [n for n in peta if str(n) not in posisi]
    if hilang:
        raise KeyError("surat jalan tidak ditemukan di sheet: " + ", ".join(map(str, hilang)))
    waktu = sekarang().isoformat(timespec="seconds")
    data = []
    for n, id_po in peta.items():
        isi = {"id_po_dok": str(id_po), "ditautkan_oleh": oleh if id_po else "", "ditautkan_pada": waktu if id_po else ""}
        data += [{"range": f"{_huruf(header.index(k) + 1)}{posisi[str(n)]}", "values": [[v]]} for k, v in isi.items()]
    ws.batch_update(data, value_input_option="RAW")


# ---------- aturan bisnis (murni, tanpa Sheets) ----------

def batal(sj):
    return bool(str(sj.get("tglbatal", "")).strip())


def real(sj):
    return str(sj.get("flag_real", "")).strip().upper() == "Y"


def ke_kg(df, kolom, faktor):
    """DataFrame teks: kolom jumlah (bag/drum) dikalikan `faktor` menjadi kg; sel kosong tetap kosong. faktor 1 = tidak berubah."""
    if faktor == 1:
        return df
    df = df.copy()
    for k in kolom:
        if k in df.columns:
            def _kali(v):
                if str(v).strip() == "":
                    return v
                x = angka(v) * faktor
                return str(int(x)) if x == int(x) else str(round(x, 3))
            df[k] = df[k].map(_kali)
    return df


def kg_kirim(sj):
    return angka(sj.get("qbersih_m"))


def kg_bongkar(sj):
    return angka(sj.get("qbersih_b"))


def kg_hitung(sj):
    """Tonase yang dihitung ke PO: hasil bongkar bila sudah direalisasi dan terisi, selain itu tonase saat kirim."""
    b = kg_bongkar(sj)
    return b if real(sj) and b > 0 else kg_kirim(sj)


def selisih_persen(sj):
    """(kirim - bongkar) / kirim * 100 untuk surat jalan yang sudah direalisasi; None bila belum bisa dihitung."""
    k, b = kg_kirim(sj), kg_bongkar(sj)
    if not real(sj) or k <= 0 or b <= 0:
        return None
    return (k - b) / k * 100


def kg_po(po):
    """Kuantitas PO dalam kg dari kolom kuantitas + satuan di tab Dokumen; None bila tidak ada."""
    q = angka(po.get("kuantitas"), None)
    if not q:
        return None
    s = str(po.get("satuan", "")).strip().lower()
    if s in ("ton", "tonase", "mt"):
        return q * 1000
    if s in ("kg", "kilogram", "kgs"):
        return q
    if s in ("", "-"):
        return q * 1000 if q < 1000 else q  # tanpa satuan: angka kecil dianggap ton
    return None  # m3, liter, dst. tidak bisa dibandingkan dengan kg


def daftar_po(dokumen):
    """Baris tab Dokumen berjenis PO (belum dihapus) -> list dict siap pakai."""
    hasil = []
    for d in dokumen:
        if str(d.get("jenis")) != "PO" or str(d.get("dihapus_pada", "")).strip():
            continue
        hasil.append({"id": str(d.get("id")), "no_po": str(d.get("no_dokumen", "")), "customer": str(d.get("nama_customer", "")),
                      "kunci": kunci_nama(d.get("nama_customer", "")), "tanggal": str(d.get("tanggal_dokumen", "")),
                      "kg": kg_po(d), "harga": angka(d.get("harga_per_kg")), "aspal": str(d.get("jenis_aspal", "")),
                      "nilai": angka(d.get("nilai"))})
    return hasil


def _sama_customer(a, b):
    return bool(a) and bool(b) and (a == b or a in b or b in a)


def _kata_aspal(teks):
    return {w for w in re.findall(r"[A-Z0-9]+", str(teks).upper()) if w not in ("ASPAL", "CURAH", "DRUM")}


def _no(x):
    return re.sub(r"[^A-Z0-9]", "", str(x).upper())


def tautan_nomor_po(sj_list, mhn, pos):
    """Tautan surat jalan -> PO yang pasti, dari nomor PO di permohonan kwitansi (ref_no, dikaitkan lewat no_spb = no_do)
    yang sama persis dengan nomor dokumen PO di menu Dokumen (huruf besar/kecil, spasi, dan tanda baca diabaikan;
    bila nomor sama dipakai beberapa customer, customer juga harus cocok).
    Mengembalikan (cocok, belum_ada, bentrok):
      cocok     {no_do: id PO} untuk surat jalan yang belum ditautkan,
      belum_ada [(ref_no, customer, [no_do, ...])] nomor PO di permohonan yang belum diunggah ke menu Dokumen,
      bentrok   [(no_do, id PO tertaut, id PO menurut nomor permohonan)] tautan manual yang beda dengan permohonan."""
    ref = {}
    for m in mhn:
        r = str(m.get("ref_no", "")).strip()
        if r and str(m.get("no_spb", "")).strip():
            ref.setdefault(str(m["no_spb"]).strip(), r)
    indeks = {}
    for p in pos:
        indeks.setdefault(_no(p["no_po"]), []).append(p)
    cocok, hilang, bentrok = {}, {}, []
    for s in sj_list:
        if batal(s):
            continue
        no = str(s.get("no_do", "")).strip()
        r = ref.get(no)
        if not r:
            continue
        kand = indeks.get(_no(r), [])
        if len(kand) > 1:
            kunci = kunci_nama(s.get("n_cus", ""))
            kand = [p for p in kand if _sama_customer(kunci, p["kunci"])]
        if len(kand) != 1:
            if not kand:
                hilang.setdefault(r, [str(s.get("n_cus", "")), []])[1].append(no)
            continue
        tertaut = str(s.get("id_po_dok", "")).strip()
        if not tertaut:
            cocok[no] = kand[0]["id"]
        elif tertaut != kand[0]["id"]:
            bentrok.append((no, tertaut, kand[0]["id"]))
    return cocok, [(r, v[0], v[1]) for r, v in hilang.items()], bentrok


def terkirim_per_po(sj_list):
    """{id_po_dok: kg} dari surat jalan yang sudah ditautkan dan tidak batal."""
    t = {}
    for s in sj_list:
        i = str(s.get("id_po_dok", "")).strip()
        if i and not batal(s):
            t[i] = t.get(i, 0.0) + kg_hitung(s)
    return t


def saran_massal(belum, pos, terkirim):
    """Saran PO untuk surat jalan yang belum ditautkan: {no_do: (id_po, yakin, jumlah_kandidat)}.
    Syarat: customer sama. Urutan pilihan: harga cocok, aspal cocok, PO tertua yang masih ada sisa.
    Sisa PO dihitung ikut saran sebelumnya (berurutan menurut tgl_do), jadi PO yang sudah penuh tidak disarankan lagi.
    yakin = harga cocok, atau satu-satunya kandidat."""
    sisa = {p["id"]: (p["kg"] - terkirim.get(p["id"], 0.0)) if p["kg"] else None for p in pos}
    hasil = {}
    for s in sorted((x for x in belum if not batal(x)), key=lambda x: (str(x.get("tgl_do")), str(x.get("no_do")))):
        kunci = kunci_nama(s.get("n_cus", ""))
        harga = angka(s.get("harga_po"))
        kata = _kata_aspal(s.get("eks_brg", ""))
        kand = []
        for p in pos:
            if not _sama_customer(kunci, p["kunci"]):
                continue
            skor = 0
            if harga and p["harga"] and abs(harga - p["harga"]) < 1:
                skor += 4
            if kata and kata & _kata_aspal(p["aspal"]):
                skor += 2
            if p["tanggal"] and str(s.get("tgl_do")) >= p["tanggal"]:
                skor += 1
            if sisa[p["id"]] is None or sisa[p["id"]] > 0:
                skor += 3
            kand.append((-skor, p["tanggal"] or "9999", p["id"], skor >= 4 and harga and p["harga"] and abs(harga - p["harga"]) < 1))
        if not kand:
            continue
        kand.sort()
        _, _, id_po, harga_cocok = kand[0]
        hasil[str(s["no_do"])] = (id_po, bool(harga_cocok) or len(kand) == 1, len(kand))
        if sisa[id_po] is not None:
            sisa[id_po] -= kg_hitung(s)
    return hasil


def ringkas_po(pos, sj_list, toleransi_persen=1.0):
    """Satu baris per PO: kg PO, terkirim, sisa, persen, nilai terkirim, status."""
    per = {}
    for s in sj_list:
        i = str(s.get("id_po_dok", "")).strip()
        if i and not batal(s):
            per.setdefault(i, []).append(s)
    hasil = []
    for p in pos:
        ss = per.get(p["id"], [])
        kg = sum(kg_hitung(s) for s in ss)
        nilai = sum(kg_hitung(s) * (angka(s.get("harga_po")) or p["harga"]) for s in ss)
        sisa = None if p["kg"] is None else p["kg"] - kg
        if p["kg"] is None:
            status = "Qty PO belum terbaca" if ss else "Belum kirim"
        elif not ss:
            status = "Belum kirim"
        elif sisa > p["kg"] * toleransi_persen / 100:
            status = "Berjalan"
        elif sisa >= -p["kg"] * toleransi_persen / 100:
            status = "Selesai"
        else:
            status = "Lebih kirim"
        hasil.append({"id": p["id"], "no_po": p["no_po"], "customer": p["customer"], "tanggal": p["tanggal"], "kg_po": p["kg"],
                      "harga": p["harga"], "nilai_po": p["nilai"], "rit": len(ss), "kg_terkirim": kg, "sisa_kg": sisa,
                      "persen": (kg / p["kg"] * 100) if p["kg"] else None, "nilai_terkirim": nilai, "status": status})
    return hasil
