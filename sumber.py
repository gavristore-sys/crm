"""Daftar sumber data per unit dan produk, serta pengenalan unit/produk/jenis dari nama arsip.
Unit: JTC (JTI Cilacap), JTI (JTI Cirebon), JTE (JTI Emulsi), GBU (GBU Cirebon). Produk: lihat unit.NAMA_PRODUK."""
import re

from unit import NAMA_PRODUK, NAMA_UNIT

_UNIT_DARI_TEKS = [("jti cilacap", "JTC"), ("jti cirebon", "JTI"), ("jti emulsi", "JTE"), ("gbu cirebon", "GBU")]
_PRODUK_DARI_TEKS = {"curah": "CURAH", "jap": "JAP", "buton": "BUTON", "bag": "BAG", "drum": "DRUM", "latex": "LATEX",
                     "curah emulsi": "CURAH_EMUL", "drum emulsi": "DRUM_EMUL", "cold mix": "COLDMIX", "coldmix": "COLDMIX",
                     "emulsi solution": "EMUL_SOLUTION"}

# Lokasi folder sumber (rujukan; dipakai konfigurasi uploader). jenis: keuangan | surat_jalan
SUMBER = [
    ("JTC", "CURAH", "keuangan", r"\\serverjaya\ASPAL\PIUTANGCURAH\JTC\DATABASE\JTC"),
    ("JTC", "CURAH", "surat_jalan", r"\\Cilacap1\program\timbangan_bitumen_spb\database\JTI"),
    ("JTI", "CURAH", "keuangan", r"\\serverjaya\ASPAL\PIUTANGCURAH\JTI\DATABASE\JTI"),
    ("JTI", "JAP", "keuangan", r"\\serverjaya\ASPAL\PIUTANGJAP\JTI\DATABASE\JTI"),
    ("JTI", "BUTON", "keuangan", r"\\serverjaya\ASPAL\PIUTANGBUTON\JTI\DATABASE\JTI"),
    ("JTI", "BAG", "keuangan", r"\\serverjaya\ASPAL\PIUTANGBAG\JTI\DATABASE\JTI"),
    ("JTI", "DRUM", "keuangan", r"\\serverjaya\ASPAL\PIUTANGDRUM\JTI\DATABASE\JTI"),
    ("JTI", "LATEX", "keuangan", r"\\serverjaya\ASPAL\PIUTANGLATEX\JTI\DATABASE\JTI"),
    ("JTE", "DRUM_EMUL", "keuangan", r"\\serverjaya\ASPAL\PIUTANGDRUMEMUL\JTI\DATABASE\JTI"),
    ("JTE", "CURAH_EMUL", "keuangan", r"\\serverjaya\ASPAL\PIUTANGCURAHEMUL\JTI\DATABASE\JTI"),
    ("JTE", "COLDMIX", "keuangan", r"\\serverjaya\ASPAL\PIUTANGCOLDMIX\JTI\DATABASE\JTI"),
    ("JTE", "EMUL_SOLUTION", "keuangan", r"\\serverjaya\ASPAL\PIUTANGEMULSISOLUTION\JTI\DATABASE\JTI"),
    ("GBU", "CURAH", "keuangan", r"\\serverjaya\ASPAL\PIUTANGCURAH\GBU\DATABASE\GBU"),
    ("JTI", "CURAH", "surat_jalan", r"D:\PROGRAM\stokcurah\database\JTI"),
    ("JTI", "JAP", "surat_jalan", r"D:\PROGRAM\stokjap\database\JTI"),
    ("JTI", "BUTON", "surat_jalan", r"D:\PROGRAM\stokbuton\database\JTI"),
    ("JTI", "BAG", "surat_jalan", r"D:\PROGRAM\stokbag\database\JTI"),
    ("GBU", "CURAH", "surat_jalan", r"D:\PROGRAM\BitumenCurah_gbu\Timbangan_bitumen\database\GBU"),
    ("JTE", "DRUM_EMUL", "surat_jalan", r"\\serverjaya\ASPAL\STOKDRUMEMUL\JTI\DATABASE\JTI"),
    ("JTE", "CURAH_EMUL", "surat_jalan", r"\\serverjaya\ASPAL\STOKCURAHEMUL\JTI\DATABASE\JTI"),
    ("JTE", "COLDMIX", "surat_jalan", r"\\serverjaya\ASPAL\STOKCOLDMIX\JTI\DATABASE\JTI"),
    ("JTI", "LATEX", "surat_jalan", r"\\serverjaya\ASPAL\STOKLATEX\JTI\DATABASE\JTI"),
    ("JTI", "DRUM", "surat_jalan", r"\\serverjaya\ASPAL\STOKDRUM\JTI\DATABASE\JTI"),
    ("JTE", "EMUL_SOLUTION", "surat_jalan", r"\\serverjaya\ASPAL\STOKEMULSOLUTION\JTI\DATABASE\JTI"),
]


def kenali_arsip(nama_berkas):
    """'SJ JTI Emulsi (Drum Emulsi).7z' -> ('JTE', 'DRUM_EMUL', 'surat_jalan'); 'JTI Cirebon (BAG).zip' -> ('JTI', 'BAG', 'keuangan').
    ValueError bila unit atau produk tidak dikenali."""
    dasar = re.sub(r"\.(zip|7z)$", "", str(nama_berkas).strip(), flags=re.I)
    jenis = "keuangan"
    if re.match(r"(?i)^sj\s+", dasar):
        jenis, dasar = "surat_jalan", re.sub(r"(?i)^sj\s+", "", dasar)
    m = re.match(r"^(.*?)\s*\((.*?)\)\s*$", dasar)
    if not m:
        raise ValueError(f"nama arsip tidak dikenali (harus 'Unit (Produk)'): {nama_berkas}")
    teks_unit, teks_produk = m.group(1).strip().lower(), re.sub(r"\s+", " ", m.group(2).strip().lower())
    unit = next((k for t, k in _UNIT_DARI_TEKS if teks_unit == t), None)
    produk = _PRODUK_DARI_TEKS.get(teks_produk)
    if not unit or not produk:
        raise ValueError(f"unit atau produk tidak dikenali di nama arsip: {nama_berkas}")
    if produk == "LATEX":
        unit = "JTI"   # Latex = unit JTI Cirebon (nama arsip surat jalannya sempat tertulis 'JTI Emulsi')
    return unit, produk, jenis


def nama_lengkap(unit, produk):
    return f"{NAMA_UNIT.get(unit, unit)} ({NAMA_PRODUK.get(produk, produk)})"
