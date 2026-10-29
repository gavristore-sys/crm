"""Simpan & ambil file di Google Drive lewat REST API.
Dua cara masuk (lihat PANDUAN_DRIVE.md):
  A. Akun Google pribadi: OAuth dengan refresh token (drive_client_id, drive_client_secret, drive_refresh_token)
  B. Shared Drive Google Workspace: memakai service account yang sama dengan Google Sheets
Service account TIDAK bisa menyimpan file ke 'My Drive' pribadi (tidak punya kuota penyimpanan).
Semua fungsi menerima `sesi` (requests.Session / AuthorizedSession), jadi mudah diuji."""

import re

SCOPE = ["https://www.googleapis.com/auth/drive"]
API = "https://www.googleapis.com/drive/v3"
UNGGAH = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER = "application/vnd.google-apps.folder"
MIME = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}


class DriveError(Exception):
    def __init__(self, pesan, status=None):
        super().__init__(pesan)
        self.status = status


def id_folder(teks):
    """ID folder dari ID polos atau dari alamat folder Drive (.../folders/<ID>?...)."""
    t = str(teks).strip()
    m = re.search(r"/folders/([A-Za-z0-9_-]+)", t) or re.search(r"[?&]id=([A-Za-z0-9_-]+)", t)
    return m.group(1) if m else t


def url_unduh_langsung(file_id):
    """Alamat yang langsung memberikan isi file (untuk diambil server lain, mis. Fonnte). File harus sudah dibagikan
    lewat tautan (bagikan_tautan). Untuk dibuka manusia pakai webViewLink."""
    return f"https://drive.google.com/uc?export=download&id={file_id}"


def mime_dari_nama(nama):
    return MIME.get(str(nama).rsplit(".", 1)[-1].lower(), "application/octet-stream")


def buat_sesi(rahasia):
    """rahasia: st.secrets atau dict. OAuth bila drive_refresh_token terisi; jika tidak, service account."""
    from google.auth.transport.requests import AuthorizedSession
    if rahasia.get("drive_refresh_token"):
        from google.oauth2.credentials import Credentials
        for k in ("drive_client_id", "drive_client_secret"):
            if not rahasia.get(k):
                raise DriveError(f"{k} belum diisi di Secrets (dibutuhkan bersama drive_refresh_token).")
        cred = Credentials(None, refresh_token=rahasia["drive_refresh_token"],
                           token_uri="https://oauth2.googleapis.com/token",
                           client_id=rahasia["drive_client_id"], client_secret=rahasia["drive_client_secret"],
                           scopes=SCOPE)
        mode = "oauth"
    else:
        from google.oauth2.service_account import Credentials
        cred = Credentials.from_service_account_info(dict(rahasia["gcp_service_account"]), scopes=SCOPE)
        mode = "service_account"
    sesi = AuthorizedSession(cred)
    sesi.mode_drive = mode
    return sesi


def _kirim(sesi, metode, url, **kw):
    try:
        return sesi.request(metode, url, timeout=120, **kw)
    except Exception as e:
        if type(e).__name__ == "RefreshError":
            raise DriveError("Izin Google Drive ditolak atau kedaluwarsa. Buat refresh token baru "
                             "(lihat PANDUAN_DRIVE.md) dan pastikan aplikasi OAuth berstatus 'In production'.") from e
        raise DriveError(f"Gagal terhubung ke Google Drive: {e}") from e


def _periksa(r, aksi):
    if r.ok:
        return r
    try:
        err = r.json().get("error", {})
        pesan = err.get("message", "")
        alasan = (err.get("errors") or [{}])[0].get("reason", "")
    except Exception:
        pesan, alasan = r.text[:200], ""
    if alasan == "storageQuotaExceeded":
        raise DriveError("Google Drive menolak penyimpanan: service account tidak punya kuota. Simpan ke Shared Drive "
                         "(Google Workspace) atau pakai cara A (OAuth akun pribadi) di PANDUAN_DRIVE.md.", r.status_code)
    if r.status_code == 404:
        raise DriveError(f"{aksi}: folder/file tidak ditemukan, atau belum dibagikan ke akun yang dipakai aplikasi.", 404)
    if r.status_code in (401, 403):
        raise DriveError(f"{aksi}: akses ditolak ({pesan or r.status_code}).", r.status_code)
    raise DriveError(f"{aksi}: {pesan or r.status_code}", r.status_code)


