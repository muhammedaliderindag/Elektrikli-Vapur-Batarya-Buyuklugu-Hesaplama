# İlerleme Raporu 1 "Sonraki Adımlar": yapılanlar ve sonuçlar

İlerleme Raporu 1'in 8. bölümündeki beş adımın durumu ve modelin güncel sonuçları. Gerçek tarife, iskele konumları ve hat uzunlukları
kullanıldı; enerji, filo ve maliyet verisi sentetik (ayrıntı: [SENTETIK_VERI.md](SENTETIK_VERI.md)).
Bu sayılar yöntemin gerçek tarife ölçeğinde çalıştığını gösterir, İstanbul için öneri değildir.

Sayılar İlerleme Raporu 2'dekilerden farklıdır. Neyin neden değiştiği: [RAPOR3_DOGRULAMA.md](RAPOR3_DOGRULAMA.md).

| # | Rapordaki adım | Durum | Çıktı |
| --- | --- | --- | --- |
| 1 | Kış tarifesini tabloya dökmek | Yapıldı (gerçek veri) | `data/islenmis/seferler.csv` |
| 2 | İskele verilerini ve iskeleler arası mesafeleri çıkarmak | Yapıldı (konum ve tarifedeki hat uzunlukları gerçek) | `iskeleler.csv`, `hat_mesafeleri.csv`, `mesafe_matrisi_nm.csv` |
| 3 | Hangi seferi hangi geminin yaptığını ve sefer enerjilerini hesaplamak | Yapıldı (sentetik) | `sefer_zinciri.csv`, `sefer_enerji.csv` |
| 4 | Modeli gerçek verinin bir kısmıyla çalıştırmak | Yapıldı: 3 alt ağ + tüm ağ | `cikti/tarife_sentetik/` |
| 5 | AIS alıcısını kurmak | Donanım TÜBİTAK sonucuna bağlı; işleme hattı sentetik AIS ile hazır | `ais_kayit_sentetik.csv.gz` |

## 1. Kış tarifesi

* 29 hat, 40 iskele. Kapsam içi tablolardaki 2.908 saat hücresinin tamamı sefere eşlendi. Kapsam dışı bırakılan 215 hücre
  (Tuzla–Pendik–Büyükada, Boğaz Turları, arabalı İstinye–Çubuklu) sayılınca **tarifenin tamamının %93,1'i** aktarılmış oluyor:
  önerideki %95 hedefi bütün tarifeye göre **tutmuyor**, yalnızca proje kapsamındaki hatlara göre tutuyor.
* Hafta içi 669 gemi hareketi / 1.893 iskele-iskele bacak; cumartesi 621 / 1.778; pazar 582 / 1.642.
* Varış saatlerinin 1.029'u doğrudan tarifeden, 3.380'i "sonraki kalkış − 1 dk", 904'ü sentetik
  (aynı iskele çiftinin tarifedeki medyan süresi ya da mesafe modeli).

## 2. İskeleler ve mesafeler

KML'deki 56 yer iminden arabalı iskeleler çıkarılıp çok yanaşmalı iskeleler birleştirilince
46 iskele kaldı; kış tarifesinde 40'ı kullanılıyor (şarj adayı). Tarifedeki 102 iskele çiftinin hepsinin uzunluğu İBB'nin
deniz ulaşım hatları çiziminden ölçüldü. Kuş uçuşuna göre kestirim yalnızca boş seyirlerde kullanılıyor.

## 3. Sefer zincirleri ve enerji

* Hafta içi filo: **69 gemi** (büyük 42, orta 14, küçük 13), 18 boş seyir. Kesin en az filo
  67; tarifede aynı anda seferde olan gemi sayısı en çok 51. Gerçek filodan (~30 vapur) büyük:
  sınıflar arası paylaşım ve gerçek gemi-sefer eşleşmesi bilinmediği için. **En önemli belirsizlik.**
* Bacak enerjisi: trapez hız profili + P ∝ v³ + otel yükü. İskelede beklerken çekilen otel yükü ayrıca sayılıyor.

## 4. Model sonuçları (temel senaryo E-LFP-H10-M0)

Bütün sonuçlar üç gün tipini birlikte çözen modelden gelir: ünite ve batarya kararı ortaktır, işletme gideri 251 hafta içi, 52 cumartesi,
62 pazar ve tatil günüyle ağırlıklıdır. "Bacak" üç günün toplamıdır ve boş seyirleri içerir.

