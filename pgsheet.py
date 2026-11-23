"""pgsheet.py - adaptor PostgreSQL (Supabase) yang meniru antarmuka gspread.

Tujuan: kode CRM yang sekarang memakai gspread (sh.worksheet(...), ws.get_all_records(), ws.append_row(),
ws.update(...), ws.batch_update(...), dst.) bisa berjalan di atas PostgreSQL TANPA perubahan besar.
Cukup ganti objek `sh` (file Google Sheet) dengan `PgSheet(dsn)`.

Model data:
  * satu tab Sheet = satu tabel di schema `crm` (bukan `public`, agar tidak terbuka lewat API publik Supabase);
  * urutan baris = urutan kolom `_baris` (bigserial); "nomor baris Sheet" = posisi + 1 (baris 1 = header);
  * kolom bertipe `numeric` bila di Sheet isinya angka sungguhan, selain itu `text`;
  * sel kosong disimpan NULL dan dibaca kembali sebagai "".
Metadata: tabel `_tab` (judul tab -> nama tabel) dan `_kolom` (urutan, header asli, nama kolom, tipe).
"""
from __future__ import annotations

import contextlib
import re
import threading
import time
import unicodedata
from decimal import Decimal, InvalidOperation

import psycopg2
from psycopg2 import extras, pool, sql

try:  # supaya `except gspread.WorksheetNotFound` di kode lama tetap bekerja
    from gspread.exceptions import WorksheetNotFound
except Exception:  # pragma: no cover
    class WorksheetNotFound(Exception):
        pass

UNFORMATTED = "UNFORMATTED_VALUE"


def bersihkan_dsn(dsn) -> str:
    """Buang spasi/kutip/awalan 'DATABASE_URL=' yang sering ikut tersalin saat membuat secret."""
    d = str(dsn).strip().strip("\"'").strip()
    if d.upper().startswith("DATABASE_URL="):
        d = d.split("=", 1)[1].strip().strip("\"'").strip()
    return d


def diagnosa_dsn(dsn) -> str:
    """Ciri-ciri DSN tanpa membuka isinya (aman dicetak di log): hanya ya/tidak dan panjang."""
    d = str(dsn)
    yt = lambda b: "ya" if b else "TIDAK"
    return (f"panjang={len(d)}; diawali postgresql:// atau postgres://={yt(d.strip().lower().startswith(('postgresql://', 'postgres://')))}; "
            f"ada '@'={yt('@' in d)}; ada 'supabase.com'={yt('supabase.com' in d)}; ada ':5432'={yt(':5432' in d)}; "
            f"ada 'sslmode'={yt('sslmode' in d)}; ada spasi/baris baru={yt(any(c.isspace() for c in d.strip()))}; "
            f"ada kutip={yt(chr(34) in d or chr(39) in d)}; masih ada placeholder [YOUR-PASSWORD]/SANDI="
            f"{yt('[YOUR-PASSWORD]' in d or 'SANDI' in d or 'YOUR-PASSWORD' in d)}")


def _slug(teks: str, cadangan: str = "kolom") -> str:
    s = unicodedata.normalize("NFKD", str(teks)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9_]+", "_", s).strip("_")
    if not s:
        s = cadangan
    if s[0].isdigit():
        s = "k_" + s
    return s[:55]


def _huruf_ke_angka(h: str) -> int:
    n = 0
    for c in h.upper():
        n = n * 26 + (ord(c) - 64)
    return n


def _parse_a1(rng: str) -> tuple[int, int]:
    """'C5' / 'C5:F5' / 'Sheet!C5' -> (baris, kolom) sel kiri-atas, 1-based."""
    rng = str(rng).split("!")[-1].split(":")[0].replace("$", "")
    m = re.fullmatch(r"([A-Za-z]+)(\d*)", rng)
    if not m:
        raise ValueError(f"rentang tidak dikenal: {rng}")
    return (int(m.group(2)) if m.group(2) else 1), _huruf_ke_angka(m.group(1))


def _num_ke_str(v) -> str:
    if isinstance(v, Decimal):
        d = v
    else:
        d = Decimal(repr(v)) if isinstance(v, float) else Decimal(v)
    s = format(d.normalize(), "f") if d == d.to_integral_value() else format(d.normalize(), "f")
    return s


