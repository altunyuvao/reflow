from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

UYGULAMA = Path(__file__).parent.parent / "ekran" / "uygulama.py"


def test_makine_bozulur_reddedilir_ve_onaylanir():
    ekran = AppTest.from_file(str(UYGULAMA), default_timeout=30).run()
    assert not ekran.exception
    assert ekran.metric[0].value == "08:00"

    ekran.session_state.oturum.ilerle(60)
    ekran.button(key="boz_M1").click().run()
    assert ekran.session_state.oturum.bekleyen
    assert ekran.button(key="boz_M2").disabled

    ekran.button(key="reddet").click().run()
    assert ekran.session_state.oturum.bekleyen
    ekran.button(key="onayla").click().run()
    assert not ekran.exception
    assert ekran.session_state.oturum.bekleyen is None
    assert not ekran.button(key="boz_M2").disabled

    ekran.button(key="bastan").click().run()
    assert ekran.metric[0].value == "08:00"
    assert not ekran.session_state.oturum.arizalar


@pytest.mark.parametrize("dosya", ["gida.yaml", "otomobil.yaml", "tekstil.yaml"])
def test_her_fabrikada_gun_sonuna_kadar_oynar(dosya):
    ekran = AppTest.from_file(str(UYGULAMA), default_timeout=30).run()
    ekran.selectbox(key="fabrika").select(dosya).run()
    oturum = ekran.session_state.oturum
    while not oturum.bitti:
        oturum.ilerle(60)
        ekran.run()
        assert not ekran.exception
        if oturum.bekleyen:
            ekran.button(key="onayla").click().run()
    assert ekran.run().success
