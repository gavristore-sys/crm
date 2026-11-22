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

MODEL_HEMAT = "claude-haiku-5-5"
MAKS_BARIS = 100          # baris hasil query yang dikembalikan ke Claude
MAKS_SEL = 220            # panjang satu sel
MAKS_HASIL = 14000        # panjang JSON hasil per query
MAKS_PUTARAN = 12         # alat yang boleh dipanggil per pertanyaan
MAKS_RIWAYAT = 8          # pasang tanya-jawab sebelumnya yang dikirim ulang
TOKEN_JAWAB = 2500

TABEL_BLOKIR = ("pengguna", "tandatangan", "lampiran", "mentah", "asisten_riwayat")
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
    "limitcus": "limit customer", "keluhan": "keluhan customer", "hargakompetitor": "harga jual kompetitor yang dilaporkan di customer (acuan analisa harga)", "dokumen": "arsip dokumen (PO, kwitansi, bukti bayar, dst.)",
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



# ---------------------------------------------------------------- alat resmi (rumus yang sama dengan menu aplikasi)
def _hari_ini():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone(timedelta(hours=7))).date()


@st.cache_resource
def _sheet():
    from pgsheet import PgSheet
    return PgSheet(st.secrets["database_url"])


def _baca_tab(sh, nama):
    try:
        ws = sh.worksheet(nama)
        if nama in ("SuratJalan", "Permohonan", "Kwitansi", "Pembayaran", "TandaTerima", "LimitCus") and hasattr(sh, "_tx"):
            from pgsheet import PgWorksheetUnit   # tabel gabungan semua unit: chatbot hanya JTI Cilacap (JTC / Curah)
            ws = PgWorksheetUnit(ws.sh, ws.tabel, ws.title, "JTC", "CURAH")
        return ws.get_all_records(numericise_ignore=["all"])
    except Exception:   # noqa: BLE001
        return []


@st.cache_data(ttl=300, show_spinner=False)
def _muat_dasar(_kunci_cache=0):
    """Salinan tabel yang dipakai menu penagihan/penjualan, dibaca lewat adaptor yang sama dengan aplikasi."""
    sh = _sheet()
    sj = [{k: ("" if v is None else str(v)) for k, v in r.items()} for r in _baca_tab(sh, "SuratJalan")]
    sj = [r for r in sj if r.get("no_do", "").strip()]
    sj.sort(key=lambda r: not r.get("id_po_dok", "").strip())   # nomor SJ ganda: yang ditautkan ke PO didahulukan
    sj = list({r["no_do"].strip(): r for r in reversed(sj)}.values())[::-1]
    return {"sj": sj, **{k: _baca_tab(sh, t) for k, t in (("mhn", "Permohonan"), ("kwt", "Kwitansi"), ("byr", "Pembayaran"),
                                                           ("ttk", "TandaTerima"), ("pel", "Pelanggan"),
                                                           ("hcus", "HutangCustomer"), ("hsj", "HutangSJ"))}}


def _sama(kunci, nama):
    return (kunci or "").strip().lower() in str(nama).lower()


def _jt_dan_nama(d):
    nama = {**{str(r["k_cus"]): r["n_cus"] for r in d["sj"] if r.get("k_cus")},
            **{str(r["id"]): r["nama_customer"] for r in d["pel"] if r.get("id")}}
    jt = {}
    for r in d["pel"]:
        try:
            v = int(float(str(r.get("jt_tempo")).strip()))
            if v > 0:
                jt[str(r["id"])] = v
        except (ValueError, TypeError):
            pass
    return nama, jt


def piutang_resmi(sampai=None, customer=None, detail=False):
    """Posisi piutang menurut rumus menu Piutang. sampai: YYYY-MM-DD (bawaan hari ini WIB)."""
    try:
        sd = date.fromisoformat(str(sampai)[:10]) if sampai else _hari_ini()
    except ValueError:
        return {"error": "Format tanggal harus YYYY-MM-DD."}
    d = _muat_dasar()
    nama, jt = _jt_dan_nama(d)
    return ringkas_piutang(d["kwt"], d["byr"], d["ttk"], nama, jt, sd, customer, detail)


def rekap_hutang_resmi(customer=None, tahun=None):
    """Rekap Hutang per customer (rumus menu Rekap Hutang): piutang, jatuh tempo, >90/<=90 hari, plafon, sisa plafon, tangki."""
    import penagihan as P
    import rekap_hutang as RH
    from crm_data import kunci_nama
    d = _muat_dasar()
    hari = _hari_ini()
    sik = P.bangun_siklus(d["sj"], d["mhn"], d["kwt"], d["byr"], d["ttk"], hari)
    cus = {}
    for s_ in sik:
        if s_.get("n_cus"):
            cus.setdefault(kunci_nama(s_["n_cus"]), s_["n_cus"])
    cfg = {RH._s(r.get("kunci")): r for r in d["hcus"]}
    info_sj = {RH._s(r.get("no_do")): r for r in d["hsj"]}
    plf = {kunci_nama(r.get("nama_customer", "")): RH._n(r.get("plafon")) for r in d["pel"]}
    hasil = []
    for k, nm in cus.items():
        if customer and not _sama(customer, nm):
            continue
        c = cfg.get(k, {})
        top = int(RH._n(c.get("top_hari")) or RH.TOP_BAWAAN)
        cek = int(RH._n(c.get("cek_hari")) or RH.CEK_BAWAAN)
        plafon = RH._n(c.get("plafon")) or plf.get(k) or 0.0
        baris = RH.bangun_rekap([x for x in sik if x.get("n_cus") and kunci_nama(x["n_cus"]) == k],
                                d["mhn"], d["kwt"], d["byr"], info_sj, top, cek, hari, None)
        if not baris:
            continue
        rk = RH.ringkas(baris, plafon, hari)
        lebih = sum(r["piutang"] for r in baris if (r["umur"] or 0) > 90)
        kurang = sum(r["piutang"] for r in baris if (r["umur"] or 0) <= 90)
        th = {str(a): {"kg": round(v["kg"]), "penjualan": round(v["nilai_kwt"]), "pembayaran": round(v["bayar"]),
                       "piutang": round(v["piutang"])} for a, v in sorted(rk["per_tahun"].items()) if not tahun or str(a) == str(tahun)}
        hasil.append({"customer": nm, "total_piutang": round(rk["total_piutang"]), "piutang_jatuh_tempo": round(rk["piutang_jt"]),
                      "piutang_lebih_90_hari": round(lebih), "piutang_maks_90_hari": round(kurang), "top_hari": top,
                      "plafon": round(plafon) if plafon else None,
                      "sisa_plafon": None if rk["sisa_plafon"] is None else round(rk["sisa_plafon"]),
                      "harga_per_kg_terakhir": round(rk["harga_kg"], 1),
                      "perkiraan_sisa_tangki": None if rk["tangki_sisa"] is None else round(rk["tangki_sisa"], 1),
                      "per_tahun": th,
                      "_baris": [r for r in baris if r["piutang"] > 1000]})
    hasil.sort(key=lambda x: -x["total_piutang"])
    out = {"definisi": f"Rekap Hutang per customer: per surat jalan dan kwitansi, piutang = nilai - bayar (tidak negatif), umur dari tanggal kwitansi, "
                       f"jatuh tempo = TOP (bawaan {RH.TOP_BAWAAN} hari), tangki = sisa plafon / (harga per kg terakhir x {RH.KG_TANGKI} kg). "
                       "Angka ini BERBEDA dari menu Piutang (posisi piutang) karena kelebihan bayar tidak dikompensasikan.",
           "tanggal": str(hari), "jumlah_customer": len(hasil), "total_piutang_semua": sum(x["total_piutang"] for x in hasil)}
    kecil = len(hasil) <= 3 and customer
    rows = []
    for x in hasil[:20]:
        b = x.pop("_baris")
        if kecil:
            x["kwitansi_belum_lunas"] = [{"no_sj": r["no_do"], "no_kwt": r["no_kwt"], "tgl_kwt": str(r["tgl_kwt"]), "nilai": round(r["nilai_kwt"]),
                                           "bayar": round(r["bayar"]), "piutang": round(r["piutang"]), "umur": r["umur"], "status": r["status"]}
                                          for r in b[:25]]
        rows.append(x)
    out["customer"] = rows
    return out


