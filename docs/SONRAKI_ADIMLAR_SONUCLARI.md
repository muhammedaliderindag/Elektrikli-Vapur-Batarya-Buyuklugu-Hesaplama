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
62 pazar ve tatil günüyle ağırlıklıdır. "Bacak" üç günün toplamıdır ve boş seyirleri içerir. Gemi geceyi üniteli bir iskelede geçirir ve yalnızca orada
şarj olur; batarya ömrü günlük kullanıma göre en çok 10 yıldır (varsayımlar: [SENTETIK_VERI.md](SENTETIK_VERI.md)).

| Ağ | İskele | Gemi | Bacak | MILP süresi | En iyiden en çok | Z, milyon TL/yıl | Ünite | Büyük / orta / küçük, kWh | Elektrikli sefer | Elektrikli gemi hareketi | CO₂ azaltımı, t/yıl | GA fark, ort. / en kötü |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haliç | 12 | 6 | 1.099 | 18 s | %0 | 50,2 | 3 (%25) | 1.000 | %100 | %100 | 430 | %0 / %0 |
| Adalar | 11 | 14 | 923 | 22 s | %0 | 222,4 | 7 (%63,6) | 2.000 / 250 | %100 | %100 | 2.046 | %0 / %0 |
| Merkez | 6 | 13 | 1.130 | 24 s | %0 | 159,9 | 4 (%66,7) | 1.000 | %100 | %100 | 1.863 | %0 / %0 |
| **Tüm ağ** | 40 | 69 | 5.364 | 270 s | %0 | 834,2 | 18 (%45) | 2.500 / 1.250 / 750 | %99,96 | %99,97 | 6.866 | %1,18 / %6,09 |

* MILP (HiGHS) dört ağı da en iyi olarak kanıtladı. Süreler bilgisayar başka hesaplar da yaparken ölçüldü; boş bilgisayarda daha kısadır.
* 4 MILP ve 120 GA çözümünün hepsi bağımsız kontrol betiğinden geçti (kısıt (1)–(6), gece kısıtları ve batarya üst sınırı).
* **İkincil hipotez destekleniyor.** Öneri, MILP optimumunun bilindiği alt ağlarda ortalama farkın %5'in altında kalmasını istiyor; üç alt ağda da fark %0.
* Tüm ağda ortalama fark %1,18, en kötü çalıştırmada %6,09. Tek bir GA çalıştırmasına güvenilmemeli; en iyi çalıştırma MILP ile aynı sonucu buluyor.
* GA artık tek şarj kuralıyla ("ihtiyaç") çalışıyor. Maliyet yalnızca karşılanamayan enerjiye bağlı olduğu için "maks" kuralı aynı maliyeti verir; ikinci 120 çalıştırma yeni bilgi vermez.
* Yıllık CO₂ (tüm ağ): dizel referansı 34.975 t, elektrikli işletme 28.108 t, azaltım **6.866 t/yıl** (%19,6). Azaltım, şebeke emisyon
  faktörünün (2024: 0,462 kg/kWh) yüksekliği nedeniyle sınırlı.

### Gün tipleri

| Karar | Ünite | Büyük / orta / küçük, kWh | Hafta içi / cumartesi / pazar | Yıl | Ceza hariç, milyon TL | Z, milyon TL | CO₂ azaltımı, t/yıl |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Yalnızca hafta içine göre | 18 | 2.000 / 1.250 / 750 | %100 / %99,4 / %93,8 | %98,97 | 764,5 | 1.320,4 | 6.809 |
| **Üç güne göre (ana sonuç)** | 18 | 2.500 / 1.250 / 750 | %100 / %100 / %99,8 | %99,96 | 815,6 | 834,2 | 6.866 |
| Üç güne göre, en fazla 8 ünite | 8 | 3.000 / 1.500 / 750 | %99,6 / %99,4 / %96,7 | %99,11 | 892,9 | 1.143,2 | 5.929 |

Üç çözüm de en iyi olarak kanıtlandı. Pazar günü gemi sayısı azdır, gemi başına sefer artar. Bu yüzden yalnızca hafta içine göre seçilen kararda
pazar günü oran %93,8'e iniyor. Ana kararda da pazar günü 1 gemide günde 301 kWh açık kalıyor; model bunu kapatmak yerine cezasını ödüyor.

### Bataryayla yapılamayan seferler

Liste: `cikti/tarife_sentetik/yapilamayan_seferler.csv` (hat, saat, gemi, eksik kWh, neden). Panelde seçili karar için Hesap sayfasındadır. Neden, tek başına değişse o bacağı
elektrikli yapacak şeydir; birden çok olabilir. Batarya bir kez alt sınıra inince geminin sonraki bacakları da genellikle listeye girer.

