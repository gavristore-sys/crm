"""Cetak PDF laporan piutang: Rekap dan Detail, meniru susunan 'Laporan (Rekap) Analisa Posisi Piutang' sistem internal."""
import io
from datetime import date, datetime

from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.platypus import LongTable, Paragraph, Spacer, TableStyle, BaseDocTemplate, Frame, PageTemplate
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm

JUDUL1, JUDUL2 = "DIVISI ASPAL CURAH", "PT JAYA TRADE CAB.CILACAP"
FONT, FONT_B = "Helvetica", "Helvetica-Bold"


def _n(x, nol="0"):
    try:
        v = round(float(x))
    except (TypeError, ValueError):
        return nol
    return nol if v == 0 else f"{v:,}".replace(",", ".")


def _tgl(s):
    try:
        return date.fromisoformat(str(s)[:10]).strftime("%d-%m-%Y")
    except ValueError:
        return "-"


def _dok(buf, ukuran, judul, periode, unit_nama):
    def hal(c, d):
        c.saveState()
        c.setFont(FONT, 7)
        c.drawRightString(ukuran[0] - 12 * mm, ukuran[1] - 14 * mm, f"Hal : {d.page}")
        c.drawString(12 * mm, 8 * mm, f"{periode[1]} | {unit_nama} | Aspal Curah")
        c.restoreState()
    doc = BaseDocTemplate(buf, pagesize=ukuran, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
                          title=judul)
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(12 * mm, 14 * mm, ukuran[0] - 24 * mm, ukuran[1] - 26 * mm, id="f",
                                                              leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)], onPage=hal)])
    return doc


def _kop(judul, periode):
    b = ParagraphStyle("b", fontName=FONT_B, fontSize=9, leading=11)
    return [Paragraph(JUDUL1, b), Paragraph(JUDUL2, b), Paragraph(judul, b), Spacer(1, 3),
            Paragraph(f"Periode sd : {periode[0]}", ParagraphStyle("n", fontName=FONT, fontSize=8, leading=10)), Spacer(1, 6)]


