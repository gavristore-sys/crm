"""Dukungan multi-unit. Kolom 'unit' kosong dianggap unit bawaan (JTC)."""
UNIT_BAWAAN = "JTC"
PRODUK_BAWAAN = "CURAH"

# Kode unit -> nama tampilan. Kode dipakai di nama tab/tabel database dan kolom 'unit'.
NAMA_UNIT = {"JTC": "JTI Cilacap", "JTI": "JTI Cirebon", "JTE": "JTI Emulsi", "GBU": "GBU Cirebon"}
# Kode produk -> nama tampilan. Bag dan Drum: harga di data tertera per bag / per drum (bukan per kg).
NAMA_PRODUK = {"CURAH": "Aspal Curah", "JAP": "JAP", "BUTON": "Buton", "BAG": "Bag", "DRUM": "Drum", "LATEX": "Latex",
               "CURAH_EMUL": "Curah Emulsi", "DRUM_EMUL": "Drum Emulsi", "COLDMIX": "Cold Mix", "EMUL_SOLUTION": "Emulsi Solution"}
HARGA_PER_SATUAN = {"BAG", "DRUM", "DRUM_EMUL"}   # harga tertera per bag / per drum
# Produk yang jumlahnya dicatat dalam bag/drum (bukan kg): kg per satuan. Jumlah di surat jalan (qkotor/qtera/qbersih) dan qty_keu
# pada permohonan kwitansi dikalikan faktor ini saat dibaca aplikasi, sehingga tonase dan harga rata-rata per kg ikut benar.
KG_PER_SATUAN = {"BAG": 25, "DRUM": 200, "DRUM_EMUL": 200}


def kg_per_satuan(produk):
    """Kg per bag/drum untuk produk itu; 1 bila produk dicatat dalam kg."""
    return KG_PER_SATUAN.get(produk_dari(produk), 1)


def unit_dari(nilai):
    """Nilai unit rapi (huruf besar); kosong -> JTC."""
    s = "" if nilai is None else str(nilai).strip().upper()
    return s or UNIT_BAWAAN


def daftar_unit(seri):
    """Daftar unit unik terurut (JTC selalu pertama bila ada)."""
    u = sorted({unit_dari(x) for x in seri})
    return sorted(u, key=lambda x: (x != UNIT_BAWAAN, x))


def produk_dari(nilai):
    """Kode produk rapi (huruf besar); kosong -> CURAH."""
    s = "" if nilai is None else str(nilai).strip().upper().replace(" ", "_")
    return s or PRODUK_BAWAAN


def nama_tab(dasar, unit=UNIT_BAWAAN, produk=PRODUK_BAWAAN):
    """Nama tab/tabel data impor sebuah unit dan produk. Unit bawaan + produk bawaan memakai tab lama ('SuratJalan'); produk Curah di unit lain
    'SuratJalan_JTI'; produk lain 'SuratJalan_JTI_JAP'. Tiap kombinasi unit-produk punya tab sendiri, jadi nomor yang sama
    (tiap produk punya program dan penomoran sendiri) tidak saling menimpa."""
    u, pr = unit_dari(unit), produk_dari(produk)
    if pr == PRODUK_BAWAAN:
        return dasar if u == UNIT_BAWAAN else f"{dasar}_{u}"
    return f"{dasar}_{u}_{pr}"


def kunci_folder_data(unit=UNIT_BAWAAN):
    """Nama isian Secrets untuk folder data Drive sebuah unit: drive_folder_data (bawaan), drive_folder_data_JTI (unit lain)."""
    return nama_tab("drive_folder_data", unit)


def kode_global(nilai):
    """Kode customer global (kcus_jti, dari DBM001) untuk konsolidasi antar unit. Kosong atau seluruhnya angka nol
    ('0', '00', '00000') = tidak punya kode: customer itu berdiri sendiri dan tidak boleh digabung dengan customer lain. Hasil '' bila begitu."""
    s = "" if nilai is None else str(nilai).strip()
    return "" if not s or set(s) <= {"0"} else s