| Karar | Hafta içi / cumartesi / pazar bacak | Nerede | Neden |
| --- | --- | --- | --- |
| 18 ünite (ana sonuç) | 0 / 0 / 4 | 1 gemi-gün, H16 | 4'ünde de hem batarya küçük hem bekleme kısa: 3.000 kWh batarya ya da daha uzun bekleme yeter, daha çok ünite yetmez |
| En fazla 8 ünite | 8 / 10 / 55 | 13 gemi-gün, 10 hat; en çok H21 (26) ve H20 (13) | 73'ünde ünite yok ya da zayıf, 60'ında ayrıca bekleme kısa; bataryalar zaten sınıfın üst sınırında |

### Temel hipotez (ödünleşim eğrisi, tüm ağ)

| En fazla ünite | Ri | Elektrikli sefer | Elektrikli gemi hareketi | Z, milyon TL/yıl | En iyiden en çok |
| --- | --- | --- | --- | --- | --- |
| 0 | %0 | %0 | %0 | 55.543,8 | %0 |
| 2 | %5 | %55,11 | %54,17 | 19.657,5 | %0 |
| 4 | %10 | %88,63 | %88,01 | 5.748,2 | %0 |
| 6 | %15 | %96,86 | %96,83 | 2.197,7 | %0 |
| **8** | **%20** | %99,11 | %98,46 | 1.143,2 | %0 |
| 10 | %25 | %99,86 | %99,76 | 948,2 | %0 |
| 12 | %30 | %99,9 | %99,79 | 855,0 | %0 |
| 14 | %35 | %99,96 | %99,95 | 844,8 | %0,01 |
| 16 | %40 | %99,96 | %99,97 | 835,8 | %0,01 |
| 18 (sınırsız) | %45 | %99,96 | %99,97 | 834,2 | %0 |

"Elektrikli sefer" bacakları sayar. "Elektrikli gemi hareketi", bütün bacakları bataryayla yapılabilen hareketlerin oranıdır ve genellikle daha katıdır.

