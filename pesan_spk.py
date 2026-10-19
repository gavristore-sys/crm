"""Menyusun pesan WhatsApp yang meminta staf admin membuat Surat Perintah Kirim, berisi data PO, ringkasan bukti
pembayaran, dan tautan unduh file. Tanpa Streamlit di sini, agar mudah diuji."""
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


def _pendek(url):
    """Tautan Drive tanpa parameter tambahan ('?usp=drivesdk') agar pesan lebih pendek; tetap bisa dibuka."""
    return str(url).split("?")[0]


def _susun(po, bukti, pengirim, ref_po, level):
    po = po or {}
    baris = []
    if bukti and not po:
        baris.append("Bukti pembayaran sudah diterima" + (f" untuk PO {ref_po}" if ref_po else "")
                     + ". Mohon dibuatkan *Surat Perintah Kirim*.")
    else:
        baris.append("Mohon dibuatkan *Surat Perintah Kirim* untuk PO berikut:")
    baris.append("")

    def tambah(label, nilai):
        if nilai:
            baris.append(f"*{label}:* {nilai}")

    customer = po.get("nama_customer") or (bukti[0].get("nama_customer") if bukti else "")
    no_po = po.get("no_dokumen") or ref_po
    tambah("Customer", customer)
    tambah("No. PO", f"{no_po} ({tgl_indo(po['tanggal_dokumen'])})" if no_po and po.get("tanggal_dokumen") else no_po)
    tambah("Jenis aspal", po.get("jenis_aspal"))
    tambah("Kuantitas", fmt_kuantitas(po.get("kuantitas"), po.get("satuan", "")))
    harga = fmt_angka_id(po.get("harga_per_kg"))
    tambah("Harga per kg", f"Rp{harga}" if harga else "")
    cara = po.get("cara_bayar")
    tambah("Cara pembayaran", "CBD (Cash Before Delivery)" if cara == "CBD" else cara)
    nilai_po = _angka(po.get("nilai"))
    tambah("Total nilai PO", rp(nilai_po) if nilai_po else "")
    if level == 0:
        tambah("Keterangan", " ".join(str(po.get("keterangan") or "").split())[:200])

    if bukti:
        total = sum(_angka(b.get("nilai")) or 0 for b in bukti)
        tanggal = [b["tanggal_dokumen"] for b in bukti if b.get("tanggal_dokumen")]
        baris += ["", "*Bukti pembayaran:*"]
        tambah("Total dibayar", rp(total) if total else "")
        tambah("Tanggal bayar", tgl_indo(min(tanggal)) if tanggal else "")
        if nilai_po and total:
            tambah("Status", "Lunas" + (" (lebih " + rp(total - nilai_po) + ")" if total > nilai_po else "")
                   if total >= nilai_po else f"Kurang {rp(nilai_po - total)}")
        if level < 2:
            tambah("Bank tujuan", " ".join(x for x in (bukti[0].get("bank_tujuan"), bukti[0].get("no_rekening_tujuan")) if x))

    if po.get("links"):
        baris += ["", "*File PO:*"] + [_pendek(u) for u in po["links"]]
    tautan_bukti = [_pendek(u) for b in bukti for u in b.get("links", [])]
    if tautan_bukti:
        baris += ["", "*File bukti pembayaran:*"] + [f"{i}. {u}" for i, u in enumerate(tautan_bukti, 1)]
    baris += ["", "Terima kasih." + (f" (dikirim dari aplikasi CRM oleh {pengirim})" if pengirim else "")]
    return "\n".join(baris)


def susun_pesan_spk(po, bukti=(), pengirim="", ref_po="", batas=1800):
    """po: dict {nama_customer, no_dokumen, tanggal_dokumen, jenis_aspal, kuantitas, satuan, cara_bayar, nilai,
    keterangan, links} atau None; bukti: daftar dict {nama_customer, tanggal_dokumen, nilai, bank_tujuan,
    no_rekening_tujuan, links}; ref_po: nomor PO bila hanya bukti yang diketahui. Bila terlalu panjang, bagian
    keterangan lalu bank tujuan dibuang (tautan file selalu dipertahankan)."""
    bukti = list(bukti)
    for level in (0, 1, 2):
        teks = _susun(po, bukti, pengirim, ref_po, level)
        if len(teks) <= batas:
            return teks
    return teks