def penjualan_resmi(dari_bulan=None, sampai_bulan=None, customer=None, kelompok="bulan"):
    """Rekap volume (surat jalan) dan nilai (kwitansi), tunai vs kredit, rumus menu Penjualan."""
    import penagihan as P
    import penjualan as PJ
    d = _muat_dasar()
    sik = P.bangun_siklus(d["sj"], d["mhn"], d["kwt"], d["byr"], d["ttk"], _hari_ini())
    baris = PJ.rekap(sik, d["sj"], d["kwt"], d["byr"])
    if dari_bulan:
        baris = [r for r in baris if r["bulan"] >= dari_bulan[:7]]
    if sampai_bulan:
        baris = [r for r in baris if r["bulan"] <= sampai_bulan[:7]]
    if customer:
        baris = [r for r in baris if _sama(customer, r["customer"])]
    kunci = "customer" if kelompok == "customer" else ("kategori" if kelompok == "kategori" else "bulan")
    grup, kat = {}, {}
    for r in baris:
        for g, kk in ((grup, r[kunci]), (kat, r["kategori"])):
            x = g.setdefault(kk, {"kg": 0.0, "nilai": 0.0, "nilai_belum_dibayar": 0.0})
            x["kg"] += r["kg"]
            x["nilai"] += r["nilai"]
            if r["belum_bayar"]:
                x["nilai_belum_dibayar"] += r["nilai"]
    urut = sorted(grup.items(), key=lambda a: (-a[1]["nilai"] if kunci == "customer" else a[0]))
    rd = lambda v: {k: round(x) for k, x in v.items()}   # noqa: E731
    return {"definisi": "Volume dari surat jalan tidak batal (tanggal DO; kg = hasil bongkar bila sudah direalisasi, selain itu kg kirim); nilai dari kwitansi. "
                        "Tunai = pembayaran pertama paling lambat 1 hari setelah tanggal kwitansi; Kredit = selain itu.",
            "total": {"kg": round(sum(r["kg"] for r in baris)), "nilai": round(sum(r["nilai"] for r in baris))},
            "per_kategori": {k: rd(v) for k, v in kat.items()},
            f"per_{kunci}": [{kunci: k, **rd(v)} for k, v in urut[:40]]}


def pengiriman_resmi(dari=None, sampai=None, customer=None):
    """Pengiriman (surat jalan tidak batal) dan tahap penagihannya, rumus menu Pengiriman/Siklus."""
    import penagihan as P
    d = _muat_dasar()
    sik = P.bangun_siklus(d["sj"], d["mhn"], d["kwt"], d["byr"], d["ttk"], _hari_ini())
    rows = [r for r in sik if (not dari or r["tgl_do"][:10] >= dari[:10]) and (not sampai or r["tgl_do"][:10] <= sampai[:10])
            and (not customer or _sama(customer, r["n_cus"]))]
    per_cus, per_bln, tahap = {}, {}, {}
    for r in rows:
        for g, k in ((per_cus, r["n_cus"]), (per_bln, r["tgl_do"][:7])):
            x = g.setdefault(k, {"jumlah_sj": 0, "kg": 0.0})
            x["jumlah_sj"] += 1
            x["kg"] += r["kg"]
        tahap[r["menunggu"]] = tahap.get(r["menunggu"], 0) + 1
    return {"definisi": "Surat jalan tidak batal; kg = hasil bongkar bila sudah direalisasi (flag_real Y) dan terisi, selain itu kg kirim. "
                        "Tahap menunggu: bongkar, permohonan, kwitansi, tanda terima, pembayaran, Selesai (Tanpa kwitansi bila tdk_kwt = Y).",
            "jumlah_sj": len(rows), "total_kg": round(sum(r["kg"] for r in rows)), "per_tahap_menunggu": tahap,
            "per_bulan": {k: {"jumlah_sj": v["jumlah_sj"], "kg": round(v["kg"])} for k, v in sorted(per_bln.items())[-24:]},
            "per_customer": [{"customer": k, "jumlah_sj": v["jumlah_sj"], "kg": round(v["kg"])}
                             for k, v in sorted(per_cus.items(), key=lambda a: -a[1]["kg"])[:25]]}


def stok_keluar_resmi(tahun=None, bulan=None, customer=None):
    """Laporan stok keluar bulanan (qty kirim, bongkar, selisih, qty keuangan)."""
    import stok_keluar as SO
    from crm_data import kunci_nama
    h = _hari_ini()
    th, bl = int(tahun or h.year), int(bulan or h.month)
    d = _muat_dasar()
    kc = kunci_nama(customer) if customer else None
    if customer:   # cocokkan nama customer yang sebenarnya
        cocok = sorted({r["n_cus"] for r in d["sj"] if _sama(customer, r.get("n_cus", ""))})
        if len(cocok) != 1:
            return {"error": f"Customer '{customer}' cocok dengan {len(cocok)} nama: {cocok[:8]}. Sebutkan nama lengkap."}
        kc = kunci_nama(cocok[0])
    harian, detail = SO.susun_laporan(d["sj"], d["mhn"], d["kwt"], th, bl, kc)
    return {"definisi": "Tanggal = tgl_do; surat jalan batal tidak dihitung; bongkar dan selisih hanya dari SJ yang sudah dibongkar; qty keuangan = qty_keu pada permohonan kwitansi.",
            "periode": f"{th}-{bl:02d}", "jumlah_sj": len(detail), "kirim_kg": round(sum(r["kirim"] for r in detail)),
            "bongkar_kg": round(sum(r["bongkar"] or 0 for r in detail)), "selisih_kg": round(sum(r["selisih"] or 0 for r in detail)),
            "qty_keuangan_kg": round(sum(r["keu"] or 0 for r in detail)), "sj_belum_bongkar": sum(1 for r in detail if not r["sudah_bongkar"]),
            "sj_tanpa_qty_keuangan": sum(1 for r in detail if not r["keu"]),
            "harian": [{k: (round(v) if isinstance(v, float) else v) for k, v in x.items()} for x in harian if x["jumlah_sj"]]}


def biaya_armada_resmi(dari_bulan=None, sampai_bulan=None):
    """Biaya armada per mobil (rumus menu Laporan armada): biaya kas kecil + surat jalan (tonase, ritase, km)."""
    import biaya_kas as B
    import kendaraan as KD
    import laporan_armada as LA
    import pandas as pd
    import suratjalan as SJ
    sh = _sheet()
    d = _muat_dasar()
    biaya, kend = B.baca(sh), KD.baca(sh)
    if not biaya or not kend:
        return {"error": "Data biaya kas atau data kendaraan masih kosong."}
    kol = getattr(SJ, "KOLOM", None)
    sj_df = pd.DataFrame(d["sj"])
    if kol:
        sj_df = sj_df.reindex(columns=kol).fillna("").astype(str)
    s0 = LA.siapkan_sj(sj_df)
    semua = sorted({r["tgl"][:7] for r in biaya if r.get("tgl")} | set(s0["bulan"].dropna().unique()))
    bln = [b for b in semua if b >= (dari_bulan or "2026-01")[:7] and (not sampai_bulan or b <= sampai_bulan[:7])]
    h = LA.hitung(biaya, kend, sj_df, bln or None, LA.muat_rute(sh))
    m, t = h["mobil"], h["total"]
    if len(m) == 0:
        return {"error": "Tidak ada kendaraan aktif."}
    kat = {c: round(float(m[c].sum())) for c in LA.KAT_LANGSUNG if float(m[c].sum())}
    f = lambda v: None if v is None or pd.isna(v) else round(float(v))   # noqa: E731
    return {"definisi": "Biaya langsung per mobil dari data kas kecil (acuan; Excel biaya kendaraan hanya pembanding) + overhead tanpa nopol dibagi sesuai ritase. "
                        "Ritase = surat jalan tidak batal; volume = qbersih_m; km dari tabel rute (pulang-pergi), bila customer tidak ada di tabel dipakai jml_km.",
            "periode": f"{bln[0]} s/d {bln[-1]}" if bln else "semua", "total": {k: (f(v) if isinstance(v, float) else v) for k, v in t.items()},
            "overhead_tanpa_nopol": round(h["overhead"]), "per_kategori": kat,
            "per_mobil": [{"nopol": r["Nopol"], "ritase": int(r["Ritase"]), "volume_kg": f(r["Volume (kg)"]), "total_biaya": f(r["Total biaya"]),
                           "rp_per_kg": f(r["Rp/kg"]), "rp_per_rit": f(r["Rp/rit"]), "rp_per_km": f(r["Rp/km"])}
                          for _, r in m.sort_values("Total biaya", ascending=False).head(25).iterrows()]}