def _numericise(v):
    """Seperti gspread.numericise: teks angka -> int/float, lainnya tetap."""
    if isinstance(v, str):
        s = v.strip()
        if s == "":
            return v
        try:
            return int(s)
        except ValueError:
            try:
                return float(s)
            except ValueError:
                return v
    return v


class Cell:
    def __init__(self, row, col, value):
        self.row, self.col, self.value = row, col, value

    def __repr__(self):
        return f"<Cell R{self.row}C{self.col} {self.value!r}>"


class _Stat(threading.local):
    """Hitung transaksi dan waktu database per thread (satu thread = satu sesi Streamlit); untuk diagnosa kecepatan."""
    n = 0
    detik = 0.0


STAT = _Stat()
_TTL_META = 120  # detik; batas atas basi bila skema diubah proses lain
_CACHE: dict = {}
_KUNCI = threading.Lock()


class PgSheet:
    """Pengganti objek Spreadsheet gspread."""

    title = "CRM (PostgreSQL)"

    def __init__(self, dsn: str, schema: str = "crm", minconn: int = 1, maxconn: int = 5):
        dsn = bersihkan_dsn(dsn)
        self.dsn, self.schema = dsn, schema
        try:
            self._pool = pool.ThreadedConnectionPool(minconn, maxconn, dsn)
        except psycopg2.ProgrammingError as e:   # format DSN salah (pesan asli bisa memuat sandi, jadi tidak dicetak)
            raise ValueError("DATABASE_URL tidak valid. Seharusnya berbentuk "
                             "postgresql://postgres.<ref>:<sandi>@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require. "
                             "Ciri nilai yang tersimpan: " + diagnosa_dsn(dsn)) from None
        self._siap = False
        self._kotor = False
        self._ck = (self.dsn, self.schema)
        with self._tx() as cur:
            self._pastikan_skema(cur)

    # ---------- infrastruktur ----------
    @contextlib.contextmanager
    def _tx(self):
        t0 = time.perf_counter()
        try:
            with self._tx_asli() as cur:
                yield cur
        finally:
            STAT.n += 1
            STAT.detik += time.perf_counter() - t0

    @contextlib.contextmanager
    def _tx_asli(self):
        for percobaan in (1, 2):
            conn = self._pool.getconn()
            try:
                if conn.closed:
                    raise psycopg2.InterfaceError("koneksi tertutup")
                cur = conn.cursor()
                try:
                    yield cur
                    conn.commit()
                    if self._kotor:
                        self._kotor = False
                        self._buang_cache()
                except (psycopg2.OperationalError, psycopg2.InterfaceError):
                    self._pool.putconn(conn, close=True)
                    conn = None
                    if percobaan == 2:
                        raise
                    continue
                except Exception:
                    conn.rollback()
                    if self._kotor:
                        self._kotor = False
                        self._buang_cache()
                    raise
                return
            finally:
                if conn is not None:
                    self._pool.putconn(conn)

    # ---------- cache metadata (tab & kolom) di memori ----------
    def _cache(self):
        with _KUNCI:
            return _CACHE.setdefault(self._ck, {"tab": {}, "kol": {}})

    def _buang_cache(self):
        with _KUNCI:
            _CACHE.pop(self._ck, None)

    def _ambil(self, jenis, kunci):
        c = self._cache()[jenis].get(kunci)
        if c and time.time() - c[0] < _TTL_META:
            return c[1]
        return None

    def _simpan(self, jenis, kunci, nilai):
        self._cache()[jenis][kunci] = (time.time(), nilai)

    def _t(self, nama):  # identifier ber-schema
        return sql.Identifier(self.schema, nama)

    def _pastikan_skema(self, cur):
        cur.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema)))
        cur.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (tabel text PRIMARY KEY, judul text UNIQUE NOT NULL)").format(self._t("_tab")))
        cur.execute(sql.SQL("""CREATE TABLE IF NOT EXISTS {} (tabel text NOT NULL, urut int NOT NULL, header text NOT NULL,
                               kolom text NOT NULL, tipe text NOT NULL DEFAULT 'text', PRIMARY KEY (tabel, urut))""").format(self._t("_kolom")))

    # ---------- antarmuka Spreadsheet ----------
    def worksheet(self, judul: str) -> "PgWorksheet":
        t = self._ambil("tab", judul)
        if t:
            return PgWorksheet(self, t, judul)
        with self._tx() as cur:
            cur.execute(sql.SQL("SELECT tabel FROM {} WHERE judul = %s").format(self._t("_tab")), (judul,))
            r = cur.fetchone()
        if not r:
            raise WorksheetNotFound(judul)
        self._simpan("tab", judul, r[0])
        return PgWorksheet(self, r[0], judul)

    def worksheets(self):
        with self._tx() as cur:
            cur.execute(sql.SQL("SELECT tabel, judul FROM {} ORDER BY judul").format(self._t("_tab")))
            return [PgWorksheet(self, t, j) for t, j in cur.fetchall()]

    def add_worksheet(self, title: str, rows=1000, cols=26, **_):
        with self._tx() as cur:
            cur.execute(sql.SQL("SELECT 1 FROM {} WHERE judul = %s").format(self._t("_tab")), (title,))
            if cur.fetchone():
                raise ValueError(f"tab sudah ada: {title}")
            dasar, tabel, n = _slug(title, "tab"), None, 1
            while True:
                tabel = dasar if n == 1 else f"{dasar}_{n}"
                cur.execute(sql.SQL("SELECT 1 FROM {} WHERE tabel = %s").format(self._t("_tab")), (tabel,))
                if not cur.fetchone():
                    break
                n += 1
            self._kotor = True
            cur.execute(sql.SQL("CREATE TABLE {} (_baris bigserial PRIMARY KEY)").format(self._t(tabel)))
            cur.execute(sql.SQL("INSERT INTO {} (tabel, judul) VALUES (%s, %s)").format(self._t("_tab")), (tabel, title))
        return PgWorksheet(self, tabel, title)

    # ---------- khusus migrasi ----------
    def hapus_tab(self, judul: str):
        with self._tx() as cur:
            cur.execute(sql.SQL("SELECT tabel FROM {} WHERE judul = %s").format(self._t("_tab")), (judul,))
            r = cur.fetchone()
            if r:
                self._kotor = True
                cur.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(self._t(r[0])))
                cur.execute(sql.SQL("DELETE FROM {} WHERE tabel = %s").format(self._t("_kolom")), (r[0],))
                cur.execute(sql.SQL("DELETE FROM {} WHERE tabel = %s").format(self._t("_tab")), (r[0],))

    def impor_tab(self, judul: str, header: list[str], tipe: list[str], baris: list[list], ulang: bool = False):
        """Buat tab + isi sekaligus (dipakai skrip migrasi). `baris` berisi nilai Python (str/angka/None)."""
        if ulang:
            self.hapus_tab(judul)
        ws = self.add_worksheet(judul)
        with self._tx() as cur:
            ws._set_kolom(cur, header, tipe)
            kols = ws._kolom(cur)
            if baris:
                tpl = sql.SQL("INSERT INTO {} ({}) VALUES %s").format(
                    self._t(ws.tabel), sql.SQL(", ").join(sql.Identifier(k[1]) for k in kols))
                data = [tuple(ws._masuk(v, k[2]) if v not in ("", None) else None
                              for v, k in zip(list(r) + [None] * (len(kols) - len(r)), kols)) for r in baris]
                extras.execute_values(cur, tpl.as_string(cur), data, page_size=500)
        return ws


