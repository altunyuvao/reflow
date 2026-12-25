"""Hangi fabrika ve hangi arızalar olursa olsun her günün uyması gereken kurallar."""

from itertools import pairwise


def kurallari_denetle(sonuc):
    for siparis in sonuc.fabrika.siparisler:
        kayitlar = [k for k in sonuc.kayitlar if k.is_.siparis == siparis]
        son = max(k.is_.deneme for k in kayitlar)
        assert son == sum(i.siparis == siparis for i in sonuc.bozulanlar)
        adimlar = [k for k in kayitlar if k.is_.deneme == son]
        # Her adım tam bir kez, sırasıyla ve bekleme sınırı aşılmadan yapılır.
        assert [k.is_.adim_no for k in adimlar] == list(range(len(siparis.urun.adimlar)))
        for once, sonra in pairwise(adimlar):
            assert once.bitis <= sonra.baslangic
            sinir = sonra.is_.adim.en_cok_bekleme
            assert sinir is None or sonra.baslangic - once.bitis <= sinir + 1e-6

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
