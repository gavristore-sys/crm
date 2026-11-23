"""Membaca berkas DBF sistem internal dari beberapa folder bulan sekaligus lalu menggabungkannya menjadi satu paket impor.
Tanpa Streamlit dan tanpa Drive di sini, agar mudah diuji."""
import os
import re
import shutil
import subprocess
import zipfile

from dbf import baca_dbf, info_dbf
from penagihan import TABEL, bulan_dari_jalur, jenis_berkas, siapkan, siapkan_limit
from suratjalan import SUMBER_DBF, dari_dbf

POLA_NAMA = re.compile(r"^(dbt00[2-5](_mhn)?|dbm001)\.dbf$", re.I)   # dbt002, dbt002_mhn, dbt003, dbt004, dbt005, dbm001 (master customer)


def nama_dbt(nama):
    return bool(POLA_NAMA.match(str(nama).strip()))


def baca_berkas(raw, tahun, jalur="", bulan_cadangan=""):
    """Satu berkas DBF -> (jenis, recs, jumlah_record, dilewati). Jenis dikenali dari nama kolom. ValueError bila tidak dikenali."""
    info = info_dbf(raw)
    jenis = jenis_berkas([c["nama"] for c in info["kolom"]])
    if jenis is None:
        raise ValueError("jenis berkas tidak dikenali (bukan DBT002, DBT002_mhn, DBT003, DBT004, DBT005, atau DBM001)")
    if jenis == "SuratJalan":
        baris, _ = baca_dbf(raw, kolom=SUMBER_DBF)
        recs = [r for r in dari_dbf(baris) if r["tgl_do"][:4].isdigit() and int(r["tgl_do"][:4]) >= tahun]
        return jenis, recs, info["jumlah_record"], len(baris) - len(recs)
    if jenis == "LimitCus":
        bulan = bulan_dari_jalur(jalur) or bulan_cadangan
        if not bulan:
            raise ValueError("bulan master customer tidak diketahui: nama folder harus memuat tahun dan bulan, mis. 202610")
        baris, _ = baca_dbf(raw, kolom=TABEL[jenis]["sumber"])
        recs, lewat = siapkan_limit(baris, bulan, tahun)
        return jenis, recs, info["jumlah_record"], lewat
    baris, _ = baca_dbf(raw, kolom=TABEL[jenis]["kolom"])
    recs, lewat = siapkan(jenis, baris, tahun)
    return jenis, recs, info["jumlah_record"], lewat


def _tgl_rec(jenis, r):
    return str(r.get("tgl_do" if jenis == "SuratJalan" else TABEL[jenis]["tgl"], ""))[:10]


def batas_bulan(hari, n):
    """Tanggal awal (teks ISO) jendela `n` bulan terakhir: tanggal 1 pada bulan (bulan ini dikurangi n-1). n=3 pada 23-11-2026 -> 2026-09-01."""
    idx = hari.year * 12 + (hari.month - 1) - (n - 1)
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}-01"


def saring_bulan_terakhir(paket, hari, n):
    """Batasi isi paket unggahan ke `n` bulan terakhir (bulan ini + n-1 bulan sebelumnya) supaya proses cepat. n<=0 = tanpa batas.
    Baris disaring menurut tanggal acuan tiap jenis. Pembayaran disaring per kwitansi: bila ada satu baris bayar di jendela,
    SEMUA baris bayar kwitansi itu ikut (unggahan Pembayaran mengganti seluruh baris sebuah kwitansi). LimitCus tidak disaring
    (salinan master per bulan, kecil). Data lama di database tidak disentuh. Mengembalikan ({jenis: recs}, jumlah_dibuang)."""
    if not n or n <= 0:
        return paket, 0
    batas = batas_bulan(hari, n)
    hasil, dibuang = {}, 0
    for jenis, recs in paket.items():
        if jenis == "LimitCus":
            hasil[jenis] = recs
            continue
        baru = [r for r in recs if _tgl_rec(jenis, r) >= batas]
        if jenis != "SuratJalan" and TABEL[jenis].get("kelompok"):
            kunci_ada = {_kunci_rec(jenis, r) for r in baru}
            baru = [r for r in recs if _kunci_rec(jenis, r) in kunci_ada]
        dibuang += len(recs) - len(baru)
        hasil[jenis] = baru
    return hasil, dibuang


def _kunci_rec(jenis, r):
    if jenis == "SuratJalan":
        return (r["no_do"],)
    return tuple(str(r.get(k, "")).strip() for k in TABEL[jenis]["kunci"])


