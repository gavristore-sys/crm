"""Tes asap statis: berjalan tanpa Streamlit, Google Sheets, atau data.
Jalankan sebelum mengunggah perubahan:  python test_statis.py   (atau: python -m pytest test_statis.py -q)
Menangkap kesalahan seperti NameError saat sebuah fungsi dipindah ke menu lain, menu tanpa ikon, atau submenu tanpa halaman."""
import ast
import builtins
import pathlib
import re
import sys

_INI = pathlib.Path(__file__).resolve().parent
AKAR = _INI if (_INI / "app.py").exists() else _INI.parent   # boleh di akar repo atau di folder tests/


def _sumber(nama):
    return (AKAR / nama).read_text(encoding="utf-8")


def _pohon(nama):
    return ast.parse(_sumber(nama), filename=nama)


def _nilai_assign(nama_file, nama_var):
    for n in _pohon(nama_file).body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == nama_var for t in n.targets):
            return ast.literal_eval(n.value)
    raise AssertionError(f"{nama_var} tidak ditemukan di {nama_file}")


def test_semua_berkas_python_bisa_dikompilasi():
    for p in AKAR.glob("*.py"):
        compile(p.read_text(encoding="utf-8"), str(p), "exec")


def _nama_global(pohon):
    glob = set(dir(builtins))

    def kumpul(node):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                glob.add(n.name)
                continue
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                glob.add(n.id)
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    glob.add((a.asname or a.name).split(".")[0])
            if isinstance(n, ast.ExceptHandler) and n.name:
                glob.add(n.name)
            kumpul(n)

    kumpul(pohon)
    return glob


def test_fungsi_app_tidak_memakai_nama_yang_tidak_ada():
    """Nama yang dipakai di dalam fungsi harus berasal dari argumen, variabel lokal, atau global modul.
    (Kasus nyata: serumpun_df dulu dibuat di halaman Pelanggan, lalu fungsi dipindah ke Aktivitas.)"""
    pohon = _pohon("app.py")
    glob = _nama_global(pohon)
    masalah = []
    for f in [n for n in pohon.body if isinstance(n, ast.FunctionDef)]:
        lokal = set()
        for n in ast.walk(f):
            if isinstance(n, ast.arg):
                lokal.add(n.arg)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                lokal.add(n.id)
            if isinstance(n, ast.FunctionDef) and n is not f:
                lokal.add(n.name)
            if isinstance(n, ast.ExceptHandler) and n.name:
                lokal.add(n.name)
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    lokal.add((a.asname or a.name).split(".")[0])
        for n in ast.walk(f):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in lokal and n.id not in glob:
                masalah.append(f"{f.name} baris {n.lineno}: {n.id}")
    assert not masalah, "Nama tidak terdefinisi:\n" + "\n".join(masalah)


def _tersedia_selalu(pohon):
    """Nama yang pasti ada di setiap menu: dibuat di luar blok `if tabXXX is not None:` (hanya satu menu yang dijalankan per klik)."""
    ada = set(dir(builtins))

    def kumpul(node, dalam_menu):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                if not dalam_menu:
                    ada.add(n.name)
                continue
            masuk = dalam_menu or (isinstance(n, ast.If) and any(isinstance(x, ast.Name) and x.id.startswith("tab") for x in ast.walk(n.test)))
            if not masuk:
                if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                    ada.add(n.id)
                if isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a_ in n.names:
                        ada.add((a_.asname or a_.name).split(".")[0])
                if isinstance(n, ast.ExceptHandler) and n.name:
                    ada.add(n.name)
            kumpul(n, masuk)

    kumpul(pohon, False)
    return ada


