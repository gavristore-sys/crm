"""Menu Asisten (khusus admin): chatbot yang menjawab pertanyaan dari seluruh data di database
(schema `crm` = data aplikasi, schema `pasar` = data pasar eksternal + info internal).

Cara kerja: Claude menyusun query baca-saja (SELECT) lewat alat `sql`, menjalankannya, lalu menjawab dari hasilnya.
Untuk dokumen/info/berita dipakai alat `cari_dokumen`. Pengaman: hanya SELECT, transaksi read-only, batas waktu,
batas baris, tabel sensitif (pengguna, tandatangan, lampiran) diblokir.
"""
import json
import re
from datetime import date

import streamlit as st

MAKS_BARIS = 100          # baris hasil query yang dikembalikan ke Claude
MAKS_SEL = 220            # panjang satu sel
MAKS_HASIL = 14000        # panjang JSON hasil per query
MAKS_PUTARAN = 12         # alat yang boleh dipanggil per pertanyaan
MAKS_RIWAYAT = 8          # pasang tanya-jawab sebelumnya yang dikirim ulang
TOKEN_JAWAB = 2500

TABEL_BLOKIR = ("pengguna", "tandatangan", "lampiran", "mentah")
KATA_BLOKIR = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|call|do|execute|vacuum|analyze|reindex|"
    r"set|reset|listen|notify|lock|into|merge|refresh|comment|security|pg_sleep|lo_import|lo_export|dblink|"
    r"set_config|current_setting|pg_read_file|pg_ls_dir)\b")
POLA_SENSITIF = re.compile(r"(sandi|password|passwd|\bhash\b|hash_|secret|\btoken\b|api_key)")

KETERANGAN_TABEL = {
    "pelanggan": "master customer", "kontak": "kontak customer", "deal": "pipeline penawaran/deal",
    "interaksi": "aktivitas/kunjungan/interaksi dengan customer", "tugas": "tugas tim",
    "kwitansi": "kwitansi penjualan (sumber piutang)", "pembayaran": "pembayaran customer",
    "suratjalan": "surat jalan / pengiriman", "hutangsj": "hutang per surat jalan", "hutangcustomer": "plafon, TOP, hari cek per customer",
    "limitcus": "limit customer", "keluhan": "keluhan customer", "dokumen": "arsip dokumen (PO, kwitansi, bukti bayar, dst.)",
    "biayakas": "biaya kas", "biayakendaraan": "biaya kendaraan/armada", "biayaton": "biaya per ton per tahun",
    "kalkulasiharga": "kalkulasi harga jual", "hargaaspal": "harga aspal beli (USD, kurs)", "hargapertamina": "harga publish Pertamina (Rp/MT)",
    "hargadexlite": "harga Dexlite bulanan", "kendaraan": "master kendaraan", "supirkernet": "supir/kernet",
    "permohonan": "permohonan", "suratkeluar": "surat keluar", "tandaterima": "tanda terima",
    "ketrencana": "rencana/keterangan", "logreminder": "log pengingat", "stafwa": "staf WhatsApp",
}


# ------------------------------------------------------------------ database
def _dsn():
    from pgsheet import bersihkan_dsn
    return bersihkan_dsn(st.secrets["database_url"])


def _hapus_literal(sql):
    """Buang komentar dan isi string supaya pemeriksaan kata kunci tidak salah sasaran."""
    s = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    s = re.sub(r"--[^\n]*", " ", s)
    s = re.sub(r"'(?:[^']|'')*'", "''", s)
    return s


def periksa_sql(sql):
    """Kembalikan (aman, alasan). Hanya satu perintah SELECT/WITH baca-saja."""
    if not isinstance(sql, str) or not sql.strip():
        return False, "Query kosong."
    s = _hapus_literal(sql).strip().rstrip(";").strip().lower()
    if ";" in s:
        return False, "Hanya satu perintah per query."
    if not re.match(r"^(select|with)\b", s):
        return False, "Hanya query SELECT/WITH yang diizinkan."
    m = KATA_BLOKIR.search(s)
    if m:
        return False, f"Kata '{m.group(1)}' tidak diizinkan (hanya baca)."
    if re.search(r"\b(pg_[a-z_]+|information_schema)\b", s):
        return False, "Tabel sistem tidak boleh dibaca. Struktur tabel sudah ada di petunjuk."
    for t in TABEL_BLOKIR:
        if re.search(rf"\b{t}\b", s):
            return False, f"Tabel/kolom '{t}' tidak boleh dibaca (sensitif atau biner)."
    if POLA_SENSITIF.search(s):
        return False, "Kolom sensitif (sandi/hash/token) tidak boleh dibaca."
    return True, ""