class PgWorksheet:
    """Pengganti objek Worksheet gspread (subset yang dipakai CRM)."""

    def __init__(self, sheet: PgSheet, tabel: str, judul: str):
        self.sh, self.tabel, self.title = sheet, tabel, judul

    # ---------- util ----------
    def _kolom(self, cur):
        cur.execute(sql.SQL("SELECT header, kolom, tipe FROM {} WHERE tabel = %s ORDER BY urut").format(self.sh._t("_kolom")), (self.tabel,))
        return cur.fetchall()

    def _set_kolom(self, cur, header, tipe=None):
        """Awal: definisikan semua kolom (tabel masih tanpa kolom). Satu ALTER dan satu INSERT metadata."""
        self.sh._kotor = True
        tipe = tipe or ["text"] * len(header)
        pakai, rows, add = {"_baris"}, [], []
        for i, (h, tp) in enumerate(zip(header, tipe), start=1):
            nama = _slug(h, f"kolom_{i}")
            while nama in pakai:
                nama += "_"
            pakai.add(nama)
            tp = "numeric" if tp == "numeric" else "text"
            add.append(sql.SQL("ADD COLUMN {} {}").format(sql.Identifier(nama), sql.SQL(tp)))
            rows.append((self.tabel, i, str(h), nama, tp))
        if add:
            cur.execute(sql.SQL("ALTER TABLE {} {}").format(self.sh._t(self.tabel), sql.SQL(", ").join(add)))
            extras.execute_values(cur, sql.SQL("INSERT INTO {} (tabel, urut, header, kolom, tipe) VALUES %s").format(
                self.sh._t("_kolom")).as_string(cur), rows)

    def _tambah_kolom(self, cur, sampai: int, kols):
        """Pastikan ada minimal `sampai` kolom."""
        self.sh._kotor = True
        pakai = {k[1] for k in kols} | {"_baris"}
        for i in range(len(kols) + 1, sampai + 1):
            nama = f"kolom_{i}"
            while nama in pakai:
                nama += "_"
            pakai.add(nama)
            cur.execute(sql.SQL("ALTER TABLE {} ADD COLUMN {} text").format(self.sh._t(self.tabel), sql.Identifier(nama)))
            cur.execute(sql.SQL("INSERT INTO {} (tabel, urut, header, kolom, tipe) VALUES (%s,%s,%s,%s,'text')").format(self.sh._t("_kolom")),
                        (self.tabel, i, "", nama))
            kols = kols + [("", nama, "text")]
        return kols

    def _jadikan_teks(self, cur, kolom):
        self.sh._kotor = True
        cur.execute(sql.SQL("ALTER TABLE {t} ALTER COLUMN {c} TYPE text USING trim_scale({c})::text").format(
            t=self.sh._t(self.tabel), c=sql.Identifier(kolom)))
        cur.execute(sql.SQL("UPDATE {} SET tipe='text' WHERE tabel=%s AND kolom=%s").format(self.sh._t("_kolom")), (self.tabel, kolom))

    def _selaraskan(self, cur, kols, pasangan):
        """pasangan: [(indeks_kolom, [nilai...])]. Kolom text yang hanya menerima angka sungguhan (int/float) dijadikan
        numeric bila kolom itu masih kosong ATAU seluruh isinya teks angka (seperti sel yang ditulis ulang sebagai angka
        di Google Sheet). Kolom yang berisi teks bukan angka tidak diubah."""
        for i, nilai in pasangan:
            isi = [v for v in nilai if v not in (None, "")]
            if not isi or kols[i][2] != "text":
                continue
            if all(isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) for v in isi):
                t, c = self.sh._t(self.tabel), sql.Identifier(kols[i][1])
                cur.execute(sql.SQL("SELECT NOT EXISTS (SELECT 1 FROM {t} WHERE {c} IS NOT NULL AND {c} !~ %s)").format(t=t, c=c),
                            (r"^\s*-?[0-9]+(\.[0-9]+)?\s*$",))
                if cur.fetchone()[0]:
                    self.sh._kotor = True
                    cur.execute(sql.SQL("ALTER TABLE {t} ALTER COLUMN {c} TYPE numeric USING NULLIF(trim({c}), '')::numeric").format(t=t, c=c))
                    cur.execute(sql.SQL("UPDATE {} SET tipe='numeric' WHERE tabel=%s AND kolom=%s").format(self.sh._t("_kolom")),
                                (self.tabel, kols[i][1]))
                    kols[i] = (kols[i][0], kols[i][1], "numeric")
        return kols

    @staticmethod
    def _masuk(v, tipe):
        """Nilai Python -> nilai kolom. Lempar ValueError bila bukan angka untuk kolom numeric."""
        if v is None or v == "":
            return None
        if tipe == "numeric":
            if isinstance(v, bool):
                raise ValueError("bool")
            if isinstance(v, (int, float, Decimal)):
                return v
            try:
                return Decimal(str(v).strip())
            except InvalidOperation:
                raise ValueError(str(v))
        if isinstance(v, bool):
            return "TRUE" if v else "FALSE"
        if isinstance(v, (int, float, Decimal)):
            return _num_ke_str(v)
        if hasattr(v, "isoformat"):
            return v.isoformat()
        return str(v)

    @staticmethod
    def _keluar(v, mentah: bool):
        if v is None:
            return ""
        if isinstance(v, Decimal):
            n = int(v) if v == v.to_integral_value() else float(v)
            return n if mentah else _num_ke_str(v)
        return v

    def _semua(self, cur, mentah=False):
        kols = self.sh._ambil("kol", self.tabel)
        if kols is None:
            kols = self._kolom(cur)
            self.sh._simpan("kol", self.tabel, kols)
        if not kols:
            return kols, []
        cur.execute(sql.SQL("SELECT {} FROM {} ORDER BY _baris").format(
            sql.SQL(", ").join(sql.Identifier(k[1]) for k in kols), self.sh._t(self.tabel)))
        return kols, [[self._keluar(v, mentah) for v in r] for r in cur.fetchall()]

    @staticmethod
    def _mentah(value_render_option):
        return str(value_render_option or "").upper() == UNFORMATTED

    @staticmethod
    def _potong(baris):
        b = list(baris)
        while b and b[-1] == "":
            b.pop()
        return b

    # ---------- membaca ----------
    def get_all_values(self, value_render_option=None, **_):
        try:
            with self.sh._tx() as cur:
                kols, rows = self._semua(cur, self._mentah(value_render_option))
        except (psycopg2.errors.UndefinedColumn, psycopg2.errors.UndefinedTable):
            self.sh._buang_cache()   # skema diubah proses lain -> muat ulang
            with self.sh._tx() as cur:
                kols, rows = self._semua(cur, self._mentah(value_render_option))
        if not kols:
            return []
        return [[k[0] for k in kols]] + rows

    def get_all_records(self, head=1, expected_headers=None, value_render_option=None, default_blank="",
                        numericise_ignore=None, **_):
        v = self.get_all_values(value_render_option)
        if not v:
            return []
        header = v[0]
        ign = numericise_ignore or []
        out = []
        for r in v[1:]:
            d = {}
            for i, h in enumerate(header):
                x = r[i] if i < len(r) else ""
                if x == "":
                    x = default_blank
                elif "all" not in ign and (i + 1) not in ign:
                    x = _numericise(x)
                d[h] = x
            out.append(d)
        return out

    def _header(self):
        kols = self.sh._ambil("kol", self.tabel)
        if kols is None:
            with self.sh._tx() as cur:
                kols = self._kolom(cur)
            self.sh._simpan("kol", self.tabel, kols)
        return [k[0] for k in kols]

    def row_values(self, row, value_render_option=None, **_):
        if row == 1:   # jalur cepat: hanya header (dipakai pastikan_kolom di setiap akses tab), tanpa membaca isi tabel
            return self._potong(self._header())
        v = self.get_all_values(value_render_option)
        return self._potong(v[row - 1]) if 0 < row <= len(v) else []

    def col_values(self, col, value_render_option=None, **_):
        v = self.get_all_values(value_render_option)
        return self._potong([(r[col - 1] if col - 1 < len(r) else "") for r in v])

    def cell(self, row, col, value_render_option=None, **_):
        v = self.get_all_values(value_render_option)
        x = v[row - 1][col - 1] if 0 < row <= len(v) and 0 < col <= len(v[row - 1]) else ""
        return Cell(row, col, x)

    def find(self, query, in_row=None, in_column=None, case_sensitive=True, **_):
        v = self.get_all_values()
        q = str(query) if case_sensitive else str(query).lower()
        for i, r in enumerate(v, start=1):
            if in_row and i != in_row:
                continue
            for j, x in enumerate(r, start=1):
                if in_column and j != in_column:
                    continue
                s = str(x) if case_sensitive else str(x).lower()
                if s == q:
                    return Cell(i, j, x)
        return None

    @property
    def id(self):
        return self.tabel

    @property
    def row_count(self):
        return len(self.get_all_values()) + 1000

    @property
    def col_count(self):
        return 1000  # kolom dibuat otomatis bila perlu

    # ---------- menulis ----------
    def _tulis_baris(self, cur, kols, baris_list):
        """Sisipkan baris-baris baru; kolom numeric yang menerima teks otomatis dijadikan text."""
        lebar = max((len(b) for b in baris_list), default=0)
        if lebar > len(kols):
            kols = self._tambah_kolom(cur, lebar, kols)
        kols = self._selaraskan(cur, list(kols), [(i, [b[i] for b in baris_list if i < len(b)]) for i in range(len(kols))])
        for _ in range(3):
            try:
                data = [tuple(self._masuk(b[i] if i < len(b) else None, kols[i][2]) for i in range(len(kols))) for b in baris_list]
                break
            except ValueError:
                # cari kolom numeric yang bermasalah dan jadikan text
                for i, k in enumerate(kols):
                    if k[2] == "numeric":
                        try:
                            [self._masuk(b[i] if i < len(b) else None, "numeric") for b in baris_list]
                        except ValueError:
                            self._jadikan_teks(cur, k[1])
                            kols = [(a, b, "text") if b == k[1] else (a, b, c) for a, b, c in kols]
        tpl = sql.SQL("INSERT INTO {} ({}) VALUES %s").format(self.sh._t(self.tabel), sql.SQL(", ").join(sql.Identifier(k[1]) for k in kols))
        extras.execute_values(cur, tpl.as_string(cur), data, page_size=500)

    def append_row(self, values, value_input_option=None, insert_data_option=None, table_range=None, **_):
        self.append_rows([values])
        return {}

    def append_rows(self, values, value_input_option=None, insert_data_option=None, table_range=None, **_):
        with self.sh._tx() as cur:
            kols = self._kolom(cur)
            if not kols:  # tab tanpa header: baris pertama = header
                self._set_kolom(cur, [str(x) for x in values[0]])
                values = values[1:]
                kols = self._kolom(cur)
            if values:
                self._tulis_baris(cur, kols, [list(b) for b in values])
        return {}

    def ganti_isi(self, values):
        """Hapus semua baris data (header tetap) lalu isi `values` dalam SATU transaksi (lebih cepat dari delete_rows + append_rows)."""
        with self.sh._tx() as cur:
            kols = self._kolom(cur)
            if not kols:
                if not values:
                    return {}
                self._set_kolom(cur, [str(x) for x in values[0]])
                values = values[1:]
                kols = self._kolom(cur)
            else:
                cur.execute(sql.SQL("DELETE FROM {}").format(self.sh._t(self.tabel)))
            if values:
                self._tulis_baris(cur, kols, [list(b) for b in values])
        return {}

    def _id_baris(self, cur):
        cur.execute(sql.SQL("SELECT _baris FROM {} ORDER BY _baris").format(self.sh._t(self.tabel)))
        return [r[0] for r in cur.fetchall()]

    def update(self, values=None, range_name=None, raw=True, value_input_option=None, **_):
        if isinstance(values, str) and not isinstance(range_name, str):  # gaya lama: update("A1", [[...]])
            values, range_name = range_name, values
        if values is not None and values and not isinstance(values[0], (list, tuple)):
            values = [values]
        r0, c0 = _parse_a1(range_name or "A1")
        with self.sh._tx() as cur:
            self._tulis_triples(cur, self._triples(r0, c0, values or []))
        return {}

    @staticmethod
    def _triples(r0, c0, nilai):
        return [(r0 + i, c0 + j, v) for i, baris in enumerate(nilai) for j, v in enumerate(baris)]

    def _tulis_triples(self, cur, triples):
        """Tulis sekumpulan sel (baris, kolom, nilai); satu UPDATE per baris data (cepat untuk impor besar)."""
        if not triples:
            return
        kols = self._kolom(cur)
        maks_c = max(c for _, c, _ in triples)
        if maks_c > len(kols):
            if not kols and min(r for r, _, _ in triples) > 1:
                raise ValueError("tab belum punya header")
            kols = self._tambah_kolom(cur, maks_c, kols)
        # 1) header (baris 1)
        if any(t[0] == 1 for t in triples):
            self.sh._kotor = True
        for r, c, h in [t for t in triples if t[0] == 1]:
            k = kols[c - 1]
            h = "" if h is None else str(h)
            nama = k[1]
            if h.strip() and re.fullmatch(r"kolom_\d+_*", nama):  # kolom penampung -> beri nama sesuai header
                baru = _slug(h, nama)
                pakai = {x[1] for x in kols} | {"_baris"}
                while baru in pakai:
                    baru += "_"
                cur.execute(sql.SQL("ALTER TABLE {} RENAME COLUMN {} TO {}").format(
                    self.sh._t(self.tabel), sql.Identifier(nama), sql.Identifier(baru)))
                cur.execute(sql.SQL("UPDATE {} SET kolom=%s WHERE tabel=%s AND kolom=%s").format(self.sh._t("_kolom")),
                            (baru, self.tabel, nama))
                nama = baru
            cur.execute(sql.SQL("UPDATE {} SET header=%s WHERE tabel=%s AND kolom=%s").format(self.sh._t("_kolom")),
                        (h, self.tabel, nama))
            kols = self._kolom(cur)
        data = [t for t in triples if t[0] > 1]
        if not data:
            return
        # 2) selaraskan tipe kolom per kolom
        per_kolom = {}
        for r, c, v in data:
            per_kolom.setdefault(c - 1, []).append(v)
        kols = self._selaraskan(cur, list(kols), list(per_kolom.items()))
        for i, nilai in per_kolom.items():
            if kols[i][2] == "numeric":
                try:
                    [self._masuk(v, "numeric") for v in nilai]
                except ValueError:
                    self._jadikan_teks(cur, kols[i][1])
                    kols[i] = (kols[i][0], kols[i][1], "text")
        # 3) pastikan barisnya ada, lalu satu UPDATE per baris
        ids = self._id_baris(cur)
        maks_r = max(r for r, _, _ in data)
        while len(ids) < maks_r - 1:  # Sheet punya baris kosong; buat bila dituju
            cur.execute(sql.SQL("INSERT INTO {} DEFAULT VALUES RETURNING _baris").format(self.sh._t(self.tabel)))
            ids.append(cur.fetchone()[0])
        per_baris = {}
        for r, c, v in data:
            per_baris.setdefault(r, {})[c - 1] = self._masuk(v, kols[c - 1][2])
        for r, sel in per_baris.items():
            idx = sorted(sel)
            cur.execute(sql.SQL("UPDATE {} SET {} WHERE _baris = %s").format(
                self.sh._t(self.tabel),
                sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(kols[i][1])) for i in idx)),
                tuple(sel[i] for i in idx) + (ids[r - 2],))

    def update_cell(self, row, col, value, **_):
        with self.sh._tx() as cur:
            self._tulis_triples(cur, [(row, col, value)])
        return {}

    def update_cells(self, cell_list, value_input_option=None, **_):
        with self.sh._tx() as cur:
            self._tulis_triples(cur, [(c.row, c.col, c.value) for c in cell_list])

    def batch_update(self, data, value_input_option=None, raw=True, **_):
        triples = []
        for d in data:
            r0, c0 = _parse_a1(d["range"])
            vals = d["values"]
            if vals and not isinstance(vals[0], (list, tuple)):
                vals = [vals]
            triples += self._triples(r0, c0, vals)
        with self.sh._tx() as cur:
            self._tulis_triples(cur, triples)
        return {}

    def delete_rows(self, start_index, end_index=None):
        end_index = end_index or start_index
        with self.sh._tx() as cur:
            ids = self._id_baris(cur)
            hapus = [ids[i - 2] for i in range(max(start_index, 2), end_index + 1) if 0 <= i - 2 < len(ids)]
            if hapus:
                cur.execute(sql.SQL("DELETE FROM {} WHERE _baris = ANY(%s)").format(self.sh._t(self.tabel)), (hapus,))

    delete_row = delete_rows

    def clear(self):
        with self.sh._tx() as cur:
            self.sh._kotor = True
            for h, k, t in self._kolom(cur):
                cur.execute(sql.SQL("ALTER TABLE {} DROP COLUMN {}").format(self.sh._t(self.tabel), sql.Identifier(k)))
            cur.execute(sql.SQL("DELETE FROM {} WHERE tabel=%s").format(self.sh._t("_kolom")), (self.tabel,))
            cur.execute(sql.SQL("TRUNCATE {}").format(self.sh._t(self.tabel)))

    # tidak perlu pada Postgres
    def add_cols(self, n=0): return None
    def add_rows(self, n=0): return None
    def resize(self, rows=None, cols=None): return None
    def freeze(self, *a, **k): return None
    def format(self, *a, **k): return None