def _gaya(n_kolom, kolom_kiri, baris_judul=2):
    return [("FONT", (0, 0), (-1, -1), FONT, 6.3), ("FONT", (0, 0), (-1, baris_judul - 1), FONT_B, 6.3),
            ("ALIGN", (kolom_kiri, 0), (-1, -1), "RIGHT"), ("ALIGN", (0, 0), (kolom_kiri - 1, -1), "LEFT"),
            ("LINEABOVE", (0, 0), (-1, 0), 0.6, colors.black), ("LINEBELOW", (0, baris_judul - 1), (-1, baris_judul - 1), 0.6, colors.black),
            ("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2), ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2)]


def pdf_rekap(rows, bk_cols, periode_sd, dibuat, unit_nama="PT JAYA TRADE INDONESIA"):
    """rows: dict per customer (customer, limit, awal, dibuka, pembayaran, adm, total_bayar, total, + kolom umur)."""
    ukuran = (1008, 612)
    buf = io.BytesIO()
    doc = _dok(buf, ukuran, "Rekap Analisa Posisi Piutang", (periode_sd, dibuat), unit_nama)
    kep = [["", "", "Saldo", "Kwitansi", "", "Adm", "", "", ""] + [""] * len(bk_cols),
           ["Nama Customer", "Limit Kredit", "Awal", "Dibuka", "Pembayaran", "Biaya", "Total Bayar", "Saldo Akhir"] + [""] * (len(bk_cols))]
    kep[0] = ["", "", "Saldo", "Kwitansi", "", "Adm", "", ""] + ["Umur Piutang (Hari)"] + [""] * (len(bk_cols) - 1)
    kep[1] = ["Nama Customer", "Limit Kredit", "Awal", "Dibuka", "Pembayaran", "Biaya", "Total Bayar", "Saldo Akhir"] + [b.replace(" hari", "") for b in bk_cols]
    data = kep[:]
    for i, r in enumerate(rows, 1):
        data.append([f"{i} {r['customer'][:34]}", _n(r.get("limit")), _n(r["awal"]), _n(r["dibuka"]), _n(r["pembayaran"]), _n(r["adm"]),
                     _n(r["total_bayar"]), _n(r["total"])] + [_n(r.get(b)) for b in bk_cols])
    tot = ["GRAND TOTAL"] + [_n(sum(float(r.get(k) or 0) for r in rows)) for k in ("limit", "awal", "dibuka", "pembayaran", "adm", "total_bayar", "total")] \
          + [_n(sum(float(r.get(b) or 0) for r in rows)) for b in bk_cols]
    data.append(tot)
    lebar = ukuran[0] - 24 * mm
    w0 = 150
    sisa = (lebar - w0) / (len(data[0]) - 1)
    t = LongTable(data, colWidths=[w0] + [sisa] * (len(data[0]) - 1), repeatRows=2)
    st = _gaya(len(data[0]), 1) + [("LINEABOVE", (0, len(data) - 1), (-1, len(data) - 1), 0.6, colors.black),
                                   ("FONT", (0, len(data) - 1), (-1, len(data) - 1), FONT_B, 6.3),
                                   ("LINEBELOW", (0, len(data) - 1), (-1, len(data) - 1), 0.6, colors.black),
                                   ("SPAN", (8, 0), (-1, 0))]
    t.setStyle(TableStyle(st))
    doc.build(_kop("Laporan Rekap Analisa Posisi Piutang", (periode_sd, dibuat)) + [t])
    return buf.getvalue()


def pdf_detail(grup, bk_cols, kunci_bucket, periode_sd, dibuat, unit_nama="PT JAYA TRADE INDONESIA"):
    """grup: list (nama_customer, limit, [piutang p_ ...]) urut nama."""
    ukuran = (1071, 792)
    buf = io.BytesIO()
    doc = _dok(buf, ukuran, "Analisa Posisi Piutang", (periode_sd, dibuat), unit_nama)
    kep = ["No Kwitansi", "Tgl Kwitansi", "Saldo Awal", "Kwitansi Dibuka", "Tgl Bayar", "Pembayaran", "Saldo Akhir", "Jt Tempo"] \
          + [b.replace(" hari", "") for b in bk_cols] + ["Umur Bayar", "Umur Piutang"]
    n = len(kep)
    data, st = [["", "", "", "", "", "", "", ""] + ["Umur Piutang (Hari)"] + [""] * (len(bk_cols) - 1) + ["", ""], kep], []
    st += _gaya(n, 2) + [("SPAN", (8, 0), (7 + len(bk_cols), 0)), ("ALIGN", (4, 0), (4, -1), "LEFT")]
    tot = [0.0] * 4 + [0.0] * len(bk_cols)
    for no, (nama, limit, ps) in enumerate(grup, 1):
        data.append([f"{no}  {nama} (Limit kredit : {_n(limit)})"] + [""] * (n - 1))
        st += [("SPAN", (0, len(data) - 1), (-1, len(data) - 1)), ("FONT", (0, len(data) - 1), (-1, len(data) - 1), FONT_B, 6.3)]
        for p in ps:
            data.append([p["no_kwt"], _tgl(p["tgl_kwt"]), _n(p["awal"]), _n(p["dibuka"]), _tgl(p["tgl_bayar"]) if p.get("tgl_bayar") else "- -",
                         _n(p["pembayaran"]), _n(p["sisa"]), str(p.get("jt_hari", ""))]
                        + [_n(p["sisa"]) if p.get(kunci_bucket) == b else "0" for b in bk_cols]
                        + [f"{p['umur_bayar']:.2f}" if p.get("umur_bayar") is not None else "0.00", f"{p['umur_kwt']:.2f}" if p.get("umur_kwt") is not None else ""])
        sub = ["Sub total :", "", _n(sum(p["awal"] for p in ps)), _n(sum(p["dibuka"] for p in ps)), "", _n(sum(p["pembayaran"] for p in ps)),
               _n(sum(p["sisa"] for p in ps)), ""] + [_n(sum(p["sisa"] for p in ps if p.get(kunci_bucket) == b)) for b in bk_cols] + ["", ""]
        data.append(sub)
        st += [("FONT", (0, len(data) - 1), (-1, len(data) - 1), FONT_B, 6.3), ("LINEABOVE", (0, len(data) - 1), (-1, len(data) - 1), 0.3, colors.grey)]
        data.append([""] * n)
        for i, k in enumerate(("awal", "dibuka", "pembayaran", "sisa")):
            tot[i] += sum(p[k] for p in ps)
        for j, b in enumerate(bk_cols):
            tot[4 + j] += sum(p["sisa"] for p in ps if p.get(kunci_bucket) == b)
    gt = ["GRAND TOTAL", "", _n(tot[0]), _n(tot[1]), "", _n(tot[2]), _n(tot[3]), ""] + [_n(x) for x in tot[4:]] + ["", ""]
    data.append(gt)
    st += [("FONT", (0, len(data) - 1), (-1, len(data) - 1), FONT_B, 6.3), ("LINEABOVE", (0, len(data) - 1), (-1, len(data) - 1), 0.6, colors.black),
           ("LINEBELOW", (0, len(data) - 1), (-1, len(data) - 1), 0.6, colors.black)]
    lebar = ukuran[0] - 24 * mm
    w = [62, 52, 62, 62, 52, 58, 62, 36] + [58] * len(bk_cols) + [40, 44]
    w = [x * lebar / sum(w) for x in w]
    t = LongTable(data, colWidths=w, repeatRows=2)
    t.setStyle(TableStyle(st))
    doc.build(_kop("Laporan Analisa Posisi Piutang", (periode_sd, dibuat)) + [t])
    return buf.getvalue()
