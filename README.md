# ReFlow

**Multi-agent factory rescheduling system.** When a machine breaks down, software agents negotiate a new production plan. A maintenance agent predicts failures and schedules repairs before they happen.

Bir fabrikada makine bozulunca siparişler gecikmesin diye üretim planını yeniden kuran çok ajanlı bir sistem. Makineler iş için teklif verir, siparişler gecikmeye itiraz eder, bakım ajanı arızayı önceden tahmin eder, koordinatör karar verir. Bir sipariş gecikecekse son söz kullanıcınındır.

![ReFlow demosu: makine bozulur, ajanlar yeni plan önerir, kullanıcı onaylar](docs/demo.gif)

> Bu bir simülasyondur. Gerçek makinelere bağlanmaz, örnek fabrikaların verileri kurgusaldır.

## Sonuçlar

Aynı kod, yalnızca ayar dosyası değiştirilerek dört farklı fabrikada çalışır. Ölçü **ağırlıklı gecikmedir**: her sipariş için `gecikme dakikası × öncelik` toplanır, düşük olan iyidir.

**Yeniden planlama:** fabrika başına 500 rastgele senaryo, her birinde 2 arıza.

| Fabrika | İlk plana bağlı kal | Basit kural | Ajanlar | İlk plana göre |
|---|---|---|---|---|
| Mobilya (5 makine, 20 sipariş) | 761 | 542 | **426** | %44 daha az |
| Tekstil (6 makine, 24 sipariş) | 574 | 339 | **223** | %61 daha az |
| Gıda (7 makine, 24 sipariş) | 661 | 202 | **136** | %79 daha az |
| Otomobil parçası (10 makine, 40 sipariş) | 504 | 133 | **90** | %82 daha az |

**Bakım ajanı:** fabrika başına 200 rastgele gün, makineler aşındıkça bozuluyor. İki durumda da arızadan sonra ajanlar yeniden planlıyor.

| Fabrika | Gecikme, bakım ajanı yok | Gecikme, bakım ajanı var | Günlük arıza |
|---|---|---|---|
| Mobilya | 240 | **42** | 2,08 → 0,34 |
| Tekstil | 94 | **37** | 2,21 → 0,61 |
| Gıda | 94 | **31** | 2,08 → 0,89 |
| Otomobil parçası | 111 | **25** | 4,01 → 1,77 |

**En iyi plana uzaklık:** aynı arıza anı OR-Tools CP-SAT ile de çözüldü. Fabrika başına 24 senaryo, her birinde 1 arıza, çözücüye en fazla 10 saniye.

| Fabrika | Basit kural | Ajanlar | OR-Tools | Ajanlar OR-Tools'a eşit |
|---|---|---|---|---|
| Mobilya | 253,8 | 194,6 | **159,3** | 24 senaryonun 14'ü |
| Otomobil parçası | 35,7 | 30,9 | **20,0** | 24 senaryonun 15'i |

Ajanlar ortalama yaklaşık 0,05 saniyede karar verir, ama OR-Tools daha iyi planlar bulur. OR-Tools en iyi planı mobilyada 17, otomobilde 23 senaryoda kanıtladı.

**Arıza modeli:** AI4I 2020 verisinin eğitimde kullanılmayan dörtte birinde (2.500 satır, 85 arıza) arızaların %67'sini yakaladı, alarmlarının %89'u doğruydu. Ortalama kesinliği 0,80 (rastgele tahminde 0,03 olurdu).

### Bu sonuçlar neyi göstermez?

- Bakım deneyindeki arızalar, modelin eğitildiği veri setinin yayımlanmış kurallarıyla üretildi. Gerçek bir fabrikada kazanç daha düşük olabilir.
- Ajanlar her zaman kazanmaz. İki arızalı senaryolarda, fabrikaya göre 500'ün 7 ila 17'sinde basit kuraldan kötü sonuç verdiler, çünkü ikinci arızayı önceden bilmezler.
- Deneylerde bütün öneriler otomatik onaylandı.
- Tamir süresinin arıza anında bilindiği, yarım kalan işin baştan yapıldığı ve işlerin makineler arasında beklemeden taşındığı varsayılır.

## Çalıştırma

