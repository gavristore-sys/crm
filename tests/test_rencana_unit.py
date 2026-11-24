import rencana_unit as ru


class FakeWs:
    def __init__(self):
        self.v = [list(ru.KOLOM)]

    def get_all_values(self):
        return [list(r) for r in self.v]

    def update_cell(self, r, c, val):
        row = self.v[r - 1]
        row += [""] * (c - len(row))
        row[c - 1] = val

    def append_rows(self, rows, value_input_option=None):
        self.v += [list(r) for r in rows]


def test_simpan_dan_ambil():
    ws = FakeWs()
    n = ru.simpan(ws, "2026-11", "JTI", "CURAH", "Volume",
                  [{"customer": "PT. Abc", "marketing": "Budi", "m1": 1000, "m2": 0, "m3": 500, "m4": 0},
                   {"customer": "", "m1": 5}], "u1")
    assert n == 1
    rows = ru.ambil([dict(zip(ru.KOLOM, r)) for r in ws.v[1:]], "2026-11", "JTI", "CURAH", "Volume")
    assert rows[0]["marketing"] == "Budi" and rows[0]["m3"] == 500
    data = ru.ke_data(rows)
    assert [(d["minggu"], d["rencana"], d["dari"], d["sampai"]) for d in data] == [(1, 1000, 1, 7), (3, 500, 15, 21)]
    # ubah + hapus
    ru.simpan(ws, "2026-11", "JTI", "CURAH", "Volume", [{"customer": "PT ABC", "marketing": "Sari", "m1": 2000}], "u2")
    r2 = ru.ambil([dict(zip(ru.KOLOM, r)) for r in ws.v[1:]], "2026-11", "JTI", "CURAH", "Volume")
    assert len(r2) == 1 and r2[0]["marketing"] == "Sari" and r2[0]["m1"] == 2000 and r2[0]["m3"] == 0
    ru.simpan(ws, "2026-11", "JTI", "CURAH", "Volume", [], "u2")
    assert ru.ke_data(ru.ambil([dict(zip(ru.KOLOM, r)) for r in ws.v[1:]], "2026-11", "JTI", "CURAH", "Volume")) == []
    # unit lain tidak tercampur
    assert ru.ambil([dict(zip(ru.KOLOM, r)) for r in ws.v[1:]], "2026-11", "GBU", "CURAH", "Volume") == []