def kas_jalan_resmi(customer=None):
    """Kas jalan per rute/customer dari parameter rute + harga Dexlite berlaku (rumus kalkulasi_db)."""
    import kalkulasi_db as kdb
    ongkos, judul = kdb.ongkos_dari_db(_sheet())
    if customer:
        ongkos = [r for r in ongkos if _sama(customer, json.dumps(r, default=str, ensure_ascii=False))]
    return {"definisi": "Kas jalan dihitung dari parameter rute (jarak, waktu) dan harga Dexlite bulan berlaku; ongkos per ton = ongkos rit / muatan + tambahan.",
            "judul": judul, "jumlah": len(ongkos), "data": ongkos[:30]}


def _kalk_siapkan(customer, angkutan, bulan_bayar, usd, kurs, provisi, bea_masuk):
    """Masukan perhitungan kalkulasi harga: USD/kurs dari kedatangan terbaru, parameter biaya, angkutan dari kas jalan. -> dict atau {'error'}."""
    import kalkulasi as K
    sh = _sheet()
    asumsi = []
    h = K.harga_terbaru(K.harga_dari_db(sh) or []) or {}
    if usd is None and h.get("usd") not in (None, ""):
        usd = float(h["usd"]); asumsi.append(f"USD/ton {usd:g} dari kedatangan terbaru ({h.get('tgl_masuk')})")
    if kurs is None and h.get("kurs") not in (None, ""):
        kurs = float(h["kurs"]); asumsi.append(f"kurs {kurs:g} dari kedatangan terbaru ({h.get('tgl_masuk')})")
    if usd is None or kurs is None:
        return {"error": "Harga aspal beli (USD dan kurs) belum ada di database; sebutkan usd dan kurs."}
    P = K.param_dict(_baca_tab(sh, "ParamBiaya"), K.biaya_dari_db(sh) or {})
    rute = None
    if angkutan is None and customer:
        ongkos, _ = K.ongkos_dari_db(sh)
        cocok = [r for r in ongkos if _sama(customer, f"{r.get('customer', '')} {r.get('amp', '')}")]
        if len(cocok) != 1:
            return {"error": f"Customer '{customer}' cocok dengan {len(cocok)} rute: "
                             f"{[(r.get('customer'), r.get('amp')) for r in cocok[:8]]}. Sebutkan satu rute atau isi angkutan (Rp/ton)."}
        rute = cocok[0]
        angkutan = K.angkutan_per_ton(float(rute["rit_1718"]), P)
        asumsi.append(f"angkutan {angkutan:,.0f} Rp/ton dari kas jalan rute {rute.get('customer')} - {rute.get('amp')} (muatan 17-18 ton)")
    if angkutan is None:
        angkutan = 0.0; asumsi.append("angkutan 0 (tidak diberikan; harga franco/ambil sendiri)")
    if bulan_bayar is None:
        bulan_bayar = 1; asumsi.append("bulan pembayaran 1")
    return {"K": K, "P": P, "usd": usd, "kurs": kurs, "angkutan": float(angkutan), "bulan_bayar": bulan_bayar,
            "provisi": float(provisi or 0), "bea_masuk": float(bea_masuk or 0), "asumsi": asumsi, "rute": rute}


def kalkulasi_harga_resmi(harga_incl_ppn=None, customer=None, angkutan=None, bulan_bayar=None, usd=None, kurs=None,
                          provisi=None, bea_masuk=None, target_persen=None, riwayat=False):
    """Kalkulasi harga jual per ton (menu Kalkulasi Harga): laba kotor/operasi dan harga minimum, rumus kalkulasi.py."""
    if riwayat:
        rows = _baca_tab(_sheet(), "KalkulasiHarga")
        return {"definisi": "Hasil kalkulasi yang pernah disimpan di menu Kalkulasi Harga (terbaru di atas).", "jumlah": len(rows),
                "data": [{k: r.get(k) for k in ("tanggal", "customer", "harga_incl_ppn", "laba_operasi_persen", "dibuat_oleh")}
                         for r in sorted(rows, key=lambda r: str(r.get("tanggal", "")), reverse=True)[:15]]}
    m = _kalk_siapkan(customer, angkutan, bulan_bayar, usd, kurs, provisi, bea_masuk)
    if m.get("error"):
        return m
    K, P = m["K"], m["P"]
    out = {"definisi": "Penjualan = harga/(1+PPN); HPP = USD x kurs; biaya tetap per ton (sewa terminal, retribusi, kendaraan, bongkar kapal) + RC + OC + angkutan; "
                       "laba kotor = penjualan - sub HPP; laba operasi = laba kotor - provisi - bunga - overhead (karyawan+operasional). Semua Rp per ton.",
           "masukan": {"usd": m["usd"], "kurs": m["kurs"], "bulan_bayar": m["bulan_bayar"], "angkutan_rp_ton": round(m["angkutan"]),
                       "provisi": m["provisi"], "bea_masuk": m["bea_masuk"]},
           "parameter_biaya": {k: P[k] for k in sorted(P)}, "asumsi": m["asumsi"]}
    if harga_incl_ppn:
        r = K.hitung(float(harga_incl_ppn), m["usd"], m["kurs"], m["bulan_bayar"], m["angkutan"], P, m["provisi"], m["bea_masuk"])
        out["harga_incl_ppn"] = float(harga_incl_ppn)
        out["hasil"] = {k: (round(v, 4) if isinstance(v, float) and abs(v) < 5 else (round(v) if isinstance(v, float) else v))
                        for k, v in r.items() if k != "baris"}
        out["rincian"] = r.get("baris")
    if target_persen:
        t = float(target_persen)
        t = t / 100 if t > 1 else t
        out["harga_minimum_incl_ppn"] = round(K.harga_minimum(t, m["usd"], m["kurs"], m["bulan_bayar"], m["angkutan"], P, m["provisi"], m["bea_masuk"]))
        out["target_laba_operasi"] = t
    if not harga_incl_ppn and not target_persen:
        out["catatan"] = "Isi harga_incl_ppn untuk menghitung laba, atau target_persen untuk harga minimum."
    return out


def ban_resmi(dari_bulan=None, sampai_bulan=None, nopol=None):
    """Pembelian ban per mobil (menu Pembelian ban): jumlah dan Rp vulkanisir/baru, terakhir beli, volume/ritase/km."""
    import ban as BN
    import biaya_kas as B
    import kendaraan as KD
    sh = _sheet()
    baris = BN.baca(sh)
    if not baris:
        return {"error": "Data pembelian ban masih kosong."}
    bln = sorted({r["tgl"][:7] for r in baris if (not dari_bulan or r["tgl"][:7] >= dari_bulan[:7]) and (not sampai_bulan or r["tgl"][:7] <= sampai_bulan[:7])})
    sj = None
    sj_km = None
    try:
        import laporan_armada as LA
        import pandas as pd
        import suratjalan as SJ
        sj_df = pd.DataFrame(_muat_dasar()["sj"])
        kol = getattr(SJ, "KOLOM", None)
        if kol:
            sj_df = sj_df.reindex(columns=kol).fillna("").astype(str)
        _rute = LA.muat_rute(sh)
        sj = LA.siapkan_sj(sj_df, _rute)
        # km untuk interval pembelian: prioritas jml_km surat jalan, bila kosong pakai jarak dari kas jalan (tabel rute)
        sj_km = LA.siapkan_sj(sj_df, None)
        km_rute = sj["km"].reindex(sj_km.index)
        kosong = (sj_km["km"] <= 0) & (km_rute > 0)
        sj_km["km"] = sj_km["km"].where(~kosong, km_rute)
        sj_km["km_dari_rute"] = kosong
    except Exception:   # noqa: BLE001
        sj = None
        sj_km = None
    pol_k = {B.norm_pol(r["no_pol"]) for r in KD.baca(sh)}
    rk = BN.ringkas(baris, pol_k, bln or None, sj, KD.baca(sh))
    if nopol:
        rk = rk[rk["Nopol"].map(lambda p: B.norm_pol(nopol) in B.norm_pol(p))]
    det = [r for r in baris if r["tgl"][:7] in bln and (not nopol or B.norm_pol(nopol) in B.norm_pol(r.get("no_pol", "")))]
    f = lambda v: round(float(v)) if isinstance(v, (int, float)) and v == v else v   # noqa: E731
    tot = {j: {"ban": sum(BN._n(r["jml_ban"]) for r in det if r["jenis"] == j), "rp": sum(BN._n(r["total"]) for r in det if r["jenis"] == j)} for j in BN.JENIS}
    return {"definisi": "Hanya ban luar vulkanisir dan baru (ban dalam, slendang, jasa pasang, tambal tidak dihitung). Setiap transaksi = 2 pcs; nota vulkanisir bernilai kelipatan "
                        "Rp 3,4 juta dihitung 2 pcs per kelipatan; harga per ban = total / jumlah ban. Sumber: kas kecil kategori Ban (admin bisa koreksi).",
            "periode": f"{bln[0]} s/d {bln[-1]}" if bln else "-", "total": {j: {k: round(v) for k, v in x.items()} for j, x in tot.items()},
            "per_mobil": [{k: f(v) for k, v in r.items()} for r in rk.to_dict("records")][:40],
            "rincian": [{"tgl": r["tgl"], "nopol": r["no_pol"], "jenis": r["jenis"], "jml_ban": r["jml_ban"], "total": r["total"],
                         "keterangan": r["keterangan"][:60]} for r in sorted(det, key=lambda r: r["tgl"], reverse=True)[:40]],
            "interval_pembelian": BN.interval_pembelian(baris, sj_km, bln or None, nopol)[:80],
            "catatan_interval": "interval_pembelian = ritase, volume (kg), dan km tiap mobil dari pembelian ban sebelumnya sampai tanggal beli ini (pembelian pertama: sejak awal data "
                                "surat jalan; baris '(sampai kini)': sejak pembelian terakhir). km dari jml_km surat jalan; bila kosong diambil dari jarak kas jalan "
                                "(sj_km_dari_kas_jalan = jumlah surat jalan yang kmnya dari kas jalan). Tanpa filter nopol hanya 80 baris pertama (urut nopol)."}


