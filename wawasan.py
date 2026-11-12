"""Menu Wawasan (khusus admin): data pasar eksternal (schema `pasar`, diisi pengumpul harian) + info internal
yang diinput manual atau diunggah sebagai file. Semua info internal ikut ditulis ke pasar.dokumen supaya
chatbot/analisa membaca satu sumber untuk data eksternal dan internal.

Tabel baru: pasar.info (satu info) dan pasar.lampiran (file asli + metode baca). Lihat buat_tabel_wawasan.sql.
"""
import contextlib
import hashlib
import io
import json
import re
import zipfile
from datetime import date, timedelta

import pandas as pd
import streamlit as st

MAKS_MB = 10
MAKS_TEKS = 60000      # batas teks hasil baca per file yang disimpan
KATEGORI = ["Harga pesaing", "Info proyek / tender", "Kebijakan / regulasi", "Pasokan / stok / kapal",
            "Kondisi lapangan", "Info pelanggan", "Lainnya"]
KEYAKINAN = ["Sumber langsung (terpercaya)", "Kabar / belum terverifikasi"]
JENIS_FILE = ["pdf", "docx", "xlsx", "xls", "csv", "txt", "jpg", "jpeg", "png"]
KELOMPOK_NAMA = {"energi": "Energi (minyak, gas)", "bunker": "Bunker kapal", "aspal": "Aspal / bitumen", "kurs": "Kurs",
                 "bbm": "BBM (Dexlite)", "makro": "Makro Indonesia", "lainnya": "Lainnya"}
PROMPT_BACA = ("Salin seluruh teks yang terbaca dari dokumen ini apa adanya (tabel dijadikan baris teks, kolom dipisah ' | '). "
               "Setelah itu tulis baris 'RINGKASAN:' diikuti 3-5 kalimat bahasa Indonesia tentang isi pentingnya: "
               "tanggal, pihak, produk, angka harga/volume/pasokan. Jangan menambah informasi yang tidak ada di dokumen.")


# ------------------------------------------------------------------ database
def _dsn():
    from pgsheet import bersihkan_dsn
    return bersihkan_dsn(st.secrets["database_url"])


@contextlib.contextmanager
def _sambung(dsn):
    import psycopg2
    con = psycopg2.connect(dsn, connect_timeout=15)
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def _ambil(dsn, sql, params=None):
    """Hasil query sebagai list dict."""
    from psycopg2 import extras
    with _sambung(dsn) as con, con.cursor(cursor_factory=extras.RealDictCursor) as cur:
        cur.execute(sql, params or ())
        return [dict(r) for r in cur.fetchall()]


@st.cache_data(ttl=300, show_spinner=False)
def data_harga(dsn, hari):
    r = _ambil(dsn, "select h.tanggal, h.seri, h.nilai::float8 as nilai, h.satuan, h.sumber, coalesce(s.kelompok, 'lainnya') as kelompok "
                    "from pasar.harga h left join pasar.seri s on s.seri = h.seri where h.tanggal >= %s order by h.tanggal",
               (date.today() - timedelta(days=hari),))
    df = pd.DataFrame(r, columns=["tanggal", "seri", "nilai", "satuan", "sumber", "kelompok"])
    df["tanggal"] = pd.to_datetime(df["tanggal"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def data_berita(dsn, hari):
    return _ambil(dsn, "select tgl, judul, sumber, tautan, topik from pasar.berita "
                       "where tgl >= now() - make_interval(days => %s) order by tgl desc limit 5000", (hari,))


@st.cache_data(ttl=120, show_spinner=False)
def data_status(dsn):
    return _ambil(dsn, "select distinct on (sumber) sumber, ok, baris, pesan, waktu from pasar.status order by sumber, waktu desc")


def data_info(dsn, kategori=None, keyakinan=None, cari=None):
    sql = ("select i.id, i.tanggal, i.judul, i.kategori, i.sumber, i.keyakinan, i.catatan, i.dibuat_oleh, i.dibuat, "
           "(select count(*) from pasar.lampiran l where l.info_id = i.id) as n_file from pasar.info i where true")
    p = []
    if kategori:
        sql += " and i.kategori = %s"
        p.append(kategori)
    if keyakinan:
        sql += " and i.keyakinan = %s"
        p.append(keyakinan)
    if cari:
        sql += " and (i.judul ilike %s or i.catatan ilike %s or i.isi_file ilike %s or i.sumber ilike %s)"
        p += ["%" + cari + "%"] * 4
    return _ambil(dsn, sql + " order by i.tanggal desc, i.id desc limit 300", p)


# ------------------------------------------------------------------ membaca isi file
def _teks_pdf(data):
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data))
    hal = [(p.extract_text() or "").strip() for p in r.pages[:60]]
    return "\n\n".join(h for h in hal if h), len(r.pages)


def _teks_docx(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        x = z.read("word/document.xml").decode("utf-8", errors="replace")
    x = re.sub(r"</w:p>", "\n", x)
    x = re.sub(r"<w:tab/>", "\t", x)
    x = re.sub(r"<[^>]+>", "", x)
    import html
    return html.unescape(x).strip()


def _teks_xlsx(data):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets[:10]:
        out.append(f"## Sheet: {ws.title}")
        for i, baris in enumerate(ws.iter_rows(values_only=True)):
            if i >= 300:
                out.append("... (dipotong)")
                break
            sel = ["" if v is None else str(v) for v in baris[:30]]
            if any(s.strip() for s in sel):
                out.append(" | ".join(sel).rstrip(" |"))
    return "\n".join(out)


def _teks_xls(data):
    import xlrd
    wb = xlrd.open_workbook(file_contents=data)
    out = []
    for sh in wb.sheets()[:10]:
        out.append(f"## Sheet: {sh.name}")
        for i in range(min(sh.nrows, 300)):
            out.append(" | ".join(str(c) for c in sh.row_values(i)[:30]))
    return "\n".join(out)


def _ocr_lokal(data):
    import pytesseract
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("L")
    try:
        return pytesseract.image_to_string(img, lang="ind+eng").strip()
    except Exception:
        return pytesseract.image_to_string(img).strip()


def _baca_claude(ai, model, data, nama):
    from baca_dokumen import siapkan_berkas
    blok = siapkan_berkas(data, nama)
    resp = ai.messages.create(model=model, max_tokens=4000,
                              messages=[{"role": "user", "content": [blok, {"type": "text", "text": PROMPT_BACA}]}])
    return "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text").strip()


def baca_berkas(data, nama, ai=None, model=None):
    """(teks, metode, catatan). Teks berbasis file dibaca lokal; scan dan foto dengan Claude bila tersedia, jika tidak OCR lokal."""
    eks = str(nama).rsplit(".", 1)[-1].lower()
    catatan = ""
    try:
        if eks == "pdf":
            teks, n_hal = _teks_pdf(data)
            if len(teks) >= 40 * max(1, min(n_hal, 60)):
                return teks, "teks PDF", ""
            # PDF hasil scan: sedikit/tidak ada teks
            if ai is not None:
                try:
                    return _baca_claude(ai, model, data, nama), "Claude (PDF scan)", ""
                except Exception as e:   # noqa: BLE001
                    catatan = f"Claude gagal ({str(e)[:80]})."
            return teks, "teks PDF (sedikit)", (catatan + " PDF ini tampaknya hasil scan; isinya belum terbaca penuh.").strip()
        if eks == "docx":
            return _teks_docx(data), "Word", ""
        if eks == "xlsx":
            return _teks_xlsx(data), "Excel", ""
        if eks == "xls":
            return _teks_xls(data), "Excel", ""
        if eks in ("csv", "txt"):
            for enc in ("utf-8-sig", "latin-1"):
                try:
                    return data.decode(enc), "teks", ""
                except UnicodeDecodeError:
                    pass
        if eks in ("jpg", "jpeg", "png"):
            if ai is not None:
                try:
                    return _baca_claude(ai, model, data, nama), "Claude (gambar)", ""
                except Exception as e:   # noqa: BLE001
                    catatan = f"Claude gagal ({str(e)[:80]}); dipakai OCR lokal."
            try:
                return _ocr_lokal(data), "OCR lokal", catatan
            except Exception as e:   # noqa: BLE001
                return "", "tidak terbaca", f"{catatan} OCR lokal gagal ({str(e)[:60]})".strip()
    except Exception as e:   # noqa: BLE001
        return "", "tidak terbaca", f"Gagal membaca file: {str(e)[:100]}"
    return "", "tidak terbaca", "Jenis file belum didukung."


