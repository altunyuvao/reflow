"""Canlı ekran: streamlit run ekran/uygulama.py

Bu dosya yalnızca gösterir. Bütün kararlar reflow paketinde verilir.
"""

import time
from datetime import datetime, timedelta
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from reflow.ajanlar import RISK_ESIGI, Tur
from reflow.oturum import MakineHali, Oturum
from reflow.simulasyon import Sonuc
from reflow.yukleyici import fabrika_yukle

FABRIKALAR = Path(__file__).parent.parent / "fabrikalar"
ONCELIK = {1: "Normal", 2: "Önemli", 3: "Acil"}
HAL_ROZETI = {
    MakineHali.CALISIYOR: ("green", ":material/play_arrow:"),
    MakineHali.BOS: ("gray", ":material/pause:"),
    MakineHali.BAKIMDA: ("orange", ":material/handyman:"),
    MakineHali.BOZUK: ("red", ":material/build:"),
}
RENKLER = {
    "Biten": "#1b64be",
    "Süren": "#338ced",
    "Planlanan": "#b6d5f8",
    "Yarım kalan": "#f18a59",
    "Tamir": "#666666",
    "Bakım": "#008a17",
}
AYRINTI = {Tur.IS_DUYURUSU, Tur.TEKLIF, Tur.GECIKME_ETKISI, Tur.IS_ATANDI}


def yeni_gun(ad: str) -> None:
    st.session_state.oturum = Oturum(fabrika_yukle(FABRIKALAR / ad))
    st.session_state.fabrika_dosyasi = ad
    st.session_state.oynuyor = False


def zamani_ilerlet(oturum: Oturum) -> None:
    simdi = time.monotonic()
    if st.session_state.oynuyor:
        oturum.ilerle((simdi - st.session_state.son_an) * st.session_state.hiz)
        if oturum.bitti:
            st.session_state.oynuyor = False
            st.rerun()
    st.session_state.son_an = simdi


def denetimler(oturum: Oturum) -> None:
    oynat, sifirla, hiz, tamir = st.columns([1, 1, 2, 2], vertical_alignment="bottom")
    oynuyor = st.session_state.oynuyor
    if oynat.button(
        "Durdur" if oynuyor else "Başlat",
        icon=":material/pause:" if oynuyor else ":material/play_arrow:",
        type="primary", width="stretch", key="oynat",
        disabled=oturum.bitti or oturum.bekleyen is not None,
    ):
        st.session_state.oynuyor = not oynuyor
        st.rerun()
    if sifirla.button("Baştan", icon=":material/replay:", width="stretch", key="bastan"):
        yeni_gun(st.session_state.fabrika_dosyasi)
        st.rerun()
    hiz.select_slider(
        "Hız (saniyede geçen dakika)", [1, 2, 5, 10, 20], value=5, key="hiz"
    )
    tamir.slider("Arızada tamir süresi (dakika)", 15, 120, 60, 15, key="tamir")


def ozet(oturum: Oturum) -> None:
    sonuc = oturum.gosterilen
    ek = " (öneri)" if oturum.bekleyen else ""
    saat, biten, geciken, gecikme = st.columns(4)
    saat.metric("Saat", oturum.fabrika.saat(oturum.zaman))
    biten.metric("Biten sipariş", f"{len(oturum.biten_siparisler())} / {len(oturum.fabrika.siparisler)}")
    geciken.metric(f"Geciken sipariş{ek}", len(sonuc.geciken_siparisler))
    gecikme.metric(
        f"Ağırlıklı gecikme{ek}", f"{sonuc.agirlikli_gecikme:.0f}",
        help="Her sipariş için gecikme dakikası x öncelik. Düşük olan iyidir.",
    )
    if sonuc.bozulanlar:
        st.caption(
            "Çok bekleyip bozulduğu için baştan yapılacak: "
            + ", ".join(sorted({i.siparis.id for i in sonuc.bozulanlar}))
        )
    # Gün bitmeden söylenirse henüz olmamış arızaları ele verirdi.
    if oturum.bitti:
        st.success(
            f"Gün bitti. Ağırlıklı gecikme {sonuc.agirlikli_gecikme:.0f}. Aynı gün yeniden "
            f"planlama ve bakım olmasaydı {oturum.tepkisiz_gecikme():.0f} olacaktı.",
            icon=":material/flag:",
        )


