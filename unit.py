"""Dukungan multi-unit. Kolom 'unit' kosong dianggap unit bawaan (JTC)."""
UNIT_BAWAAN = "JTC"


def unit_dari(nilai):
    """Nilai unit rapi (huruf besar); kosong -> JTC."""
    s = "" if nilai is None else str(nilai).strip().upper()
    return s or UNIT_BAWAAN


def daftar_unit(seri):
    """Daftar unit unik terurut (JTC selalu pertama bila ada)."""
    u = sorted({unit_dari(x) for x in seri})
    return sorted(u, key=lambda x: (x != UNIT_BAWAAN, x))


def nama_tab(dasar, unit=UNIT_BAWAAN):
    """Nama tab Sheet data impor sebuah unit. Unit bawaan memakai tab lama ('SuratJalan'), unit lain tab sendiri ('SuratJalan_JTI'),
    jadi nomor yang sama di dua unit tidak saling menimpa dan penggantian isi tab hanya mengenai unit itu."""
    u = unit_dari(unit)
    return dasar if u == UNIT_BAWAAN else f"{dasar}_{u}"


def kunci_folder_data(unit=UNIT_BAWAAN):
    """Nama isian Secrets untuk folder data Drive sebuah unit: drive_folder_data (bawaan), drive_folder_data_JTI (unit lain)."""
    return nama_tab("drive_folder_data", unit)