def gabung_folder(hasil_baca):
    """hasil_baca: [(jalur_folder, nama_berkas, jenis, recs)] terurut dari folder terlama ke terbaru.
    - Baris dengan kunci sama: yang dari folder lebih baru dipakai.
    - Pembayaran: dua baris yang persis sama bisa sah (mis. cicilan Rp50.000.000 berulang), jadi tidak dibuang. Bila folder
      berbeda memuat baris yang sama (salinan), dipakai jumlah terbanyak dari satu folder, bukan dijumlahkan.
    Mengembalikan {jenis: recs}."""
    per_jenis = {}
    for jalur, nama, jenis, recs in hasil_baca:
        daftar = per_jenis.setdefault(jenis, [])
        if daftar and daftar[-1][0] == jalur:
            daftar[-1][1].extend(recs)
        else:
            daftar.append((jalur, list(recs)))
    paket = {}
    for jenis, folder in per_jenis.items():
        kelompok = jenis != "SuratJalan" and TABEL[jenis].get("kelompok")
        d, hitung = {}, {}
        for n, (jalur, recs) in enumerate(folder):
            baru = []
            for r in recs:
                baru.append(r)
            if kelompok:
                sekarang = {}
                for r in baru:
                    sekarang.setdefault(tuple(sorted(r.items())), []).append(r)
                for k, baris in sekarang.items():
                    if len(baris) > len(hitung.get(k, [])):
                        hitung[k] = baris
            else:
                for r in baru:
                    d[_kunci_rec(jenis, r)] = r
        paket[jenis] = [x for baris in hitung.values() for x in baris] if kelompok else list(d.values())
    return paket


EKSTENSI_ARSIP = (".7z", ".zip")


def nama_arsip(nama):
    return str(nama).strip().lower().endswith(EKSTENSI_ARSIP)


def _aman(jalur):
    j = str(jalur).replace("\\", "/")
    return not (j.startswith("/") or ".." in j.split("/"))


def _biner_7z():
    for n in ("7z", "7zz", "7za", "7zr"):
        p = shutil.which(n)
        if p:
            return p
    return None


def _daftar_7z(biner, arsip):
    out = subprocess.run([biner, "l", "-slt", "-ba", arsip], capture_output=True, text=True, timeout=600)
    if out.returncode not in (0, 1):
        raise ValueError(f"arsip 7z tidak bisa dibuka ({(out.stderr or out.stdout).strip()[:200]})")
    nama = [b[7:] for b in out.stdout.splitlines() if b.startswith("Path = ")]
    return nama


def keluarkan_dbt(arsip, tujuan):
    """Ekstrak hanya berkas dbt002/dbt002_mhn/dbt003/dbt004/dbt005 (.dbf) dari arsip .zip atau .7z (folder di dalamnya dipertahankan)
    ke `tujuan`. Mengembalikan [(jalur_folder_di_arsip, path_berkas_di_disk)]."""
    os.makedirs(tujuan, exist_ok=True)
    dipilih = []
    if arsip.lower().endswith(".zip"):
        with zipfile.ZipFile(arsip) as z:
            for info in z.infolist():
                if not info.is_dir() and _aman(info.filename) and nama_dbt(info.filename.rsplit("/", 1)[-1]):
                    z.extract(info, tujuan)
                    dipilih.append(info.filename)
    else:
        biner = _biner_7z()
        if biner:
            semua = _daftar_7z(biner, arsip)
            dipilih = [n for n in semua if _aman(n) and nama_dbt(n.replace("\\", "/").rsplit("/", 1)[-1])]
            if dipilih:
                out = subprocess.run([biner, "x", arsip, f"-o{tujuan}", "-y", *dipilih], capture_output=True, text=True, timeout=3000)
                if out.returncode not in (0, 1):
                    raise ValueError(f"gagal mengekstrak arsip 7z ({(out.stderr or out.stdout).strip()[:200]})")
        else:
            try:
                import py7zr
            except ImportError:
                py7zr = None
            if py7zr is not None:
                with py7zr.SevenZipFile(arsip, mode="r") as z:
                    dipilih = [n for n in z.getnames() if _aman(n) and nama_dbt(n.replace("\\", "/").rsplit("/", 1)[-1])]
                    if dipilih:
                        z.extract(path=tujuan, targets=dipilih)
            else:   # tanpa program 7z maupun py7zr: pembaca 7z bawaan (arsip7z.py)
                import arsip7z
                try:
                    dipilih = arsip7z.ekstrak_pilihan(arsip, tujuan, lambda n: _aman(n) and nama_dbt(n.rsplit("/", 1)[-1]))
                except NotImplementedError as e:
                    raise ValueError(f"arsip 7z memakai kompresi yang tidak didukung pembaca bawaan ({e}); pasang 7-Zip atau ekstrak manual") from e
    hasil = []
    for n in dipilih:
        n = n.replace("\\", "/")
        p = os.path.join(tujuan, *n.split("/"))
        if os.path.isfile(p):
            hasil.append(("/".join(n.split("/")[:-1]) or "(arsip)", p))
    return sorted(hasil, key=lambda x: (x[0].lower(), os.path.basename(x[1]).lower()))