# ------------------------------------------------------------------ ekstraksi isian otomatis
FAKTA_KOLOM = ["produk", "harga", "satuan", "wilayah", "tanggal_berlaku", "pihak", "volume", "keterangan"]
PROMPT_EKSTRAK = (
    "Anda membantu admin perusahaan aspal curah mencatat info pasar dari sebuah dokumen. Keluarkan HANYA satu objek JSON "
    "dengan kunci berikut (kosongkan atau null bila tidak ada di dokumen; jangan mengarang):\n"
    '"tanggal" (YYYY-MM-DD; tanggal dokumen/info), "judul" (maks 100 karakter), '
    '"kategori" (salah satu dari: ' + "; ".join(KATEGORI) + '), "sumber" (penerbit atau pihak pengirim dokumen), '
    '"ringkasan" (3-5 kalimat bahasa Indonesia, hanya dari isi dokumen), '
    '"fakta" (daftar objek, satu per butir harga/pasokan, kunci: produk, harga (angka saja tanpa pemisah ribuan), satuan, wilayah, '
    "tanggal_berlaku (YYYY-MM-DD atau null), pihak, volume (teks), keterangan), "
    '"ragu" (daftar nama kunci di atas yang tebakannya tidak pasti).')
BULAN_ID = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7, "agustus": 8, "september": 9,
            "oktober": 10, "november": 11, "desember": 12, "january": 1, "february": 2, "march": 3, "may": 5, "june": 6, "july": 7,
            "august": 8, "october": 10, "december": 12}


def _tgl_iso(x):
    s = str(x or "").strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _angka(x):
    """'17.500' -> 17500; '17.250,5' -> 17250.5; '17,5' -> 17.5; 'Rp 17,500' -> 17500."""
    if x is None or x == "":
        return None
    if isinstance(x, (int, float)):
        return float(x)
    t = re.sub(r"[^\d,.\-]", "", str(x))
    if not re.search(r"\d", t):
        return None
    if "." in t and "," in t:
        desimal = "." if t.rfind(".") > t.rfind(",") else ","
        t = t.replace("," if desimal == "." else ".", "")
        t = t.replace(desimal, ".")
    else:
        for sep in (",", "."):
            if sep in t:
                bagian = t.split(sep)
                ribuan = len(bagian) > 2 or (len(bagian[-1]) == 3 and 1 <= len(bagian[0].lstrip("-")) <= 3)
                t = t.replace(sep, "") if ribuan else t.replace(sep, ".")
                break
    try:
        return float(t)
    except ValueError:
        return None


def _heuristik(teks, nama):
    """Tebakan sederhana tanpa AI: judul = baris pertama, tanggal = tanggal pertama yang ditemukan."""
    baris = [b.strip() for b in (teks or "").splitlines() if len(b.strip()) >= 6]
    judul = (baris[0][:100] if baris else nama.rsplit(".", 1)[0][:100])
    tgl = None
    m = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\s+(20\d{2})\b", teks or "")
    if m and m.group(2).lower() in BULAN_ID:
        try:
            tgl = date(int(m.group(3)), BULAN_ID[m.group(2).lower()], int(m.group(1)))
        except ValueError:
            tgl = None
    if tgl is None:
        m = re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})\b", teks or "")
        if m:
            try:
                tgl = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            except ValueError:
                tgl = None
    ring = " ".join(baris[:6])[:500]
    return {"tanggal": tgl, "judul": judul, "kategori": None, "sumber": "", "ringkasan": ring, "fakta": [],
            "ragu": ["tanggal", "kategori", "sumber"], "metode_ekstrak": "tebakan sederhana (tanpa AI)"}


def _bersihkan_hasil(d):
    kat = d.get("kategori")
    fakta = []
    for f in d.get("fakta") or []:
        if not isinstance(f, dict):
            continue
        baris = {k: ("" if f.get(k) is None else f.get(k)) for k in FAKTA_KOLOM}
        baris["harga"] = _angka(f.get("harga"))
        baris["tanggal_berlaku"] = str(f.get("tanggal_berlaku") or "")[:10]
        if any(str(v).strip() for v in baris.values() if v is not None):
            fakta.append(baris)
    return {"tanggal": _tgl_iso(d.get("tanggal")), "judul": str(d.get("judul") or "").strip()[:100],
            "kategori": kat if kat in KATEGORI else None, "sumber": str(d.get("sumber") or "").strip(),
            "ringkasan": str(d.get("ringkasan") or "").strip(), "fakta": fakta,
            "ragu": [k for k in (d.get("ragu") or []) if isinstance(k, str)]}


def ekstrak(data, nama, ai=None, model=None, lokal_saja=False):
    """Baca satu file lalu isi isian: {teks, metode_baca, catatan, tanggal, judul, kategori, sumber, ringkasan, fakta, ragu, metode_ekstrak}.
    lokal_saja=True: isi file tidak dikirim ke Claude."""
    pakai_ai = ai is not None and not lokal_saja
    teks, metode, cat = baca_berkas(data, nama, None, None)     # baca lokal dulu (gratis)
    hasil = None
    if pakai_ai:
        try:
            from baca_dokumen import ambil_json, siapkan_berkas
            if len(teks) >= 200:
                isi = [{"type": "text", "text": "DOKUMEN (" + nama + "):\n" + teks[:30000] + "\n\n" + PROMPT_EKSTRAK}]
                maks = 1800
            else:   # scan / foto: kirim file; minta juga transkrip
                isi = [siapkan_berkas(data, nama), {"type": "text", "text": PROMPT_EKSTRAK + ' Tambahkan kunci "teks_lengkap": salinan seluruh teks yang terbaca.'}]
                maks = 4000
            resp = ai.messages.create(model=model, max_tokens=maks, messages=[{"role": "user", "content": isi}])
            balasan = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
            mentah = ambil_json(balasan)
            hasil = _bersihkan_hasil(mentah)
            hasil["metode_ekstrak"] = "Claude"
            if len(teks) < 200 and mentah.get("teks_lengkap"):
                teks, metode = str(mentah["teks_lengkap"]), "Claude (scan/gambar)"
        except Exception as e:   # noqa: BLE001
            cat = (cat + " " if cat else "") + f"Claude gagal ({str(e)[:90]}); dipakai tebakan sederhana."
    if hasil is None:
        if len(teks) < 200 and str(nama).rsplit(".", 1)[-1].lower() in ("jpg", "jpeg", "png", "pdf") and not teks:
            teks, metode2, cat2 = baca_berkas(data, nama, None, None)
            cat = (cat + " " + cat2).strip()
        hasil = _heuristik(teks, nama)
    hasil.update({"teks": (teks or "")[:MAKS_TEKS], "metode_baca": metode, "catatan": cat})
    return hasil


