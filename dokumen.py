"""Arsip dokumen (Penawaran, PO, Surat Jalan, Kwitansi, Faktur Pajak).
Datanya (siapa, nomor, tanggal, nilai, tautan) dicatat di tab 'Dokumen' pada Google Sheet yang sama;
file aslinya disimpan di Google Drive (lihat drive_io.py). Tanpa Streamlit di sini, agar mudah diuji."""
import hashlib
import io
import json
import re
from datetime import date

import gspread
from crm_data import kunci_nama
from sheets_io import edit_kolom, pastikan_kolom
from tugas import sekarang

JENIS = ["Penawaran", "PO", "Surat Jalan", "Kwitansi", "Faktur Pajak", "Bukti Pembayaran"]
BUKTI = "Bukti Pembayaran"      # satu-satunya jenis yang boleh terdiri dari beberapa file
MAKS_BERKAS_BUKTI = 22
CARA_BAYAR = ["Kredit", "Tunai", "CBD"]   # CBD = Cash Before Delivery (bayar sebelum barang dikirim)
KOLOM = ["id", "jenis", "nama_customer", "no_dokumen", "tanggal_dokumen", "nilai", "no_referensi", "keterangan",
         "nama_file", "ukuran_kb", "sha256", "folder", "drive_file_id", "drive_url", "diunggah_oleh", "diunggah_pada",
         "bank_tujuan", "no_rekening_tujuan", "biaya_admin", "rekening_sumber", "jenis_transaksi", "berkas",
         "kuantitas", "satuan", "cara_bayar", "diubah_oleh", "diubah_pada", "dihapus_oleh", "dihapus_pada",
         "jenis_aspal", "tautan_publik", "harga_per_kg", "wa_terkirim", "penanggung_jawab"]
_TERLARANG = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

# Batas unggahan
MAKS_MB = 3
MAKS_BYTE = MAKS_MB * 1024 * 1024
MAKS_HALAMAN = 5
_TANDA = {"pdf": (b"%PDF",), "jpg": (b"\xff\xd8\xff",), "jpeg": (b"\xff\xd8\xff",), "png": (b"\x89PNG\r\n\x1a\n",)}


def ws_dokumen(sh):
    """Tab 'Dokumen'; dibuat otomatis jika belum ada. Sheet lama otomatis diberi kolom baru."""
    try:
        ws = sh.worksheet("Dokumen")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Dokumen", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def periksa_berkas(nama, data):
    """Periksa berkas unggahan: hanya PDF/JPG/PNG, isi sesuai ekstensi, maksimal 3 MB, PDF maksimal 5 halaman,
    tidak rusak / tidak dikunci. Mengembalikan jumlah halaman, atau raise ValueError dengan pesan untuk pengguna."""
    ext = str(nama).rsplit(".", 1)[-1].lower() if "." in str(nama) else ""
    if ext not in _TANDA:
        raise ValueError("Hanya file PDF, JPG, atau PNG yang diterima.")
    if not data:
        raise ValueError("File kosong.")
    if len(data) > MAKS_BYTE:
        ukuran = f"{len(data) / 1048576:.1f} MB"
        if len(data) / 1048576 < MAKS_MB + 0.05:
            ukuran = f"sedikit lebih dari {MAKS_MB} MB"
        raise ValueError(f"Ukuran file {ukuran}, melebihi batas {MAKS_MB} MB. "
                         "Kecilkan file (kompres PDF atau kurangi resolusi foto) lalu unggah lagi.")
    if not any(data.startswith(t) for t in _TANDA[ext]):
        raise ValueError("Isi file tidak sesuai dengan ekstensinya. Pastikan file asli PDF, JPG, atau PNG.")
    if ext == "pdf":
        try:
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(data))
            if r.is_encrypted and not r.decrypt(""):
                raise ValueError("PDF dikunci dengan kata sandi. Buka kuncinya dulu, lalu unggah lagi.")
            halaman = len(r.pages)
        except ValueError:
            raise
        except Exception:
            raise ValueError("PDF tidak bisa dibuka (mungkin rusak). Coba simpan ulang atau cetak ulang ke PDF.")
        if halaman < 1:
            raise ValueError("PDF tidak memiliki halaman.")
        if halaman > MAKS_HALAMAN:
            raise ValueError(f"PDF memiliki {halaman} halaman, maksimal {MAKS_HALAMAN} halaman.")
        return halaman
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
    except Exception:
        raise ValueError("Gambar tidak bisa dibuka (mungkin rusak).")
    return 1


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def bersihkan_nama(teks, maks=80):
    """Aman dipakai sebagai nama file / folder di Google Drive dan komputer."""
    t = _TERLARANG.sub("-", " ".join(str(teks).split()))
    t = re.sub(r"-{2,}", "-", t).strip(" .-")
    return t[:maks].rstrip(" .-") or "tanpa-nama"


