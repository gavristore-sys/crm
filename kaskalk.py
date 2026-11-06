"""Hitung kas jalan aspal curah ke AMP (Cilacap) dari parameter rute dan harga Dexlite.

Rumus mengikuti berkas 'KAS JALAN - JTICILACAP 2026' (tiap sheet rute). Berkas itu memakai 'precision as displayed':
tiap sel dibulatkan sesuai format tampilannya (jam 2 desimal, rupiah bulat), maka di sini dibulatkan sama (setengah ke atas).
Tanpa Streamlit agar mudah diuji."""
from decimal import Decimal, ROUND_HALF_UP

KELOMPOK = {"rit_1516": 1.1, "rit_1718": 1.2, "rit_1920": 1.3}   # pengali biaya solar per kelompok muatan (15-16, 17-18, 19-20 ton)
BIAYA_TETAP = ["bi_bongkar", "bi_pos_pelabuhan", "bi_timbang_amp", "bi_tambal_ban", "bi_keamanan"]
BIAYA_TIDAK_TETAP = ["bi_tol", "bi_laborat", "bi_dllaj", "bi_mel", "bi_retribusi", "bi_penyeberangan", "bi_lain"]
PARAM_BAWAAN = {"dexlite": 23700.0, "umk": 2773184.0, "jtl_isi": 3.0, "jtl_kosong": 3.5, "kecepatan": 40.0,
                "uang_makan": 12500.0, "faktor_skill": 1.4, "faktor_komisi": 0.75}


def bulat(x, desimal=0):
    """Pembulatan gaya Excel (setengah menjauhi nol)."""
    q = Decimal(1).scaleb(-desimal)
    return float(Decimal(format(float(x), ".15g")).quantize(q, rounding=ROUND_HALF_UP))   # Excel membulatkan dari 15 digit signifikan


def _f(v, d=0.0):
    try:
        return float(v) if str(v).strip() != "" else d
    except (TypeError, ValueError):
        return d


def hitung_rute(r, p):
    """r: parameter rute (jarak_km [PP], waktu_bongkar, waktu_khusus, jam_seberang, biaya...). p: parameter umum.
    Mengembalikan dict rinci + rit_1516/rit_1718/rit_1920 (sudah dibulatkan ke ribuan)."""
    P = {**PARAM_BAWAAN, **{k: v for k, v in p.items() if v not in (None, "")}}
    jarak = _f(r.get("jarak_km"))
    bongkar = _f(r.get("waktu_bongkar"), 7.0)
    khusus = _f(r.get("waktu_khusus"))
    seberang = _f(r.get("jam_seberang"))
    jtl_isi = _f(r.get("jtl_isi"), P["jtl_isi"]) or P["jtl_isi"]
    jtl_kosong = _f(r.get("jtl_kosong"), P["jtl_kosong"]) or P["jtl_kosong"]
    kec = P["kecepatan"]
    # --- waktu (jam, 2 desimal) ---
    tempuh = bulat(jarak / kec, 2)
    istirahat = bulat(tempuh / 6, 2)
    toleransi = bulat((jarak / 50) * (15 / 60), 2)
    total_waktu = bulat(tempuh + istirahat + bongkar + toleransi, 2)
    # --- biaya solar ---
    isi = bulat((jarak / 2) / jtl_isi * P["dexlite"])
    kosong = bulat((jarak / 2) / jtl_kosong * P["dexlite"])
    solar = bulat(isi + kosong)
    # --- uang makan (sopir + kernet) ---
    makan_1 = bulat(total_waktu / 6 * P["uang_makan"])
    makan = bulat(makan_1 + makan_1)
    # --- biaya tetap & tidak tetap ---
    tetap = sum(_f(r.get(k)) for k in BIAYA_TETAP)
    tidak_tetap = sum(_f(r.get(k)) for k in BIAYA_TIDAK_TETAP)
    # --- komisi sopir & kernet (transport) ---
    sub = bulat(tempuh + istirahat + bongkar + toleransi + khusus, 2)
    total_jam = bulat((seberang + sub) * P["faktor_komisi"], 2)
    k_sopir = bulat(total_jam * P["umk"] / 173 * P["faktor_skill"])
    k_kernet = bulat(total_jam * P["umk"] / 173)
    um_k = bulat(sub / 6 * P["uang_makan"])
    transport_sopir = bulat(k_sopir - um_k)
    transport_kernet = bulat(k_kernet - um_k)
    hasil = {"waktu_tempuh": tempuh, "total_waktu": total_waktu, "sub_waktu": sub, "total_jam_komisi": total_jam,
             "uang_makan": makan, "biaya_tetap": tetap, "biaya_tidak_tetap": tidak_tetap,
             "transport_sopir": transport_sopir, "transport_kernet": transport_kernet}
    for kode, pengali in KELOMPOK.items():
        solar_k = bulat(solar * pengali)
        kas_jalan = bulat(tidak_tetap + tetap + makan + solar_k)
        total = bulat(kas_jalan + transport_sopir + transport_kernet)
        hasil[kode + "_solar"] = solar_k
        hasil[kode + "_kas_jalan"] = kas_jalan
        hasil[kode + "_total"] = total
        hasil[kode] = bulat(total, -3)
    return hasil
