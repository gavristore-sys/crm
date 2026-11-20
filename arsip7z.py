"""Pembaca 7z minimal (LZMA/LZMA2, tanpa enkripsi), hanya pustaka standar. Dipakai bila program 7z maupun py7zr tidak ada.
Seluruh isi arsip dibuka di memori (arsip 7z di sini berukuran puluhan MB; yang lebih besar sebaiknya dibuka dengan 7-Zip)."""
import os
import io, lzma, struct, zlib


class _R:
    def __init__(s, b): s.b, s.i = b, 0
    def byte(s): v = s.b[s.i]; s.i += 1; return v
    def raw(s, n): v = s.b[s.i:s.i + n]; s.i += n; return v
    def num(s):
        f = s.byte(); m = 0x80; v = 0
        for i in range(8):
            if f & m == 0:
                return v | ((f & (m - 1)) << (8 * i))
            v |= s.byte() << (8 * i); m >>= 1
        return v


def _filtri(coders):
    fl = []
    for cid, props in coders:
        if cid == b"\x21":
            fl.append({"id": lzma.FILTER_LZMA2, "dict_size": _dict2(props[0])})
        elif cid == b"\x03\x01\x01":
            b0 = props[0]; lc = b0 % 9; r = b0 // 9
            fl.append({"id": lzma.FILTER_LZMA1, "lc": lc, "lp": r % 5, "pb": r // 5, "dict_size": struct.unpack("<I", props[1:5])[0]})
        elif cid == b"\x00":
            pass
        else:
            raise NotImplementedError(f"coder {cid.hex()}")
    return fl


def _dict2(b):
    return 0xFFFFFFFF if b == 40 else (2 | (b & 1)) << (b // 2 + 11)


def _decode(data, coders, usize):
    fl = _filtri(coders)
    if not fl:
        return data[:usize]
    d = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=fl)
    out = d.decompress(data, max_length=usize)
    return out


def _folder(r):
    n = r.num(); coders = []; nin = nout = 0; props_list = []
    for _ in range(n):
        f = r.byte(); idl = f & 0xF; cid = r.raw(idl)
        ni, no = (r.num(), r.num()) if f & 0x10 else (1, 1)
        pr = r.raw(r.num()) if f & 0x20 else b""
        coders.append((cid, pr)); nin += ni; nout += no
    for _ in range(nout - 1):
        r.num(); r.num()
    npk = nin - (nout - 1)
    if npk > 1:
        for _ in range(npk): r.num()
    return coders


def _streams(r):
    packpos, sizes, folders, unpack, subs = 0, [], [], [], None
    while True:
        t = r.byte()
        if t == 0: break
        if t == 6:
            packpos = r.num(); n = r.num()
            while True:
                u = r.byte()
                if u == 0: break
                if u == 9: sizes = [r.num() for _ in range(n)]
                elif u == 10:
                    d = r.byte(); cnt = n - 0
                    if d == 0: [r.num() for _ in range(0)]
                    r.raw(4 * n if d else 0)
        elif t == 7:
            r.byte(); nf = r.num(); r.byte()
            folders = [_folder(r) for _ in range(nf)]
            r.byte()
            unpack = [r.num() for _ in range(nf)]
            while True:
                u = r.byte()
                if u == 0: break
                if u == 10:
                    d = r.byte(); k = nf
                    if d == 0:
                        alld = r.raw((k + 7) // 8)
                        k = sum(bin(x).count("1") for x in alld)
                    r.raw(4 * k)
        elif t == 8:
            nsub = [1] * len(folders); sz = None
            while True:
                u = r.byte()
                if u == 0: break
                if u == 13: nsub = [r.num() for _ in folders]
                elif u == 9:
                    sz = []
                    for fi, c in enumerate(nsub):
                        if c == 0: continue
                        tot = 0
                        for _ in range(c - 1):
                            v = r.num(); sz.append(v); tot += v
                        sz.append(unpack[fi] - tot)
                elif u == 10:
                    d = r.byte()
                    ncrc = sum(c for c in nsub if c)  # perkiraan: lewati
                    # lewati CRC (4 byte tiap berkas tanpa CRC folder)
                    need = sum(c for fi, c in enumerate(nsub) if not (c == 1))
                    if d == 0: r.raw((need + 7) // 8)
                    r.raw(4 * need)
            subs = (nsub, sz)
    return packpos, sizes, folders, unpack, subs


def _header(buf):
    r = _R(buf); t = r.byte()
    streams = None; files = []
    while t != 0:
        if t == 4:
            streams = _streams(r)
        elif t == 5:
            n = r.num(); names = []; empty = None
            while True:
                p = r.byte()
                if p == 0: break
                sz = r.num(); body = r.raw(sz)
                if p == 17:
                    names = body[1:].decode("utf-16-le").split("\x00")[:n]
                elif p == 14:
                    empty = body
            files = (names, empty, n)
        elif t == 2:
            r.raw(r.num())
        t = r.byte()
    return streams, files


def baca(path):
    """-> {nama: bytes} semua berkas di arsip 7z."""
    with open(path, "rb") as f:
        raw = f.read()
    nh_off, nh_len = struct.unpack("<QQ", raw[12:28])
    hdr = raw[32 + nh_off: 32 + nh_off + nh_len]
    if hdr[0] == 0x17:   # header terkompresi
        r = _R(hdr[1:]); pp, sizes, folders, unpack, _ = _streams(r)
        packed = raw[32 + pp: 32 + pp + sizes[0]]
        hdr = _decode(packed, folders[0], unpack[0])
    streams, (names, empty, n) = _header(hdr)
    pp, sizes, folders, unpack, subs = streams
    # bagian kosong
    emp = [False] * n
    if empty:
        for i in range(n):
            emp[i] = bool(empty[i // 8] & (0x80 >> (i % 8)))
    hasil = {}; pos = 32 + pp; fi_data = []
    nsub, sz = subs; pk = 0
    for fi, fo in enumerate(folders):
        packed = raw[pos: pos + sizes[pk]]; pos += sizes[pk]; pk += 1
        fi_data.append(_decode(packed, fo, unpack[fi]))
    stream = b"".join(fi_data)
    off, si = 0, 0
    for i in range(n):
        if emp[i]:
            hasil[names[i]] = b""; continue
        hasil[names[i]] = stream[off: off + sz[si]]; off += sz[si]; si += 1
    return hasil


def ekstrak_pilihan(path, tujuan, pilih):
    """Tulis berkas yang namanya lolos `pilih(nama_di_arsip)` ke folder `tujuan` (struktur folder dipertahankan).
    Mengembalikan daftar nama di arsip yang ditulis."""
    ditulis = []
    for nama, isi in baca(path).items():
        n = nama.replace("\\", "/")
        if not n or n.endswith("/") or not pilih(n):
            continue
        tujuan_berkas = os.path.join(tujuan, *n.split("/"))
        os.makedirs(os.path.dirname(tujuan_berkas), exist_ok=True)
        with open(tujuan_berkas, "wb") as f:
            f.write(isi)
        ditulis.append(n)
    return ditulis
