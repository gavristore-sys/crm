"""Jaga aplikasi Streamlit tidak tidur, hanya bila sepi.

  python jaga_aktif.py cek     -> cetak 'bangun=ya|tidak' (ke $GITHUB_OUTPUT bila ada): ya bila tidak ada aktivitas pengguna
                                  >= JEDA_JAM jam (atau tabel/DB tidak terbaca: lebih aman membangunkan).
  python jaga_aktif.py bangun  -> buka aplikasi dengan browser sungguhan (Playwright), tekan tombol bangunkan bila ada.

Aktivitas dicatat aplikasi (app.py: catat_aktivitas) di tabel pasar.aktivitas_web hanya untuk pengguna yang sudah login,
jadi kunjungan robot ini (hanya halaman login) tidak dihitung sebagai aktivitas."""
import os
import sys
from datetime import datetime, timezone

JEDA_JAM = float(os.environ.get("JEDA_JAM", "6"))
URL = os.environ.get("APP_URL", "https://crm-cilacap.streamlit.app")


def jam_sejak_aktivitas(dsn):
    import psycopg2
    con = psycopg2.connect(dsn, connect_timeout=15)
    try:
        cur = con.cursor()
        cur.execute("SELECT max(waktu) FROM pasar.aktivitas_web")
        t = cur.fetchone()[0]
    finally:
        con.close()
    if t is None:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - t).total_seconds() / 3600


def cek():
    dsn = os.environ.get("DATABASE_URL") or os.environ.get("PASAR_DATABASE_URL")
    paksa = os.environ.get("PAKSA", "").lower() in ("1", "true", "ya")
    try:
        jam = jam_sejak_aktivitas(dsn) if dsn else None
    except Exception as e:  # noqa: BLE001
        print(f"aktivitas tidak terbaca ({type(e).__name__}); bangunkan saja")
        jam = None
    ya = paksa or jam is None or jam >= JEDA_JAM
    print("terakhir ada aktivitas:", "tidak diketahui" if jam is None else f"{jam:.1f} jam lalu", "-> bangun =", "ya" if ya else "tidak")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"bangun={'ya' if ya else 'tidak'}\n")


def bangun():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(URL, wait_until="domcontentloaded", timeout=90_000)
        pg.wait_for_timeout(8_000)
        tombol = pg.get_by_role("button", name="Yes, get this app back up!")
        if tombol.count():
            print("aplikasi tertidur; menekan tombol bangunkan")
            tombol.first.click()
            pg.wait_for_timeout(60_000)
        # halaman login (atau aplikasi) tampil di dalam iframe/halaman utama: tunggu tanda aplikasi hidup
        try:
            pg.wait_for_selector("[data-testid='stApp'], iframe", timeout=60_000)
            print("aplikasi hidup")
        except Exception:  # noqa: BLE001
            print("peringatan: tanda aplikasi tidak terlihat")
            b.close()
            sys.exit(1)
        pg.wait_for_timeout(15_000)   # tahan koneksi sebentar supaya dihitung kunjungan
        b.close()


if __name__ == "__main__":
    {"cek": cek, "bangun": bangun}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
