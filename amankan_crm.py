"""Pengaman schema crm di Supabase (praktik: RLS + cabut akses role API publik).
  python amankan_crm.py            -> hanya melaporkan keadaan (tidak mengubah apa pun)
  python amankan_crm.py --terapkan -> menerapkan
Yang dilakukan: (1) role API publik (anon, authenticated) dicabut aksesnya ke schema crm dan seluruh tabelnya; (2) RLS diaktifkan di
tiap tabel crm, dengan kebijakan 'app_penuh' yang mengizinkan semua akses untuk role yang dipakai aplikasi (role yang sedang login di
sini dan role lain yang punya hak di tabel itu, selain anon/authenticated). Role postgres/service_role melewati RLS dari sananya.
Aplikasi tidak terpengaruh karena terhubung langsung ke database. Jalankan SETELAH gabungkan_tabel.py selesai; aman diulang.
Pembatalan bila ada yang aneh: ALTER TABLE crm.<tabel> DISABLE ROW LEVEL SECURITY (per tabel)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PUBLIK = ("anon", "authenticated")
ABAIKAN = ("anon", "authenticated", "postgres", "service_role", "supabase_admin", "PUBLIC")


def main(argv):
    from psycopg2 import sql
    from pgsheet import PgSheet, bersihkan_dsn
    terapkan = "--terapkan" in argv
    cfg_path = next((a for a in argv if a.endswith(".json")), os.path.join(os.path.dirname(os.path.abspath(__file__)), "unggah_config.json"))
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    skema = cfg.get("schema", "crm")
    sh = PgSheet(bersihkan_dsn(cfg["database_url"]), schema=skema)
    print("MODE:", "TERAPKAN (mengubah database)" if terapkan else "LAPORAN saja")
    with sh._tx() as cur:
        cur.execute("SELECT current_user")
        saya = cur.fetchone()[0]
        cur.execute("SELECT c.relname, c.relrowsecurity, pg_has_role(current_user, c.relowner, 'USAGE'), pg_get_userbyid(c.relowner) "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = %s AND c.relkind = 'r' ORDER BY 1", (skema,))
        semua = cur.fetchall()
        tabel = [(n_, r_) for n_, r_, ok_, _ in semua if ok_]       # hanya tabel yang boleh diubah role ini
        lain = [(n_, o_) for n_, _, ok_, o_ in semua if not ok_]    # milik role lain (mis. data pasar): dilewati
        # semua role yang bisa login dan TIDAK melewati RLS, selain role API publik dan role internal Supabase: semuanya perlu kebijakan
        cur.execute("SELECT rolname FROM pg_roles WHERE rolcanlogin AND NOT rolbypassrls AND rolname <> ALL(%s) AND rolname NOT LIKE 'supabase%%' "
                    "AND rolname NOT LIKE 'pgbouncer%%' AND rolname <> 'authenticator'", (list(ABAIKAN),))
        peran = sorted({r[0] for r in cur.fetchall()} | {saya})
        cur.execute("SELECT count(*) FROM pg_roles WHERE rolname = ANY(%s)", (list(PUBLIK),))
        ada_publik = cur.fetchone()[0]
        print(f"role aplikasi saat ini: {saya}; semua role yang akan diberi kebijakan: {peran}")
        akses = []
        if ada_publik:
            for r in PUBLIK:
                cur.execute("SELECT has_schema_privilege(%s, %s, 'USAGE')", (r, skema))
                usage = cur.fetchone()[0]
                n = 0
                for nama, _ in tabel:
                    cur.execute("SELECT has_table_privilege(%s, %s, 'SELECT')", (r, f'"{skema}"."{nama}"'))
                    n += 1 if cur.fetchone()[0] else 0
                akses.append((r, f"akses schema: {usage}, tabel yang bisa dibaca: {n}"))
        print("hak role API publik:", akses or "role tidak ada")
        print(f"tabel: {len(semua)} (milik role ini: {len(tabel)}); RLS sudah aktif di {sum(1 for _, rls in tabel if rls)}")
        if lain:
            print("dilewati (dimiliki role lain):", ", ".join(f"{n_} [{o_}]" for n_, o_ in lain))
        if not terapkan:
            print("\nUntuk menerapkan: python amankan_crm.py --terapkan")
            return
        cur.execute("SET LOCAL lock_timeout = '15s'")
        if ada_publik:
            for r in PUBLIK:
                for nama, _ in tabel:   # hanya bila memang ada hak, supaya tidak menyentuh yang tidak perlu
                    cur.execute("SELECT has_table_privilege(%s, %s, 'SELECT, INSERT, UPDATE, DELETE')", (r, f'"{skema}"."{nama}"'))
                    if cur.fetchone()[0]:
                        cur.execute(sql.SQL("REVOKE ALL ON {} FROM {}").format(sql.Identifier(skema, nama), sql.Identifier(r)))
                cur.execute("SELECT has_schema_privilege(%s, %s, 'USAGE')", (r, skema))
                if cur.fetchone()[0]:
                    cur.execute(sql.SQL("REVOKE USAGE ON SCHEMA {} FROM {}").format(sql.Identifier(skema), sql.Identifier(r)))
        for nama, _ in tabel:
            t = sql.Identifier(skema, nama)
            cur.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(t))
            cur.execute("SELECT 1 FROM pg_policies WHERE schemaname = %s AND tablename = %s AND policyname = 'app_penuh'", (skema, nama))
            if cur.fetchone():
                cur.execute(sql.SQL("DROP POLICY app_penuh ON {}").format(t))
            cur.execute(sql.SQL("CREATE POLICY app_penuh ON {} FOR ALL TO {} USING (true) WITH CHECK (true)").format(
                t, sql.SQL(", ").join(sql.Identifier(p) for p in peran)))
        print(f"Selesai: RLS aktif di {len(tabel)} tabel; akses anon/authenticated dicabut bila ada." + (f" {len(lain)} tabel milik role lain dilewati." if lain else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
