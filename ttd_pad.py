"""Editor tanda tangan digital: kanvas gambar (mouse/jari/pena) sebagai komponen Streamlit v2.
Mengembalikan data URL PNG (latar transparan) setelah tombol 'Gunakan gambar ini' ditekan."""
import base64

import streamlit as st

_HTML = """
<div class="ttd-kotak">
  <canvas class="ttd-kanvas" width="900" height="320"></canvas>
  <div class="ttd-tombol">
    <button type="button" class="ttd-hapus">Hapus</button>
    <button type="button" class="ttd-urung">Urungkan</button>
    <label>Tebal <input type="range" class="ttd-tebal" min="2" max="10" value="4"></label>
    <label>Warna <input type="color" class="ttd-warna" value="#0b1f6b"></label>
    <button type="button" class="ttd-pakai">Gunakan gambar ini</button>
    <a class="ttd-unduh" download="tanda_tangan.png">Unduh PNG</a>
  </div>
  <div class="ttd-info"></div>
</div>
"""

_CSS = """
.ttd-kotak { font-family: sans-serif; }
.ttd-kanvas { width: 100%; max-width: 640px; height: auto; aspect-ratio: 900/320; border: 1px dashed #888; border-radius: 8px;
  background: #fff; touch-action: none; cursor: crosshair; display: block; }
.ttd-tombol { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 8px; font-size: 14px; }
.ttd-tombol button, .ttd-tombol a { padding: 6px 12px; border: 1px solid #999; border-radius: 6px; background: #f4f4f4; color: #222;
  text-decoration: none; cursor: pointer; font-size: 14px; }
.ttd-pakai { background: #e8f0fe !important; border-color: #4a7ae0 !important; font-weight: 600; }
.ttd-info { margin-top: 6px; font-size: 13px; color: #555; }
@media (prefers-color-scheme: dark) { .ttd-info { color: #bbb; } }
"""

_JS = """
export default function (component) {
  const { setStateValue, parentElement } = component;
  const q = (s) => parentElement.querySelector(s);
  const kanvas = q(".ttd-kanvas"), ctx = kanvas.getContext("2d");
  const info = q(".ttd-info");
  let garis = [], aktif = null;
  const warna = () => q(".ttd-warna").value, tebal = () => Number(q(".ttd-tebal").value);

  function gambarUlang(cetak) {
    ctx.clearRect(0, 0, kanvas.width, kanvas.height);
    if (!cetak) { ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, kanvas.width, kanvas.height); }
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    for (const g of garis) {
      ctx.strokeStyle = g.warna; ctx.lineWidth = g.tebal * 2.2;
      ctx.beginPath();
      g.titik.forEach((t, i) => { if (i === 0) ctx.moveTo(t[0], t[1]); else ctx.lineTo(t[0], t[1]); });
      if (g.titik.length === 1) ctx.lineTo(g.titik[0][0] + 0.1, g.titik[0][1]);
      ctx.stroke();
    }
  }
  function posisi(e) {
    const r = kanvas.getBoundingClientRect();
    return [(e.clientX - r.left) * kanvas.width / r.width, (e.clientY - r.top) * kanvas.height / r.height];
  }
  kanvas.addEventListener("pointerdown", (e) => {
    kanvas.setPointerCapture(e.pointerId);
    aktif = { warna: warna(), tebal: tebal(), titik: [posisi(e)] };
    garis.push(aktif); gambarUlang(false); e.preventDefault();
  });
  kanvas.addEventListener("pointermove", (e) => {
    if (!aktif) return;
    aktif.titik.push(posisi(e)); gambarUlang(false); e.preventDefault();
  });
  const selesai = () => { aktif = null; };
  kanvas.addEventListener("pointerup", selesai);
  kanvas.addEventListener("pointercancel", selesai);

  function pngTransparan() {
    gambarUlang(true);
    const url = kanvas.toDataURL("image/png");
    gambarUlang(false);
    return url;
  }
  q(".ttd-hapus").onclick = () => { garis = []; gambarUlang(false); info.textContent = ""; setStateValue("gambar", ""); };
  q(".ttd-urung").onclick = () => { garis.pop(); gambarUlang(false); };
  q(".ttd-pakai").onclick = () => {
    if (!garis.length) { info.textContent = "Kanvas masih kosong."; return; }
    setStateValue("gambar", pngTransparan());
    info.textContent = "Gambar dipakai. Isi nama dan jabatan di bawah, lalu klik Simpan tanda tangan.";
  };
  q(".ttd-unduh").onclick = () => { q(".ttd-unduh").href = garis.length ? pngTransparan() : "#"; };
  gambarUlang(false);
}
"""

_komponen = None


def _ambil_komponen():
    global _komponen
    if _komponen is None:
        _komponen = st.components.v2.component("ttd_pad_jti", html=_HTML, css=_CSS, js=_JS)
    return _komponen


def kanvas_tanda_tangan(key="ttd_pad"):
    """Tampilkan kanvas; kembalikan bytes PNG bila 'Gunakan gambar ini' sudah ditekan, selain itu None.
    Bila komponen v2 tidak tersedia (Streamlit lama), kembalikan None dan tampilkan petunjuk."""
    try:
        komp = _ambil_komponen()
        hasil = komp(key=key, on_gambar_change=lambda: None)
    except Exception as e:
        st.info(f"Kanvas gambar belum bisa dipakai di versi Streamlit ini ({type(e).__name__}). Pakai unggah gambar di bawah.")
        return None
    try:
        url = hasil.gambar if hasattr(hasil, "gambar") else hasil.get("gambar")
    except Exception:
        url = None
    if url and str(url).startswith("data:image/png;base64,"):
        return base64.b64decode(str(url).split(",", 1)[1])
    return None