def _rapikan(v):
    if v is None:
        return None
    if isinstance(v, (int, float, bool)):
        return v
    t = str(v)
    return t if len(t) <= MAKS_SEL else t[:MAKS_SEL] + "…"


def jalankan_sql(dsn, sql):
    """Jalankan satu SELECT dalam transaksi read-only. Hasil: dict {kolom, baris, terpotong} atau {error}."""
    ok, alasan = periksa_sql(sql)
    if not ok:
        return {"error": alasan}
    import psycopg2
    con = None
    try:
        con = psycopg2.connect(dsn, connect_timeout=15)
        con.set_session(readonly=True, autocommit=False)
        cur = con.cursor()
        cur.execute("set local statement_timeout = 20000")
        cur.execute(sql.strip().rstrip(";"))
        kolom = [d[0] for d in cur.description]
        data = cur.fetchmany(MAKS_BARIS + 1)
        terpotong = len(data) > MAKS_BARIS
        baris = [[_rapikan(v) for v in r] for r in data[:MAKS_BARIS]]
        hasil = {"kolom": kolom, "baris": baris, "jumlah_baris": len(baris), "terpotong": terpotong}
        while len(json.dumps(hasil, default=str, ensure_ascii=False)) > MAKS_HASIL and hasil["baris"]:
            hasil["baris"] = hasil["baris"][: max(1, len(hasil["baris"]) // 2)] if len(hasil["baris"]) > 1 else []
            hasil["jumlah_baris"] = len(hasil["baris"])
            hasil["terpotong"] = True
        if hasil["terpotong"]:
            hasil["catatan"] = f"Hasil dipotong ({hasil['jumlah_baris']} baris ditampilkan). Gunakan agregasi/filter/LIMIT yang lebih spesifik."
        return hasil
    except Exception as e:   # noqa: BLE001
        return {"error": str(e).strip().splitlines()[0][:400] if str(e).strip() else type(e).__name__}
    finally:
        if con is not None:
            try:
                con.rollback()
            except Exception:   # noqa: BLE001
                pass
            con.close()


def cari_dokumen(dsn, kata, jenis=None, batas=8):
    """Cari teks di pasar.dokumen (info internal, berita, dokumen pasar) dengan ILIKE per kata."""
    kata = [k for k in re.split(r"\s+", (kata or "").strip()) if len(k) >= 2][:6]
    if not kata:
        return {"error": "Kata pencarian kosong."}
    import psycopg2
    con = None
    try:
        con = psycopg2.connect(dsn, connect_timeout=15)
        con.set_session(readonly=True, autocommit=False)
        cur = con.cursor()
        cur.execute("set local statement_timeout = 20000")
        skor = " + ".join(["(case when judul ilike %s then 3 else 0 end) + (case when isi ilike %s then 1 else 0 end)"] * len(kata))
        param = []
        for k in kata:
            param += [f"%{k}%", f"%{k}%"]
        where = " or ".join(["judul ilike %s or isi ilike %s"] * len(kata))
        wparam = []
        for k in kata:
            wparam += [f"%{k}%", f"%{k}%"]
        sql = f"select jenis, tanggal, judul, sumber, tautan, isi, ({skor}) as skor from pasar.dokumen where ({where})"
        allp = param + wparam
        if jenis:
            sql += " and jenis = %s"
            allp.append(jenis)
        sql += " order by skor desc, tanggal desc nulls last limit %s"
        allp.append(int(batas))
        cur.execute(sql, allp)
        hasil = []
        for j, tgl, judul, sumber, tautan, isi, _ in cur.fetchall():
            isi = isi or ""
            pos = min([p for p in (isi.lower().find(k.lower()) for k in kata) if p >= 0] or [0])
            a = max(0, pos - 200)
            hasil.append({"jenis": j, "tanggal": str(tgl)[:10] if tgl else None, "judul": _rapikan(judul), "sumber": sumber,
                          "tautan": tautan, "kutipan": isi[a:a + 900]})
        return {"hasil": hasil, "jumlah": len(hasil)}
    except Exception as e:   # noqa: BLE001
        return {"error": str(e).strip().splitlines()[0][:400] if str(e).strip() else type(e).__name__}
    finally:
        if con is not None:
            try:
                con.rollback()
            except Exception:   # noqa: BLE001
                pass
            con.close()


def _tabel_crm(cur, nama):
    cur.execute(f'select * from crm."{nama}"')
    kol = [d[0] for d in cur.description]
    return [dict(zip(kol, r)) for r in cur.fetchall()]


def ringkas_piutang(kwt, byr, ttk, nama_kcus, jt_kcus, sd, customer=None, detail=False, top=15):
    """Pakai rumus resmi menu Piutang (penagihan.bangun_piutang + ringkas_umur_piutang). Tanpa database, mudah diuji."""
    import penagihan as P
    piu, _ = P.bangun_piutang(kwt, byr, ttk, nama_kcus, jt_kcus, sd)
    ring = P.ringkas_umur_piutang(piu, P.DASAR_KWITANSI)
    kunci = (customer or "").strip().lower()
    if kunci:
        ring = [g for g in ring if kunci in str(g["customer"]).lower()]
        piu = [p for p in piu if kunci in str(p["customer"]).lower()]
    bucket = {b: 0.0 for b in P.BUCKET + [P.BELUM_TTK]}
    for g in ring:
        for b in bucket:
            bucket[b] += g.get(b, 0.0)
    out = {"definisi": "Posisi piutang resmi menu Piutang (tiruan laporan Analisa Posisi Piutang): kwitansi tipe P tidak batal, "
                       "saldo awal + kwitansi dibuka - pembayaran; umur dari tanggal kwitansi; kelebihan bayar dikompensasikan sesuai aturan aplikasi.",
           "sampai_tanggal": str(sd), "total_piutang": round(sum(g["total"] for g in ring)),
           "total_jatuh_tempo": round(sum(g["lewat_tempo"] for g in ring)),
           "jumlah_kwitansi_belum_lunas": sum(g["kwitansi"] for g in ring),
           "per_umur_hari": {b: round(v) for b, v in bucket.items() if abs(v) > 0.5},
           "jumlah_customer_dengan_saldo": sum(1 for g in ring if g["total"] > 1000),
           "customer_terbesar": [{"customer": g["customer"], "total": round(g["total"]), "jatuh_tempo": round(g["lewat_tempo"]),
                                  "kwitansi_belum_lunas": g["kwitansi"], "umur_terlama_hari_sejak_tanda_terima": g["terlama"],
                                  "per_umur": {b: round(g.get(b, 0)) for b in bucket if abs(g.get(b, 0)) > 0.5}}
                                 for g in ring[:top] if g["total"] > 1000]}
    if detail or kunci:
        out["kwitansi_belum_lunas"] = [{"no_kwt": p["no_kwt"], "customer": p["customer"], "tgl_kwt": p["tgl_kwt"], "nilai": round(p["nilai"]),
                                         "sisa": round(p["sisa"]), "umur_hari": p["umur_kwt"], "jatuh_tempo": p["jatuh_tempo"] or None}
                                        for p in sorted(piu, key=lambda x: -x["sisa"]) if not p["lunas"]][:40]
    return out


def piutang_resmi(dsn, sampai=None, customer=None, detail=False):
    """Piutang menurut rumus aplikasi. sampai: YYYY-MM-DD (bawaan hari ini WIB)."""
    from datetime import datetime, timedelta, timezone
    import psycopg2
    try:
        sd = date.fromisoformat(str(sampai)[:10]) if sampai else (datetime.now(timezone(timedelta(hours=7))).date())
    except ValueError:
        return {"error": "Format tanggal harus YYYY-MM-DD."}
    con = None
    try:
        con = psycopg2.connect(dsn, connect_timeout=15)
        con.set_session(readonly=True, autocommit=False)
        cur = con.cursor()
        cur.execute("set local statement_timeout = 30000")
        kwt, byr, ttk = _tabel_crm(cur, "kwitansi"), _tabel_crm(cur, "pembayaran"), _tabel_crm(cur, "tandaterima")
        sj, pel = _tabel_crm(cur, "suratjalan"), _tabel_crm(cur, "pelanggan")
        nama = {**{str(r["k_cus"]): r["n_cus"] for r in sj if r.get("k_cus")},
                **{str(r["id"]): r["nama_customer"] for r in pel if r.get("id")}}
        jt = {}
        for r in pel:
            try:
                v = int(float(str(r.get("jt_tempo")).strip()))
                if v > 0:
                    jt[str(r["id"])] = v
            except (ValueError, TypeError):
                pass
        return ringkas_piutang(kwt, byr, ttk, nama, jt, sd, customer, detail)
    except Exception as e:   # noqa: BLE001
        return {"error": str(e).strip().splitlines()[0][:400] if str(e).strip() else type(e).__name__}
    finally:
        if con is not None:
            try:
                con.rollback()
            except Exception:   # noqa: BLE001
                pass
            con.close()


@st.cache_data(ttl=3600, show_spinner=False)
def ringkasan_skema(dsn):
    """Daftar tabel + kolom + jumlah baris (tanpa tabel sensitif/biner) sebagai petunjuk untuk Claude."""
    import psycopg2
    con = psycopg2.connect(dsn, connect_timeout=15)
    try:
        con.set_session(readonly=True, autocommit=True)
        cur = con.cursor()
        cur.execute("select table_schema, table_name, column_name, data_type from information_schema.columns "
                    "where table_schema in ('crm','pasar') order by table_schema, table_name, ordinal_position")
        tabel = {}
        for s, t, c, tp in cur.fetchall():
            if t in TABEL_BLOKIR or t.startswith("_") or tp == "bytea" or POLA_SENSITIF.search(c):
                continue
            tabel.setdefault((s, t), []).append(f"{c}:{'num' if tp in ('numeric', 'bigint', 'integer', 'double precision') else 'tgl' if tp.startswith(('date', 'timestamp')) else 'teks'}")
        baris = []
        for (s, t), cols in tabel.items():
            try:
                cur.execute(f'select count(*) from "{s}"."{t}"')
                n = cur.fetchone()[0]
            except Exception:   # noqa: BLE001
                n = "?"
            ket = KETERANGAN_TABEL.get(t, "")
            baris.append(f"- {s}.{t} ({n} baris){' — ' + ket if ket else ''}: " + ", ".join(cols))
        return "\n".join(baris)
    finally:
        con.close()


def _petunjuk(dsn):
    skema = ringkasan_skema(dsn)
    return f"""Kamu adalah Asisten data internal PT Jaya Trade Indonesia unit Cilacap (penjualan aspal curah). Pengguna: admin perusahaan.
Hari ini {date.today():%A, %d-%m-%Y}. Jawab dalam bahasa Indonesia, ringkas, langsung ke angka. Satuan uang Rupiah (format 1.234.567), tonase dalam kg atau ton sesuai data.

SUMBER JAWABAN: hanya hasil alat. Jangan menebak angka. Untuk pertanyaan data, SELALU jalankan query dulu. Bila hasil kosong, katakan apa adanya dan sebutkan filter yang dipakai.
ALAT:
- sql: satu query SELECT/WITH baca-saja ke database PostgreSQL (nama tabel selalu diawali schema, mis. crm.kwitansi). Maks {MAKS_BARIS} baris; pakai agregasi (sum/count/group by), filter, dan LIMIT.
- piutang_resmi: posisi piutang customer MENURUT RUMUS RESMI aplikasi (sama dengan menu Piutang). WAJIB dipakai untuk semua pertanyaan tentang piutang, hutang customer, jatuh tempo, umur piutang, atau customer penunggak. JANGAN menghitung piutang sendiri dari crm.kwitansi dikurangi crm.pembayaran: aturan resminya (kwitansi uang muka, kwitansi batal, kompensasi kelebihan bayar, kwitansi dinyatakan lunas manual) tidak bisa ditiru lewat SQL. Sebutkan tanggal posisi dan definisinya saat menjawab.
- cari_dokumen: pencarian teks pada info internal, berita, dan dokumen pasar (pasar.dokumen). Pakai untuk pertanyaan tentang kabar, tender, regulasi, isi file/surat.

CATATAN DATA:
- Data schema crm berasal dari spreadsheet: HAMPIR SEMUA KOLOM BERTIPE TEKS, termasuk tanggal dan angka (kolom dengan tipe 'num' sudah angka). Sebelum menghitung, cek contoh: select * from crm.<tabel> limit 3. Tanggal bisa YYYY-MM-DD atau DD-MM-YYYY; ubah dengan hati-hati (pakai CASE/NULLIF atau regexp agar tidak error), angka teks dengan format Indonesia (titik ribuan, koma desimal) perlu dibersihkan.
- Kolom _baris hanyalah nomor urut internal. Pada crm.dokumen, baris dengan dihapus_pada terisi sudah dihapus: abaikan.
- Jika query error, baca pesannya, perbaiki, dan coba lagi. Jika data tidak ada di tabel mana pun, katakan terus terang.
- Kamu tidak bisa mengubah data. Tabel pengguna/sandi/tanda tangan tidak dapat diakses.
- Info internal (pasar.info) berlabel keyakinan: 'Sumber langsung' lebih dipercaya daripada 'Kabar / belum terverifikasi'; sebutkan labelnya saat mengutip.
- Setelah menjawab, bila relevan tulis satu kalimat dasar jawaban (tabel/periode yang dipakai). Jangan menampilkan SQL kecuali diminta.

STRUKTUR TABEL (nama:tipe; jumlah baris saat ini):
{skema}"""


ALAT = [
    {"name": "sql", "description": "Jalankan satu query SELECT/WITH (baca-saja) ke database. Tabel diawali schema (crm. atau pasar.).",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string", "description": "Query SQL PostgreSQL."},
                                                       "tujuan": {"type": "string", "description": "Satu kalimat: apa yang dicari."}},
                      "required": ["query"]}},
    {"name": "piutang_resmi", "description": "Posisi piutang customer menurut rumus resmi aplikasi (menu Piutang): total, jatuh tempo, per umur, customer terbesar, dan rincian kwitansi bila customer disebut.",
     "input_schema": {"type": "object", "properties": {"sampai": {"type": "string", "description": "Tanggal posisi YYYY-MM-DD (bawaan hari ini)."},
                                                       "customer": {"type": "string", "description": "Opsional: sebagian nama customer untuk menyaring dan menampilkan rincian kwitansi."},
                                                       "detail": {"type": "boolean", "description": "Tampilkan rincian kwitansi belum lunas."}}}},
    {"name": "cari_dokumen", "description": "Cari teks pada info internal, berita, dan dokumen pasar (pasar.dokumen).",
     "input_schema": {"type": "object", "properties": {"kata": {"type": "string", "description": "Kata kunci, dipisah spasi."},
                                                       "jenis": {"type": "string", "description": "Opsional: filter kolom jenis."}},
                      "required": ["kata"]}},
]


