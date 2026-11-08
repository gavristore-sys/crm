"""Menu Konten: tampilan dashboard konten media sosial (salinan baca-saja, tampilan sama dengan dashboard asli)."""
import json
import os

import streamlit as st
import streamlit.components.v1 as components

URL_DASHBOARD = "https://claude.ai/code/artifact/932ce227-0700-4917-b728-79f01014b658"
_DIR = os.path.dirname(os.path.abspath(__file__))


@st.cache_data(show_spinner=False, ttl=300)
def _html():
    with open(os.path.join(_DIR, "konten_data.json"), encoding="utf-8") as f:
        data = json.load(f)
    with open(os.path.join(_DIR, "konten_dashboard.html"), encoding="utf-8") as f:
        html = f.read()
    for _v in data.get("docs", {}).values():
        _v.pop("videoId", None)  # video diputar lewat pemutar CRM di bawah, bukan di iframe
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return html.replace("/*__DATA__*/{}", js, 1), data.get("disalin", "")


def tampil():
    try:
        html, disalin = _html()
    except Exception as e:
        st.error(f"Data konten belum bisa dimuat: {e}")
        return
    c1, c2 = st.columns([4, 1])
    c1.caption(f"Salinan dashboard konten, disinkronkan otomatis tiap jam (terakhir disalin {disalin}). "
               "Tampilan baca-saja: untuk menambah, review, dan unggah video, buka dashboard asli.")
    c2.link_button("Buka dashboard", URL_DASHBOARD, icon=":material/open_in_new:")
    components.html(html, height=1100, scrolling=True)
    _pemutar()


def _pemutar():
    with open(os.path.join(_DIR, "konten_data.json"), encoding="utf-8") as f:
        docs = json.load(f)["docs"]
    daftar = sorted(((k, v) for k, v in docs.items() if v.get("videoId") or v.get("caption")),
                    key=lambda kv: (kv[1].get("tanggal") or "9999", kv[0]))
    st.markdown("#### Putar video & salin caption")
    if not daftar:
        st.info("Belum ada konten.")
        return
    label = {k: f'{v.get("tanggal") or "-"} · {v.get("judul") or k}' for k, v in daftar}
    pilih = st.selectbox("Pilih konten", [k for k, _ in daftar], format_func=lambda k: label[k], key="kt_putar")
    v = docs[pilih]
    kiri, kanan = st.columns([1, 1])
    with kiri:
        vid = v.get("videoId")
        berkas = os.path.join(_DIR, "videos", f"{vid}.mp4") if vid else ""
        if vid and os.path.exists(berkas):
            st.video(berkas)
            st.caption(v.get("videoName") or "")
        elif vid:
            st.info("Video belum tersalin ke CRM. Akan muncul setelah sinkron berikutnya (maksimal 1 jam).")
        else:
            st.info("Konten ini belum punya video.")
    with kanan:
        st.markdown("**Caption** (klik ikon salin di pojok kanan atas kotak)")
        st.code(v.get("caption") or "-", language=None, wrap_lines=True)
        if v.get("naskah"):
            st.markdown("**Naskah voiceover**")
            st.code(v["naskah"], language=None, wrap_lines=True)