| Ağ | İskele | Gemi | Bacak | MILP süresi | Z, milyon TL/yıl | Üniteli iskele | Batarya, kWh | Elektrikli sefer | GA-ihtiyaç farkı, ort. / en kötü | GA-maks farkı, ort. / en kötü |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haliç | 12 | 6 | 1.099 | 13 s | 43,6 | 3 (%25) | orta 1.000 | %100 | %0 / %0 | %0 / %0 |
| Adalar | 11 | 14 | 923 | 37 s | 186,6 | 7 (%63,6) | büyük 1.500, küçük 250 | %99,03 | %0,60 / %0,60 | %0,58 / %0,60 |
| Merkez | 6 | 13 | 1.130 | 22 s | 116,7 | 4 (%66,7) | büyük 1.000 | %100 | %0 / %0 | %0 / %0 |
| **Tüm ağ** | 40 | 69 | 5.364 | 68 s | 776,7 | 18 (%45) | büyük 2.000, orta 1.250, küçük 750 | %99,87 | **%1,61** / %12,22 | %1,43 / %11,97 |

* MILP (HiGHS) dört ağı da en iyi olarak kanıtladı. Süreler bilgisayar başka hesaplar da yaparken ölçüldü; boş bilgisayarda daha kısadır.
* 4 MILP ve 240 GA çözümünün hepsi bağımsız kontrol betiğinden geçti (kısıt (1)–(7) ve batarya üst sınırı).
* **İkincil hipotez destekleniyor.** Öneri, MILP optimumunun bilindiği alt ağlarda ortalama farkın %5'in altında kalmasını istiyor; ortalama en çok %0,60.
* Tüm ağda ortalama da %5'in altında, ama her iki kuralda 30 çalıştırmanın 3'ü %5'i aşıyor ve en kötüsü %12. Tek bir GA çalıştırmasına
  güvenilmemeli; en iyi çalıştırma MILP ile aynı sonucu buluyor.
* Rapor 2'deki "yalnızca ihtiyaç kuralı hipotezi sağlıyor" sonucu artık geçerli değil. Gece şarjının elektriği maliyete girince gün sonunda fazladan
  şarj etmenin cezası kalkıyor ve iki kural neredeyse aynı sonucu veriyor.
* Yıllık CO₂ (tüm ağ): dizel referansı 34.975 t, elektrikli işletme 27.745 t, azaltım **7.229 t/yıl** (%20,7). Azaltım, şebeke emisyon
  faktörünün (2024: 0,462 kg/kWh) yüksekliği nedeniyle sınırlı.

### Gün tipleri

| Karar | Ünite | Büyük / orta / küçük, kWh | Elektrikli sefer: hafta içi / cumartesi / pazar | Yıl | Ceza hariç maliyet | Z, ceza dahil |
| --- | --- | --- | --- | --- | --- | --- |
| Yalnızca hafta içine göre | 16 (%40) | 2.000 / 1.250 / 750 | %100 / %99,6 / %94,0 | %99,03 | 700,6 | 1.222,8 |
| **Üç güne göre (ana sonuç)** | **18 (%45)** | **2.000 / 1.250 / 750** | **%100 / %99,9 / %99,3** | **%99,87** | **717,3** | **776,7** |
| Üç güne göre, en fazla 8 ünite | 8 (%20) | 3.000 / 1.500 / 750 | %99,7 / %99,6 / %97,0 | %99,30 | 876,9 | 1.018,0 |

Maliyetler milyon TL/yıl; üç çözüm de en iyi olarak kanıtlandı. Pazar günü gemi sayısı azdır, gemi başına sefer artar. Bu yüzden yalnızca
hafta içine göre seçilen karar pazar günü 11 gemiye yetmiyor. Ana kararda da pazar günü 2 gemide günde 916 kWh açık kalıyor; model bunu kapatmak
yerine cezasını ödüyor.

### Bataryayla yapılamayan seferler

Liste: `cikti/tarife_sentetik/yapilamayan_seferler.csv` (hat, saat, gemi, eksik kWh, neden). Panelde seçili karar için Hesap sayfasındadır. Neden, tek başına değişse o bacağı
elektrikli yapacak şeydir; birden çok olabilir. Batarya bir kez alt sınıra inince geminin sonraki bacakları da genellikle listeye girer.

| Karar | Hafta içi / cumartesi / pazar bacak | Nerede | Neden |
| --- | --- | --- | --- |
| 18 ünite (ana sonuç) | 0 / 2 / 12 | 3 gemi-gün, hepsi H16 | 14'ünde hem batarya küçük hem bekleme kısa: 3.000 kWh batarya ya da daha uzun bekleme yeter, daha çok ünite yetmez |
| En fazla 8 ünite | 5 / 8 / 49 | 12 gemi-gün, 9 hat; en çok H21 (26) ve H20 (12) | 62'sinde ünite yok ya da zayıf, 56'sında ayrıca bekleme kısa; bataryalar zaten sınıfın üst sınırında |

