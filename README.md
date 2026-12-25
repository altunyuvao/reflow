# ReFlow

**Multi-agent factory rescheduling system.**

ReFlow, bir makine bozulduğunda üretim planını yeniden kuran çok ajanlı bir sistem olarak geliştiriliyor. Fabrikalar kodda değil YAML dosyalarında tanımlanır: işleri adım adım makinelerden geçen bir fabrika, kod değiştirmeden eklenebilir.

> Bu bir simülasyondur. Gerçek makinelere bağlanmaz, örnek fabrikaların verileri kurgusaldır.

![ReFlow ekranı: Kesim 1 makinesi bozulmuş, işleri yeniden planlanmış](docs/ekran.png)

## Durum

- [x] **1. Sanal fabrika:** makineler siparişleri adım adım üretir
- [x] **2. Arıza ve basit yeniden planlama:** bozulan makinenin işleri yeniden dağıtılır
- [x] **3. Ajanlar:** teklif ve pazarlıkla karar (Contract Net Protocol)
- [x] **4. Canlı ekran:** makineyi boz, öneriyi onayla veya reddet, sonucu izle
- [ ] **5. Arıza tahmini**
- [ ] **6. Ölçüm:** ajanlar, basit kural ve OR-Tools karşılaştırması
- [ ] **7. Dört farklı fabrika ve demo**

## Çalıştırma

Python 3.10 veya üstü gerekir. PowerShell'de:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m streamlit run ekran/uygulama.py
.venv\Scripts\python -m pytest
```

Aynı işlemler ekran olmadan, komut satırından da yapılabilir:

```powershell
.venv\Scripts\python -m reflow fabrikalar/mobilya.yaml --ariza M1 09:00 60 --konusma
.venv\Scripts\python -m reflow fabrikalar/mobilya.yaml --deney 500
```

Arıza bir siparişi geciktirecekse program planı uygulamadan önce onay ister. `--onayla` sormadan onaylar, `--konusma` ajanların bütün mesajlarını gösterir.

## Ajanlar nasıl karar veriyor?

1. **Koordinatör**, bozulan makinenin işlerini uygun makinelere duyurur.
2. **Makine ajanları** işi ne zaman bitireceklerini teklif eder.
3. Koordinatör her teklifi fabrikanın bir kopyasında dener. **Sipariş ajanı** o teklifle ne kadar gecikeceğini bildirir. Bütün fabrikanın ağırlıklı gecikmesi en az olan teklif kazanır.
4. Hâlâ geciken siparişler öne alınmak ister. İstek yalnızca toplam gecikmeyi azaltıyorsa kabul edilir.
5. Hiçbir sipariş daha geç bitmiyorsa plan otomatik uygulanır, yoksa **kullanıcıya** sorulur. Ret gelirse sıradaki plan önerilir.

Ajanlar kural ve simülasyonla çalışır, dil modeli kullanılmaz. Bakım ajanı, arıza tahminiyle birlikte 5. aşamada eklenecek.

## Sonuç

Mobilya fabrikasında, her birinde 2 arıza olan 500 rastgele senaryo:

| | İlk plana bağlı kal | Basit kural | Ajanlar |
|---|---|---|---|
| Ortalama ağırlıklı gecikme | 762 | 542 | **426** |

Ajanlar toplam gecikmeyi ilk plana göre %44, basit kurala göre %21 azalttı. Basit kurala göre 332 senaryoda daha iyi, 155 senaryoda aynı, 13 senaryoda daha kötüydüler. Tek arızada ajanlar basit kuraldan kötü sonuç vermez, çünkü onun planını da denerler. Birden çok arızada bu garanti yoktur: ajanlar ikinci arızayı önceden bilmez.

**Varsayımlar:** Deneyde bütün planlar onaylanır, onay beklerken zaman geçmez. Tamir süresi arıza anında bilinir. Yarım kalan iş baştan yapılır. İşler makineler arasında beklemeden taşınır.

## Yapı

| Dosya | Görevi |
|---|---|
| `fabrikalar/` | Fabrika tanımları |
| `reflow/modeller.py` | Makine, ürün, sipariş ve iş |
| `reflow/yukleyici.py` | YAML okuma ve hata denetimi |
| `reflow/planlama.py` | İşin hangi makineye gideceğini seçen kurallar |
| `reflow/simulasyon.py` | Fabrikanın zaman içinde çalışması ve sonuç ölçüleri |
| `reflow/arizalar.py` | Elle verilen ve rastgele arızalar |
| `reflow/ajanlar.py` | Makine ve sipariş ajanları, koordinatör, mesajlar |
| `reflow/karsilastirma.py` | İlk plan, basit kural ve ajanları aynı arızalarda karşılaştırma |
| `reflow/oturum.py` | Ekranda izlenen gün: saat, arızalar ve kullanıcı kararları |
| `ekran/uygulama.py` | Streamlit ekranı; yalnızca gösterir, karar vermez |
| `testler/` | Otomatik testler |

**Ana başarı ölçüsü** ağırlıklı gecikmedir: her sipariş için `gecikme dakikası × öncelik` toplanır, düşük olan iyidir.
