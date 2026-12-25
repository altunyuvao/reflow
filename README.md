# ReFlow

**Multi-agent factory rescheduling system.**

ReFlow, bir makine bozulduğunda üretim planını yeniden kuran çok ajanlı bir sistem olarak geliştiriliyor. Fabrikalar kodda değil YAML dosyalarında tanımlanır: işleri adım adım makinelerden geçen bir fabrika, kod değiştirmeden eklenebilir.

> Bu bir simülasyondur. Gerçek makinelere bağlanmaz, örnek fabrikaların verileri kurgusaldır.

## Durum

- [x] **1. Sanal fabrika:** makineler siparişleri adım adım üretir
- [x] **2. Arıza ve basit yeniden planlama:** bozulan makinenin işleri yeniden dağıtılır
- [ ] **3. Ajanlar:** teklif ve pazarlıkla karar (Contract Net Protocol)
- [ ] **4. Canlı ekran**
- [ ] **5. Arıza tahmini**
- [ ] **6. Ölçüm:** ajanlar, basit kural ve OR-Tools karşılaştırması
- [ ] **7. Dört farklı fabrika ve demo**

## Çalıştırma

Python 3.10 veya üstü gerekir. PowerShell'de:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m reflow fabrikalar/mobilya.yaml
.venv\Scripts\python -m pytest
```

Makine bozmak ve rastgele arıza deneyi yapmak için:

```powershell
.venv\Scripts\python -m reflow fabrikalar/mobilya.yaml --ariza M1 09:00 60
.venv\Scripts\python -m reflow fabrikalar/mobilya.yaml --deney 500
```

## İlk sonuç

Mobilya fabrikasında, her birinde 2 arıza olan 500 rastgele senaryo:

| | İlk plana bağlı kal | Yeniden planla |
|---|---|---|
| Ortalama ağırlıklı gecikme | 762 | 542 (%29 daha az) |

Yeniden planlama 368 senaryoda daha iyi, 107 senaryoda aynı, 25 senaryoda daha kötü sonuç verdi. Kötüleşmenin nedeni henüz incelenmedi. Kural her işi tek tek değerlendirir, bütün plana ve sipariş önceliğine bakmaz.

**Varsayımlar:** Tamir süresi arıza anında bilinir. Yarım kalan iş baştan yapılır. İşler makineler arasında beklemeden taşınır.

## Yapı

| Dosya | Görevi |
|---|---|
| `fabrikalar/` | Fabrika tanımları |
| `reflow/modeller.py` | Makine, ürün, sipariş ve iş |
| `reflow/yukleyici.py` | YAML okuma ve hata denetimi |
| `reflow/planlama.py` | İşin hangi makineye gideceğini seçen kurallar |
| `reflow/simulasyon.py` | Fabrikanın zaman içinde çalışması ve sonuç ölçüleri |
| `reflow/arizalar.py` | Elle verilen ve rastgele arızalar |
| `reflow/karsilastirma.py` | İlk plan ile yeniden planı aynı arızalarda karşılaştırma |
| `testler/` | Otomatik testler |

**Ana başarı ölçüsü** ağırlıklı gecikmedir: her sipariş için `gecikme dakikası × öncelik` toplanır, düşük olan iyidir.