# ------------------------------------------------------------------ menyimpan info internal
def _isi_dokumen(catatan, isi_file, fakta):
    bagian = [catatan or ""]
    if fakta:
        bagian.append("Fakta: " + "; ".join(
            ", ".join(f"{k} {f[k]}" for k in FAKTA_KOLOM if f.get(k) not in (None, "")) for f in fakta))
    bagian.append((isi_file or "")[:20000])
    return "\n\n".join(x for x in bagian if x.strip())


def _tulis_dokumen(cur, id_, tgl, judul, catatan, isi_file, fakta, kategori, sumber, keyakinan, nama_file):
    meta = {"keyakinan": keyakinan, "kategori": kategori, "info_id": id_, "lampiran": nama_file, "fakta": fakta}
    cur.execute("insert into pasar.dokumen (kunci, jenis, tanggal, judul, isi, topik, sumber, tautan, meta) "
                "values (%s,'internal',%s,%s,%s,%s,%s,NULL,%s::jsonb) on conflict (kunci) do update set "
                "tanggal = excluded.tanggal, judul = excluded.judul, isi = excluded.isi, topik = excluded.topik, "
                "sumber = excluded.sumber, meta = excluded.meta",
                (f"info:{id_}", tgl, judul, _isi_dokumen(catatan, isi_file, fakta) or judul, kategori, sumber or "internal",
                 json.dumps(meta, default=str)))


def simpan_info(dsn, rec, berkas, oleh):
    """rec: tanggal, judul, kategori, sumber, keyakinan, catatan, fakta. berkas: [(nama, data, teks, metode, hasil)]. Mengembalikan id."""
    import psycopg2
    isi_file = "\n\n".join(f"[{b[0]}]\n{b[2]}" for b in berkas if b[2])[:MAKS_TEKS * 2]
    with _sambung(dsn) as con, con.cursor() as cur:
        cur.execute("insert into pasar.info (tanggal, judul, kategori, sumber, keyakinan, catatan, isi_file, fakta, dibuat_oleh) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s) returning id",
                    (rec["tanggal"], rec["judul"], rec["kategori"], rec["sumber"], rec["keyakinan"], rec["catatan"], isi_file,
                     json.dumps(rec.get("fakta") or [], default=str), oleh))
        id_ = cur.fetchone()[0]
        for nama, data, teks, metode, hasil in berkas:
            cur.execute("insert into pasar.lampiran (info_id, nama_file, tipe, ukuran, sha256, metode_baca, isi, hasil) "
                        "values (%s,%s,%s,%s,%s,%s,%s,%s::jsonb)",
                        (id_, nama, nama.rsplit(".", 1)[-1].lower(), len(data), hashlib.sha256(data).hexdigest(), metode,
                         psycopg2.Binary(data), json.dumps(hasil or {}, default=str)))
        _tulis_dokumen(cur, id_, rec["tanggal"], rec["judul"], rec["catatan"], isi_file, rec.get("fakta") or [],
                       rec["kategori"], rec["sumber"], rec["keyakinan"], [b[0] for b in berkas])
    return id_


def perbarui_hasil(dsn, id_, isi_file, fakta, catatan_baru=None):
    """Terapkan hasil baca ulang: perbarui teks file dan fakta (catatan hanya bila catatan_baru diberikan) lalu sinkronkan ke pasar.dokumen."""
    with _sambung(dsn) as con, con.cursor() as cur:
        if catatan_baru is not None:
            cur.execute("update pasar.info set isi_file = %s, fakta = %s::jsonb, catatan = %s where id = %s",
                        (isi_file, json.dumps(fakta, default=str), catatan_baru, id_))
        else:
            cur.execute("update pasar.info set isi_file = %s, fakta = %s::jsonb where id = %s", (isi_file, json.dumps(fakta, default=str), id_))
        cur.execute("select tanggal, judul, catatan, kategori, sumber, keyakinan from pasar.info where id = %s", (id_,))
        tgl, judul, catatan, kat, sumber, yak = cur.fetchone()
        cur.execute("select nama_file from pasar.lampiran where info_id = %s order by id", (id_,))
        nama = [r[0] for r in cur.fetchall()]
        _tulis_dokumen(cur, id_, tgl, judul, catatan, isi_file, fakta, kat, sumber, yak, nama)


def hapus_info(dsn, id_):
    with _sambung(dsn) as con, con.cursor() as cur:
        cur.execute("delete from pasar.dokumen where kunci = %s", (f"info:{id_}",))
        cur.execute("delete from pasar.info where id = %s", (id_,))


def _sudah_ada(dsn, sha):
    r = _ambil(dsn, "select i.id, i.judul from pasar.lampiran l join pasar.info i on i.id = l.info_id where l.sha256 = %s limit 1", (sha,))
    return r[0] if r else None


# ------------------------------------------------------------------ tampilan
def _fmt(x):
    if x is None or pd.isna(x):
        return "-"
    return f"{x:,.2f}".rstrip("0").rstrip(".") if abs(x) < 1000 else f"{x:,.0f}"


def _perubahan(df, hari_bandingkan=7):
    """Per seri: nilai terbaru, tanggalnya, nilai ~7 hari sebelumnya, % perubahan."""
    baris = []
    for seri, g in df.groupby("seri"):
        g = g.dropna(subset=["nilai"]).sort_values("tanggal")
        if g.empty:
            continue
        akhir = g.iloc[-1]
        lama = g[g["tanggal"] <= akhir["tanggal"] - pd.Timedelta(days=hari_bandingkan)]
        pembanding = lama.iloc[-1]["nilai"] if not lama.empty else None
        pct = (akhir["nilai"] / pembanding - 1) * 100 if pembanding else None
        baris.append({"seri": seri, "satuan": akhir["satuan"], "tanggal": akhir["tanggal"].date(), "terbaru": akhir["nilai"],
                      "pembanding": pembanding, "perubahan_pct": pct, "kelompok": akhir["kelompok"], "sumber": akhir["sumber"]})
    return pd.DataFrame(baris)


@st.cache_data(ttl=300, show_spinner=False)
def data_pertamina(dsn):
    r = _ambil(dsn, "select berlaku, jenis, produk, harga::float8 as harga from crm.hargapertamina order by berlaku", None)
    df = pd.DataFrame(r, columns=["berlaku", "jenis", "produk", "harga"])
    df["berlaku"] = pd.to_datetime(df["berlaku"], errors="coerce")
    return df.dropna(subset=["berlaku", "harga"])


def _pertamina(dsn):
    """Harga publish aspal Pertamina (Rp/MT) dari menu Kalkulasi Harga: periode terbaru dan perubahannya."""
    try:
        df = data_pertamina(dsn)
    except Exception as e:
        st.caption(f"Harga publish Pertamina belum bisa dibaca: {e}")
        return
    st.markdown("**Harga publish aspal Pertamina (Rp/MT)**")
    if df.empty:
        st.caption("Belum ada data harga publish Pertamina di menu Kalkulasi Harga.")
        return
    jenis = st.radio("Jenis harga", sorted(df["jenis"].unique()), horizontal=True, key="wa_pert_jenis")
    d = df[df["jenis"] == jenis]
    periode = sorted(d["berlaku"].unique())
    akhir = periode[-1]
    sebelum = periode[-2] if len(periode) > 1 else None
    baris = []
    for prod, g in d.groupby("produk"):
        g = g.set_index("berlaku")["harga"]
        if akhir not in g.index:
            continue
        now = g[akhir]
        lama = g.get(sebelum) if sebelum is not None else None
        sel = (now - lama) if lama is not None and not pd.isna(lama) else None
        baris.append({"Produk": prod, "Berlaku": pd.Timestamp(akhir).date(), "Harga": f"{now:,.0f}".replace(",", "."),
                      "Periode sebelumnya": "-" if sel is None else f"{lama:,.0f}".replace(",", "."),
                      "Naik/turun": "-" if sel is None else f"{sel:+,.0f} ({sel / lama * 100:+.1f}%)".replace(",", ".")})
    st.dataframe(pd.DataFrame(baris), hide_index=True, width="stretch")
    st.caption("Wilayah Jawa Bagian Barat dan Tengah (Cilacap, Gresik), dari menu Kalkulasi Harga. Diubah di sana, bukan di sini.")