def onay_kutusu(oturum: Oturum) -> None:
    oneri = oturum.bekleyen
    if oneri is None:
        return
    with st.container(border=True):
        st.subheader("Koordinatör onayını bekliyor", anchor=False)
        st.write(
            f"{oneri.neden}. **{oneri.baslik}** planıyla {len(oneri.gecikme_artisi)} sipariş daha geç bitecek. "
            f"Toplam ağırlıklı gecikme **{oneri.tahmin.agirlikli_gecikme:.0f}** olacak."
        )
        artislar = sorted(oneri.gecikme_artisi.items(), key=lambda g: -g[1] * g[0].oncelik)
        st.dataframe(
            pd.DataFrame(
                {
                    "Sipariş": s.id, "Ürün": s.urun.ad, "Öncelik": ONCELIK[s.oncelik],
                    "Ek gecikme (dk)": round(dk),
                }
                for s, dk in artislar
            ),
            hide_index=True, height=min(36 * (len(artislar) + 1), 216),
        )
        onayla, reddet, _ = st.columns([1, 1, 3])
        if onayla.button("Onayla", icon=":material/check:", type="primary", width="stretch", key="onayla"):
            oturum.cevapla(True)
            st.rerun()
        if reddet.button("Reddet", icon=":material/close:", width="stretch", key="reddet"):
            oturum.cevapla(False)
            st.rerun()
        st.caption(
            "Reddedersen makine bakımsız çalışmaya devam eder."
            if oneri.kimlik[0] == "bakim"
            else "Reddedersen sıradaki plan önerilir. Hepsi reddedilirse işler tamiri bekler."
        )


def makineler(oturum: Oturum) -> None:
    f = oturum.fabrika
    for bas in range(0, len(f.makineler), 5):
        for sutun, makine in zip(st.columns(5), f.makineler[bas : bas + 5]):
            g = oturum.makine_gorunumu(makine)
            renk, simge = HAL_ROZETI[g.hal]
            with sutun.container(border=True):
                st.markdown(f"**{makine.ad}** ({makine.id})")
                st.badge(g.hal.value, color=renk, icon=simge)
                if g.is_:
                    st.caption(f"{g.is_.siparis.id} {g.is_.siparis.urun.ad}, bitiş {f.saat(g.bitis)}")
                elif g.bitis is not None:
                    st.caption(f"{'Bakım' if g.hal is MakineHali.BAKIMDA else 'Tamir'} bitişi {f.saat(g.bitis)}")
                else:
                    st.caption("Bekleyen iş yok")
                st.caption(f"{'⚠ ' if g.risk >= RISK_ESIGI else ''}Arıza riski %{g.risk * 100:.0f}")
                if st.button(
                    "Boz", icon=":material/bolt:", key=f"boz_{makine.id}", width="stretch",
                    disabled=g.hal in (MakineHali.BOZUK, MakineHali.BAKIMDA) or oturum.bekleyen is not None or oturum.bitti,
                ):
                    oturum.boz(makine.id, st.session_state.tamir)
                    st.rerun()


def takvim(oturum: Oturum) -> None:
    baslik, secim = st.columns([3, 2], vertical_alignment="center")
    baslik.subheader("Üretim takvimi", anchor=False)
    ilk = secim.segmented_control(
        "Plan", ["Güncel plan", "İlk plan"], default="Güncel plan",
        format_func=lambda ad: "Önerilen plan" if ad == "Güncel plan" and oturum.bekleyen else ad,
        key="plan", label_visibility="collapsed",
    ) == "İlk plan"
    st.altair_chart(_takvim_grafigi(oturum, oturum.ilk_plan if ilk else oturum.gosterilen, ilk))


