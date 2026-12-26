# ReFlow

**Multi-agent factory rescheduling system.** When a machine breaks down, software agents negotiate a new production plan. A maintenance agent predicts failures and schedules repairs before they happen.

Bir fabrikada makine bozulunca siparişler gecikmesin diye üretim planını yeniden kuran çok ajanlı bir sistem. Makineler iş için teklif verir, siparişler gecikmeye itiraz eder, bakım ajanı arızayı önceden tahmin eder, koordinatör karar verir. Bir sipariş gecikecekse son söz kullanıcınındır.

**[Tarayıcıda dene: altunyuvao.github.io/reflow](https://altunyuvao.github.io/reflow/)** (kurulum gerekmez, ilk açılış 10-20 saniye sürer)

![ReFlow demosu: makine bozulur, ajanlar yeni plan önerir, kullanıcı onaylar](docs/demo.gif)

> Bu bir simülasyondur. Gerçek makinelere bağlanmaz, örnek fabrikaların verileri kurgusaldır.

## Neler yapabiliyor?

- **Makine bozulunca** işleri yeniden dağıtır ve planı iki küçük çizelgeyle gösterir: beklersek ne olur, ajanların planıyla ne olur.
- **Tamir uzarsa** veya **araya acil sipariş girerse** planı yeniden kurar.
- **Bozulmadan önce** riskli makineyi bakıma alır. Geçmiş arızalara bakarak tahminini düzeltir.
- **Gün sonunda** her kararın gecikmeyi ne kadar azalttığını özetler.
- **Kendi fabrikanı** ekrandaki formla kurabilirsin; kod veya YAML bilmek gerekmez.

## Sonuçlar

Aynı kod, yalnızca ayar dosyası değiştirilerek altı farklı fabrikada çalışır. Ölçü **ağırlıklı gecikmedir**: her sipariş için `gecikme dakikası × öncelik` toplanır, düşük olan iyidir.

**Yeniden planlama:** fabrika başına 200 rastgele senaryo, her birinde 2 arıza.

| Fabrika | İlk plana bağlı kal | Basit kural | Ajanlar | İlk plana göre |
|---|---|---|---|---|
| Mobilya (5 makine, 20 sipariş) | 775 | 553 | **389** | %50 daha az |
| Tekstil (6 makine, 24 sipariş) | 599 | 355 | **206** | %66 daha az |
| Gıda (7 makine, 24 sipariş) | 671 | 196 | **117** | %83 daha az |
| Otomobil parçası (10 makine, 40 sipariş) | 489 | 138 | **75** | %85 daha az |
| Bisiklet, montajlı (8 makine, 20 sipariş) | 389 | 176 | **111** | %71 daha az |
| İçecek, sürekli akış (8 makine, 18 sipariş) | 566 | 184 | **104** | %82 daha az |

**Zor günler:** fabrika başına 200 senaryo, her birinde 1 arıza, uzayan 1 tamir ve araya giren 1 acil sipariş.

| Fabrika | İlk plana bağlı kal | Basit kural | Ajanlar | İlk plana göre |
|---|---|---|---|---|
| Mobilya (5 makine, 20 sipariş) | 1371 | 1111 | **762** | %44 daha az |
| Tekstil (6 makine, 24 sipariş) | 1094 | 731 | **353** | %68 daha az |
| Gıda (7 makine, 24 sipariş) | 1109 | 514 | **319** | %71 daha az |
| Otomobil parçası (10 makine, 40 sipariş) | 981 | 307 | **152** | %85 daha az |
| Bisiklet, montajlı (8 makine, 20 sipariş) | 876 | 506 | **308** | %65 daha az |
| İçecek, sürekli akış (8 makine, 18 sipariş) | 892 | 400 | **214** | %76 daha az |

**En iyi plana uzaklık:** aynı arıza anı OR-Tools CP-SAT ile de çözüldü. Fabrika başına 24 senaryo, her birinde 1 arıza, çözücüye en fazla 10 saniye.

| Fabrika | Basit kural | Ajanlar | OR-Tools | Ajanlar OR-Tools'a eşit |
|---|---|---|---|---|
| Mobilya | 253,8 | 161,8 | **156,2** | 24 senaryonun 18'i |
| Otomobil parçası | 35,7 | 21,4 | **20,0** | 24 senaryonun 20'si |
| Bisiklet | 45,4 | 21,1 | **19,4** | 24 senaryonun 22'si |

Ajanlar bu deneyde ortalama 0,2-0,4 saniyede karar verdi. OR-Tools hâlâ %4-9 daha iyi; en iyi planı mobilyada 17, diğer ikisinde 23 senaryoda kanıtladı.

**Bakım ajanı:** fabrika başına 48 rastgele gün. Tabloda bakım ajanı yokken ve varken oluşan gecikme var. Ajan, modelinin öğrendiği arızalarla da öğrenmediği arızalarla da sınandı.

| Fabrika | Tanıdığı arızalar | Ömürler tahminden çok farklı | Aşınmayla ilgisiz arızalar |
|---|---|---|---|
| Mobilya | 164 → **8** | 206 → **120** | 329 → 345 |
| Tekstil | 75 → **25** | 93 → **65** | 320 → 356 |
| Gıda | 78 → **19** | 91 → **39** | 255 → 262 |
| Otomobil parçası | 95 → **28** | 135 → **80** | 304 → 359 |
| Bisiklet | 193 → **157** | 220 → **154** | 411 → 441 |
| İçecek | 256 → **52** | 278 → **87** | 437 → 562 |

Arızalar aşınmaya bağlıysa bakım ajanı, tahmini tutmasa bile gecikmeyi azaltır. Arızalar tamamen rastgeleyse bakım boşa gider ve gecikme %3-29 artar. Kazanç en az bisiklet fabrikasında: orada 48 günün 13'ünde bakım yapmamak daha iyiydi.

**Arıza modeli:** AI4I 2020 verisinin eğitimde kullanılmayan dörtte birinde (2.500 satır, 85 arıza) arızaların %67'sini yakaladı, alarmlarının %89'u doğruydu. Ortalama kesinliği 0,80 (rastgele tahminde 0,03 olurdu).

### Bu sonuçlar neyi göstermez?

- Bütün arızalar benzetimdir. Bakım ajanının gerçek başarısı ancak gerçek bir fabrikanın verisiyle ölçülebilir.
- Ajanlar her zaman kazanmaz. İki arızalı senaryolarda, fabrikaya göre 200'ün 2 ila 11'inde basit kuraldan kötü sonuç verdiler, çünkü sonraki olayları önceden bilmezler.
- Deneylerde bütün öneriler otomatik onaylandı.
- Tamir süresi arıza anında tahmin olarak verilir; uzarsa ajanlar bunu ancak uzadığı söylenince öğrenir. Yarım kalan işin baştan yapıldığı ve işlerin makineler arasında beklemeden taşındığı varsayılır.

## Çalıştırma

Python 3.10 veya üstü gerekir. PowerShell'de:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m ekran
```

Ekran tarayıcıda açılır ve kısa bir tanıtımla başlar. Günü başlatın, bir makineyi bozun veya acil sipariş ekleyin; ekran hangi işlerin ortada kaldığını ve her birinin neden başka makineye geçtiğini adım adım anlatır, sonunda planın uygulanıp uygulanmayacağına siz karar verirsiniz.

Komut satırından:

| Komut (`.venv\Scripts\python -m reflow fabrikalar/mobilya.yaml` ile başlar) | Ne yapar? |
|---|---|
| `--ariza M1 09:00 60 --konusma` | M1'i saat 09.00'da 60 dakika bozar, ajan mesajlarını gösterir |
| `--deney 200` | Yeniden planlama deneyi |
| `--olay-deneyi 200` | Uzayan tamir ve acil sipariş deneyi |
| `--bakim-deneyi 48` | Bakım ajanı deneyi, üç arıza türüyle |
| `--optimum 24` | OR-Tools karşılaştırması |

Testler: `.venv\Scripts\python -m pytest`. Arıza modelini yeniden eğitmek için `python -m reflow.egitim`, sunucusuz siteyi hazırlamak için `python -m ekran.yayinla KLASOR` kullanılır. Yayındaki sitede aynı Python kodu [Pyodide](https://pyodide.org) ile ziyaretçinin tarayıcısında çalışır.

## Ajanlar nasıl karar veriyor?

Akış, Contract Net Protocol'e dayanır:

1. **Koordinatör**, ortada kalan işleri (bozulan makinenin işleri veya yeni gelen sipariş) uygun makinelere duyurur.
2. **Makine ajanları** işi ne zaman bitireceklerini teklif eder.
3. Koordinatör her teklifi fabrikanın bir kopyasında dener. **Sipariş ajanı** o teklifle ne kadar gecikeceğini bildirir. Bütün fabrikanın gecikmesi en az olan teklif kazanır.
4. Hâlâ geciken siparişler öne alınmak ister. İstek yalnızca toplam gecikmeyi azaltıyorsa kabul edilir.
5. **Takas turunda** siparişler sıralarını ve makinelerini değiştirmeyi önerir. En fazla 4.000 takas denenir, bulunan en iyi plan saklanır. Bu tur aslında merkezi bir aramadır: pazarlık hızlı ve açıklanabilir bir başlangıç planı verir, arama onu iyileştirir.
6. Hiçbir sipariş daha geç bitmiyorsa plan otomatik uygulanır, yoksa **kullanıcıya** sorulur.

**Bakım ajanı**, riskli bir makine yeni işe başlamadan önce uyarır. Koordinatör "şimdi bakım yap" ile "devam et ve arızayı göze al" seçeneklerinin beklenen gecikmesini karşılaştırır. Sensörü olan makinelerde risk, AI4I verisiyle eğitilmiş modelden gelir; olmayanlarda son bakımdan beri geçen çalışma süresinden (Weibull) hesaplanır. Ajan geçmiş günlerden arızaların bu tahmine uyup uymadığını öğrenir; aşınmayla ilgisi yoksa bakım önermeyi bırakır.

Kararlar kural, simülasyon ve makine öğrenmesiyle verilir; dil modeli kullanılmaz.

## Yeni fabrika eklemek

En kolayı ekrandaki **Kendi fabrikanı kur** sayfasıdır; fabrika tarayıcıda saklanır, YAML olarak indirilebilir. Kalıcı eklemek için `fabrikalar/` klasörüne YAML dosyası koymak yeterlidir; ekranda ve testlerde kendiliğinden görünür. Örnek olarak [mobilya.yaml](fabrikalar/mobilya.yaml) dosyasına bakın.

- `hazirlik`: ürün değişince gereken ayar süresi ([tekstil.yaml](fabrikalar/tekstil.yaml))
- `en_cok_bekleme`: ürünün bozulmadan bekleyebileceği süre ([gida.yaml](fabrikalar/gida.yaml))
- Birden fazla iş yapabilen makineler ([otomobil.yaml](fabrikalar/otomobil.yaml))
- `once`: ayrı yapılan parçaların montajda birleşmesi ([bisiklet.yaml](fabrikalar/bisiklet.yaml))
- `akis`: önceki adım bitmeden ürünün sonraki makineye akması ([icecek.yaml](fabrikalar/icecek.yaml))

**Kapsam:** işleri adım adım makinelerden geçen, montajlı veya partiler hâlinde akan fabrikalar. Rafineri gibi hiç durmayan tesisler desteklenmez. `en_cok_bekleme`, montaj ve akışla birlikte kullanılamaz. OR-Tools karşılaştırması hazırlık, bekleme sınırı ve sürekli akış olan fabrikalarda çalışmaz.

## Yapı

| Dosya | Görevi |
|---|---|
| `fabrikalar/` | Fabrika tanımları |
| `reflow/modeller.py`, `yukleyici.py` | Veri modelleri, YAML okuma ve hata denetimi |
| `reflow/simulasyon.py` | Fabrikanın zaman içinde çalışması (SimPy) |
| `reflow/planlama.py` | Basit atama kuralları |
| `reflow/ajanlar.py` | Makine, sipariş ve bakım ajanları, koordinatör, mesajlar |
| `reflow/takas.py`, `hizli.py` | Takas turu ve planları hızlı hesaplama |
| `reflow/tahmin.py`, `egitim.py` | Arıza riski, geçmişten öğrenme ve modelin eğitimi (scikit-learn) |
| `reflow/arizalar.py` | Elle verilen, rastgele ve aşınmaya bağlı arızalar, uzayan tamir |
| `reflow/karsilastirma.py`, `optimum.py` | Deneyler ve OR-Tools karşılaştırması |
| `reflow/oturum.py` | Ekranda izlenen gün: saat, arızalar ve kullanıcı kararları |
| `ekran/gun.py` | Ekranın Python tarafı: istekleri denetler, günü yürütür |
| `ekran/sunucu.py`, `yayinla.py` | Yerel sunucu (FastAPI) ve sunucusuz site |
| `ekran/sayfa/` | Canlı fabrika ekranı (HTML, CSS, JavaScript); yalnızca gösterir, karar vermez |
| `testler/` | Otomatik testler |

## Veri

[AI4I 2020 Predictive Maintenance Dataset](https://doi.org/10.24432/C5HS5C), UCI Machine Learning Repository, CC BY 4.0. Yapay olarak üretilmiş bir veri setidir.
