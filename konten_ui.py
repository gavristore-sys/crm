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