def _tab_pasar(dsn):
    import altair as alt
    hari = st.radio("Periode", [30, 90, 180, 365], index=1, horizontal=True, format_func=lambda d: f"{d} hari", key="wa_periode")
    df = data_harga(dsn, hari)
    if df.empty:
        st.info("Belum ada data harga pada periode ini.")
        _pertamina(dsn)
        return
    ring = _perubahan(df)
    harian = ring[ring["satuan"] != "%"] if not ring.empty else ring
    st.markdown("**Harga terbaru**")
    tab = harian.assign(
        Seri=harian["seri"], Satuan=harian["satuan"], Tanggal=harian["tanggal"],
        Terbaru=harian["terbaru"].map(_fmt), **{"7 hari lalu": harian["pembanding"].map(_fmt)},
        Perubahan=harian["perubahan_pct"].map(lambda v: "-" if v is None or pd.isna(v) else f"{v:+.1f}%"),
        Sumber=harian["sumber"])[["Seri", "Satuan", "Tanggal", "Terbaru", "7 hari lalu", "Perubahan", "Sumber"]]
    st.dataframe(tab, hide_index=True, width="stretch")
    st.caption("Perubahan dibanding nilai sekitar 7 hari sebelum tanggal terbaru. ")
    _pertamina(dsn)
    kel = sorted(k for k in df["kelompok"].unique() if k != "makro")
    if not kel:
        return
    pilih = st.selectbox("Grafik kelompok", kel, format_func=lambda k: KELOMPOK_NAMA.get(k, k), key="wa_kelompok")
    d = df[df["kelompok"] == pilih]
    seri_ada = sorted(d["seri"].unique())
    pilih_seri = st.multiselect("Seri", seri_ada, default=seri_ada, key="wa_seri_" + pilih)
    d = d[d["seri"].isin(pilih_seri)].dropna(subset=["nilai"])
    if d.empty:
        st.info("Pilih minimal satu seri.")
        return
    satuan = ", ".join(sorted(d["satuan"].dropna().unique()))
    grafik = (alt.Chart(d).mark_line(point=True)
              .encode(x=alt.X("tanggal:T", title=None), y=alt.Y("nilai:Q", scale=alt.Scale(zero=False), title=satuan),
                      color=alt.Color("seri:N", title=None, legend=alt.Legend(orient="bottom")),
                      tooltip=["seri", alt.Tooltip("tanggal:T", format="%d-%m-%Y"), alt.Tooltip("nilai:Q", format=",.2f"), "satuan"])
              .properties(height=340))
    st.altair_chart(grafik, width="stretch")
    makro = df[df["kelompok"] == "makro"]
    if not makro.empty:
        with st.expander("Indikator makro Indonesia (tahunan)"):
            m = makro.sort_values("tanggal", ascending=False).assign(Tahun=lambda x: x["tanggal"].dt.year)
            st.dataframe(m[["Tahun", "seri", "nilai", "satuan", "sumber"]], hide_index=True, width="stretch")