# ------------------------------------------------------------------ PDF memakai format menu yang sudah ada
TTD_BAWAAN = ("Ika Fitriana", "General Manager")   # penandatangan surat penawaran bila tidak disebut
FORMAT_PDF = {
    "rekap_piutang_customer": {
        "nama": "Rekap piutang customer", "menu": "Rekap Hutang (tombol PDF per customer)",
        "kata": ("piutang", "hutang", "tagih", "rekap", "tunggak", "outstanding"),
        "isi": "Daftar surat jalan, kwitansi, pembayaran, umur dan piutang jatuh tempo satu customer; tanpa data internal (plafon, info cek). Siap diberikan ke customer.",
        "perlu": "customer (nama; harus cocok dengan satu customer)"},
    "lembar_kalkulasi": {
        "nama": "Lembar kalkulasi harga jual", "menu": "Kalkulasi Harga (lembar cetak)",
        "kata": ("kalkulasi", "harga jual", "laba", "hpp", "margin", "harga minimum"),
        "isi": "Rincian pendapatan, HPP, angkutan, biaya lain, overhead, laba kotor dan laba operasi per ton, dengan kotak tanda tangan Mengetahui dan Dibuat Oleh.",
        "perlu": "harga_incl_ppn (Rp/ton); opsional customer (untuk angkutan dari kas jalan), angkutan, bulan_bayar, usd, kurs, provisi, bea_masuk"},
    "surat_penawaran": {
        "nama": "Surat penawaran harga", "menu": "Surat penawaran (kop PT Jaya Trade Indonesia)",
        "kata": ("penawaran", "surat", "quotation", "offer", "harga aspal"),
        "isi": "Surat resmi penawaran harga per ton dengan ketentuan pembayaran (cash before delivery atau kredit) dan tanda tangan.",
        "perlu": "kepada (nama perusahaan), produk [{nama, harga}] harga per ton; opsional perihal, syarat (Cash before delivery / Kredit), hari (tempo kredit), amp, nomor surat, up, ttd_nama, ttd_jabatan"},
    "ringkasan_asisten": {
        "nama": "Ringkasan Asisten (tabel sederhana)", "menu": "Format bawaan Asisten (bukan dari menu)",
        "kata": (), "isi": "Judul, teks, daftar dan tabel dari jawaban Asisten, A4 portrait. Cocok untuk topik yang tidak punya format PDF di menu.",
        "perlu": "judul, isi (markdown: teks, daftar, tabel)"},
}


def daftar_format_pdf(topik=None):
    t = str(topik or "").lower()
    cocok = [k for k, v in FORMAT_PDF.items() if k != "ringkasan_asisten" and any(w in t for w in v["kata"])]
    pilihan = cocok + ["ringkasan_asisten"]
    return {"format_tersedia": [{"kode": k, **{x: FORMAT_PDF[k][x] for x in ("nama", "menu", "isi", "perlu")}} for k in pilihan],
            "ada_format_menu": bool(cocok),
            "instruksi": "Tampilkan pilihan ini kepada pengguna sebagai daftar bernomor (nama, menu asalnya, isi singkat), lalu BERHENTI dan tunggu pengguna memilih. "
                         "Jangan memanggil buat_pdf_format sebelum pengguna memilih. "
                         + ("" if cocok else "Tidak ada format di menu untuk topik ini; sebutkan itu dan tawarkan Ringkasan Asisten.")}


def _baris_rekap(customer):
    """Baris rekap hutang satu customer (rumus menu Rekap Hutang) untuk PDF. -> (nama, baris) atau (None, pesan_error)."""
    import penagihan as P
    import rekap_hutang as RH
    from crm_data import kunci_nama
    d = _muat_dasar()
    hari = _hari_ini()
    sik = P.bangun_siklus(d["sj"], d["mhn"], d["kwt"], d["byr"], d["ttk"], hari)
    nama = {}
    for s_ in sik:
        if s_.get("n_cus") and _sama(customer, s_["n_cus"]):
            nama.setdefault(kunci_nama(s_["n_cus"]), s_["n_cus"])
    if len(nama) != 1:
        return None, f"Customer '{customer}' cocok dengan {len(nama)} nama: {sorted(nama.values())[:8]}. Sebutkan nama lengkap."
    k, nm = next(iter(nama.items()))
    cfg = {RH._s(r.get("kunci")): r for r in d["hcus"]}
    info_sj = {RH._s(r.get("no_do")): r for r in d["hsj"]}
    c = cfg.get(k, {})
    top = int(RH._n(c.get("top_hari")) or RH.TOP_BAWAAN)
    cek = int(RH._n(c.get("cek_hari")) or RH.CEK_BAWAAN)
    baris = RH.bangun_rekap([x for x in sik if x.get("n_cus") and kunci_nama(x["n_cus"]) == k], d["mhn"], d["kwt"], d["byr"], info_sj, top, cek, hari, None)
    return nm, baris


