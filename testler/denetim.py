"""Hangi fabrika ve hangi arızalar olursa olsun her günün uyması gereken kurallar."""

from itertools import pairwise


def kurallari_denetle(sonuc):
    for siparis in sonuc.fabrika.siparisler:
        kayitlar = [k for k in sonuc.kayitlar if k.is_.siparis == siparis]
        son = max(k.is_.deneme for k in kayitlar)
        assert son == sum(i.siparis == siparis for i in sonuc.bozulanlar)
        adimlar = [k for k in kayitlar if k.is_.deneme == son]
        # Her adım tam bir kez, sırasıyla ve bekleme sınırı aşılmadan yapılır.
        yapilan = {k.is_.adim_no: k for k in adimlar}
        assert len(adimlar) == len(yapilan) == len(siparis.urun.adimlar)
        for sonra in adimlar:
            adim = sonra.is_.adim
            for once in (yapilan[no] for no in adim.onceki):
                if adim.akis is None:
                    assert once.bitis <= sonra.baslangic
                    sinir = adim.en_cok_bekleme
                    assert sinir is None or sonra.baslangic - once.bitis <= sinir + 1e-6
                else:  # sürekli akış: besleyen adımdan ne önce başlar ne önce biter
                    en_erken = min(once.baslangic + once.hazirlik + adim.akis, once.bitis)
                    assert sonra.baslangic >= en_erken - 1e-6
                    assert sonra.bitis >= once.bitis - 1e-6

    for makine in sonuc.fabrika.makineler:
        isler = [k for k in sonuc.kayitlar + sonuc.yarim_kalanlar if k.makine.id == makine.id]
        isler.sort(key=lambda k: k.baslangic)
        assert all(makine.yapabilir_mi(k.is_.adim.islem) for k in isler)
        assert all(a.bitis <= b.baslangic for a, b in pairwise(isler))
        # Tamir ve bakım sırasında hiçbir iş yapılmaz.
        for d in sonuc.duruslar:
            if d.makine_id == makine.id:
                assert all(
                    k.bitis <= d.baslangic + 1e-6 or k.baslangic >= d.bitis - 1e-6 for k in isler
                )