def nama_file(jenis, tanggal, no_dokumen, customer, ekstensi, urutan=None, total=None):
    """'2026-10-14 - PO - 123-PO-2026 - PT ABC.pdf'; untuk beberapa file: '... - PT ABC (2 dari 3).pdf'"""
    ext = re.sub(r"[^a-z0-9]", "", str(ekstensi).lower()) or "bin"
    no = bersihkan_nama(no_dokumen, 40) if re.search(r"[A-Za-z0-9]", str(no_dokumen)) else "tanpa nomor"
    nama = " - ".join([bersihkan_nama(tanggal, 10), bersihkan_nama(jenis, 20), no, bersihkan_nama(customer, 50)])
    if total and total > 1 and urutan:
        nama += f" ({urutan} dari {total})"
    return nama + "." + ext


def daftar_berkas(b):
    """Berkas milik satu dokumen: [{nama_file, ukuran_kb, sha256, drive_file_id, drive_url}].
    Dokumen lama (satu file, tanpa kolom 'berkas') tetap terbaca dari kolom-kolom lamanya."""
    try:
        j = json.loads(str(b.get("berkas") or ""))
        if isinstance(j, list) and j:
            return [x for x in j if isinstance(x, dict)]
    except ValueError:
        pass
    if b.get("drive_file_id"):
        return [{"nama_file": b.get("nama_file", ""), "ukuran_kb": b.get("ukuran_kb", ""), "sha256": b.get("sha256", ""),
                 "drive_file_id": b.get("drive_file_id", ""), "drive_url": b.get("drive_url", "")}]
    return []


def jalur_folder(jenis, customer):
    """Subfolder di bawah folder utama: [jenis dokumen, nama customer]."""
    return [bersihkan_nama(jenis, 40), bersihkan_nama(customer, 100)]


def _norm_no(x):
    return re.sub(r"[^A-Z0-9]", "", str(x).upper())


def cari_duplikat(baris, sha256, jenis, nama_customer, no_dokumen):
    """('file', baris) bila file persis sama sudah pernah diunggah; ('nomor', baris) bila jenis + customer + nomor
    dokumen sama sudah ada; selain itu None."""
    for b in baris:
        if sha256 and (str(b.get("sha256", "")) == sha256 or any(x.get("sha256") == sha256 for x in daftar_berkas(b))):
            return "file", b
    no = _norm_no(no_dokumen)
    if no:
        kc = kunci_nama(nama_customer)
        for b in baris:
            if (b.get("jenis") == jenis and kunci_nama(b.get("nama_customer", "")) == kc
                    and _norm_no(b.get("no_dokumen", "")) == no):
                return "nomor", b
    return None


def angka_kuantitas(x):
    """Kuantitas tersimpan (teks '36000' / '36.5' / '36,5') -> float; kosong atau tidak valid -> None."""
    try:
        return float(str(x).strip().replace(",", ".")) if str(x).strip() else None
    except ValueError:
        return None


def _teks_angka(v):
    """float -> '36000' atau '36.5' (teks agar tidak berubah oleh pengaturan bahasa Google Sheets)."""
    return str(int(v)) if float(v) == int(float(v)) else f"{float(v):.3f}".rstrip("0").rstrip(".")


def _cek(rec):
    """Validasi dan rapikan isian dokumen (dipakai saat tambah dan ubah). Mengembalikan dict isian yang bersih."""
    jenis = rec.get("jenis")
    if jenis not in JENIS:
        raise ValueError("Jenis dokumen tidak valid.")
    customer = " ".join(str(rec.get("nama_customer", "")).split())
    if not customer:
        raise ValueError("Nama customer wajib diisi.")
    nomor = " ".join(str(rec.get("no_dokumen", "")).split())
    if not nomor:
        if jenis != BUKTI:
            raise ValueError("Nomor dokumen wajib diisi (tulis '-' bila memang tidak ada).")
        nomor = "-"  # bukti pembayaran boleh tanpa nomor (ID transaksi tidak terbaca)
    try:
        date.fromisoformat(str(rec.get("tanggal_dokumen", "")))
    except ValueError:
        raise ValueError("Tanggal dokumen tidak valid.")

    def angka(nilai, nama):
        if nilai in ("", None):
            return ""
        try:
            nilai = int(nilai)
        except (TypeError, ValueError):
            raise ValueError(f"{nama} harus berupa angka.")
        if nilai < 0:
            raise ValueError(f"{nama} tidak boleh negatif.")
        return nilai

    kuantitas = rec.get("kuantitas", "")
    if kuantitas not in ("", None):
        try:
            kuantitas = float(str(kuantitas).replace(",", "."))
        except ValueError:
            raise ValueError("Kuantitas harus berupa angka.")
        if kuantitas < 0:
            raise ValueError("Kuantitas tidak boleh negatif.")
        kuantitas = _teks_angka(kuantitas) if kuantitas else ""
    harga = rec.get("harga_per_kg", "")
    if harga not in ("", None):
        try:
            harga = float(str(harga).replace(",", "."))
        except ValueError:
            raise ValueError("Harga per kg harus berupa angka.")
        if harga < 0:
            raise ValueError("Harga per kg tidak boleh negatif.")
        harga = _teks_angka(harga) if harga else ""
    cara = str(rec.get("cara_bayar", "") or "").strip()
    if cara and cara not in CARA_BAYAR:
        raise ValueError("Cara pembayaran tidak valid.")
    teks = lambda k: " ".join(str(rec.get(k, "") or "").split())
    return {"jenis": jenis, "nama_customer": customer, "no_dokumen": nomor,
            "tanggal_dokumen": str(rec["tanggal_dokumen"]), "nilai": angka(rec.get("nilai", ""), "Nilai"),
            "no_referensi": teks("no_referensi"), "keterangan": str(rec.get("keterangan", "") or "").strip(),
            "kuantitas": kuantitas if kuantitas is not None else "", "satuan": teks("satuan"), "cara_bayar": cara,
            "jenis_aspal": teks("jenis_aspal"), "harga_per_kg": harga if harga is not None else "",
            "bank_tujuan": teks("bank_tujuan"), "no_rekening_tujuan": teks("no_rekening_tujuan"),
            "biaya_admin": angka(rec.get("biaya_admin", ""), "Biaya admin"),
            "rekening_sumber": teks("rekening_sumber"), "jenis_transaksi": teks("jenis_transaksi"),
            "penanggung_jawab": teks("penanggung_jawab")}


