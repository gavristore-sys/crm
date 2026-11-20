"""Pembersihan data pelanggan (cust.xls) menjadi tabel siap pakai untuk CRM.

Pakai:  python crm_data.py cust.xls   ->  menulis pelanggan_bersih.xlsx
"""
import re
import sys
try:
    import pandas as pd
except ImportError:   # PC uploader: hanya kunci_nama yang dipakai, pandas tidak wajib
    pd = None

KOLOM = ["id", "nama_customer", "nama_jobsite", "alamat", "wilayah", "kota", "jobsite",
         "telp", "kontak", "npwp", "tk", "jt_tempo", "plafon", "kd_group",
         "status", "catatan", "terakhir_dihubungi", "marketing"]


CARA_BAYAR = {"T": "Tunai", "K": "Kredit"}


def label_bayar(x):
    """T = Tunai, K = Kredit; kolom kosong dianggap Tunai."""
    x = "" if pd.isna(x) else str(x).strip().upper()
    return CARA_BAYAR.get(x, "Tunai" if not x else "-")


def kunci_nama(s):
    """Samakan 'PT. ABC' dan 'PT ABC' sebagai customer yang sama."""
    return re.sub(r"[^A-Z0-9]+", " ", str(s).upper()).strip()


def baca_mentah(path):
    if str(path).lower().endswith(".csv"):
        return pd.read_csv(path, dtype=str)
    return pd.read_excel(path, dtype=str)  # .xls butuh: pip install xlrd


def bersihkan(raw):
    d = raw.fillna("").apply(lambda c: c.str.strip())
    # nama customer = nmcab; jika kosong, ambil bagian sebelum " - " di n_cus_jobsite
    nama = d["nmcab"].where(d["nmcab"] != "", d["n_cus_jobsite"].str.split(" - ").str[0])
    alamat = d[["al1_cus", "al2_cus", "al3_cus"]].apply(
        lambda r: ", ".join(x for x in r if x), axis=1)
    out = pd.DataFrame({
        "id": d["k_cus"], "nama_customer": nama, "nama_jobsite": d["n_cus_jobsite"],
        "alamat": alamat, "wilayah": d["n_wilayah"], "kota": d["n_kota"],
        "jobsite": d["n_jobsite"], "telp": d["telp"], "kontak": d["kontak"],
        "npwp": d["npwp"], "tk": d["tk"],
        "jt_tempo": pd.to_numeric(d["jt_tempo"], errors="coerce").fillna(0).astype(int),
        "plafon": pd.to_numeric(d["limit"], errors="coerce").fillna(0).astype("int64"),
        "kd_group": d["kd_group"],
        "status": "", "catatan": "", "terakhir_dihubungi": "", "marketing": "",
    })
    return out.drop_duplicates(subset="id").reset_index(drop=True)[KOLOM]


def ringkas_customer(df):
    """Satu baris per customer. Plafon berlaku per nama customer, jadi diambil MAX
    (bukan SUM) karena angkanya berulang di setiap jobsite customer tersebut."""
    d = df.assign(kunci=df["nama_customer"].map(kunci_nama))
    return (d.groupby(["kd_group", "kunci"], as_index=False)
              .agg(nama_customer=("nama_customer", "first"),
                   jumlah_jobsite=("id", "count"),
                   plafon=("plafon", "max"),
                   cara_bayar=("tk", lambda s: "/".join(sorted({label_bayar(x) for x in s}))))
              .drop(columns="kunci"))


def ringkas_grup(cust):
    return (cust.groupby("kd_group", as_index=False)
                .agg(nama_grup=("nama_customer", "first"),
                     jumlah_customer=("nama_customer", "count"),
                     jumlah_jobsite=("jumlah_jobsite", "sum"),
                     total_plafon=("plafon", "sum"))
                .sort_values("total_plafon", ascending=False))


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "cust.xls"
    raw = baca_mentah(src)
    df = bersihkan(raw)
    df.to_excel("pelanggan_bersih.xlsx", index=False)
    cust = ringkas_customer(df)
    print(f"Baris mentah {len(raw)} -> {len(df)} setelah hapus duplikat id")
    print(f"Customer: {len(cust)} | Grup: {df['kd_group'].nunique()}")
    print(f"Total plafon (max per customer): Rp {cust['plafon'].sum():,}")
