"""Pengingat tugas lewat WhatsApp (Fonnte): normalisasi nomor, penyusunan pesan, dan pengiriman.
Tanpa Streamlit di sini, agar mudah diuji dan bisa dipakai skrip terjadwal."""
import re
from datetime import date

API_FONNTE = "https://api.fonnte.com/send"
MAKS_PER_KELOMPOK = 10
_HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
_BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def normalisasi_nomor(teks):
    """'0812-3456-7890' / '+62 812...' / '812...' -> '62812...'. Kosong -> ''. Salah -> ValueError."""
    t = str(teks).strip()
    if not t:
        return ""
    if re.search(r"[^\d\s+\-().]", t):
        raise ValueError("Nomor hanya boleh berisi angka.")
    d = re.sub(r"\D", "", t)
    if d.startswith("620"):    # salah ketik '+62 0812...'
        d = "62" + d[3:]
    elif d.startswith("62"):
        pass
    elif d.startswith("0"):
        d = "62" + d[1:]
    elif d.startswith("8"):
        d = "62" + d
    else:
        raise ValueError("Gunakan nomor Indonesia, misalnya 0812xxxxxxx.")
    if not 10 <= len(d) <= 15:
        raise ValueError("Panjang nomor tidak wajar. Periksa kembali nomornya.")
    return d


def samarkan(nomor):
    n = str(nomor)
    return n if len(n) <= 8 else n[:5] + "*" * (len(n) - 8) + n[-3:]


def tgl_indo(d, dengan_hari=False):
    teks = f"{d.day} {_BULAN[d.month - 1]} {d.year}"
    return f"{_HARI[d.weekday()]}, {teks}" if dengan_hari else teks


def pilih_tugas(tugas, username, hari):
    """Tugas belum selesai milik `username`: terlambat, jatuh tempo hari ini, dan besok."""
    hasil = {"terlambat": [], "hari_ini": [], "besok": []}
    for t in tugas:
        if str(t.get("status", "")).strip() == "selesai" or str(t.get("ditugaskan_ke", "")).strip() != username:
            continue
        try:
            tempo = date.fromisoformat(str(t.get("jatuh_tempo", "")).strip())
        except ValueError:
            continue
        selisih = (tempo - hari).days
        kunci = "terlambat" if selisih < 0 else "hari_ini" if selisih == 0 else "besok" if selisih == 1 else None
        if kunci:
            hasil[kunci].append((tempo, t))
    return {k: [t for _, t in sorted(v, key=lambda x: x[0])] for k, v in hasil.items()}


def susun_pesan(nama, kelompok, hari, url=""):
    label = {"terlambat": "⚠️ Terlambat", "hari_ini": "📌 Hari ini", "besok": "⏰ Besok"}
    baris = [f"Halo {nama}, pengingat tugas CRM untuk {tgl_indo(hari, True)}:", ""]
    for kunci, judul in label.items():
        daftar = kelompok.get(kunci, [])
        if not daftar:
            continue
        baris.append(f"{judul} ({len(daftar)})")
        for t in daftar[:MAKS_PER_KELOMPOK]:
            tempo = date.fromisoformat(str(t["jatuh_tempo"]).strip())
            baris.append(f"• {t['judul']} – {t['nama_customer'] or ('Internal ' + str(t.get('kategori') or 'Umum'))} (tempo {tgl_indo(tempo)})")
            baris.append("")   # satu baris kosong di antara poin tugas
        if len(daftar) > MAKS_PER_KELOMPOK:
            baris.append(f"… dan {len(daftar) - MAKS_PER_KELOMPOK} lainnya")
            baris.append("")
    if url:
        baris.append(f"Buka aplikasi: {url}")
    return "\n".join(baris).strip()


def kirim_fonnte(token, nomor, pesan, timeout=30, url=None, nama_file=None):
    """(berhasil, keterangan). Token dikirim apa adanya di header Authorization (tanpa 'Bearer').
    Bila `url` diberikan, Fonnte mengambil file dari alamat itu dan mengirimkannya sebagai lampiran; `pesan` menjadi
    keterangannya, dan `nama_file` nama yang tampil di WhatsApp. Alamat file harus bisa dibuka tanpa login."""
    import requests
    data = {"target": nomor, "message": pesan}
    if url:
        data["url"] = url
        if nama_file:
            data["filename"] = nama_file
    r = requests.post(API_FONNTE, headers={"Authorization": token}, data=data, timeout=timeout)
    try:
        data = r.json()
    except ValueError:
        return False, f"HTTP {r.status_code}: {r.text[:150]}"
    if r.ok and data.get("status") is True:
        return True, "ok"
    return False, str(data.get("reason") or data.get("detail") or data)[:200]