* **Temel hipotez destekleniyor.** 8 üniteyle (iskelelerin %20'si) seferlerin %99,1'i tam elektrikli. %80 hedefi 4 üniteyle (%10) aşılıyor; 2 üniteyle oran %55,1.
* **Ünite olmadan hiçbir sefer yapılamıyor.** Gece şarjı da ünite gerektirir. Önceki sürümde ünitesiz oran %64,7 idi, çünkü her gemi sabah dolu sayılıyordu. Rapor 2'deki "ünite olmadan da yüksek"
  yorumu geçersiz.
* Maliyet daha yavaş düşüyor: %20 sınırında Z, sınırsız çözümün 1,4 katı. Farkın dörtte üçü yapılamayan seferlerin cezası, kalanı daha büyük batarya.
* Az üniteli çözümlerde maliyetin çoğu, yapılamayan seferlerin cezasıdır (1.000 TL/kWh). Bu yüzden 0–6 ünitelik maliyetler gerçek bir bütçe gibi okunmamalı.

### 16 senaryo (Ek 3, tüm ağ, MILP)

`senaryolar_yillik.csv`; `python scripts/hafta_sonu.py --senaryolar`. Oranlar yıllık, maliyet milyon TL/yıl:

| Senaryo | Ünite | Büyük / orta / küçük, kWh | Elektrikli sefer | Pazar | Z, milyon TL/yıl | CO₂ azaltımı, t/yıl | En iyiden en çok | 8 üniteyle elektrikli sefer | 8 üniteyle pazar | 8 üniteyle en iyiden en çok |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E-LFP-H10-M0 | 18 | 2.500 / 1.250 / 750 | %99,96 | %99,8 | 834,2 | 6.866 | %0,01 | %99,11 | %96,7 | %0 |
| E-LFP-H10-M+ | 18 | 2.500 / 1.250 / 750 | %99,96 | %99,8 | 947,6 | 6.866 | %0,01 | %99,11 | %96,7 | %0 |
| E-LFP-H20-M0 | 20 | 2.500 / 1.500 / 750 | %99,9 | %99,4 | 911,8 | 7.358 | %0 | %98,43 | %95,5 | %0 |
| E-LFP-H20-M+ | 20 | 2.500 / 1.500 / 750 | %99,9 | %99,4 | 1.031,5 | 7.358 | %0,01 | %98,43 | %95,5 | %0 |
| E-NMC-H10-M0 | 20 | 2.500 / 1.250 / 500 | %99,96 | %99,8 | 1.089,7 | 6.875 | %0,01 | %99,43 | %98,1 | %0 |
| E-NMC-H10-M+ | 20 | 2.000 / 1.250 / 500 | %99,83 | %99,3 | 1.245,1 | 6.869 | %0,01 | %99,43 | %98,1 | %0 |
| E-NMC-H20-M0 | 19 | 2.500 / 1.250 / 750 | %99,9 | %99,4 | 1.183,1 | 7.356 | %0,01 | %99,05 | %96,3 | %0 |
| E-NMC-H20-M+ | 19 | 2.500 / 1.250 / 750 | %99,9 | %99,4 | 1.357,1 | 7.356 | %0,01 | %99,05 | %96,3 | %0 |
| H-LFP-H10-M0 | 18 | 1.000 / 750 / 250 | %89,03 | %79,8 | 708,1 | 6.320 | %0,01 | %82,81 | %73,5 | %0 |
| H-LFP-H10-M+ | 19 | 1.000 / 500 / 250 | %85,48 | %75,4 | 790,4 | 6.248 | %0 | %82,81 | %73,5 | %0 |
| H-LFP-H20-M0 | 18 | 1.250 / 750 / 250 | %89,84 | %81,2 | 765,1 | 6.861 | %0,01 | %82,68 | %73,1 | %0 |
| H-LFP-H20-M+ | 18 | 1.000 / 750 / 250 | %86,47 | %78,6 | 852,7 | 6.614 | %0,01 | %78,36 | %68,2 | %0 |
| H-NMC-H10-M0 | 18 | 750 / 500 / 250 | %81,28 | %74,7 | 891,5 | 5.967 | %0,01 | %75,9 | %70,2 | %0 |
| H-NMC-H10-M+ | 18 | 750 / 500 / 250 | %80,87 | %73,7 | 1.005,3 | 5.950 | %0,01 | %69,25 | %64,4 | %0 |
| H-NMC-H20-M0 | 19 | 1.000 / 500 / 250 | %85,93 | %78,1 | 961,9 | 6.658 | %0,01 | %76,5 | %68,6 | %0 |
| H-NMC-H20-M+ | 18 | 750 / 500 / 250 | %78,77 | %72,5 | 1.084,2 | 6.185 | %0,01 | %72,23 | %66,7 | %0 |

**Hipotez senaryolarda.** Öneri, "Ri en fazla %20 iken Re en az %80 olan bir çözüm bulunursa" hipotezi desteklenmiş sayıyor:

* **Tam elektrikli 8 senaryo:** 8 ünitelik en ucuz çözüm seferlerin en az %98,4'ünü elektrikli yapıyor. Destekleniyor.
* **Hibrit 8 senaryo:** Böyle bir çözüm her senaryoda var. Aynı koşullardaki tam elektrikli senaryonun 8 ünitelik kararı hibritte de seferlerin %98,4–99,4'ünü elektrikli
  yapıyor, ama 8 ünitelik en ucuz hibrit çözümden %15–32 pahalı (`dogrulama.json`, `hibrit_hipotez`). **En ucuz çözüm** 3 senaryoda %80'i geçiyor (%82,7–82,8), 5 senaryoda
  geçmiyor (%69–78). Ünite sınırı yokken oran %79–90; yalnızca H-NMC-H20-M+ %80'in altında (%78,8).
* Raporda iki sonuç birlikte yazılmalı: teknik olarak yetiyor, maliyete bakınca hibritte her zaman tercih edilmiyor.

Diğer sonuçlar:

* 32 çözümün hepsi en iyi olarak kanıtlandı.
* **Hibritte batarya maliyeti fazla hesaplanıyor.** Ömür, günlük enerjinin tamamı bataryadan geliyormuş gibi bulunur; hibritte bir bölümü dizelden gelir. Kararlar sabitken yeniden
  hesaplanınca batarya maliyeti ünite sınırı yokken %6–15, 8 üniteyle %9–20 düşüyor; toplam maliyet en çok %13. Tam elektrikli senaryolarda fark en çok %0,3. Hibrit çözümler bu
  düzeltmeyle yeniden eniyilenmedi; daha büyük batarya ve daha yüksek elektrikli oran seçilebilirdi.
* 17 iskele, ünite sınırı olmadan çözülen bütün senaryolarda seçiliyor: Anadolu Kavağı, Aşiyan, Beşiktaş, Beykoz, Bostancı, Büyükada, Çengelköy,
  Eminönü, Eyüp Sultan, Heybeliada, Kabataş, Kadıköy, Kınalıada, Maltepe, Rumeli Kavağı, Sarıyer, Üsküdar.
* NMC, LFP'den tam elektrikli senaryolarda %29,8–31,6, hibritte %25,7–27,2 pahalı.

## 5. AIS

Donanım kurulamadı. Önerideki 300 sefer hedefi kadar sentetik AIS kaydı (her sınıftan 100 bacak,
29.774 mesaj) üretilip Ek 4 kalite kontrol kurallarından geçirildi; kurallar ve süre ölçümü
çalışıyor (97 aykırı mesaj elendi, 11 bacak boşluk nedeniyle dışarıda, süre MAPE %8,5). Bu bir
**hat sınaması**dır; enerji modeli doğrulaması gerçek kayıt gerektirir.

## Sonraki dönem

Yalnızca yazılımla yapılabilecek işler: [EKSIKLER.md](EKSIKLER.md). Dışarıdan veri bekleyenler:

1. Şehir Hatları'ndan ya da AIS'ten gerçek gemi-sefer eşleşmesi: filo büyüklüğü (69 → ~30) batarya maliyetini en çok değiştirecek girdi.
2. Gemi sınıfı teknik verisi (çekilen güç, otel yükü, batarya için yer ve ağırlık sınırı).