# ------------------------------------------------------------------ percakapan
def _teks(blok):
    return "".join(getattr(b, "text", "") for b in blok if getattr(b, "type", "") == "text").strip()


def tanya(ai, model, dsn, riwayat, pertanyaan, jalan=jalankan_sql, cari=cari_dokumen, piutang=piutang_resmi):
    """Satu pertanyaan -> (jawaban, log_alat). riwayat = [(tanya, jawab), ...] teks saja."""
    pesan = []
    for t, j in riwayat[-MAKS_RIWAYAT:]:
        pesan.append({"role": "user", "content": t})
        pesan.append({"role": "assistant", "content": j})
    pesan.append({"role": "user", "content": pertanyaan})
    sistem = [{"type": "text", "text": _petunjuk(dsn), "cache_control": {"type": "ephemeral"}}]
    log = []
    for putaran in range(MAKS_PUTARAN + 1):
        pakai_alat = ALAT if putaran < MAKS_PUTARAN else []
        kw = dict(model=model, max_tokens=TOKEN_JAWAB, system=sistem, messages=pesan)
        if pakai_alat:
            kw["tools"] = pakai_alat
        r = ai.messages.create(**kw)
        if getattr(r, "stop_reason", "") != "tool_use":
            teks = _teks(r.content)
            if putaran >= MAKS_PUTARAN and not teks:
                teks = "Pertanyaan ini butuh terlalu banyak langkah. Coba persempit (periode, customer, atau tabel tertentu)."
            return teks or "(Tidak ada jawaban.)", log
        pesan.append({"role": "assistant", "content": r.content})
        hasil_alat = []
        for b in r.content:
            if getattr(b, "type", "") != "tool_use":
                continue
            if b.name == "sql":
                q = (b.input or {}).get("query", "")
                out = jalan(dsn, q)
                log.append({"alat": "sql", "tujuan": (b.input or {}).get("tujuan", ""), "query": q,
                            "baris": out.get("jumlah_baris"), "error": out.get("error")})
            elif b.name == "cari_dokumen":
                out = cari(dsn, (b.input or {}).get("kata", ""), (b.input or {}).get("jenis"))
                log.append({"alat": "cari_dokumen", "tujuan": (b.input or {}).get("kata", ""), "query": "",
                            "baris": out.get("jumlah"), "error": out.get("error")})
            elif b.name == "piutang_resmi":
                inp = b.input or {}
                out = piutang(dsn, inp.get("sampai"), inp.get("customer"), bool(inp.get("detail")))
                log.append({"alat": "piutang_resmi", "tujuan": f"posisi {inp.get('sampai') or 'hari ini'} {inp.get('customer') or ''}".strip(),
                            "query": "", "baris": out.get("jumlah_customer_dengan_saldo"), "error": out.get("error")})
            else:
                out = {"error": "Alat tidak dikenal."}
            hasil_alat.append({"type": "tool_result", "tool_use_id": b.id,
                               "content": json.dumps(out, default=str, ensure_ascii=False)[:MAKS_HASIL + 2000],
                               **({"is_error": True} if out.get("error") else {})})
        pesan.append({"role": "user", "content": hasil_alat})
    return "(Selesai.)", log