def cek_folder(sesi, folder_id):
    """Pastikan folder utama bisa diakses. Mengembalikan namanya."""
    r = _periksa(_kirim(sesi, "GET", f"{API}/files/{folder_id}",
                        params={"fields": "id,name,mimeType", "supportsAllDrives": "true"}), "Folder utama")
    j = r.json()
    if j.get("mimeType") != FOLDER:
        raise DriveError("ID di drive_folder_id bukan folder.")
    return j.get("name", "")


def _q(teks):
    return str(teks).replace("\\", "\\\\").replace("'", "\\'")


def cari_atau_buat_folder(sesi, nama, induk_id, cache=None):
    kunci = (induk_id, nama.lower())
    if cache is not None and kunci in cache:
        return cache[kunci]
    q = f"name = '{_q(nama)}' and '{induk_id}' in parents and mimeType = '{FOLDER}' and trashed = false"
    r = _periksa(_kirim(sesi, "GET", f"{API}/files", params={
        "q": q, "fields": "files(id,name)", "pageSize": 10, "supportsAllDrives": "true",
        "includeItemsFromAllDrives": "true", "corpora": "allDrives"}), "Mencari folder")
    ada = r.json().get("files", [])
    if ada:
        fid = ada[0]["id"]
    else:
        r = _periksa(_kirim(sesi, "POST", f"{API}/files", params={"supportsAllDrives": "true", "fields": "id"},
                            json={"name": nama, "mimeType": FOLDER, "parents": [induk_id]}), "Membuat folder")
        fid = r.json()["id"]
    if cache is not None:
        cache[kunci] = fid
    return fid