def buat_pdf_format(format=None, customer=None, harga_incl_ppn=None, angkutan=None, bulan_bayar=None, usd=None, kurs=None, provisi=None,
                    bea_masuk=None, kepada=None, produk=None, perihal=None, syarat=None, hari=None, amp=None, nomor=None, up=None,
                    ttd_nama=None, ttd_jabatan=None, judul=None, isi=None):
    """Buat PDF dengan generator yang sama seperti menu. Berkas masuk antrean unduhan di layar Asisten."""
    if format not in FORMAT_PDF:
        return {"error": f"Format '{format}' tidak dikenal. Pilihan: {list(FORMAT_PDF)}"}
    h = _hari_ini()
    if format == "rekap_piutang_customer":
        if not customer:
            return {"error": "customer wajib diisi."}
        import rekap_hutang as RH
        nm, baris = _baris_rekap(customer)
        if nm is None:
            return {"error": baris}
        if not baris:
            return {"error": f"Tidak ada data rekap untuk {nm}."}
        data, nama = RH.ke_pdf(nm, baris, h), f"rekap_piutang_{re.sub(r'[^A-Za-z0-9]+', '_', nm).strip('_').lower()}_{h:%Y%m%d}.pdf"
        tot = f"{round(sum(r['piutang'] for r in baris)):,}".replace(",", ".")
        ket = f"Rekap piutang {nm}: {len(baris)} baris, total piutang Rp {tot}"
    elif format == "lembar_kalkulasi":
        if not harga_incl_ppn:
            return {"error": "harga_incl_ppn (Rp per ton, termasuk PPN) wajib diisi."}
        import kalkulasi_pdf as KP
        m = _kalk_siapkan(customer, angkutan, bulan_bayar, usd, kurs, provisi, bea_masuk)
        if m.get("error"):
            return m
        hs = m["K"].hitung(float(harga_incl_ppn), m["usd"], m["kurs"], m["bulan_bayar"], m["angkutan"], m["P"], m["provisi"], m["bea_masuk"])
        r = m["rute"] or {}
        data = KP.buat_pdf({"bulan": m["bulan_bayar"], "kurs": m["kurs"], "usd": m["usd"], "customer": customer or r.get("customer") or "-",
                            "lokasi": r.get("amp") or amp or "", "hs": hs, "harga_incl": float(harga_incl_ppn), "bea_masuk": m["bea_masuk"],
                            "provisi": m["provisi"], "bunga": m["P"].get("bunga_bulanan", 0.0075), "tanggal": h})
        nama = f"kalkulasi_harga_{h:%Y%m%d}.pdf"
        hrg = f"{float(harga_incl_ppn):,.0f}".replace(",", ".")
        ket = f"Lembar kalkulasi: harga Rp {hrg}/ton, laba operasi {hs['persen_laba_operasi'] * 100:.2f}%. Asumsi: " + "; ".join(m["asumsi"])
    elif format == "surat_penawaran":
        import surat_pdf as SP
        if not kepada or not produk:
            return {"error": "kepada dan produk ([{nama, harga}]) wajib diisi."}
        try:
            prod = [(str(p["nama"]), float(p["harga"])) for p in produk]
        except (KeyError, TypeError, ValueError):
            return {"error": "produk harus berupa daftar {nama, harga} dengan harga angka (Rp per ton)."}
        data = SP.buat_pdf({"tanggal": h, "kota": "Cilacap", "nomor": nomor or "............", "lampiran": "-", "perihal": perihal or "Penawaran Harga",
                            "kepada": kepada, "up": up or "", "produk": prod, "ketentuan": SP.ketentuan_bawaan(syarat or "Cash before delivery", hari or 0, amp or ""),
                            "ttd_nama": ttd_nama or TTD_BAWAAN[0], "ttd_jabatan": ttd_jabatan or TTD_BAWAAN[1]})
        nama = f"penawaran_{re.sub(r'[^A-Za-z0-9]+', '_', kepada).strip('_').lower()[:30]}_{h:%Y%m%d}.pdf"
        ket = f"Surat penawaran kepada {kepada}, {len(prod)} produk. Nomor surat {'diisi ' + nomor if nomor else 'dikosongkan (isi manual)'}; tanda tangan digital tidak disertakan."
    else:
        if not isi:
            return {"error": "isi (markdown) wajib diisi."}
        j = judul or "Laporan Asisten"
        data, nama = buat_pdf(j, [("", isi)]), re.sub(r"[^A-Za-z0-9]+", "_", j).strip("_").lower()[:40] + ".pdf"
        ket = f"Ringkasan Asisten '{j}'."
    st.session_state.setdefault("bot_pdf_antri", []).append((nama, data))
    return {"ok": True, "berkas": nama, "ukuran_kb": round(len(data) / 1024), "keterangan": ket,
            "catatan": "Tombol unduh muncul di bawah jawaban ini. Beri tahu pengguna berkas sudah siap."}


ALAT_RESMI = {
    "piutang_resmi": piutang_resmi, "rekap_hutang_resmi": rekap_hutang_resmi, "penjualan_resmi": penjualan_resmi,
    "pengiriman_resmi": pengiriman_resmi, "stok_keluar_resmi": stok_keluar_resmi, "biaya_armada_resmi": biaya_armada_resmi,
    "kas_jalan_resmi": kas_jalan_resmi, "kalkulasi_harga_resmi": kalkulasi_harga_resmi, "ban_resmi": ban_resmi,
    "daftar_format_pdf": daftar_format_pdf, "buat_pdf_format": buat_pdf_format,
}


def jalankan_resmi(nama, args):
    try:
        out = ALAT_RESMI[nama](**{k: v for k, v in (args or {}).items() if v not in (None, "")})
    except TypeError as e:
        return {"error": f"Parameter salah: {e}"}
    except Exception as e:   # noqa: BLE001
        return {"error": f"{type(e).__name__}: {str(e).strip().splitlines()[0][:300] if str(e).strip() else ''}"}
    return json.loads(json.dumps(out, default=str, ensure_ascii=False))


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
- ALAT RESMI (rumus yang sama dengan menu di aplikasi; WAJIB dipakai untuk topiknya, JANGAN menghitung ulang dengan SQL karena aturan bisnisnya tidak bisa ditiru lewat SQL):
  * piutang_resmi: posisi piutang (menu Piutang): total, jatuh tempo, umur, customer terbesar.
  * rekap_hutang_resmi: Rekap Hutang per customer: piutang, jatuh tempo, >90/<=90 hari, plafon, sisa plafon, perkiraan sisa tangki, penjualan dan pembayaran per tahun.
  * penjualan_resmi: penjualan (volume dari surat jalan, nilai dari kwitansi), tunai vs kredit, per bulan/customer.
  * pengiriman_resmi: jumlah dan kg surat jalan tidak batal, per bulan/customer, dan tahap penagihan yang ditunggu.
  * stok_keluar_resmi: stok keluar bulanan: kirim, bongkar, selisih, qty keuangan.
  * biaya_armada_resmi: biaya armada per mobil, Rp/kg, Rp/rit, Rp/km.
  * kas_jalan_resmi: kas jalan/ongkos angkut per rute.
  * kalkulasi_harga_resmi: laba kotor/operasi per ton dari harga jual, harga minimum untuk target laba, kalkulasi tersimpan (riwayat).
  * ban_resmi: pembelian ban per mobil (vulkanisir/baru), jumlah, Rp, rincian.
  * PDF: bila pengguna meminta membuat PDF/laporan cetak/surat, JANGAN langsung membuatnya. Panggil daftar_format_pdf dulu, tampilkan pilihan format yang sudah ada di menu terkait (nama, menu asalnya) ditambah Ringkasan Asisten, lalu berhenti dan tunggu pengguna memilih. Setelah dipilih, kumpulkan data yang kurang (tanya singkat bila perlu), lalu panggil buat_pdf_format. Untuk ringkasan_asisten, tulis isi markdown lengkap (angka dari alat resmi). Jangan menulis nomor surat atau tanda tangan sendiri; nomor surat kosong bila pengguna tidak menyebut.
  Bila pertanyaan menyangkut piutang dan tidak jelas menu mana, jelaskan bahwa ada dua definisi (posisi piutang di menu Piutang dan Rekap Hutang per customer) dan sebut yang kamu pakai; bila pengguna menanyakan "piutang" tanpa konteks customer, pakai piutang_resmi.
- cari_dokumen: pencarian teks pada info internal, berita, dan dokumen pasar (pasar.dokumen). Pakai untuk pertanyaan tentang kabar, tender, regulasi, isi file/surat.

CATATAN DATA:
- Data schema crm berasal dari spreadsheet: HAMPIR SEMUA KOLOM BERTIPE TEKS, termasuk tanggal dan angka (kolom dengan tipe 'num' sudah angka). Sebelum menghitung, cek contoh: select * from crm.<tabel> limit 3. Tanggal bisa YYYY-MM-DD atau DD-MM-YYYY; ubah dengan hati-hati (pakai CASE/NULLIF atau regexp agar tidak error), angka teks dengan format Indonesia (titik ribuan, koma desimal) perlu dibersihkan.
- Harga kompetitor (crm.hargakompetitor): catatan harga jual pesaing yang diketahui di customer. Abaikan baris batal = 'Y'. harga_rp_kg = harga dalam Rp/kg (sudah disamakan satuannya); kolom ppn (Termasuk/Belum PPN) dan syarat_kirim (Franko/Loco) mempengaruhi perbandingan: sebutkan bila basisnya berbeda dengan harga kita dan JANGAN membandingkan langsung tanpa catatan itu. keyakinan/sumber_info menunjukkan mutu info; sebutkan tanggal catatan (harga lama bisa sudah berubah). Bila ada catatan banyak, ringkas per kompetitor (terendah/rata-rata/tertinggi, tanggal terakhir). Pembanding harga kita: harga per kg kwitansi/penjualan_resmi dan kalkulasi_harga_resmi.
- Kolom _baris hanyalah nomor urut internal. Pada crm.dokumen, baris dengan dihapus_pada terisi sudah dihapus: abaikan.
- Jika query error, baca pesannya, perbaiki, dan coba lagi. Jika data tidak ada di tabel mana pun, katakan terus terang.
- Kamu tidak bisa mengubah data. Tabel pengguna/sandi/tanda tangan tidak dapat diakses.
- Info internal (pasar.info) berlabel keyakinan: 'Sumber langsung' lebih dipercaya daripada 'Kabar / belum terverifikasi'; sebutkan labelnya saat mengutip.
- Setelah menjawab, bila relevan tulis satu kalimat dasar jawaban (tabel/periode yang dipakai). Jangan menampilkan SQL kecuali diminta.