CONTOH = ["Berapa total piutang customer saat ini, dan siapa lima terbesar?",
          "Rekap pengiriman (surat jalan) bulan ini per customer.",
          "Berapa total biaya kendaraan tahun ini per kategori?",
          "Apa info internal terbaru tentang harga pesaing atau tender?",
          "Bandingkan harga publish Pertamina periode terbaru dengan sebelumnya."]


def _tampil_log(log):
    if not log:
        return
    with st.expander(f"Langkah pencarian ({len(log)})"):
        for i, l in enumerate(log, 1):
            st.caption(f"{i}. {l['alat']} — {l.get('tujuan') or ''}" + (f" · {l['baris']} baris" if l.get("baris") is not None else "")
                       + (f" · ERROR: {l['error']}" if l.get("error") else ""))
            if l.get("query"):
                st.code(l["query"], language="sql")


def tampil(pengguna, ai=None, model=None):
    """Titik masuk dari app.py. Hanya admin."""
    if (pengguna or {}).get("peran") != "admin":
        st.error("Menu Asisten hanya untuk admin.")
        return
    if "database_url" not in st.secrets:
        st.info("Menu Asisten membutuhkan database_url di Secrets.")
        return
    if ai is None:
        st.warning("Asisten membutuhkan Claude: isi anthropic_api_key di Secrets dan atur pembaca = otomatis atau claude.")
        return
    dsn = _dsn()
    s = st.session_state
    s.setdefault("bot_riwayat", [])     # [(tanya, jawab, log)]
    c1, c2 = st.columns([4, 1])
    c1.caption("Tanya apa saja tentang data di aplikasi: penjualan, piutang, pengiriman, biaya, aktivitas, harga pasar, info internal. "
               "Asisten hanya membaca data (tidak mengubah) dan mengirim potongan hasil query ke Claude untuk disusun jadi jawaban.")
    if c2.button("Percakapan baru", key="bot_baru", disabled=not s["bot_riwayat"]):
        s["bot_riwayat"] = []
        st.rerun()
    try:
        ringkasan_skema(dsn)
    except Exception as e:   # noqa: BLE001
        st.error(f"Database tidak bisa dibaca: {e}")
        return
    for t, j, log in s["bot_riwayat"]:
        with st.chat_message("user"):
            st.write(t)
        with st.chat_message("assistant"):
            st.markdown(j)
            _tampil_log(log)
    if not s["bot_riwayat"]:
        st.markdown("**Contoh pertanyaan**")
        for i, c in enumerate(CONTOH):
            if st.button(c, key=f"bot_contoh_{i}"):
                s["bot_tanya"] = c
                st.rerun()
    q = st.chat_input("Tulis pertanyaan…", key="bot_input") or s.pop("bot_tanya", None)
    if q:
        with st.chat_message("user"):
            st.write(q)
        with st.chat_message("assistant"):
            with st.spinner("Mencari di database…"):
                try:
                    jawab, log = tanya(ai, model, dsn, [(a, b) for a, b, _ in s["bot_riwayat"]], q)
                except Exception as e:   # noqa: BLE001
                    jawab, log = f"Maaf, terjadi kesalahan: {e}", []
            st.markdown(jawab)
            _tampil_log(log)
        s["bot_riwayat"].append((q, jawab, log))
