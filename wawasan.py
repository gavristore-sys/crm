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
                       "where tgl >= now() - make_interval(days => %s) order by tgl desc limit 400", (hari,))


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


# ------------------------------------------------------------------ menyimpan info internal
def simpan_info(dsn, rec, berkas, oleh):
    """rec: tanggal, judul, kategori, sumber, keyakinan, catatan. berkas: [(nama, data, teks, metode)]. Mengembalikan id."""
    isi_file = "\n\n".join(f"[{n}]\n{t}" for n, _, t, _ in berkas if t)[:MAKS_TEKS * 2]
    with _sambung(dsn) as con, con.cursor() as cur:
        cur.execute("insert into pasar.info (tanggal, judul, kategori, sumber, keyakinan, catatan, isi_file, dibuat_oleh) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                    (rec["tanggal"], rec["judul"], rec["kategori"], rec["sumber"], rec["keyakinan"], rec["catatan"], isi_file, oleh))
        id_ = cur.fetchone()[0]
        import psycopg2
        for nama, data, teks, metode in berkas:
            cur.execute("insert into pasar.lampiran (info_id, nama_file, tipe, ukuran, sha256, metode_baca, isi) values (%s,%s,%s,%s,%s,%s,%s)",
                        (id_, nama, nama.rsplit(".", 1)[-1].lower(), len(data), hashlib.sha256(data).hexdigest(), metode, psycopg2.Binary(data)))
        isi_dok = "\n\n".join(x for x in (rec["catatan"], isi_file[:20000]) if x) or rec["judul"]
        meta = {"keyakinan": rec["keyakinan"], "kategori": rec["kategori"], "info_id": id_, "lampiran": [b[0] for b in berkas]}
        cur.execute("insert into pasar.dokumen (kunci, jenis, tanggal, judul, isi, topik, sumber, tautan, meta) "
                    "values (%s,'internal',%s,%s,%s,%s,%s,NULL,%s::jsonb) on conflict (kunci) do update set "
                    "tanggal = excluded.tanggal, judul = excluded.judul, isi = excluded.isi, topik = excluded.topik, "
                    "sumber = excluded.sumber, meta = excluded.meta",
                    (f"info:{id_}", rec["tanggal"], rec["judul"], isi_dok, rec["kategori"], rec["sumber"] or "internal", json.dumps(meta)))
    return id_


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


def _tab_pasar(dsn):
    import altair as alt
    hari = st.radio("Periode", [30, 90, 180, 365], index=1, horizontal=True, format_func=lambda d: f"{d} hari", key="wa_periode")
    df = data_harga(dsn, hari)
    if df.empty:
        st.info("Belum ada data harga pada periode ini.")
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
    st.caption("Perubahan dibanding nilai sekitar 7 hari sebelum tanggal terbaru. Harga aspal Pertamina (Jateng, Jabar, Jatim) ada di menu Kalkulasi Harga.")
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
    st.caption(f"{len(daftar)} berita")
    for b in daftar[:120]:
        tgl = pd.Timestamp(b["tgl"]).tz_convert("Asia/Jakarta").strftime("%d-%m-%Y %H:%M") if b["tgl"] else ""
        st.markdown(f"**[{b['judul']}]({b['tautan']})**  \n<small>{tgl} · {b['sumber'] or '-'} · {b['topik'] or '-'}</small>", unsafe_allow_html=True)
    if len(daftar) > 120:
        st.caption("Hanya 120 berita teratas yang ditampilkan. Persempit dengan filter.")


def _form_info(dsn, pengguna, ai, model):
    with st.form("wa_form_info", clear_on_submit=True):
        c1, c2 = st.columns([1, 2])
        tgl = c1.date_input("Tanggal info", value=date.today(), format="DD/MM/YYYY")
        judul = c2.text_input("Judul")
        c3, c4 = st.columns(2)
        kategori = c3.selectbox("Kategori", KATEGORI)
        keyakinan = c4.selectbox("Tingkat keyakinan", KEYAKINAN)
        sumber = st.text_input("Sumber info (siapa/dari mana)", placeholder="contoh: Pak Andi, Pertamina Cilacap / surat edaran / grup WA")
        catatan = st.text_area("Catatan / isi info", height=140)
        files = st.file_uploader(f"Lampiran (opsional; maks. {MAKS_MB} MB per file)", type=JENIS_FILE, accept_multiple_files=True)
        kirim = st.form_submit_button("Simpan info", type="primary")
    if ai is None:
        st.caption("Pembacaan scan dan foto dengan Claude tidak aktif (kunci belum diisi atau pembaca = lokal): dipakai OCR lokal.")
    if not kirim:
        return
    if not judul.strip():
        st.error("Judul wajib diisi.")
        return
    if not catatan.strip() and not files:
        st.error("Isi catatan atau unggah minimal satu file.")
        return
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
        with st.spinner(f"Membaca {f.name} ..."):
            teks, metode, cat = baca_berkas(data, f.name, ai, model)
        if cat:
            peringatan.append(f"{f.name}: {cat}")
        berkas.append((f.name, data, (teks or "")[:MAKS_TEKS], metode))
    try:
        id_ = simpan_info(dsn, {"tanggal": tgl, "judul": judul.strip(), "kategori": kategori, "sumber": sumber.strip(),
                                "keyakinan": keyakinan, "catatan": catatan.strip()}, berkas, (pengguna or {}).get("username", ""))
    except Exception as e:   # noqa: BLE001
        st.error(f"Gagal menyimpan: {e}")
        return
    st.success(f"Info #{id_} tersimpan" + (f" dengan {len(berkas)} lampiran." if berkas else "."))
    for b in berkas:
        n_kar = len(b[2])
        st.caption(f"{b[0]}: {b[3]}, {n_kar:,} karakter terbaca".replace(",", "."))
    for p in peringatan:
        st.warning(p)


def _daftar_info(dsn):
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
    lamp = _ambil(dsn, "select id, nama_file, ukuran, metode_baca, length(coalesce((select isi_file from pasar.info where id = info_id), '')) as n "
                       "from pasar.lampiran where info_id = %s order by id", (pilih["id"],))
    for l in lamp:
        a, b = st.columns([3, 1])
        a.write(f"📎 {l['nama_file']} · {l['ukuran'] / 1024:,.0f} KB · dibaca: {l['metode_baca'] or '-'}".replace(",", "."))
        with _sambung(dsn) as con, con.cursor() as cur:
            cur.execute("select isi from pasar.lampiran where id = %s", (l["id"],))
            data = bytes(cur.fetchone()[0])
        b.download_button("Unduh", data, file_name=l["nama_file"], key=f"wa_dl_{l['id']}")
    if lamp:
        isi = _ambil(dsn, "select isi_file from pasar.info where id = %s", (pilih["id"],))[0]["isi_file"]
        if isi:
            with st.expander("Teks yang terbaca dari file"):
                st.text(isi[:20000])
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
    t1, t2, t3, t4 = st.tabs(["Pasar", "Berita", "Info internal", "Ringkasan"])
    try:
        with t1:
            _tab_pasar(dsn)
        with t2:
            _tab_berita(dsn)
        with t3:
            with st.expander("➕ Tambah info", expanded=False):
                _form_info(dsn, pengguna, ai, model)
            _daftar_info(dsn)
        with t4:
            _tab_ringkasan(dsn)
    except Exception as e:   # noqa: BLE001
        st.error(f"Gagal membaca database: {e}")
        st.caption("Pastikan tabel sudah dibuat (buat_tabel_wawasan.sql) dan akun database_url boleh membaca schema pasar.")