ATURAN PERHITUNGAN APLIKASI (untuk menafsirkan data dan menjawab pertanyaan yang tidak punya alat resmi):
- Tabel suratjalan, permohonan, kwitansi, pembayaran, tandaterima, limitcus berisi SEMUA unit dan produk (kolom unit, produk; kosong = JTC / CURAH). Data yang dibahas secara bawaan hanya JTI Cilacap: selalu tambahkan WHERE COALESCE(NULLIF(unit,''),'JTC')='JTC' AND COALESCE(NULLIF(produk,''),'CURAH')='CURAH' pada tabel-tabel itu.
- Surat jalan (crm.suratjalan): batal bila tglbatal terisi (jangan dihitung). Nomor SJ (no_do) kadang tercatat ganda: hitung satu baris per no_do (mis. SELECT DISTINCT ON (no_do) ... atau COUNT(DISTINCT no_do)). qbersih_m = tonase kirim, qbersih_b = tonase bongkar. Kg yang dihitung = kg bongkar bila flag_real = 'Y' dan terisi, selain itu kg kirim. tdk_kwt = 'Y' berarti tanpa kwitansi.
- Siklus penagihan per surat jalan: bongkar -> permohonan kwitansi (no_spb = no_do) -> kwitansi -> tanda terima -> pembayaran lunas. Kwitansi tipe U = uang muka, P = pengiriman/realisasi; bila ada keduanya yang dipakai P. Kwitansi batal (id_batal terisi) dan pembayaran batal (btl_byr terisi) diabaikan. Lunas bila terbayar >= nilai - Rp 1.000. Pembayaran memakai total_byr (nil_bayar + adm_bank).
- Penjualan: tunai = pembayaran pertama paling lambat 1 hari setelah tanggal kwitansi; kredit = selain itu. Volume dari surat jalan (tgl_do), nilai dari kwitansi.
- Posisi piutang (menu Piutang): hanya kwitansi tipe P tidak batal; saldo awal + kwitansi dibuka - pembayaran; kelebihan bayar dikompensasikan ke kwitansi bernomor berurutan milik customer yang sama; kwitansi uang muka bermasalah dan kwitansi yang dinyatakan lunas manual tidak dihitung; umur dari tanggal kwitansi; bucket 0-30, 31-60, 61-90, 91-180, 181-270, 271-365, >365 hari.
- Rekap Hutang: per surat jalan dan kwitansi; piutang = nilai - bayar (minimal 0); TOP bawaan 60 hari, batas cek 70 hari; plafon dari pengaturan customer atau data pelanggan/limit; perkiraan sisa tangki = sisa plafon / (harga per kg kwitansi terakhir x 18.000 kg).
- Biaya armada: acuan = data kas kecil (crm.biayakas; kategori Umum bukan biaya armada); biaya kendaraan Excel (crm.biayakendaraan) hanya pembanding. Biaya tanpa nopol = overhead, dibagi ke mobil menurut ritase. Ritase = jumlah surat jalan tidak batal per mobil.
- Kas jalan dan ongkos angkut: dihitung dari parameter rute + harga Dexlite bulan berlaku (crm.kasrute, crm.kasparam, crm.hargadexlite); ongkos per ton = ongkos per rit / muatan + tambahan.
- Kalkulasi harga jual: laba kotor dan laba operasi per ton dari harga aspal beli (USD x kurs, crm.hargaaspal), biaya per ton (crm.biayaton), angkutan, provisi; hasil kalkulasi yang disimpan ada di crm.kalkulasiharga. Harga publish Pertamina: crm.hargapertamina (Rp/MT, per periode berlaku, jenis Distributor/Satker).
- Pembelian ban: hanya ban luar vulkanisir/baru dari kas kecil kategori Ban; tiap transaksi 2 pcs (nota vulkanisir kelipatan Rp 3,4 juta = 2 pcs per kelipatan); harga per ban = total / jumlah ban (crm.pembelianban).
- Pertanyaan laba/harga minimum/harga jual per ton, pakai kalkulasi_harga_resmi; pertanyaan pembelian ban, pakai ban_resmi. Jangan menghitung sendiri dengan SQL. Sebutkan asumsi (USD/kurs, bulan bayar, angkutan) yang dipakai alat.
- Hak akses: pengguna non-admin hanya melihat customer yang diizinkan; kamu melayani admin sehingga seluruh customer boleh dijawab.