def unggah_file(sesi, folder_id, nama, mime, data):
    """Unggah bertahap (resumable) agar aman untuk file besar. Mengembalikan {id, name, webViewLink, size}."""
    r = _periksa(_kirim(sesi, "POST", UNGGAH, params={
        "uploadType": "resumable", "supportsAllDrives": "true", "fields": "id,name,webViewLink,size"},
        headers={"X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(len(data))},
        json={"name": nama, "parents": [folder_id]}), "Menyiapkan unggahan")
    lokasi = r.headers.get("Location")
    if not lokasi:
        raise DriveError("Google Drive tidak memberi alamat unggahan.")
    r = _periksa(_kirim(sesi, "PUT", lokasi, data=data, headers={"Content-Type": mime}), "Mengunggah file")
    return r.json()


def simpan_dokumen(sesi, folder_utama_id, bagian_jalur, nama, mime, data, cache=None):
    """Buat (bila perlu) folder utama/<jenis>/<customer> lalu unggah file. Mengembalikan
    {'id', 'url', 'folder'}. Jika folder di cache ternyata sudah dihapus, cache dikosongkan dan dicoba sekali lagi."""
    for percobaan in (1, 2):
        try:
            induk = folder_utama_id
            for bagian in bagian_jalur:
                induk = cari_atau_buat_folder(sesi, bagian, induk, cache)
            j = unggah_file(sesi, induk, nama, mime, data)
            return {"id": j["id"], "url": j.get("webViewLink", ""), "folder": "/".join(bagian_jalur)}
        except DriveError as e:
            if percobaan == 1 and e.status == 404 and cache:
                cache.clear()
                continue
            raise


def buang_file(sesi, file_id):
    """Pindahkan file ke tempat sampah Drive (bisa dipulihkan). Dipakai membersihkan unggahan yang gagal di tengah."""
    _periksa(_kirim(sesi, "PATCH", f"{API}/files/{file_id}", params={"supportsAllDrives": "true", "fields": "id"},
                    json={"trashed": True}), "Membuang file")


def bagikan_tautan(sesi, file_id):
    """Buat file bisa dibuka (hanya baca) oleh siapa saja yang memegang tautannya, tanpa login Google, dan tidak bisa
    ditemukan lewat pencarian. Bisa gagal bila administrator Google Workspace melarang berbagi ke luar organisasi."""
    _periksa(_kirim(sesi, "POST", f"{API}/files/{file_id}/permissions",
                    params={"supportsAllDrives": "true", "fields": "id"},
                    json={"type": "anyone", "role": "reader", "allowFileDiscovery": False}), "Membuat tautan berbagi")


def cabut_tautan(sesi, file_id):
    """Cabut akses 'siapa saja yang memegang tautan'. Akses akun yang diberi izin langsung tidak berubah."""
    r = _kirim(sesi, "DELETE", f"{API}/files/{file_id}/permissions/anyoneWithLink", params={"supportsAllDrives": "true"})
    if r.status_code != 404:  # 404 = memang sudah tidak dibagikan
        _periksa(r, "Mencabut tautan berbagi")


def ubah_file(sesi, file_id, nama=None, folder_baru_id=None):
    """Ganti nama dan/atau pindahkan file ke folder lain (ID file tidak berubah, jadi tautan tetap berlaku)."""
    params = {"supportsAllDrives": "true", "fields": "id,name,parents"}
    if folder_baru_id:
        r = _periksa(_kirim(sesi, "GET", f"{API}/files/{file_id}",
                            params={"fields": "parents", "supportsAllDrives": "true"}), "Membaca lokasi file")
        lama = [p for p in r.json().get("parents", []) if p != folder_baru_id]
        params["addParents"] = folder_baru_id
        if lama:
            params["removeParents"] = ",".join(lama)
    badan = {"name": nama} if nama else {}
    _periksa(_kirim(sesi, "PATCH", f"{API}/files/{file_id}", params=params, json=badan), "Mengubah file")


def unduh_file(sesi, file_id):
    r = _periksa(_kirim(sesi, "GET", f"{API}/files/{file_id}",
                        params={"alt": "media", "supportsAllDrives": "true"}), "Mengambil file")
    return r.content


def daftar_anak(sesi, folder_id):
    """Semua isi (file dan subfolder, tidak termasuk tempat sampah) satu folder: [{id, name, mimeType, modifiedTime, size}]."""
    hasil, token = [], None
    while True:
        params = {"q": f"'{folder_id}' in parents and trashed = false",
                  "fields": "nextPageToken,files(id,name,mimeType,modifiedTime,size)", "pageSize": 200,
                  "supportsAllDrives": "true", "includeItemsFromAllDrives": "true", "corpora": "allDrives"}
        if token:
            params["pageToken"] = token
        j = _periksa(_kirim(sesi, "GET", f"{API}/files", params=params), "Membaca isi folder").json()
        hasil += j.get("files", [])
        token = j.get("nextPageToken")
        if not token:
            return hasil


def cari_berkas(sesi, folder_id, cocok, jalur="", kedalaman=3):
    """Telusuri folder beserta subfolder (maksimal `kedalaman` tingkat). Mengembalikan [(jalur_folder, file)] untuk file
    yang namanya lolos fungsi `cocok(nama)`, terurut menurut jalur folder lalu nama."""
    hasil = []
    for f in daftar_anak(sesi, folder_id):
        if f["mimeType"] == FOLDER:
            if kedalaman > 1:
                hasil += cari_berkas(sesi, f["id"], cocok, f"{jalur}/{f['name']}" if jalur else f["name"], kedalaman - 1)
        elif cocok(f["name"]):
            hasil.append((jalur or "(folder data)", f))
    return sorted(hasil, key=lambda x: (x[0].lower(), x[1]["name"].lower()))


def unduh_ke_berkas(sesi, file_id, tujuan, potong=8 * 1024 * 1024):
    """Unduh file besar langsung ke disk (tidak ditampung di memori). Mengembalikan jumlah byte."""
    r = _periksa(_kirim(sesi, "GET", f"{API}/files/{file_id}", params={"alt": "media", "supportsAllDrives": "true"},
                        stream=True), "Mengambil file")
    total = 0
    try:
        with open(tujuan, "wb") as f:
            for bagian in r.iter_content(potong):
                f.write(bagian)
                total += len(bagian)
    finally:
        r.close()
    return total