Python 3.10 veya üstü gerekir. PowerShell'de:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m ekran
```

Ekran tarayıcıda açılır. Günü başlatın, sahada bir makineye tıklayıp bozun ve ajanların planına karar verin.

Komut satırından:

| Komut (`.venv\Scripts\python -m reflow fabrikalar/mobilya.yaml` ile başlar) | Ne yapar? |
|---|---|
| `--ariza M1 09:00 60 --konusma` | M1'i saat 09.00'da 60 dakika bozar, ajan mesajlarını gösterir |
| `--deney 500` | Yeniden planlama deneyi |
| `--bakim-deneyi 200` | Bakım ajanı deneyi |
| `--optimum 24` | OR-Tools karşılaştırması |

Testler: `.venv\Scripts\python -m pytest`

## Ajanlar nasıl karar veriyor?

Akış, Contract Net Protocol'e dayanır:

1. **Koordinatör**, bozulan makinenin işlerini uygun makinelere duyurur.
2. **Makine ajanları** işi ne zaman bitireceklerini teklif eder.
3. Koordinatör her teklifi fabrikanın bir kopyasında dener. **Sipariş ajanı** o teklifle ne kadar gecikeceğini bildirir. Bütün fabrikanın gecikmesi en az olan teklif kazanır.
4. Hâlâ geciken siparişler öne alınmak ister. İstek yalnızca toplam gecikmeyi azaltıyorsa kabul edilir.
5. Hiçbir sipariş daha geç bitmiyorsa plan otomatik uygulanır, yoksa **kullanıcıya** sorulur.

**Bakım ajanı**, riskli bir makine yeni işe başlamadan önce uyarır. Koordinatör "şimdi bakım yap" ile "devam et ve arızayı göze al" seçeneklerinin beklenen gecikmesini karşılaştırır. Sensörü olan makinelerde risk, AI4I verisiyle eğitilmiş modelden gelir; olmayanlarda son bakımdan beri geçen çalışma süresinden (Weibull) hesaplanır.

Kararlar kural, simülasyon ve makine öğrenmesiyle verilir; dil modeli kullanılmaz.

## Yeni fabrika eklemek

`fabrikalar/` klasörüne yeni bir YAML dosyası koymak yeterlidir; ekranda ve testlerde kendiliğinden görünür. Örnek olarak [mobilya.yaml](fabrikalar/mobilya.yaml) dosyasına bakın.

- `hazirlik`: ürün değişince gereken ayar süresi ([tekstil.yaml](fabrikalar/tekstil.yaml))
- `en_cok_bekleme`: ürünün bozulmadan bekleyebileceği süre ([gida.yaml](fabrikalar/gida.yaml))
- Birden fazla iş yapabilen makineler ([otomobil.yaml](fabrikalar/otomobil.yaml))

**Kapsam:** işleri adım adım makinelerden geçen fabrikalar. Rafineri gibi sürekli akan üretim ve montajda parça birleştirme desteklenmez. OR-Tools karşılaştırması hazırlık ve bekleme sınırı olan fabrikalarda çalışmaz.

## Yapı

| Dosya | Görevi |
|---|---|
| `fabrikalar/` | Fabrika tanımları |
| `reflow/modeller.py`, `yukleyici.py` | Veri modelleri, YAML okuma ve hata denetimi |
| `reflow/simulasyon.py` | Fabrikanın zaman içinde çalışması (SimPy) |
| `reflow/planlama.py` | Basit atama kuralları |
| `reflow/ajanlar.py` | Makine, sipariş ve bakım ajanları, koordinatör, mesajlar |
| `reflow/tahmin.py` | Arıza riski modeli (scikit-learn) |
| `reflow/arizalar.py` | Elle verilen, rastgele ve aşınmaya bağlı arızalar |
| `reflow/karsilastirma.py`, `optimum.py` | Deneyler ve OR-Tools karşılaştırması |
| `reflow/oturum.py` | Ekranda izlenen gün: saat, arızalar ve kullanıcı kararları |
| `ekran/sunucu.py`, `ekran/sayfa/` | Canlı fabrika ekranı (FastAPI, HTML, JavaScript); yalnızca gösterir, karar vermez |
| `testler/` | Otomatik testler |

## Veri

[AI4I 2020 Predictive Maintenance Dataset](https://doi.org/10.24432/C5HS5C), UCI Machine Learning Repository, CC BY 4.0. Yapay olarak üretilmiş bir veri setidir.