def test_fungsi_tidak_bergantung_pada_variabel_milik_satu_menu():
    """Hanya blok menu yang dipilih yang berjalan. Fungsi yang memakai variabel buatan blok menu lain akan NameError
    (kasus nyata: serumpun_df dibuat di halaman Pelanggan tetapi dipakai bagian_interaksi yang dipanggil dari Aktivitas)."""
    pohon = _pohon("app.py")
    ada = _tersedia_selalu(pohon)
    semua = _nama_global(pohon)
    masalah = []
    for f in [n for n in pohon.body if isinstance(n, ast.FunctionDef)]:
        lokal = {n.arg for n in ast.walk(f) if isinstance(n, ast.arg)}
        lokal |= {n.id for n in ast.walk(f) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        lokal |= {n.name for n in ast.walk(f) if isinstance(n, ast.FunctionDef)}
        lokal |= {n.name for n in ast.walk(f) if isinstance(n, ast.ExceptHandler) and n.name}
        for n in ast.walk(f):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                lokal |= {(a_.asname or a_.name).split(".")[0] for a_ in n.names}
        for n in ast.walk(f):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in lokal and n.id in semua and n.id not in ada:
                masalah.append(f"{f.name} baris {n.lineno}: {n.id}")
    assert not masalah, "Fungsi memakai variabel yang hanya dibuat di dalam blok menu tertentu:\n" + "\n".join(masalah)


def test_setiap_menu_punya_ikon_dan_kode():
    kode = _nilai_assign("hakakses.py", "KODE_MENU")
    ikon = _nilai_assign("app.py", "IKON_MENU")
    assert len(set(kode)) == len(kode) and len(set(kode.values())) == len(kode.values())
    kurang = [m for m in kode.values() if m not in ikon]
    assert not kurang, f"Menu tanpa ikon di IKON_MENU: {kurang}"


def test_label_lama_menu_masih_terbaca():
    kode = _nilai_assign("hakakses.py", "KODE_MENU")
    lama = _nilai_assign("hakakses.py", "_LABEL_LAMA")
    assert all(k in kode for k in lama.values()), "Label lama menunjuk ke kode yang tidak ada"
    assert {"Tugas", "Surat Jalan", "Catat cepat"} <= set(lama)


def test_setiap_submenu_penjualan_punya_halaman():
    sub = _nilai_assign("app.py", "SUB_PP")
    sumber = _sumber("app.py")
    hilang = [n for n in sub if not re.search(r'tampil == "%s"' % re.escape(n), sumber)]
    # satu submenu boleh ditangani cabang terakhir (else); itu 'Impor'
    assert hilang in ([], ["Impor"]), f"Submenu tanpa halaman (tampil == ...): {hilang}"
    assert "Impor" in sub


def test_menu_aplikasi_cocok_dengan_blok_halaman():
    """Urutan MENU di hakakses dipakai untuk membongkar tab_*; jumlahnya harus sama dengan variabel yang dibongkar."""
    kode = _nilai_assign("hakakses.py", "KODE_MENU")
    cocok = re.search(r"^(tab\w*(?:, tab\w*)+) = \(_tab_menu\.get\(m\) for m in MENU_APLIKASI\)", _sumber("app.py"), re.M)
    assert cocok, "Baris pembongkaran tab_* tidak ditemukan"
    assert len(cocok.group(1).split(", ")) == len(kode)


def test_unit_bawaan_tetap_memakai_tab_dan_folder_lama():
    sys.path.insert(0, str(AKAR))
    from unit import kunci_folder_data, nama_tab
    assert nama_tab("SuratJalan", "JTC") == "SuratJalan"
    assert nama_tab("Kwitansi", "") == "Kwitansi"
    assert nama_tab("SuratJalan", "jti") == "SuratJalan_JTI"
    assert kunci_folder_data("JTC") == "drive_folder_data"
    assert kunci_folder_data("GBU") == "drive_folder_data_GBU"


if __name__ == "__main__":
    import traceback
    gagal = 0
    for nama, fn in sorted(globals().items()):
        if nama.startswith("test_") and callable(fn):
            try:
                fn()
                print("OK   ", nama)
            except Exception:
                gagal += 1
                print("GAGAL", nama)
                traceback.print_exc()
    sys.exit(1 if gagal else 0)