class PgWorksheetUnit(PgWorksheet):
    """Pandangan SATU unit + produk atas tabel gabungan (satu tabel per jenis data untuk semua unit, dengan kolom 'unit' dan 'produk').
    Antarmukanya sama dengan PgWorksheet: baris yang terlihat, nomor baris, ganti_isi, hapus, dan tulis hanya menyentuh milik unit+produk ini.
    Baris lama yang kolom unit/produknya masih kosong dianggap milik JTC / CURAH (data sebelum penggabungan)."""
    BAWAAN = {"unit": "JTC", "produk": "CURAH"}

    def __init__(self, sheet, tabel, judul, unit, produk):
        super().__init__(sheet, tabel, judul)
        self.unit, self.produk = str(unit).strip().upper(), str(produk).strip().upper()

    def _nilai_pandang(self):
        return {"unit": self.unit, "produk": self.produk}

    def _kondisi(self, kols):
        """(potongan SQL WHERE, parameter) untuk unit+produk ini; kosong bila tabel belum punya kolom unit/produk."""
        nama = {k[0]: k[1] for k in kols}
        bagian, par = [], []
        for h, v in self._nilai_pandang().items():
            if h in nama:
                bagian.append(sql.SQL("COALESCE(NULLIF(btrim({}), ''), %s) = %s").format(sql.Identifier(nama[h])))
                par += [self.BAWAAN[h], v]
        return (sql.SQL(" AND ").join(bagian) if bagian else sql.SQL("TRUE")), par

    def _semua(self, cur, mentah=False):
        kols = self.sh._ambil("kol", self.tabel)
        if kols is None:
            kols = self._kolom(cur)
            self.sh._simpan("kol", self.tabel, kols)
        if not kols:
            return kols, []
        kond, par = self._kondisi(kols)
        cur.execute(sql.SQL("SELECT {} FROM {} WHERE {} ORDER BY _baris").format(
            sql.SQL(", ").join(sql.Identifier(k[1]) for k in kols), self.sh._t(self.tabel), kond), par)
        return kols, [[self._keluar(v, mentah) for v in r] for r in cur.fetchall()]

    def _id_baris(self, cur):
        kond, par = self._kondisi(self._kolom(cur))
        cur.execute(sql.SQL("SELECT _baris FROM {} WHERE {} ORDER BY _baris").format(self.sh._t(self.tabel), kond), par)
        return [r[0] for r in cur.fetchall()]

    def _tulis_baris(self, cur, kols, baris_list):
        """Baris baru selalu diberi unit dan produk pandangan ini."""
        idx = {k[0]: i for i, k in enumerate(kols)}
        hasil = []
        for b in baris_list:
            b = list(b)
            for h, v in self._nilai_pandang().items():
                if h in idx:
                    b += [None] * (idx[h] + 1 - len(b))
                    b[idx[h]] = v
            hasil.append(b)
        super()._tulis_baris(cur, kols, hasil)

    def ganti_isi(self, values):
        """Hapus semua baris data MILIK unit+produk ini (header dan unit lain tetap) lalu isi `values`, dalam satu transaksi."""
        with self.sh._tx() as cur:
            kols = self._kolom(cur)
            if not kols:
                if not values:
                    return {}
                self._set_kolom(cur, [str(x) for x in values[0]])
                values = values[1:]
                kols = self._kolom(cur)
            else:
                kond, par = self._kondisi(kols)
                cur.execute(sql.SQL("DELETE FROM {} WHERE {}").format(self.sh._t(self.tabel), kond), par)
            if values:
                self._tulis_baris(cur, kols, [list(b) for b in values])
        return {}

    def pastikan_indeks(self):
        """Indeks komposit (unit, produk, _baris) dengan ekspresi yang sama persis dengan filter pandangan: kolom persamaan dulu,
        _baris terakhir untuk ORDER BY (praktik Postgres: composite index). Aman diulang; True bila terpasang."""
        with self.sh._tx() as cur:
            cur.execute("SET LOCAL lock_timeout = '15s'")   # jangan menggantung bila ada transaksi lain yang memegang kunci
            nama = {k[0]: k[1] for k in self._kolom(cur)}
            if "unit" not in nama or "produk" not in nama:
                return False
            ekspr = [sql.SQL("COALESCE(NULLIF(btrim({}), ''), {})").format(sql.Identifier(nama[h]), sql.Literal(self.BAWAAN[h])) for h in ("unit", "produk")]
            cur.execute(sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} ({}, {}, _baris)").format(
                sql.Identifier("idx_" + self.tabel + "_unit_produk"), self.sh._t(self.tabel), ekspr[0], ekspr[1]))
        return True

    def clear(self):
        raise RuntimeError("clear() tidak dipakai pada tabel gabungan (akan menghapus data unit lain); pakai ganti_isi")