def _tab_berita(dsn):
    c1, c2, c3 = st.columns([1, 1, 2])
    hari = c1.selectbox("Periode", [7, 14, 30, 60], index=1, format_func=lambda d: f"{d} hari terakhir", key="wa_b_hari")
    berita = data_berita(dsn, hari)
    topik = sorted({b["topik"] for b in berita if b["topik"]})
    pilih = c2.selectbox("Topik", ["Semua"] + topik, key="wa_b_topik")
    cari = c3.text_input("Cari judul atau sumber", key="wa_b_cari").strip().lower()
    daftar = [b for b in berita if (pilih == "Semua" or b["topik"] == pilih)
              and (not cari or cari in (b["judul"] or "").lower() or cari in (b["sumber"] or "").lower())]
    per_hal = 50
    jml_hal = max(1, -(-len(daftar) // per_hal))
    tanda = (hari, pilih, cari)
    if st.session_state.get("wa_b_tanda") != tanda:   # filter berubah -> kembali ke halaman 1
        st.session_state["wa_b_tanda"] = tanda
        st.session_state["wa_b_hal"] = 1
    hal = min(max(int(st.session_state.get("wa_b_hal", 1)), 1), jml_hal)
    st.session_state["wa_b_hal"] = hal

    def _ke(h):
        st.session_state["wa_b_hal"] = h

    st.caption(f"{len(daftar)} berita · halaman {hal} dari {jml_hal}")
    for b in daftar[(hal - 1) * per_hal: hal * per_hal]:
        tgl = pd.Timestamp(b["tgl"]).tz_convert("Asia/Jakarta").strftime("%d-%m-%Y %H:%M") if b["tgl"] else ""
        st.markdown(f"**[{b['judul']}]({b['tautan']})**  \n<small>{tgl} · {b['sumber'] or '-'} · {b['topik'] or '-'}</small>", unsafe_allow_html=True)
    if jml_hal > 1:
        n1, n2, n3 = st.columns([1, 1, 1])
        n1.button("← Sebelumnya", key="wa_b_prev", disabled=hal <= 1, on_click=_ke, args=(hal - 1,), width="stretch")
        n2.markdown(f"<div style='text-align:center;padding-top:0.4rem'>{hal} / {jml_hal}</div>", unsafe_allow_html=True)
        n3.button("Berikutnya →", key="wa_b_next", disabled=hal >= jml_hal, on_click=_ke, args=(hal + 1,), width="stretch")


def _pakai(i):
    """Callback tombol: isi form dari hasil baca file ke-i (harus lewat callback agar nilai widget boleh diubah)."""
    h = st.session_state["wa_hasil"][i]
    e = h["ekstrak"]
    s = st.session_state
    if e.get("tanggal"):
        s["wa_tgl"] = e["tanggal"]
    if e.get("judul"):
        s["wa_judul"] = e["judul"]
    if e.get("kategori") in KATEGORI:
        s["wa_kat"] = e["kategori"]
    if e.get("sumber"):
        s["wa_sumber"] = e["sumber"]
    s["wa_catatan"] = e.get("ringkasan") or s.get("wa_catatan", "")
    s["wa_fakta"] = e.get("fakta") or []
    s["wa_fv"] = s.get("wa_fv", 0) + 1
    s["wa_ragu"] = e.get("ragu") or []
    s["wa_dari"] = h["nama"]


def _reset_form():
    s = st.session_state
    for k in ("wa_hasil", "wa_fakta", "wa_ragu", "wa_dari", "wa_judul", "wa_sumber", "wa_catatan", "wa_kat", "wa_yak", "wa_tgl"):
        s.pop(k, None)
    s["wa_up_n"] = s.get("wa_up_n", 0) + 1
    s["wa_fv"] = s.get("wa_fv", 0) + 1


def _form_info(dsn, pengguna, ai, model):
    s = st.session_state
    s.setdefault("wa_up_n", 0)
    s.setdefault("wa_fv", 0)
    s.setdefault("wa_tgl", date.today())
    s.setdefault("wa_kat", KATEGORI[-1])
    s.setdefault("wa_yak", KEYAKINAN[1])
    s.setdefault("wa_mode", "Lokal (isi file tidak dikirim ke Claude)")
    st.markdown("**1. Unggah file (opsional) lalu baca otomatis**")
    files = st.file_uploader(f"Lampiran (maks. {MAKS_MB} MB per file; boleh beberapa)", type=JENIS_FILE, accept_multiple_files=True,
                             key=f"wa_files_{s['wa_up_n']}")
    c1, c2 = st.columns([2, 1])
    if ai is None:
        c1.caption("Claude tidak aktif (kunci belum diisi atau pembaca = lokal): file dibaca lokal, isian ditebak sederhana.")
        s["wa_mode"] = "Lokal (isi file tidak dikirim ke Claude)"
    mode_pilih = c1.radio("Cara membaca", ["Lokal (isi file tidak dikirim ke Claude)", "Otomatis dengan AI (Claude, lebih akurat)"],
                          key="wa_mode", disabled=ai is None, horizontal=False)
    lokal = ai is None or mode_pilih.startswith("Lokal")
    if c2.button("Baca & isi otomatis", disabled=not files, key="wa_baca"):
        hasil = []
        for f in files:
            data = f.getvalue()
            if len(data) > MAKS_MB * 1024 * 1024:
                hasil.append({"nama": f.name, "data": None, "ekstrak": {"teks": "", "metode_baca": "-", "catatan": f"Lebih dari {MAKS_MB} MB, dilewati."}})
                continue
            with st.spinner(f"Membaca {f.name} ..."):
                e = ekstrak(data, f.name, ai, model, lokal_saja=lokal)
            hasil.append({"nama": f.name, "data": data, "ekstrak": e})
        s["wa_hasil"] = hasil
        if hasil and hasil[0]["data"] is not None:
            _pakai(0)   # isi otomatis dari file pertama; bisa diganti lewat tombol di bawah
    for i, h in enumerate(s.get("wa_hasil", [])):
        e = h["ekstrak"]
        with st.expander(f"📎 {h['nama']} · dibaca: {e.get('metode_baca', '-')} · isian: {e.get('metode_ekstrak', '-')}", expanded=len(s["wa_hasil"]) > 1):
            if e.get("catatan"):
                st.warning(e["catatan"])
            if h["data"] is not None:
                st.write(f"**Judul:** {e.get('judul') or '-'}  \n**Tanggal:** {e.get('tanggal') or '-'}  \n"
                         f"**Kategori:** {e.get('kategori') or '-'}  \n**Sumber:** {e.get('sumber') or '-'}")
                st.write(e.get("ringkasan") or "")
                st.caption(f"{len(e.get('fakta') or [])} fakta ditemukan · {len(e.get('teks', '')):,} karakter terbaca".replace(",", "."))
                st.button("Pakai hasil ini untuk isian form", key=f"wa_pakai_{i}", on_click=_pakai, args=(i,))
    st.markdown("**2. Periksa dan lengkapi isian**")
    if s.get("wa_dari"):
        st.caption(f"Isian berasal dari file: {s['wa_dari']}.")
    if s.get("wa_ragu"):
        st.warning("Periksa dengan teliti (tebakan ragu): " + ", ".join(s["wa_ragu"]))
    a, b = st.columns([1, 2])
    a.date_input("Tanggal info", key="wa_tgl", format="DD/MM/YYYY")
    b.text_input("Judul", key="wa_judul")
    c, d = st.columns(2)
    c.selectbox("Kategori", KATEGORI, key="wa_kat")
    d.selectbox("Tingkat keyakinan", KEYAKINAN, key="wa_yak")
    st.text_input("Sumber info (siapa/dari mana)", key="wa_sumber", placeholder="contoh: Pertamina Patra Niaga / Pak Andi / grup WA")
    st.text_area("Catatan / ringkasan", key="wa_catatan", height=140)
    st.markdown("**Fakta berstruktur** (harga, volume, wilayah; boleh diubah atau ditambah)")
    kosong = pd.DataFrame(s.get("wa_fakta") or [], columns=FAKTA_KOLOM)
    fakta_df = st.data_editor(kosong, num_rows="dynamic", hide_index=True, width="stretch", key=f"wa_fakta_ed_{s['wa_fv']}",
                              column_config={"harga": st.column_config.NumberColumn("harga", format="%.2f"),
                                             "tanggal_berlaku": st.column_config.TextColumn("tanggal_berlaku", help="YYYY-MM-DD")})
    if st.button("Simpan info", type="primary", key="wa_simpan"):
        if not s.get("wa_judul", "").strip():
            st.error("Judul wajib diisi.")
            return
        if not s.get("wa_catatan", "").strip() and not files:
            st.error("Isi catatan atau unggah minimal satu file.")
            return
        hasil_map = {h["nama"]: h for h in s.get("wa_hasil", []) if h["data"] is not None}
        berkas, peringatan = [], []
        for f in files or []:
            data = f.getvalue()
            if len(data) > MAKS_MB * 1024 * 1024:
                peringatan.append(f"{f.name}: lebih dari {MAKS_MB} MB, dilewati.")
                continue
            ada = _sudah_ada(dsn, hashlib.sha256(data).hexdigest())
            if ada:
                peringatan.append(f"{f.name}: file yang sama sudah ada di info #{ada['id']} ({ada['judul']}), dilewati.")
                continue
            h = hasil_map.get(f.name)
            if h is None:   # belum dibaca: baca lokal sekarang
                e = ekstrak(data, f.name, None, None, lokal_saja=True)
            else:
                e = h["ekstrak"]
            if e.get("catatan"):
                peringatan.append(f"{f.name}: {e['catatan']}")
            ringkas = {k: (str(v) if isinstance(v, date) else v) for k, v in e.items() if k not in ("teks",)}
            berkas.append((f.name, data, e.get("teks", ""), e.get("metode_baca", ""), ringkas))
        fakta = []
        for r in fakta_df.fillna("").to_dict("records"):
            if any(str(v).strip() for v in r.values()):
                r["harga"] = _angka(r.get("harga"))
                fakta.append({k: ("" if r.get(k) is None else r.get(k)) for k in FAKTA_KOLOM})
        try:
            id_ = simpan_info(dsn, {"tanggal": s["wa_tgl"], "judul": s["wa_judul"].strip(), "kategori": s["wa_kat"], "sumber": s.get("wa_sumber", "").strip(),
                                    "keyakinan": s["wa_yak"], "catatan": s.get("wa_catatan", "").strip(), "fakta": fakta}, berkas,
                              (pengguna or {}).get("username", ""))
        except Exception as e:   # noqa: BLE001
            st.error(f"Gagal menyimpan: {e}")
            return
        _reset_form()
        s["pesan"] = f"Info #{id_} tersimpan" + (f" dengan {len(berkas)} lampiran." if berkas else ".") + (" " + " ".join(peringatan) if peringatan else "")
        st.rerun()


def _baca_ulang(dsn, id_, lamp, ai, model, pilih):
    """Baca ulang semua lampiran satu info dengan Claude (hanya atas permintaan), lalu tawarkan menerapkan hasilnya."""
    kunci = f"wa_ulang_{id_}"
    st.markdown("**Baca ulang dengan Claude**")
    if ai is None:
        st.caption("Claude tidak aktif (kunci belum diisi atau pembaca = lokal).")
        return
    st.caption("Memakai saldo API dan mengirim isi file ke Claude.")
    ya = st.checkbox("Saya paham, kirim file info ini ke Claude", key=f"wa_ulang_ya_{id_}")
    if st.button("Baca ulang", disabled=not ya or not lamp, key=f"wa_ulang_btn_{id_}"):
        hasil = []
        for l in lamp:
            with _sambung(dsn) as con, con.cursor() as cur:
                cur.execute("select isi from pasar.lampiran where id = %s", (l["id"],))
                data = bytes(cur.fetchone()[0])
            with st.spinner(f"Membaca {l['nama_file']} ..."):
                hasil.append({"nama": l["nama_file"], "ekstrak": ekstrak(data, l["nama_file"], ai, model, lokal_saja=False)})
        st.session_state[kunci] = hasil
    hasil = st.session_state.get(kunci)
    if not hasil:
        return
    for h in hasil:
        e = h["ekstrak"]
        st.write(f"**{h['nama']}** · isian: {e.get('metode_ekstrak', '-')} · {len(e.get('fakta') or [])} fakta")
        if e.get("catatan"):
            st.warning(e["catatan"])
        st.write(e.get("ringkasan") or "")
    sumber = st.selectbox("Pakai fakta dari file", [h["nama"] for h in hasil], key=f"wa_ulang_pil_{id_}")
    ganti = st.checkbox("Ganti catatan dengan ringkasan file ini", key=f"wa_ulang_cat_{id_}")
    if st.button("Terapkan ke info ini", key=f"wa_ulang_ok_{id_}"):
        pilihan = next(h for h in hasil if h["nama"] == sumber)["ekstrak"]
        isi = "\n\n".join(f"[{h['nama']}]\n{h['ekstrak'].get('teks', '')}" for h in hasil if h["ekstrak"].get("teks"))[:MAKS_TEKS * 2]
        perbarui_hasil(dsn, id_, isi, pilihan.get("fakta") or [], pilihan.get("ringkasan") if ganti else None)
        st.session_state.pop(kunci, None)
        st.session_state["pesan"] = f"Info #{id_} diperbarui."
        st.rerun()


def _daftar_info(dsn, ai=None, model=None):
    c1, c2, c3 = st.columns([1, 1, 2])
    kat = c1.selectbox("Kategori", ["Semua"] + KATEGORI, key="wa_i_kat")
    yak = c2.selectbox("Keyakinan", ["Semua"] + KEYAKINAN, key="wa_i_yak")
    cari = c3.text_input("Cari (judul, catatan, isi file, sumber)", key="wa_i_cari").strip()
    try:
        info = data_info(dsn, None if kat == "Semua" else kat, None if yak == "Semua" else yak, cari or None)
    except Exception as e:   # noqa: BLE001
        st.error(f"Tabel info internal belum siap: {e}")
        return
    st.caption(f"{len(info)} info")
    if not info:
        return
    st.dataframe(pd.DataFrame([{"#": i["id"], "Tanggal": i["tanggal"], "Judul": i["judul"], "Kategori": i["kategori"],
                                "Keyakinan": i["keyakinan"], "Sumber": i["sumber"], "File": i["n_file"]} for i in info]),
                 hide_index=True, width="stretch")
    pilih = st.selectbox("Buka info", info, format_func=lambda i: f"#{i['id']} · {i['tanggal']:%d-%m-%Y} · {i['judul']}", key="wa_i_buka")
    if not pilih:
        return
    st.markdown(f"### {pilih['judul']}")
    st.caption(f"{pilih['tanggal']:%d-%m-%Y} · {pilih['kategori'] or '-'} · {pilih['keyakinan'] or '-'} · sumber: {pilih['sumber'] or '-'} · "
               f"dicatat oleh {pilih['dibuat_oleh'] or '-'}")
    if pilih["catatan"]:
        st.write(pilih["catatan"])
    det = _ambil(dsn, "select isi_file, fakta from pasar.info where id = %s", (pilih["id"],))[0]
    if det["fakta"]:
        st.markdown("**Fakta berstruktur**")
        st.dataframe(pd.DataFrame(det["fakta"]), hide_index=True, width="stretch")
    lamp = _ambil(dsn, "select id, nama_file, ukuran, metode_baca from pasar.lampiran where info_id = %s order by id", (pilih["id"],))
    for l in lamp:
        a, b = st.columns([3, 1])
        a.write(f"📎 {l['nama_file']} · {l['ukuran'] / 1024:,.0f} KB · dibaca: {l['metode_baca'] or '-'}".replace(",", "."))
        with _sambung(dsn) as con, con.cursor() as cur:
            cur.execute("select isi from pasar.lampiran where id = %s", (l["id"],))
            data = bytes(cur.fetchone()[0])
        b.download_button("Unduh", data, file_name=l["nama_file"], key=f"wa_dl_{l['id']}")
    if lamp and det["isi_file"]:
        with st.expander("Teks yang terbaca dari file"):
            st.text(det["isi_file"][:20000])
    if lamp:
        with st.expander("Baca ulang dengan Claude"):
            _baca_ulang(dsn, pilih["id"], lamp, ai, model, pilih)
    with st.expander("Hapus info ini"):
        ya = st.checkbox("Saya yakin, hapus info dan semua lampirannya (tidak bisa dibatalkan)", key=f"wa_hapus_ya_{pilih['id']}")
        if st.button("Hapus", disabled=not ya, key=f"wa_hapus_{pilih['id']}"):
            hapus_info(dsn, pilih["id"])
            st.session_state["pesan"] = f"Info #{pilih['id']} dihapus."
            st.rerun()


def _tab_ringkasan(dsn):
    df = data_harga(dsn, 60)
    st.markdown("**Pergerakan harga (vs ± 7 hari lalu)**")
    ring = _perubahan(df) if not df.empty else pd.DataFrame()
    if not ring.empty:
        ring = ring[(ring["satuan"] != "%") & ring["perubahan_pct"].notna()].sort_values("perubahan_pct")
    if ring.empty:
        st.caption("Belum cukup data untuk membandingkan.")
    else:
        naik, turun = ring.tail(3).iloc[::-1], ring.head(3)
        a, b = st.columns(2)
        a.markdown("Naik terbesar")
        for _, r in naik.iterrows():
            a.write(f"▲ **{r['seri']}** {r['perubahan_pct']:+.1f}% → {_fmt(r['terbaru'])} {r['satuan']}")
        b.markdown("Turun terbesar")
        for _, r in turun.iterrows():
            b.write(f"▼ **{r['seri']}** {r['perubahan_pct']:+.1f}% → {_fmt(r['terbaru'])} {r['satuan']}")
    st.markdown("**Info internal terbaru**")
    try:
        info = data_info(dsn)[:5]
    except Exception:   # noqa: BLE001
        info = []
    if not info:
        st.caption("Belum ada info internal.")
    for i in info:
        st.write(f"• {i['tanggal']:%d-%m-%Y} · **{i['judul']}** ({i['kategori'] or '-'}, {i['keyakinan'] or '-'})")
    st.markdown("**Berita terbaru**")
    for b in data_berita(dsn, 7)[:6]:
        st.markdown(f"• [{b['judul']}]({b['tautan']}) <small>— {b['sumber'] or '-'}</small>", unsafe_allow_html=True)
    st.markdown("**Status pengumpul data**")
    try:
        stt = data_status(dsn)
    except Exception:   # noqa: BLE001
        stt = []
    if stt:
        st.dataframe(pd.DataFrame([{"Sumber": s["sumber"], "Hasil": "OK" if s["ok"] else "GAGAL", "Baris": s["baris"],
                                    "Waktu": pd.Timestamp(s["waktu"]).tz_convert("Asia/Jakarta").strftime("%d-%m-%Y %H:%M"),
                                    "Pesan": (s["pesan"] or "")[:80]} for s in stt]), hide_index=True, width="stretch")


# ------------------------------------------------------------------ Sumber data (apa yang dikumpulkan, dari mana, dan tambahan dari admin)
SUMBER_OTOMATIS = [
    ("Kurs USD/IDR", "frankfurter.dev (kurs referensi ECB)"), ("Brent, WTI, gas alam", "tradingeconomics.com"),
    ("Bunker Singapura VLSFO, MGO, HSFO", "shipandbunker.com"), ("Bitumen kontrak utama", "shfe.cn (bursa Shanghai)"),
    ("Dexlite Jawa Tengah dan Jawa Barat", "API publik MyPertamina"), ("Inflasi dan PDB Indonesia", "worldbank.org"),
    ("Berita 4 topik (aspal & infrastruktur, minyak & energi, ekonomi, politik & kebijakan)", "Google News RSS, 7 hari terakhir"),
]


def _rss_uji(url):
    """Unduh dan baca RSS/Atom sekali untuk memastikan alamatnya benar. Mengembalikan jumlah butir berita."""
    import urllib.request
    import xml.etree.ElementTree as ET
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; CRM-Wawasan)"})
    with urllib.request.urlopen(req, timeout=12) as r:
        akar = ET.fromstring(r.read(2_000_000))
    return len(list(akar.iter("item"))) or len(list(akar.iter("{http://www.w3.org/2005/Atom}entry")))


def _tab_sumber(dsn, pengguna):
    oleh = str((pengguna or {}).get("username") or "admin")
    st.markdown("**Sumber otomatis** (diambil tiap hari pukul 06.00 WIB)")
    st.dataframe(pd.DataFrame(SUMBER_OTOMATIS, columns=["Data", "Sumber"]), hide_index=True, width="stretch")
    stat = data_status(dsn)
    if stat:
        st.markdown("**Hasil pengambilan terakhir per sumber**")
        st.dataframe(pd.DataFrame([{
            "Sumber": x["sumber"], "Status": "✅ berhasil" if x["ok"] else "❌ gagal", "Baris": x["baris"],
            "Waktu (WIB)": pd.Timestamp(x["waktu"]).tz_convert("Asia/Jakarta").strftime("%d-%m-%Y %H:%M"),
            "Pesan": "" if x["ok"] else (x["pesan"] or "")[:120]} for x in stat]), hide_index=True, width="stretch")
        st.caption("Sumber berstatus gagal biasanya karena format halaman situs berubah. Data lama tetap tersimpan.")
    seri = _ambil(dsn, "select s.seri, s.deskripsi, s.satuan, s.sumber, s.frekuensi, s.kelompok, max(h.tanggal) as terakhir, count(h.tanggal) as n "
                       "from pasar.seri s left join pasar.harga h on h.seri = s.seri group by s.seri, s.deskripsi, s.satuan, s.sumber, s.frekuensi, s.kelompok "
                       "order by s.kelompok, s.seri")
    if seri:
        st.markdown("**Seri harga yang tersimpan**")
        st.dataframe(pd.DataFrame([{
            "Seri": x["seri"], "Keterangan": x["deskripsi"], "Satuan": x["satuan"], "Sumber": x["sumber"], "Frekuensi": x["frekuensi"],
            "Kelompok": KELOMPOK_NAMA.get(x["kelompok"], x["kelompok"]), "Data terakhir": x["terakhir"], "Jumlah hari": x["n"]} for x in seri]),
            hide_index=True, width="stretch")
    topik = _ambil(dsn, "select coalesce(topik, '-') as topik, count(*) as n, max(tgl) as terakhir from pasar.berita "
                        "where tgl >= now() - interval '30 days' group by 1 order by 2 desc")
    if topik:
        st.markdown("**Berita 30 hari terakhir per topik**")
        st.dataframe(pd.DataFrame([{"Topik": x["topik"], "Jumlah": x["n"], "Terbaru": pd.Timestamp(x["terakhir"]).tz_convert("Asia/Jakarta").strftime("%d-%m-%Y %H:%M")}
                                   for x in topik]), hide_index=True, width="stretch")
    st.divider()
    st.markdown("### Sumber tambahan (dari Anda)")
    try:
        ekstra = _ambil(dsn, "select id, jenis, topik, kueri, aktif, dibuat_oleh, dibuat from pasar.sumber_tambahan order by id")
    except Exception as e:   # noqa: BLE001
        st.error("Tabel sumber tambahan belum ada. Jalankan SQL pembuatan tabel pasar.sumber_tambahan di Supabase. " + str(e).splitlines()[0][:120])
        return
    if ekstra:
        for x in ekstra:
            c1, c2, c3 = st.columns([6, 1.6, 1])
            jenis = {"berita": "Kata kunci berita", "rss": "RSS", "instagram": "Instagram"}.get(x["jenis"], x["jenis"])
            c1.caption(f"**{x['topik']}** · {jenis}: {x['kueri']}" + ("" if x["aktif"] else " · (nonaktif)"))
            if c2.button("Nonaktifkan" if x["aktif"] else "Aktifkan", key=f"wa_sx_t_{x['id']}"):
                _ambil_tulis(dsn, "update pasar.sumber_tambahan set aktif = not aktif where id = %s", (x["id"],))
                st.rerun()
            if c3.button("🗑", key=f"wa_sx_h_{x['id']}", help="Hapus sumber ini"):
                _ambil_tulis(dsn, "delete from pasar.sumber_tambahan where id = %s", (x["id"],))
                st.rerun()
        st.caption("Sumber tambahan ikut diambil pada pengambilan harian berikutnya (06.00 WIB), hasilnya muncul di tab Berita.")
    else:
        st.caption("Belum ada sumber tambahan.")
    topik_ada = sorted({x["topik"] for x in topik if x["topik"] != "-"} | {x["topik"] for x in ekstra})
    with st.expander("➕ Tambah kata kunci berita"):
        with st.form("wa_f_kunci", clear_on_submit=True):
            t = st.text_input("Topik (pengelompokan di tab Berita)", placeholder="mis. Pesaing, Tender, Pelabuhan Cilacap")
            q = st.text_input("Kata kunci pencarian berita", placeholder="mis. tender aspal curah Jawa Tengah")
            if st.form_submit_button("Simpan kata kunci"):
                if not t.strip() or not q.strip():
                    st.error("Topik dan kata kunci wajib diisi.")
                else:
                    _ambil_tulis(dsn, "insert into pasar.sumber_tambahan (jenis, topik, kueri, dibuat_oleh) values ('berita', %s, %s, %s)", (t.strip(), q.strip(), oleh))
                    st.success("Tersimpan. Diambil mulai pengambilan harian berikutnya.")
                    st.rerun()
        if topik_ada:
            st.caption("Topik yang sudah ada: " + ", ".join(topik_ada))
    with st.expander("➕ Tambah alamat RSS (situs berita, instansi, dll)"):
        with st.form("wa_f_rss", clear_on_submit=True):
            t = st.text_input("Topik", key="wa_rss_topik", placeholder="mis. Kementerian PU")
            u = st.text_input("Alamat RSS / Atom (https://...)", key="wa_rss_url")
            if st.form_submit_button("Uji dan simpan"):
                u = u.strip()
                if not t.strip() or not re.match(r"^https?://", u):
                    st.error("Topik wajib diisi dan alamat harus diawali http:// atau https://.")
                else:
                    try:
                        n = _rss_uji(u)
                    except Exception as e:   # noqa: BLE001
                        n = -1
                        st.error(f"Alamat tidak bisa dibaca sebagai RSS/Atom: {type(e).__name__}. Tidak disimpan.")
                    if n == 0:
                        st.error("Alamat terbaca tetapi tidak berisi berita. Tidak disimpan.")
                    elif n > 0:
                        _ambil_tulis(dsn, "insert into pasar.sumber_tambahan (jenis, topik, kueri, dibuat_oleh) values ('rss', %s, %s, %s)", (t.strip(), u, oleh))
                        st.success(f"Terbaca {n} berita. Tersimpan, diambil mulai pengambilan harian berikutnya.")
                        st.rerun()
    with st.expander("➕ Tambah akun Instagram publik untuk dipantau"):
        st.caption("Postingan terbaru akun ini diambil tiap hari (butuh IG_TOKEN & IG_USER_ID di GitHub Secrets).")
        with st.form("wa_f_ig", clear_on_submit=True):
            t = st.text_input("Topik/label (opsional)", key="wa_ig_topik", placeholder="mis. Dinas PU Subang")
            u = st.text_input("Username Instagram publik", key="wa_ig_user", placeholder="mis. pu_binamarga atau https://instagram.com/pu_binamarga")
            if st.form_submit_button("Simpan akun"):
                uname = u.strip()
                uname = re.sub(r"^https?://(www\.)?instagram\.com/", "", uname, flags=re.I).strip("/@ ").split("/")[0].split("?")[0]
                if not uname or not re.match(r"^[A-Za-z0-9_.]{1,30}$", uname):
                    st.error("Username tidak dikenali. Masukkan nama akun saja (tanpa spasi) atau tautan profil Instagram.")
                else:
                    _ambil_tulis(dsn, "insert into pasar.sumber_tambahan (jenis, topik, kueri, dibuat_oleh) values ('instagram', %s, %s, %s)",
                                 (t.strip() or f"Instagram @{uname}", uname, oleh))
                    st.success(f"Akun @{uname} tersimpan. Diambil mulai pengambilan harian berikutnya.")
                    st.rerun()
    with st.expander("➕ Input harga manual (seri baru atau tambah nilai)"):
        st.caption("Untuk data yang tidak bisa diambil otomatis (mis. harga dari pesan pemasok, harga pesaing). Satu baris per tanggal dan seri.")
        with st.form("wa_f_manual", clear_on_submit=True):
            c1, c2 = st.columns(2)
            nama = c1.text_input("Nama seri", placeholder="mis. Harga pesaing Cilacap")
            satuan = c2.text_input("Satuan", placeholder="mis. Rp/kg, USD/ton")
            c3, c4 = st.columns(2)
            tgl = c3.date_input("Tanggal", value=date.today(), key="wa_man_tgl")
            nilai = c4.number_input("Nilai", value=0.0, format="%.2f", key="wa_man_nilai")
            kel = st.selectbox("Kelompok", list(KELOMPOK_NAMA), format_func=lambda k: KELOMPOK_NAMA[k], index=len(KELOMPOK_NAMA) - 1, key="wa_man_kel")
            desk = st.text_input("Keterangan (opsional)", key="wa_man_desk")
            if st.form_submit_button("Simpan nilai"):
                ada = _ambil(dsn, "select sumber from pasar.seri where seri = %s", (nama.strip(),))
                if not nama.strip() or not satuan.strip():
                    st.error("Nama seri dan satuan wajib diisi.")
                elif ada and ada[0]["sumber"] != "input manual":
                    st.error("Nama itu dipakai seri otomatis. Pakai nama lain.")
                else:
                    _ambil_tulis(dsn, "insert into pasar.seri (seri, deskripsi, satuan, sumber, frekuensi, kelompok) values (%s, %s, %s, 'input manual', 'manual', %s) "
                                      "on conflict (seri) do update set deskripsi = coalesce(nullif(excluded.deskripsi, ''), pasar.seri.deskripsi), satuan = excluded.satuan, kelompok = excluded.kelompok",
                                 (nama.strip(), desk.strip(), satuan.strip(), kel))
                    _ambil_tulis(dsn, "insert into pasar.harga (tanggal, seri, nilai, satuan, sumber) values (%s, %s, %s, %s, 'input manual') "
                                      "on conflict (tanggal, seri) do update set nilai = excluded.nilai, satuan = excluded.satuan, sumber = excluded.sumber, diambil = now()",
                                 (tgl, nama.strip(), nilai, satuan.strip()))
                    data_harga.clear()
                    st.success("Tersimpan. Seri muncul di tab Pasar.")
                    st.rerun()


def _ambil_tulis(dsn, sql, params=()):
    with _sambung(dsn) as con, con.cursor() as cur:
        cur.execute(sql, params)


REPO_GH, WORKFLOW_GH = "gavristore-sys/crm", "pasar.yml"


def _jalankan_workflow():
    """Memicu workflow GitHub 'Data pasar & berita' (workflow_dispatch). Butuh github_token di Secrets (hak Actions: write pada repo)."""
    import json as _json
    import urllib.request
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO_GH}/actions/workflows/{WORKFLOW_GH}/dispatches",
        data=_json.dumps({"ref": "main"}).encode(), method="POST",
        headers={"Authorization": "Bearer " + st.secrets["github_token"], "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json", "User-Agent": "crm-cilacap"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def _tombol_ambil_data():
    if "github_token" not in st.secrets:
        with st.expander("Ambil data sekarang (perlu pengaturan sekali)"):
            st.markdown("Tombol ini menjalankan workflow **Data pasar & berita** di GitHub. Supaya aktif, isi `github_token` di Secrets "
                        "dengan token GitHub (fine-grained, hanya repo `crm`, izin **Actions: Read and write**). "
                        "Token dibuat di GitHub > Settings > Developer settings > Personal access tokens.")
        return
    if st.button("Ambil data pasar dan berita sekarang", icon=":material/refresh:", key="wa_jalan_wf",
                 help="Menjalankan workflow Data pasar & berita di GitHub. Prosesnya mengambil isi lengkap tiap berita satu per satu, "
                      "jadi bisa makan waktu 5-20 menit tergantung banyaknya berita hari itu."):
        try:
            _jalankan_workflow()
            st.success("Pengambilan data dimulai. Prosesnya bisa makan waktu 5-20 menit (bukan 1-2 menit) karena isi tiap berita diambil "
                       "satu per satu. Muat ulang halaman ini setelah itu.")
        except Exception as e:   # noqa: BLE001
            st.error(f"Gagal memulai: {e}. Periksa github_token (izin Actions: Read and write untuk repo crm).")


def tampil(pengguna, ai=None, model=None):
    """Titik masuk dari app.py. Hanya admin."""
    if (pengguna or {}).get("peran") != "admin":
        st.error("Menu Wawasan hanya untuk admin.")
        return
    if "database_url" not in st.secrets:
        st.info("Menu Wawasan membutuhkan database_url di Secrets.")
        return
    dsn = _dsn()
    st.caption("Data pasar eksternal (otomatis tiap hari) dan info internal. Info internal ikut menjadi bahan chatbot dan analisa harga/pasokan aspal.")
    _tombol_ambil_data()
    t1, t2, t3, t4, t5 = st.tabs(["Pasar", "Berita", "Info internal", "Ringkasan", "Sumber data"])
    try:
        with t1:
            _tab_pasar(dsn)
        with t2:
            _tab_berita(dsn)
        with t3:
            with st.expander("➕ Tambah info", expanded=st.session_state.get("wa_hasil") is not None):
                _form_info(dsn, pengguna, ai, model)
            _daftar_info(dsn, ai, model)
        with t4:
            _tab_ringkasan(dsn)
        with t5:
            _tab_sumber(dsn, pengguna)
    except Exception as e:   # noqa: BLE001
        st.error(f"Gagal membaca database: {e}")
        st.caption("Pastikan tabel sudah dibuat (buat_tabel_wawasan.sql) dan akun database_url boleh membaca schema pasar.")