### Temel hipotez (ödünleşim eğrisi, tüm ağ)

| En fazla ünite | İskele oranı | Elektrikli sefer | Elektrikli gemi hareketi | Z, milyon TL/yıl |
| --- | --- | --- | --- | --- |
| 0 | %0 | %64,7 | %59,8 | 19.772,6 |
| 2 | %5 | %81,7 | %79,0 | 7.332,8 |
| 4 | %10 | %92,9 | %89,5 | 4.010,4 |
| 6 | %15 | %97,1 | %97,3 | 1.896,0 |
| **8** | **%20** | **%99,3** | **%98,9** | **1.018,0** |
| 10 | %25 | %99,2 | %98,8 | 893,5 |
| 12 | %30 | %99,8 | %99,7 | 801,0 |
| 14 | %35 | %99,9 | %99,9 | 790,0 |
| 16 | %40 | %99,9 | %99,9 | 780,1 |
| 18 (sınırsız) | %45 | %99,9 | %99,9 | 776,7 |

"Elektrikli sefer" bacakları sayar. "Elektrikli gemi hareketi", bütün bacakları bataryayla yapılabilen hareketlerin oranıdır ve genellikle daha katıdır.

* **Temel hipotez destekleniyor.** 8 üniteyle (iskelelerin %20'si) seferlerin %99,3'ü tam elektrikli. %80 hedefi 2 üniteyle (%5) aşılıyor.
* **Dayandığı varsayım:** öneri (kısıt 7) her geminin sabah dolu olduğunu kabul ediyor, ünitesiz iskelede gecelese de. Ünitesiz iskelede geceleyen gemiler hiç şarj olmasaydı
  aynı 8 üniteli karar %92,8 verirdi; hipotez yine sağlanırdı (tam elektrikli 8 senaryoda en az %91,1). Ayrıntı: [DOGRULAMA_VE_DUYARLILIK.md](DOGRULAMA_VE_DUYARLILIK.md).
* Maliyet daha yavaş düşüyor: %20 sınırında Z, sınırsız çözümün 1,3 katı. 8 üniteyle bütün sınıflarda en büyük batarya gerekiyor.
* Ünite yokken oran %64,7; bu oran da gemilerin gece ünitesiz iskelelerde dolduğu varsayımından geliyor. Rapor 2'deki "ünite olmadan da yüksek" yorumu geçersiz.

### 16 senaryo (Ek 3, tüm ağ, MILP)

`senaryolar_yillik.csv`; `python scripts/hafta_sonu.py --senaryolar`. Oranlar yıllık, maliyet milyon TL/yıl:

| Senaryo | Ünite | Büyük / orta / küçük, kWh | Elektrikli sefer | Pazar | Z | CO₂ azaltımı, t/yıl | 8 üniteyle elektrikli sefer | 8 üniteyle en iyiden en çok |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E-LFP-H10-M0 | 18 | 2.000 / 1.250 / 750 | %99,87 | %99,3 | 776,7 | 7.229 | %99,30 | %0 |
| E-LFP-H10-M+ | 18 | 2.000 / 1.250 / 750 | %99,87 | %99,3 | 871,2 | 7.229 | %99,30 | %0 |
| E-LFP-H20-M0 | 17 | 2.000 / 1.500 / 750 | %99,78 | %98,7 | 870,9 | 7.742 | %98,78 | %0 |
| E-LFP-H20-M+ | 17 | 2.000 / 1.500 / 750 | %99,78 | %98,7 | 968,5 | 7.742 | %98,78 | %0 |
| E-NMC-H10-M0 | 20 | 2.000 / 1.250 / 500 | %99,87 | %99,3 | 973,8 | 7.229 | %99,61 | %0 |
| E-NMC-H10-M+ | 20 | 2.000 / 1.250 / 500 | %99,84 | %99,3 | 1.107,4 | 7.229 | %99,61 | %0 |
| E-NMC-H20-M0 | 18 | 2.000 / 1.250 / 500 | %99,74 | %98,7 | 1.067,0 | 7.742 | %99,22 | %0 |
| E-NMC-H20-M+ | 18 | 2.000 / 1.250 / 500 | %99,74 | %98,7 | 1.202,6 | 7.742 | %99,22 | %0 |
| H-LFP-H10-M0 | 19 | 750 / 500 / 250 | %78,58 | %68,8 | 516,4 | 6.226 | %53,38 | %6,0 |
| H-LFP-H10-M+ | 19 | 750 / 500 / 250 | %78,49 | %68,5 | 553,9 | 6.212 | %52,74 | %2,0 |
| H-LFP-H20-M0 | 19 | 750 / 500 / 250 | %75,62 | %66,8 | 557,8 | 6.496 | %68,82 | %5,8 |
| H-LFP-H20-M+ | 19 | 750 / 500 / 250 | %75,54 | %66,5 | 595,7 | 6.482 | %58,50 | %5,5 |
| H-NMC-H10-M0 | 19 | 500 / 250 / 250 | %64,43 | %57,6 | 566,2 | 5.610 | %49,32 | %3,4 |
| H-NMC-H10-M+ | 19 | 500 / 250 / 250 | %64,00 | %56,9 | 603,7 | 5.595 | %49,52 | %1,0 |
| H-NMC-H20-M0 | 19 | 500 / 250 / 250 | %60,68 | %54,6 | 612,5 | 5.792 | %46,18 | %4,2 |
| H-NMC-H20-M+ | 19 | 500 / 250 / 250 | %60,68 | %54,6 | 650,1 | 5.792 | %45,92 | %2,3 |

**Hipotez senaryolarda.** Öneri, "Ri en fazla %20 iken Re en az %80 olan bir çözüm bulunursa" hipotezi desteklenmiş sayıyor:

* **Tam elektrikli 8 senaryo:** 8 ünitelik en ucuz çözüm seferlerin en az %98,8'ini elektrikli yapıyor. Destekleniyor.
* **Hibrit 8 senaryo:** Böyle bir çözüm var. Aynı koşullardaki tam elektrikli senaryonun 8 ünitelik kararı hibritte de seferlerin %98,8–99,6'sını elektrikli
  yapıyor. Ama **en ucuz çözüm bunu seçmiyor**: 8 üniteyle oran %46–69, ünite sınırı olmadan bile %61–79. Dizelle tamamlamak (13,1 TL/kWh) daha büyük
  batarya almaktan ucuz. %99'luk çözüm, 8 ünitelik en ucuz hibrit çözümden %51–115 pahalı (`dogrulama.json`, `hibrit_hipotez`). %80'i sağlayan
  en ucuz hibrit çözüm ayrıca aranmadı; ek maliyeti bundan düşük olabilir.
* Raporda iki sonuç birlikte yazılmalı: teknik olarak yetiyor, maliyetle bakınca hibritte tercih edilmiyor.

Diğer sonuçlar:

* Hibritte elektrikli sefer oranı düşük görünse de enerjinin çoğu elektrikten geliyor: temel maliyetle ünite sınırı yokken %69–83. Bir bacakta az miktarda dizel
  kullanılınca o bacak elektrikli sayılmıyor.
* 8 üniteli hibrit çözümler 15 dakikalık süre sınırında durdu; en iyi çözümden en çok %6 pahalı olabilirler. Maliyeti çok yakın çözümlerin elektrikli
  sefer oranı belirgin farklı olabildiği için bu 8 oran kesin sayı gibi yazılmamalı. Diğer 24 çözüm en iyi olarak kanıtlandı.
* 15 iskele, ünite sınırı olmadan çözülen bütün senaryolarda seçiliyor: Anadolu Kavağı, Aşiyan, Beşiktaş, Beykoz, Bostancı, Büyükada,
  Eminönü, Eyüp Sultan, Heybeliada, Kabataş, Kadıköy, Maltepe, Rumeli Kavağı, Sarıyer, Üsküdar.
* NMC, LFP'den tam elektrikli senaryolarda %22,5–27,1, hibritte %9,0–9,8 pahalı.

## 5. AIS

Donanım kurulamadı. Önerideki 300 sefer hedefi kadar sentetik AIS kaydı (her sınıftan 100 bacak,
29.774 mesaj) üretilip Ek 4 kalite kontrol kurallarından geçirildi; kurallar ve süre ölçümü
çalışıyor (97 aykırı mesaj elendi, 11 bacak boşluk nedeniyle dışarıda, süre MAPE %8,5). Bu bir
**hat sınaması**dır; enerji modeli doğrulaması gerçek kayıt gerektirir.

## Sonraki dönem

Yalnızca yazılımla yapılabilecek işler: [EKSIKLER.md](EKSIKLER.md). Dışarıdan veri bekleyenler:

1. Şehir Hatları'ndan ya da AIS'ten gerçek gemi-sefer eşleşmesi: filo büyüklüğü (69 → ~30) batarya maliyetini en çok değiştirecek girdi.
2. Gemi sınıfı teknik verisi (çekilen güç, otel yükü, batarya için yer ve ağırlık sınırı).
