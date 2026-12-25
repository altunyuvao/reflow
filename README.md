# ReFlow

**Multi-agent factory rescheduling system.**

ReFlow, bir makine bozulduğunda üretim planını yeniden kuran çok ajanlı bir sistem olarak geliştiriliyor. Fabrikalar kodda değil YAML dosyalarında tanımlanır: işleri adım adım makinelerden geçen bir fabrika, kod değiştirmeden eklenebilir.

> Bu bir simülasyondur. Gerçek makinelere bağlanmaz, örnek fabrikaların verileri kurgusaldır.

## Durum

- [x] **1. Sanal fabrika:** makineler siparişleri adım adım üretir
- [ ] **2. Arıza ve basit yeniden planlama**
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

## Yapı

| Dosya | Görevi |
|---|---|
| `fabrikalar/` | Fabrika tanımları |
| `reflow/modeller.py` | Makine, ürün, sipariş ve iş |
| `reflow/yukleyici.py` | YAML okuma ve hata denetimi |
| `reflow/planlama.py` | İşin hangi makineye gideceğini seçen kurallar |
| `reflow/simulasyon.py` | Fabrikanın zaman içinde çalışması ve sonuç ölçüleri |
| `testler/` | Otomatik testler |

**Ana başarı ölçüsü** ağırlıklı gecikmedir: her sipariş için `gecikme dakikası × öncelik` toplanır, düşük olan iyidir.