def cek_isian(rec):
    """Validasi isian dokumen tanpa menulis apa pun (untuk memeriksa sebelum mengubah file di Drive)."""
    return _cek(rec)


def tambah_dokumen(ws, rec):
    """Catat satu dokumen yang sudah tersimpan di Drive. rec: jenis, nama_customer, no_dokumen, tanggal_dokumen,
    nilai (angka rupiah atau ''), no_referensi, keterangan, nama_file, ukuran_kb, sha256, folder, drive_file_id,
    drive_url, berkas, diunggah_oleh, serta isian khusus jenis (kuantitas, satuan, cara_bayar untuk PO; bank_tujuan,
    no_rekening_tujuan, biaya_admin, rekening_sumber, jenis_transaksi untuk Bukti Pembayaran). Mengembalikan id."""
    bersih = _cek(rec)
    pastikan_kolom(ws, KOLOM)
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, **bersih, "id": nomor, "diunggah_pada": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor


# kolom yang boleh diubah lewat ubah_dokumen (jenis tidak bisa diubah: hapus lalu unggah ulang bila salah jenis)
_BISA_DIUBAH = ["nama_customer", "no_dokumen", "tanggal_dokumen", "nilai", "no_referensi", "keterangan", "kuantitas",
                "satuan", "cara_bayar", "jenis_aspal", "harga_per_kg", "bank_tujuan", "no_rekening_tujuan", "biaya_admin", "rekening_sumber",
                "jenis_transaksi", "penanggung_jawab"]
_TEKNIS = ["nama_file", "folder", "berkas", "drive_file_id", "drive_url", "tautan_publik"]  # diubah saat nama/folder di Drive disesuaikan


def ubah_dokumen(ws, id_dokumen, jenis, isi, oleh):
    """Ubah isian dokumen yang sudah tersimpan. `isi` harus memuat nama_customer, no_dokumen, tanggal_dokumen
    (kolom lain boleh kosong); kolom teknis (nama_file, folder, berkas, ...) boleh disertakan. Mengembalikan isian bersih."""
    bersih = _cek({**isi, "jenis": jenis})
    nilai = {k: bersih[k] for k in _BISA_DIUBAH}
    nilai.update({k: isi[k] for k in _TEKNIS if k in isi})
    nilai.update({"diubah_oleh": oleh, "diubah_pada": sekarang().isoformat(timespec="seconds")})
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_dokumen)], nilai)
    return bersih


def set_tautan_publik(ws, id_dokumen, aktif):
    """Catat bahwa file dokumen ini bisa dibuka lewat tautan oleh siapa saja yang memegang link ('ya') atau tidak ('')."""
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_dokumen)], {"tautan_publik": "ya" if aktif else ""})


def set_wa_terkirim(ws, id_dokumen, teks):
    """Catat ke siapa dan kapan dokumen dikirim lewat WhatsApp (mis. 'Dewi · 2026-10-16 12:30')."""
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_dokumen)], {"wa_terkirim": teks})


def hapus_dokumen(ws, id_dokumen, oleh):
    """Hapus lunak: baris tetap ada di Sheet (untuk jejak audit) tetapi tidak tampil dan tidak dihitung di aplikasi."""
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_dokumen)], {"dihapus_oleh": oleh, "dihapus_pada": sekarang().isoformat(timespec="seconds")})