def _takvim_grafigi(oturum: Oturum, sonuc: Sonuc, ilk: bool) -> alt.LayerChart:
    f = oturum.fabrika
    acilis = datetime(2026, 1, 1) + timedelta(minutes=f.acilis)

    def satir(makine_adi, hal, is_adi, bas, bit, etiket=""):
        return {
            "Makine": makine_adi, "Durum": hal, "İş": is_adi, "etiket": etiket,
            "bas": acilis + timedelta(minutes=bas), "bit": acilis + timedelta(minutes=bit),
            "Saat": f"{f.saat(bas)} - {f.saat(bit)}",
        }

    adlar = {m.id: m.ad for m in f.makineler}
    satirlar = []
    for k in sonuc.kayitlar:
        hal = (
            "Planlanan" if ilk or k.baslangic > oturum.zaman
            else "Biten" if k.bitis <= oturum.zaman
            else "Süren"
        )
        s = k.is_.siparis
        # Dar çubuğa sığmayan etiket yazılmaz, ayrıntı üzerine gelince görünür.
        etiket = s.id if k.bitis - k.baslangic >= 10 else ""
        satirlar.append(
            satir(
                k.makine.ad, hal, f"{s.id} {s.urun.ad}, {k.is_.adim.islem}"
                + (f", {k.hazirlik:.0f} dk hazırlık" if k.hazirlik else ""),
                k.baslangic, k.bitis, etiket,
            )
        )
    if not ilk:
        satirlar += [
            satir(k.makine.ad, "Yarım kalan", f"{k.is_.siparis.id} {k.is_.siparis.urun.ad}", k.baslangic, k.bitis)
            for k in sonuc.yarim_kalanlar
        ]
        for d in sonuc.duruslar:
            hal = "Bakım" if d.bakim else "Tamir"
            satirlar.append(satir(adlar[d.makine_id], hal, hal, d.baslangic, d.bitis, hal))

    taban = alt.Chart(pd.DataFrame(satirlar)).encode(
        x=alt.X("bas:T", title=None, axis=alt.Axis(format="%H:%M", gridColor="#efefef")),
        x2="bit:T",
        y=alt.Y("Makine:N", title=None, sort=[m.ad for m in f.makineler]),
        tooltip=["İş:N", "Durum:N", "Saat:N"],
    )
    cubuklar = taban.mark_bar(cornerRadius=4, stroke="white", strokeWidth=2, height=34).encode(
        color=alt.Color(
            "Durum:N", title=None, legend=alt.Legend(orient="top"),
            scale=alt.Scale(domain=list(RENKLER), range=list(RENKLER.values())),
        )
    )
    etiketler = taban.mark_text(align="left", dx=5, fontSize=11).encode(
        text="etiket:N",
        color=alt.condition("datum.Durum === 'Planlanan'", alt.value("#191919"), alt.value("white")),
    )
    simdi = (
        alt.Chart(pd.DataFrame({"an": [acilis + timedelta(minutes=oturum.zaman)]}))
        .mark_rule(color="#191919", strokeWidth=2)
        .encode(x="an:T")
    )
    return (cubuklar + etiketler + simdi).properties(height=48 * len(f.makineler) + 60)


def siparisler(oturum: Oturum) -> None:
    f, sonuc = oturum.fabrika, oturum.gosterilen
    st.subheader("Siparişler", anchor=False)

    def durum(s):
        gecikme = sonuc.gecikme(s)
        bitti = sonuc.bitis(s) <= oturum.zaman
        if gecikme:
            return f"⚠ {gecikme:.0f} dk " + ("gecikti" if bitti else "gecikecek")
        return "✓ Bitti" if bitti else "Zamanında yetişecek"

    st.dataframe(
        pd.DataFrame(
            {
                "Sipariş": s.id, "Ürün": s.urun.ad, "Öncelik": ONCELIK[s.oncelik],
                "Teslim": f.saat(s.teslim), "Bitiş": f.saat(sonuc.bitis(s)), "Durum": durum(s),
            }
            for s in f.siparisler
        ),
        hide_index=True, height=420,
    )


def konusmalar(oturum: Oturum) -> None:
    st.subheader("Ajan konuşmaları", anchor=False)
    hepsi = st.toggle("Teklifleri de göster", key="ayrinti")
    mesajlar = [m for m in oturum.mesajlar if hepsi or m.tur not in AYRINTI]
    with st.container(height=372, border=True):
        if not mesajlar:
            st.caption("Bir makineyi bozunca ajanların pazarlığı burada görünür.")
        for m in reversed(mesajlar):  # en yeni üstte
            st.markdown(f"**{m.kimden}** → {m.kime}  \n{m.icerik}")
            st.caption(f"{oturum.fabrika.saat(m.zaman)}, {m.tur.value}")


def canli() -> None:
    oturum: Oturum = st.session_state.oturum
    zamani_ilerlet(oturum)
    denetimler(oturum)
    onay_kutusu(oturum)
    ozet(oturum)
    makineler(oturum)
    takvim(oturum)
    sol, sag = st.columns(2)
    with sol:
        siparisler(oturum)
    with sag:
        konusmalar(oturum)


st.set_page_config(page_title="ReFlow", page_icon=":material/factory:", layout="wide")
fabrikalar = {yol.name: fabrika_yukle(yol).ad for yol in sorted(FABRIKALAR.glob("*.yaml"))}
baslik, secim = st.columns([3, 1], vertical_alignment="bottom")
secilen = secim.selectbox(
    "Fabrika", fabrikalar, index=list(fabrikalar).index("mobilya.yaml"),
    format_func=fabrikalar.get, key="fabrika",
)
if st.session_state.get("fabrika_dosyasi") != secilen:
    yeni_gun(secilen)
baslik.title("ReFlow", anchor=False)
baslik.caption(f"{st.session_state.oturum.fabrika.ad}: makine bozulunca planı ajanlar yeniden kurar")

akiyor = st.session_state.oynuyor and st.session_state.oturum.bekleyen is None
st.fragment(canli, run_every=1.0 if akiyor else None)()
