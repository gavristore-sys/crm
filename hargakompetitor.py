"""Harga jual kompetitor yang diketahui di customer (tab 'HargaKompetitor', tabel crm.hargakompetitor).
Dipakai sebagai acuan analisa Asisten (chatbot). Tanpa Streamlit di sini, agar mudah diuji."""
import re
from datetime import date

from sheets_io import edit_kolom, pastikan_kolom
from tugas import hari_ini, sekarang

KOLOM = ["id", "tanggal", "id_pelanggan", "nama_customer", "kompetitor", "produk", "harga", "satuan", "harga_rp_kg",
         "ppn", "syarat_kirim", "term_bayar", "volume_ton", "sumber_info", "keyakinan", "catatan", "lampiran", "batal",
         "dibuat_oleh", "dibuat", "diubah_oleh", "diubah_pada"]
SATUAN = ["Rp/kg", "Rp/ton"]
PPN = ["Termasuk PPN", "Belum PPN", "Tidak tahu"]
SYARAT = ["Franko (diantar ke lokasi)", "Loco (ambil di terminal/kilang)", "Tidak tahu"]
SUMBER = ["Customer (lisan)", "Penawaran / surat tertulis", "Sales / tim lapangan", "Supir / pihak ketiga", "Kabar pasar"]
KEYAKINAN = ["Terverifikasi (ada dokumen)", "Cukup yakin", "Belum terverifikasi"]


def ws_harga(sh):
    """Tab 'HargaKompetitor'; dibuat otomatis jika belum ada. Sheet lama otomatis diberi kolom baru."""
    try:
        ws = sh.worksheet("HargaKompetitor")
    except Exception as e:   # noqa: BLE001  (WorksheetNotFound dari gspread / PgSheet)
        if "NotFound" not in type(e).__name__:
            raise
        ws = sh.add_worksheet("HargaKompetitor", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def angka(v):
    """Angka gaya Indonesia ('18.500', '18,5', 18500) -> float; kosong/salah -> 0."""
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v or ""))
    if not s or s in ("-", ".", ","):
        return 0.0
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def per_kg(harga, satuan):
    """Harga dalam Rp/kg dari harga + satuan (Rp/kg atau Rp/ton)."""
    h = angka(harga)
    return round(h / 1000, 2) if satuan == "Rp/ton" else round(h, 2)


def periksa_input(rec):
    """Validasi isian (tanpa menyentuh sheet); ValueError berisi pesan untuk pengguna."""
    if not str(rec.get("nama_customer", "")).strip():
        raise ValueError("Customer wajib dipilih.")
    if not str(rec.get("kompetitor", "")).strip():
        raise ValueError("Nama kompetitor wajib diisi.")
    if angka(rec.get("harga")) <= 0:
        raise ValueError("Harga harus lebih dari 0.")
    if rec.get("satuan") not in SATUAN:
        raise ValueError("Satuan harga tidak valid.")
    kg = per_kg(rec["harga"], rec["satuan"])
    if not 1000 <= kg <= 100000:   # Rp/kg aspal curah wajar ~ 6.000-30.000; di luar ini hampir pasti salah satuan
        raise ValueError(f"Harga {kg:,.0f} Rp/kg tidak masuk akal. Periksa angka dan satuannya.".replace(",", "."))
    tanggal = str(rec.get("tanggal") or hari_ini().isoformat())
    try:
        if date.fromisoformat(tanggal) > hari_ini():
            raise ValueError("Tanggal tidak boleh di masa depan.")
    except ValueError as e:
        if "masa depan" in str(e):
            raise
        raise ValueError("Tanggal tidak valid.")
    return kg, tanggal


def tambah_harga(ws, rec):
    """rec: tanggal (YYYY-MM-DD, bawaan hari ini), id_pelanggan, nama_customer, kompetitor, produk, harga, satuan, ppn,
    syarat_kirim, term_bayar, volume_ton, sumber_info, keyakinan, catatan, lampiran (JSON), dibuat_oleh. Mengembalikan id baru."""
    kg, tanggal = periksa_input(rec)
    pastikan_kolom(ws, KOLOM)
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "tanggal": tanggal, "harga": angka(rec["harga"]), "harga_rp_kg": kg, "batal": "",
           "dibuat": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor


BOLEH_UBAH = {"tanggal", "kompetitor", "produk", "harga", "satuan", "ppn", "syarat_kirim", "term_bayar", "volume_ton",
              "sumber_info", "keyakinan", "catatan", "lampiran"}


def ubah_harga(ws, id_harga, lama, isi, oleh):
    """Ubah satu catatan. `lama` = baris lama (dict), `isi` = kolom yang diubah (hanya BOLEH_UBAH). Harga dan satuan
    divalidasi ulang dan harga_rp_kg dihitung ulang. Mencatat siapa dan kapan mengubah."""
    if set(isi) - BOLEH_UBAH:
        raise ValueError("Kolom tidak boleh diubah: " + ", ".join(sorted(set(isi) - BOLEH_UBAH)))
    baru = {**lama, **isi}
    kg, tanggal = periksa_input(baru)
    if not str(baru.get("kompetitor", "")).strip():
        raise ValueError("Nama kompetitor wajib diisi.")
    nilai = {**isi, "tanggal": tanggal, "harga": angka(baru["harga"]), "harga_rp_kg": kg,
             "diubah_oleh": oleh, "diubah_pada": sekarang().isoformat(timespec="seconds")}
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_harga)], nilai)


def batalkan(ws, id_harga, oleh=""):
    """Hapus lunak (baris tetap ada untuk jejak audit): ditandai batal, diabaikan tampilan dan Asisten."""
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_harga)], {"batal": "Y", "diubah_oleh": oleh, "diubah_pada": sekarang().isoformat(timespec="seconds")})


def ringkas(baris, hari=None, sejak_hari=90):
    """Per kompetitor dari catatan aktif dalam `sejak_hari` hari: jumlah, harga terendah/rata-rata/tertinggi (Rp/kg),
    dan tanggal terakhir. Urut dari yang terbaru."""
    hari = hari or hari_ini()
    per = {}
    for r in baris:
        if str(r.get("batal", "")).strip().upper() == "Y":
            continue
        try:
            umur = (hari - date.fromisoformat(str(r.get("tanggal", "")).strip())).days
        except ValueError:
            continue
        kg = angka(r.get("harga_rp_kg"))
        if umur > sejak_hari or kg <= 0:
            continue
        per.setdefault(str(r.get("kompetitor", "")).strip().upper(), []).append((str(r["tanggal"]), kg))
    out = [{"kompetitor": k, "catatan": len(v), "terendah": min(x for _, x in v), "rata_rata": round(sum(x for _, x in v) / len(v), 2),
            "tertinggi": max(x for _, x in v), "terakhir": max(t for t, _ in v)} for k, v in per.items()]
    return sorted(out, key=lambda x: x["terakhir"], reverse=True)
