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