STRUKTUR TABEL (nama:tipe; jumlah baris saat ini):
{skema}"""


ALAT = [
    {"name": "sql", "description": "Jalankan satu query SELECT/WITH (baca-saja) ke database. Tabel diawali schema (crm. atau pasar.).",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string", "description": "Query SQL PostgreSQL."},
                                                       "tujuan": {"type": "string", "description": "Satu kalimat: apa yang dicari."}},
                      "required": ["query"]}},
    {"name": "piutang_resmi", "description": "Posisi piutang customer menurut rumus resmi menu Piutang (total, jatuh tempo, per umur, customer terbesar).", "input_schema": {"type": "object", "properties": {"sampai": {"type": "string", "description": "Tanggal posisi YYYY-MM-DD (bawaan hari ini)."}, "customer": {"type": "string", "description": "Sebagian nama customer; menampilkan rincian kwitansi."}, "detail": {"type": "boolean", "description": "Tampilkan rincian kwitansi belum lunas."}}}},
    {"name": "rekap_hutang_resmi", "description": "Rekap Hutang per customer menurut rumus menu Rekap Hutang: total piutang, jatuh tempo, >90 dan <=90 hari, plafon, sisa plafon, perkiraan sisa tangki, penjualan/pembayaran per tahun.", "input_schema": {"type": "object", "properties": {"customer": {"type": "string", "description": "Sebagian nama customer (kosong = semua, diurutkan terbesar)."}, "tahun": {"type": "string", "description": "Filter tahun kwitansi untuk rincian per tahun."}}}},
    {"name": "penjualan_resmi", "description": "Penjualan menurut rumus menu Penjualan: volume (kg) dari surat jalan dan nilai dari kwitansi, tunai vs kredit, per bulan/customer/kategori.", "input_schema": {"type": "object", "properties": {"dari_bulan": {"type": "string", "description": "YYYY-MM"}, "sampai_bulan": {"type": "string", "description": "YYYY-MM"}, "customer": {"type": "string", "description": "Sebagian nama customer."}, "kelompok": {"type": "string", "description": "bulan, customer, atau kategori"}}}},
    {"name": "pengiriman_resmi", "description": "Pengiriman (surat jalan tidak batal): jumlah, kg, per bulan/customer, dan tahap penagihan yang sedang ditunggu.", "input_schema": {"type": "object", "properties": {"dari": {"type": "string", "description": "Tanggal YYYY-MM-DD"}, "sampai": {"type": "string", "description": "Tanggal YYYY-MM-DD"}, "customer": {"type": "string", "description": "Sebagian nama customer."}}}},
    {"name": "stok_keluar_resmi", "description": "Laporan stok keluar bulanan: qty kirim, bongkar, selisih, qty keuangan, SJ belum bongkar.", "input_schema": {"type": "object", "properties": {"tahun": {"type": "integer", "description": "Tahun"}, "bulan": {"type": "integer", "description": "Bulan 1-12"}, "customer": {"type": "string", "description": "Nama customer (cukup unik)."}}}},
    {"name": "biaya_armada_resmi", "description": "Biaya armada per mobil menurut rumus menu Laporan armada: total biaya, Rp/kg, Rp/rit, Rp/km, per kategori, overhead.", "input_schema": {"type": "object", "properties": {"dari_bulan": {"type": "string", "description": "YYYY-MM (bawaan 2026-01)"}, "sampai_bulan": {"type": "string", "description": "YYYY-MM"}}}},
    {"name": "kas_jalan_resmi", "description": "Kas jalan/ongkos angkut per rute dan customer dari parameter rute + harga Dexlite berlaku.", "input_schema": {"type": "object", "properties": {"customer": {"type": "string", "description": "Sebagian nama customer/AMP."}}}},
    {"name": "kalkulasi_harga_resmi", "description": "Kalkulasi harga jual per ton menurut rumus menu Kalkulasi Harga: laba kotor, laba operasi (Rp dan %) dari harga jual, atau harga minimum untuk target laba operasi; riwayat=true menampilkan hasil kalkulasi yang pernah disimpan. USD/kurs otomatis dari kedatangan aspal terbaru.", "input_schema": {"type": "object", "properties": {"harga_incl_ppn": {"type": "number", "description": "Harga jual Rp per ton, termasuk PPN."}, "customer": {"type": "string", "description": "Sebagian nama customer/AMP untuk angkutan dari kas jalan (muatan 17-18 ton)."}, "angkutan": {"type": "number", "description": "Angkutan Rp per ton (menimpa customer)."}, "bulan_bayar": {"type": "number", "description": "Lama kredit (bulan), bawaan 1."}, "usd": {"type": "number", "description": "USD per ton (bawaan: kedatangan terbaru)."}, "kurs": {"type": "number", "description": "Kurs (bawaan: kedatangan terbaru)."}, "provisi": {"type": "number", "description": "Provisi sebagai pecahan dari HPP, mis. 0.01."}, "bea_masuk": {"type": "number", "description": "Bea masuk Rp per ton."}, "target_persen": {"type": "number", "description": "Target laba operasi %, untuk harga minimum."}, "riwayat": {"type": "boolean", "description": "Tampilkan kalkulasi tersimpan."}}}},
    {"name": "ban_resmi", "description": "Pembelian ban per mobil menurut rumus menu Pembelian ban: jumlah ban dan Rp vulkanisir/baru, terakhir beli, volume, ritase, km, rincian transaksi, dan interval_pembelian (ritase/km/volume antara dua pembelian ban berurutan tiap mobil; isi nopol agar lengkap).", "input_schema": {"type": "object", "properties": {"dari_bulan": {"type": "string", "description": "YYYY-MM"}, "sampai_bulan": {"type": "string", "description": "YYYY-MM"}, "nopol": {"type": "string", "description": "Sebagian nopol."}}}},
    {"name": "daftar_format_pdf", "description": "WAJIB dipanggil lebih dulu setiap pengguna meminta membuat PDF/laporan cetak. Mengembalikan format PDF yang sudah ada di menu aplikasi untuk topik itu, untuk ditawarkan ke pengguna.", "input_schema": {"type": "object", "properties": {"topik": {"type": "string", "description": "Topik PDF dengan kata pengguna, mis. 'rekap piutang PT X', 'kalkulasi harga', 'penawaran'."}}}},
    {"name": "buat_pdf_format", "description": "Buat PDF memakai format pilihan pengguna (setelah daftar_format_pdf ditampilkan dan pengguna memilih). Berkas muncul sebagai tombol unduh.", "input_schema": {"type": "object", "properties": {"format": {"type": "string", "enum": ["rekap_piutang_customer", "lembar_kalkulasi", "surat_penawaran", "ringkasan_asisten"]}, "customer": {"type": "string", "description": "Nama customer (rekap piutang; atau rute angkutan kalkulasi)."}, "harga_incl_ppn": {"type": "number", "description": "Harga jual Rp per ton termasuk PPN (lembar kalkulasi)."}, "angkutan": {"type": "number", "description": "Angkutan Rp per ton (lembar kalkulasi)."}, "bulan_bayar": {"type": "number"}, "usd": {"type": "number"}, "kurs": {"type": "number"}, "provisi": {"type": "number", "description": "Pecahan dari HPP, mis. 0.01."}, "bea_masuk": {"type": "number"}, "kepada": {"type": "string", "description": "Penerima surat penawaran."}, "produk": {"type": "array", "items": {"type": "object", "properties": {"nama": {"type": "string"}, "harga": {"type": "number", "description": "Rp per ton"}}, "required": ["nama", "harga"]}}, "perihal": {"type": "string"}, "syarat": {"type": "string", "description": "Cash before delivery atau Kredit"}, "hari": {"type": "integer", "description": "Tempo kredit (hari)."}, "amp": {"type": "string"}, "nomor": {"type": "string", "description": "Nomor surat bila pengguna menyebut."}, "up": {"type": "string"}, "ttd_nama": {"type": "string"}, "ttd_jabatan": {"type": "string"}, "judul": {"type": "string", "description": "Judul (ringkasan_asisten)."}, "isi": {"type": "string", "description": "Isi markdown (ringkasan_asisten)."}}, "required": ["format"]}},
    {"name": "cari_dokumen", "description": "Cari teks pada info internal, berita, dan dokumen pasar (pasar.dokumen).",
     "input_schema": {"type": "object", "properties": {"kata": {"type": "string", "description": "Kata kunci, dipisah spasi."},
                                                       "jenis": {"type": "string", "description": "Opsional: filter kolom jenis."}},
                      "required": ["kata"]}},
]


# ------------------------------------------------------------------ percakapan
def _teks(blok):
    return "".join(getattr(b, "text", "") for b in blok if getattr(b, "type", "") == "text").strip()


def _tandai_cache(pesan):
    """Cache prompt: tanda hanya di blok terakhir percakapan (maks 4 titik cache), supaya putaran alat berikutnya
    tidak membayar ulang seluruh hasil alat sebelumnya."""
    for m in pesan:
        if isinstance(m.get("content"), list):
            for b in m["content"]:
                if isinstance(b, dict):
                    b.pop("cache_control", None)
    akhir = pesan[-1].get("content") if pesan else None
    if isinstance(akhir, list) and akhir and isinstance(akhir[-1], dict):
        akhir[-1]["cache_control"] = {"type": "ephemeral"}


def tanya(ai, model, dsn, riwayat, pertanyaan, jalan=jalankan_sql, cari=cari_dokumen, resmi=jalankan_resmi):
    """Satu pertanyaan -> (jawaban, log_alat). riwayat = [(tanya, jawab), ...] teks saja."""
    pesan = []
    for t, j in riwayat[-MAKS_RIWAYAT:]:
        pesan.append({"role": "user", "content": t})
        pesan.append({"role": "assistant", "content": j})
    pesan.append({"role": "user", "content": pertanyaan})
    sistem = [{"type": "text", "text": _petunjuk(dsn), "cache_control": {"type": "ephemeral"}}]
    log = []
    didesak = False   # sudah diminta menulis jawaban akhir setelah balasan kosong
    for putaran in range(MAKS_PUTARAN + 1):
        pakai_alat = ALAT if putaran < MAKS_PUTARAN else []
        _tandai_cache(pesan)
        kw = dict(model=model, max_tokens=TOKEN_JAWAB, system=sistem, messages=pesan)
        if pakai_alat:
            kw["tools"] = pakai_alat
        r = ai.messages.create(**kw)
        if getattr(r, "stop_reason", "") != "tool_use":
            teks = _teks(r.content)
            if not teks and not didesak and isinstance(pesan[-1].get("content"), list):
                # Model kadang berhenti tanpa teks setelah memegang hasil alat: minta jawaban akhir sekali lagi.
                didesak = True
                pesan[-1]["content"].append({"type": "text", "text": (
                    "Tulis jawaban akhir untuk pertanyaan tadi dari hasil alat di atas. Jika datanya tidak cukup, "
                    "jelaskan data apa yang ada, apa yang belum bisa dijawab, dan alat/menu mana yang bisa dipakai.")})
                continue
            if putaran >= MAKS_PUTARAN and not teks:
                teks = "Pertanyaan ini butuh terlalu banyak langkah. Coba persempit (periode, customer, atau tabel tertentu)."
            if not teks:
                alasan = getattr(r, "stop_reason", "") or "tidak diketahui"
                teks = (f"Asisten tidak menghasilkan jawaban (alasan berhenti: {alasan}). Coba ulangi dengan pertanyaan yang lebih spesifik, "
                        "misalnya sebut nopol atau periode tertentu.")
            return teks, log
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
            elif b.name in ALAT_RESMI:
                inp = b.input or {}
                out = resmi(b.name, inp)
                log.append({"alat": b.name, "tujuan": ", ".join(f"{k}={v}" for k, v in inp.items() if v not in (None, "")), "query": "",
                            "baris": None, "error": out.get("error")})
            else:
                out = {"error": "Alat tidak dikenal."}
            hasil_alat.append({"type": "tool_result", "tool_use_id": b.id,
                               "content": json.dumps(out, default=str, ensure_ascii=False)[:MAKS_HASIL + 2000],
                               **({"is_error": True} if out.get("error") else {})})
        pesan.append({"role": "user", "content": hasil_alat})
    return "(Selesai.)", log


# ------------------------------------------------------------------ histori percakapan (crm.asisten_riwayat)
def _pemilik(pengguna):
    return str((pengguna or {}).get("username") or (pengguna or {}).get("nama") or "admin")


def _db(dsn, sql, par=(), ambil=False):
    import psycopg2
    con = psycopg2.connect(dsn, connect_timeout=15)
    try:
        con.autocommit = True
        with con.cursor() as cur:
            cur.execute(sql, par)
            return cur.fetchall() if ambil else None
    finally:
        con.close()


def _wib(w):
    try:
        from zoneinfo import ZoneInfo
        return w.astimezone(ZoneInfo("Asia/Jakarta")).strftime("%d-%m-%Y %H:%M") + " WIB"
    except Exception:   # noqa: BLE001
        return str(w)[:16]


def riwayat_daftar(dsn, pemilik, batas=30):
    return _db(dsn, "select id, judul, diperbarui from crm.asisten_riwayat where pemilik = %s order by diperbarui desc limit %s",
               (pemilik, batas), True)


def riwayat_muat(dsn, pemilik, rid):
    r = _db(dsn, "select isi from crm.asisten_riwayat where id = %s and pemilik = %s", (rid, pemilik), True)
    if not r:
        return []
    isi = r[0][0]
    isi = json.loads(isi) if isinstance(isi, str) else isi
    return [(x.get("t", ""), x.get("j", ""), x.get("log") or []) for x in isi]


def riwayat_simpan(dsn, pemilik, rid, pesan):
    """Simpan (buat baru bila rid None). Mengembalikan id."""
    isi = json.dumps([{"t": t, "j": j, "log": [{k: (str(v)[:600] if isinstance(v, str) else v) for k, v in l.items()} for l in (lg or [])]}
                      for t, j, lg in pesan], ensure_ascii=False, default=str)
    if rid:
        _db(dsn, "update crm.asisten_riwayat set isi = %s::jsonb, diperbarui = now() where id = %s and pemilik = %s", (isi, rid, pemilik))
        return rid
    judul = " ".join(pesan[0][0].split())[:80] if pesan else "Percakapan"
    return _db(dsn, "insert into crm.asisten_riwayat (pemilik, judul, isi) values (%s, %s, %s::jsonb) returning id", (pemilik, judul, isi), True)[0][0]


def riwayat_hapus(dsn, pemilik, rid):
    _db(dsn, "delete from crm.asisten_riwayat where id = %s and pemilik = %s", (rid, pemilik))


# ------------------------------------------------------------------ PDF
def _x(t):
    """Teks aman untuk reportlab: escape XML, **tebal** jadi <b>, `kode` jadi font mono, buang karakter di luar Latin-1."""
    import html
    t = html.escape(str(t), quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`([^`]+)`", r"<font face='Courier'>\1</font>", t)
    return t.encode("latin-1", "ignore").decode("latin-1")


def buat_pdf(judul, bagian):
    """bagian = [(label, markdown), ...] -> bytes PDF (A4). Mendukung judul #, daftar -, tabel | dan **tebal**."""
    import io
    from datetime import datetime
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    ss = getSampleStyleSheet()
    n = ParagraphStyle("n", parent=ss["Normal"], fontName="Helvetica", fontSize=9.5, leading=13)
    h = ParagraphStyle("h", parent=n, fontName="Helvetica-Bold", fontSize=12, leading=16, spaceBefore=6, spaceAfter=3)
    lb = ParagraphStyle("lb", parent=n, fontName="Helvetica-Bold", textColor=colors.HexColor("#555555"), spaceBefore=8)
    cell = ParagraphStyle("c", parent=n, fontSize=8, leading=10)
    out = [Paragraph(_x(judul), ParagraphStyle("t", parent=h, fontSize=15, leading=19)),
           Paragraph(_x("PT Jaya Trade Indonesia - Cilacap | " + datetime.now().strftime("%d-%m-%Y %H:%M")), cell), Spacer(1, 8)]
    lebar = A4[0] - 3.6 * cm
    for label, md in bagian:
        if label:
            out.append(Paragraph(_x(label), lb))
        tab = []
        def tutup():
            if not tab:
                return
            baris = [[Paragraph(_x(c), cell) for c in r] for r in tab]
            k = max(len(r) for r in baris)
            baris = [r + [Paragraph("", cell)] * (k - len(r)) for r in baris]
            t = Table(baris, colWidths=[lebar / k] * k, repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
            out.extend([t, Spacer(1, 5)])
            tab.clear()
        for ln in str(md).splitlines():
            st_ = ln.strip()
            if st_.startswith("|") and st_.endswith("|") and len(st_) > 1:
                sel = [c.strip() for c in st_.strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in sel):
                    tab.append(sel)
                continue
            tutup()
            if not st_:
                out.append(Spacer(1, 4))
            elif st_.startswith("#"):
                out.append(Paragraph(_x(st_.lstrip("#").strip()), h))
            elif re.match(r"^[-*] ", st_):
                out.append(Paragraph("&bull; " + _x(st_[2:]), ParagraphStyle("li", parent=n, leftIndent=12, firstLineIndent=-8)))
            else:
                out.append(Paragraph(_x(st_), n))
        tutup()
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                      title=judul[:80], author="Asisten CRM").build(out)
    return buf.getvalue()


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


