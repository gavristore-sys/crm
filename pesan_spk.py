"""Menyusun keterangan yang menyertai file PO dan bukti pembayaran saat dikirim lewat WhatsApp ke staf admin
(untuk pembuatan Surat Perintah Kirim). Tanpa Streamlit di sini, agar mudah diuji."""
from datetime import date

_BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def rp(n):
    return "Rp" + f"{int(n):,}".replace(",", ".")


def fmt_angka_id(v):
    """36000.0 -> '36.000', 12.5 -> '12,5' (format Indonesia); kosong -> ''."""
    if v in (None, ""):
        return ""
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        return ""
    t = f"{x:,.3f}".rstrip("0").rstrip(".")
    return t.replace(",", "§").replace(".", ",").replace("§", ".")


def fmt_kuantitas(k, satuan=""):
    teks = fmt_angka_id(k)
    return f"{teks} {satuan}".strip() if teks else ""


def tgl_indo(iso):
    """'2026-10-15' -> '15 Okt 2026'; tidak valid -> teks apa adanya."""
    try:
        d = date.fromisoformat(str(iso))
        return f"{d.day} {_BLN[d.month - 1]} {d.year}"
    except ValueError:
        return str(iso or "")


def _angka(x):
    return int(x) if str(x).strip().isdigit() else None


def _tambah(baris, label, nilai):
    if nilai and str(nilai).strip() not in ("", "-"):
        baris.append(f"{label}: {nilai}")


def keterangan_po(po):
    """Keterangan untuk file PO: customer, nomor PO, tanggal PO, qty PO, harga per satuan, total nilai PO, jenis aspal."""
    baris = ["*PO baru, mohon dibuatkan Surat Perintah Kirim*"]
    _tambah(baris, "Customer", po.get("nama_customer"))
    _tambah(baris, "No. PO", po.get("no_dokumen"))
    _tambah(baris, "Tanggal PO", tgl_indo(po["tanggal_dokumen"]) if po.get("tanggal_dokumen") else "")
    _tambah(baris, "Qty PO", fmt_kuantitas(po.get("kuantitas"), po.get("satuan", "")))
    harga = fmt_angka_id(po.get("harga_per_kg"))
    _tambah(baris, "Harga per satuan", f"Rp{harga} / kg" if harga else "")
    nilai = _angka(po.get("nilai"))
    _tambah(baris, "Total nilai PO", rp(nilai) if nilai else "")
    _tambah(baris, "Jenis aspal", po.get("jenis_aspal"))
    return "\n".join(baris)


def keterangan_bukti(bukti, no_po="", urutan=1, total=1):
    """Keterangan untuk file bukti pembayaran: customer, tanggal bayar, nilai bayar, dan nomor PO bila ada.
    Bila bukti terdiri dari beberapa file, file kedua dan seterusnya hanya diberi keterangan singkat."""
    if urutan > 1:
        return f"*Bukti pembayaran* ({urutan} dari {total}) · {bukti.get('nama_customer', '')}".rstrip(" ·")
    baris = ["*Bukti pembayaran*" + (f" ({total} file)" if total > 1 else "")]
    _tambah(baris, "Customer", bukti.get("nama_customer"))
    _tambah(baris, "Tanggal bayar", tgl_indo(bukti["tanggal_dokumen"]) if bukti.get("tanggal_dokumen") else "")
    nilai = _angka(bukti.get("nilai"))
    _tambah(baris, "Nilai bayar", rp(nilai) if nilai else "")
    _tambah(baris, "No. PO", no_po)
    return "\n".join(baris)


def _pendek(url):
    """Tautan Drive tanpa parameter tambahan ('?usp=drivesdk') agar pesan lebih pendek; tetap bisa dibuka."""
    return str(url).split("?")[0]


def susun_pesan_spk(po, bukti=(), pengirim="", ref_po=""):
    """Satu pesan teks berisi semua keterangan beserta tautan file. Dipakai sebagai cadangan (tombol WhatsApp manual)
    bila pengiriman otomatis tidak aktif atau gagal. po: dict atau None; bukti: daftar dict dengan 'links'."""
    bagian = []
    if po:
        teks = keterangan_po(po)
        if po.get("links"):
            teks += "\nFile PO: " + " ".join(_pendek(u) for u in po["links"])
        bagian.append(teks)
    no_po = (po or {}).get("no_dokumen") or ref_po
    for b in bukti:
        links = [_pendek(u) for u in b.get("links", [])]
        teks = keterangan_bukti(b, no_po, 1, max(len(links), 1))
        bagian.append(teks + ("\n" + "\n".join(f"{i}. {u}" for i, u in enumerate(links, 1)) if links else ""))
    if pengirim:
        bagian.append(f"(dikirim dari aplikasi CRM oleh {pengirim})")
    return "\n\n".join(bagian)
