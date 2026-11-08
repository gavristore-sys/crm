"""Menu Konten: tampilan baca-saja untuk dashboard konten media sosial (salinan data dari dashboard)."""
import calendar
import json
import os
from datetime import date

import pandas as pd
import streamlit as st

URL_DASHBOARD = "https://claude.ai/code/artifact/932ce227-0700-4917-b728-79f01014b658"
STATUS = {"ide": "Ide", "draf": "Draf", "review": "Menunggu Review", "revisi": "Perlu Revisi",
          "disetujui": "Disetujui", "terjadwal": "Terjadwal di IG", "terposting": "Terposting"}
IKON = {"ide": "⚪", "draf": "🔵", "review": "🟠", "revisi": "🔴", "disetujui": "🟢", "terjadwal": "🟣", "terposting": "✅"}
BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


@st.cache_data(show_spinner=False)
def _muat():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "konten_data.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _hari(s):
    try:
        return date.fromisoformat(s).strftime("%d/%m/%Y")
    except Exception:
        return "-"


def tampil():
    st.subheader("Konten")
    try:
        data = _muat()
    except Exception as e:
        st.error(f"Data konten belum ada: {e}")
        return
    items = data["konten"]
    c1, c2 = st.columns([3, 1])
    c1.caption(f"Salinan dari dashboard konten (diperbarui {_hari(data.get('disalin'))}). Tampilan baca-saja; "
               "review dan unggah video tetap di dashboard.")
    c2.link_button("Buka dashboard", URL_DASHBOARD, icon=":material/open_in_new:")

    hitung = {k: sum(1 for i in items if i["status"] == k) for k in STATUS}
    kolom = st.columns(4)
    kolom[0].metric("Total konten", len(items))
    kolom[1].metric("Disetujui", hitung["disetujui"])
    kolom[2].metric("Menunggu review / revisi", hitung["review"] + hitung["revisi"])
    kolom[3].metric("Terposting", hitung["terposting"])

    f1, f2, f3 = st.columns([2, 2, 3])
    pilih_st = f1.multiselect("Status", list(STATUS), format_func=lambda k: STATUS[k], key="kt_status")
    semua_plat = sorted({p for i in items for p in (i["platform"] or [])})
    pilih_pl = f2.multiselect("Platform", semua_plat, key="kt_plat")
    cari = f3.text_input("Cari judul / caption / naskah", key="kt_cari").strip().lower()

    def ok(i):
        if pilih_st and i["status"] not in pilih_st:
            return False
        if pilih_pl and not set(pilih_pl) & set(i["platform"] or []):
            return False
        if cari and cari not in " ".join(str(i.get(k) or "") for k in ("judul", "caption", "naskah")).lower():
            return False
        return True

    tampil_ = [i for i in items if ok(i)]
    t_tabel, t_kal, t_detail = st.tabs(["Tabel", "Kalender", "Detail & caption"])

    with t_tabel:
        if not tampil_:
            st.info("Tidak ada konten yang cocok.")
        else:
            df = pd.DataFrame([{
                "Tanggal": _hari(i["tanggal"]), "Jam": i["jamTayang"] or "", "Judul": i["judul"],
                "Status": f'{IKON.get(i["status"], "")} {STATUS.get(i["status"], i["status"])}',
                "Pilar": i["pilar"] or "", "Platform": ", ".join(i["platform"] or []),
            } for i in tampil_])
            st.dataframe(df, use_container_width=True, hide_index=True)

    with t_kal:
        hari_ini = date.today()
        awal = date(hari_ini.year, hari_ini.month, 1)
        tahun = st.session_state.get("kt_th", awal.year)
        bln = st.session_state.get("kt_bl", awal.month)
        k1, k2 = st.columns(2)
        bln = k1.selectbox("Bulan", range(1, 13), index=bln - 1, format_func=lambda m: BULAN[m], key="kt_bl")
        tahun = k2.number_input("Tahun", 2024, 2035, value=tahun, step=1, key="kt_th")
        per = {}
        for i in tampil_:
            if i["tanggal"]:
                per.setdefault(i["tanggal"], []).append(i)
        nama_hari = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
        kepala = st.columns(7)
        for c, n in zip(kepala, nama_hari):
            c.markdown(f"**{n}**")
        for minggu in calendar.Calendar(0).monthdayscalendar(int(tahun), int(bln)):
            cols = st.columns(7)
            for c, d in zip(cols, minggu):
                if not d:
                    continue
                k = date(int(tahun), int(bln), d).isoformat()
                tanda = " 🔸" if k == hari_ini.isoformat() else ""
                isi = f"**{d}**{tanda}"
                for i in per.get(k, []):
                    isi += f"\n\n{IKON.get(i['status'], '')} {i['judul'][:34]}"
                c.markdown(isi)
        st.caption("⚪ Ide  🔵 Draf  🟠 Menunggu review  🔴 Perlu revisi  🟢 Disetujui  🟣 Terjadwal  ✅ Terposting")

    with t_detail:
        if not tampil_:
            st.info("Tidak ada konten yang cocok.")
            return
        label = {i["id"]: f'{_hari(i["tanggal"])} · {i["judul"]}' for i in tampil_}
        pilih = st.selectbox("Pilih konten", list(label), format_func=lambda k: label[k], key="kt_pilih")
        i = next(x for x in tampil_ if x["id"] == pilih)
        st.markdown(f"### {i['judul']}")
        st.write(f'{IKON.get(i["status"], "")} **{STATUS.get(i["status"], i["status"])}** · {_hari(i["tanggal"])} {i["jamTayang"] or ""} · '
                 f'{i["pilar"] or "-"} · {", ".join(i["platform"] or []) or "-"}')
        if i.get("catatanPusat"):
            st.warning(f"Catatan pusat: {i['catatanPusat']}")
        if i.get("videoName"):
            st.caption(f"Video: {i['videoName']} (ada di dashboard)")
        st.markdown("**Caption**")
        st.code(i.get("caption") or "-", language=None, wrap_lines=True)
        st.markdown("**Naskah voiceover**")
        st.code(i.get("naskah") or "-", language=None, wrap_lines=True)
        if i.get("catatan"):
            st.markdown("**Catatan internal**")
            st.write(i["catatan"])