def _tombol_pdf(kunci, judul, bagian, teks):
    try:
        data = buat_pdf(judul, bagian)
    except Exception as e:   # noqa: BLE001
        st.caption(f"PDF gagal dibuat: {str(e).splitlines()[0][:100]}")
        return
    st.download_button(teks, data, file_name=re.sub(r"[^A-Za-z0-9]+", "_", judul)[:40].strip("_").lower() + ".pdf", mime="application/pdf", key=kunci)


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
    pemilik = _pemilik(pengguna)
    if c2.button("Percakapan baru", key="bot_baru", disabled=not s["bot_riwayat"]):
        s["bot_riwayat"], s["bot_id"], s["bot_pdf_map"] = [], None, {}
        st.rerun()
    try:
        daftar = riwayat_daftar(dsn, pemilik)
    except Exception as e:   # noqa: BLE001
        daftar = []
        st.caption(f"Histori tidak bisa dibaca: {str(e).splitlines()[0][:120]}")
    if daftar:
        with st.expander(f"🕘 Histori percakapan ({len(daftar)})"):
            for rid, judul, waktu in daftar:
                k1, k2, k3 = st.columns([6, 1.4, 1])
                k1.caption(f"**{judul}** · {_wib(waktu)}"
                           + (" · sedang dibuka" if rid == s.get("bot_id") else ""))
                if k2.button("Buka", key=f"bot_buka_{rid}"):
                    s["bot_riwayat"], s["bot_id"], s["bot_pdf_map"] = riwayat_muat(dsn, pemilik, rid), rid, {}
                    st.rerun()
                if k3.button("🗑", key=f"bot_hapus_{rid}", help="Hapus percakapan ini"):
                    riwayat_hapus(dsn, pemilik, rid)
                    if s.get("bot_id") == rid:
                        s["bot_riwayat"], s["bot_id"], s["bot_pdf_map"] = [], None, {}
                    st.rerun()
    try:
        ringkasan_skema(dsn)
    except Exception as e:   # noqa: BLE001
        st.error(f"Database tidak bisa dibaca: {e}")
        return
    pilih = st.radio("Model", ["Hemat (Haiku): lebih murah, cocok untuk pertanyaan sehari-hari", "Akurat (Sonnet): lebih mahal, untuk pertanyaan rumit"],
                     key="bot_model", horizontal=False)
    model_pakai = MODEL_HEMAT if pilih.startswith("Hemat") else model
    for i, (t, j, log) in enumerate(s["bot_riwayat"]):
        with st.chat_message("user"):
            st.write(t)
        with st.chat_message("assistant"):
            st.markdown(j)
            _tampil_log(log)
            for n_, (nm_, data_) in enumerate(s.get("bot_pdf_map", {}).get(i, [])):
                st.download_button(f"📄 {nm_}", data_, file_name=nm_, mime="application/pdf", key=f"bot_pdfx_{i}_{n_}")
            _tombol_pdf(f"bot_pdf_{i}", t, [("Pertanyaan", t), ("Jawaban", j)], "📄 Unduh jawaban ini (PDF ringkas)")
    if len(s["bot_riwayat"]) > 1:
        _tombol_pdf("bot_pdf_semua", s["bot_riwayat"][0][0], [(f"{i}. {t}", j) for i, (t, j, _) in enumerate(s["bot_riwayat"], 1)],
                    "📄 Unduh seluruh percakapan (PDF)")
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
                    jawab, log = tanya(ai, model_pakai, dsn, [(a, b) for a, b, _ in s["bot_riwayat"]], q)
                except Exception as e:   # noqa: BLE001
                    jawab, log = f"Maaf, terjadi kesalahan: {e}", []
            st.markdown(jawab)
            _tampil_log(log)
        antri = s.pop("bot_pdf_antri", [])
        if antri:
            s.setdefault("bot_pdf_map", {})[len(s["bot_riwayat"])] = antri
        s["bot_riwayat"].append((q, jawab, log))
        try:
            s["bot_id"] = riwayat_simpan(dsn, pemilik, s.get("bot_id"), s["bot_riwayat"])
        except Exception as e:   # noqa: BLE001
            st.caption(f"Percakapan belum tersimpan ke histori: {str(e).splitlines()[0][:120]}")
        st.rerun()
