# İlerleme Raporu 1 "Sonraki Adımlar": yapılanlar ve sonuçlar

İlerleme Raporu 1'in 8. bölümündeki beş adımın durumu. Gerçek tarife ve iskele konumları
kullanıldı; enerji, filo ve maliyet verisi sentetik (ayrıntı: [SENTETIK_VERI.md](SENTETIK_VERI.md)).
Bu sayılar yöntemin gerçek tarife ölçeğinde çalıştığını gösterir, İstanbul için öneri değildir.

| # | Rapordaki adım | Durum | Çıktı |
| --- | --- | --- | --- |
| 1 | Kış tarifesini tabloya dökmek | Yapıldı (gerçek veri) | `data/islenmis/seferler.csv` |
| 2 | İskele verilerini ve iskeleler arası mesafeleri çıkarmak | Yapıldı (konum gerçek, mesafe sentetik) | `iskeleler.csv`, `mesafe_matrisi_nm.csv` |
| 3 | Hangi seferi hangi geminin yaptığını ve sefer enerjilerini hesaplamak | Yapıldı (sentetik) | `sefer_zinciri.csv`, `sefer_enerji.csv` |
| 4 | Modeli gerçek verinin bir kısmıyla çalıştırmak | Yapıldı: 3 alt ağ + tüm ağ | `cikti/tarife_sentetik/` |
| 5 | AIS alıcısını kurmak | Donanım TÜBİTAK sonucuna bağlı; işleme hattı sentetik AIS ile hazır | `ais_kayit_sentetik.csv.gz` |

## 1. Kış tarifesi

* 29 hat, 40 iskele. Kapsam içi tablolardaki 2.908 saat hücresinin tamamı sefere eşlendi. Kapsam dışı bırakılan 215 hücre
  (Tuzla–Pendik–Büyükada, Boğaz Turları, arabalı İstinye–Çubuklu) sayılınca **tarifenin tamamının %93,1'i** aktarılmış oluyor:
  önerideki %95 hedefi bütün tarifeye göre **tutmuyor**, yalnızca proje kapsamındaki hatlara göre tutuyor.
* Hafta içi 669 gemi hareketi / 1.899 iskele-iskele bacak; cumartesi 621 / 1.773; pazar 582 / 1.634.
* Varış saatlerinin 1.046'sı doğrudan tarifeden, 3.372'si "sonraki kalkış − 1 dk", 888'i sentetik
  (aynı iskele çiftinin tarifedeki medyan süresi ya da mesafe modeli).
* Tarifeden kestirilen eşdeğer servis hızları: büyük 12,0 kn, orta 9,9 kn (sabit manevra payıyla).

## 2. İskeleler ve mesafeler

KML'deki 56 yer iminden arabalı iskeleler çıkarılıp çok yanaşmalı iskeleler birleştirilince
46 iskele kaldı; kış tarifesinde 40'ı kullanılıyor (şarj adayı).

## 3. Sefer zincirleri ve enerji

* Hafta içi filo: **69 gemi** (büyük 42, orta 14, küçük 13), 18 boş seyir. Kesin en az filo
  68; tarifede aynı anda seferde olan gemi sayısı en çok 53. Gerçek filodan (~30 vapur) büyük:
  sınıflar arası paylaşım ve gerçek gemi-sefer eşleşmesi bilinmediği için. **En önemli belirsizlik.**
* Bacak enerjisi: trapez hız profili + P ∝ v³ + otel yükü; büyük vapur Kadıköy–Karaköy ≈ 255 kWh.

## 4. Model sonuçları (temel senaryo E-LFP-H10-M0, hafta içi tasarım günü)

| Ağ | İskele | Gemi | Bacak | MILP süresi | Z (milyon TL/yıl) | Şarj iskelesi | Batarya (kWh) | Re | GA-ihtiyaç ort. fark | GA-maks ort. fark |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haliç | 12 | 6 | 380 | 0,8 s | 27,9 | 2 (%16,7) | orta 1.000 | %100 | %0,00 | %8,0 |
| Adalar | 11 | 14 | 312 | 1,8 s | 140,1 | 6 (%54,5) | büyük 2.500, küçük 250 | %100 | %0,14 | %10,6 |
| Merkez | 6 | 13 | 393 | 3,9 s | 99,2 | 3 (%50,0) | büyük 1.500 | %100 | %0,08 | %14,2 |
| **Tüm ağ** | 40 | 69 | 1.917 | 26 s | 449,1 | 16 (%40,0) | büyük 2.500, orta 1.500, küçük 750 | %100 | **%1,31** | %20,2 |

* Tüm MILP ve 240 GA çözümü bağımsız kontrol betiğinden geçti (kısıt (1)-(7) ve batarya üst sınırı).
* MILP (HiGHS) **tüm ağı** 26 saniyede optimal çözdü. Önerideki "MILP yalnız alt ağlarda" varsayımı
  bu boyutta gerekmiyor; gerçek veride (daha çok sefer, yaz tarifesi) yeniden bakılmalı.
* GA "ihtiyaç" şarj kuralıyla tüm ağda ortalama optimallik farkı %1,31 (en kötü %4,08), çalıştırma
  başına ~22 s; alt ağlarda en çok %0,14. **İkincil hipotez (< %5) yalnızca bu kuralla sağlanıyor.**
* **Öneriden sapma.** Ek 2'deki kural ("maks": bekleme süresinin izin verdiği kadar şarj) alt ağlarda %8,0–14,2 fark veriyor ve
  hipotezi sağlamıyor. Nedeni: gemi gün sonunda gereksiz şarj ediyor, amaç fonksiyonu bu elektriği sayıyor. "İhtiyaç" kuralı şarjı
  kalan seferlerin gerektirdiğiyle sınırlar, elektrikli sefer oranını değiştirmez. Kodda varsayılan artık "ihtiyaç".
* Yıllık CO₂ (tüm ağ): dizel referansı 46.864 t, elektrikli işletme 37.920 t, azaltım 8.944 t (%19). Bu değer yılın 365 gününü
  hafta içi sayar. Gün tipleriyle (251 hafta içi, 52 cumartesi, 62 pazar ve tatil) **azaltım 8.493 t/yıl**.
  Azaltım, 2022 şebeke emisyon faktörünün (0,474 kg/kWh) yüksekliği nedeniyle sınırlı.

### Hafta sonu

Karar yalnızca hafta içi gününe göre seçildi. Aynı 16 ünite ve bataryayla:

| Gün | Gemi | Re | Yetmeyen gemi | Yetmeyen enerji, kWh/gün |
| --- | --- | --- | --- | --- |
| Hafta içi | 69 | %100 | 0 | 0 |
| Cumartesi | 57 | %97,0 | 9 | 5.011 |
| Pazar | 54 | **%91,4** | 17 | 15.788 |

Yani "%100 elektrikli" sonucu yalnızca hafta içi için geçerlidir. Hafta sonu zincirleri farklıdır: gemi sayısı azdır, gemi başına sefer artar.

**Üç gün birlikte çözülünce** (`scripts/hafta_sonu.py`, sonuç `hafta_sonu.json`) ünite ve batarya kararı ortaktır, işletme gideri 251 hafta içi,
52 cumartesi, 62 pazar ve tatil günüyle ağırlıklıdır. Batarya, sınıf başına en kalabalık gündeki gemi sayısı kadar alınır (69 gemi).

| Karar | Ünite | Büyük / orta / küçük, kWh | Re: hafta içi / cumartesi / pazar | Re, yıl | Ceza hariç maliyet | Z, ceza dahil |
| --- | --- | --- | --- | --- | --- | --- |
| Yalnızca hafta içine göre | 16 (%40) | 2.500 / 1.500 / 750 | %100 / %97,0 / %91,4 | %98,3 | 444,6 | 1.684,0 |
| **Üç güne göre** | **22 (%55)** | **3.000 / 1.500 / 750** | **%100 / %100 / %99,7** | **%99,95** | **487,7** | **500,8** |
| Üç güne göre, en fazla 8 ünite | 8 (%20) | 3.000 / 1.500 / 750 | %98,3 / %96,6 / %93,8 | %97,4 | 464,8 | 1.377,9 |

Maliyetler milyon TL/yıl; iki çözüm de en iyi olarak kanıtlandı.

* Hafta sonunu kapsamak ceza hariç yılda 43,1 milyon TL (%9,7) ekliyor: 6 ünite daha ve büyük sınıfta 2.500 yerine 3.000 kWh.
* Pazar günü 2 gemide toplam 211 kWh açık kalıyor. Model bunu kapatmak yerine cezasını (13,1 milyon TL) ödüyor.
* **Temel hipotez üç gün birlikte de destekleniyor:** 8 üniteyle kış tarifesindeki seferlerin %97,4'ü elektrikli, en düşük gün %93,8.
* Bu kararla CO₂ azaltımı 8.627 t/yıl.

Aşağıdaki ödünleşim eğrisi, GA ve duyarlılık sonuçları hâlâ hafta içi modelindendir; 16 senaryo iki modelle de çözüldü. Hafta içi modelinin Z değerleri 365 günü hafta içi
saydığı için bu tabloyla doğrudan karşılaştırılmaz.

### Temel hipotez (ödünleşim eğrisi, tüm ağ)

| En fazla ünite | Ri | Re | Z (milyon TL/yıl) |
| --- | --- | --- | --- |
| 0 | %0 | %59,2 | 31.564 |
| 4 | %10 | %90,9 | 5.623 |
| **8** | **%20** | **%98,3** | **959** |
| 12 | %30 | %100 | 466 |
| 16 (kısıtsız) | %40 | %100 | 449 |

İskelelerin %20'sine (8 iskele) ünite kurulduğunda seferlerin %98,3'ü tam elektrikli: hipotez bu
sentetik veride **destekleniyor**. Hiç şarj ünitesi yokken, sınıf başına batarya üst sınırlarında (büyük
3.000, orta 1.500, küçük 750 kWh) Re %59,2'de kalıyor; %80 hedefi 4 üniteyle (%10) aşılıyor. Maliyet
daha yavaş düşüyor: %20 sınırında Z, kısıtsız optimumun 2,1 katı. Gerçek veriyle Re'nin yanında
karşılanamayan enerji miktarı (kWh) da raporlanmalı.

> **Düzeltme (Re hesabı).** Önceki sürüm Re'yi MILP çözümündeki karşılanamayan enerji dağılımından
> okuyordu. Maliyet yalnızca toplam miktara bağlı olduğundan MILP eksik enerjiyi az sayıda sefere
> yığabiliyor, Re de olduğundan yüksek çıkıyordu (0 ünitede %91,8; 8 ünitede %99,2). Artık aynı
> şarj/batarya kararı simüle ediliyor ve eksik enerji, bataryanın yetmediği seferde sayılıyor
> (`metrics.electric_share`). Z, şarj yerleşimi, batarya ve CO₂ sonuçları değişmedi.

### 16 senaryo (Ek 3, tüm ağ, MILP)

**Üç gün birlikte** (`senaryolar_yillik.csv`; `python scripts/hafta_sonu.py --senaryolar`). Re yıllıktır, maliyet milyon TL/yıl:

| Senaryo | Ünite | Büyük / orta / küçük, kWh | Re | Pazar Re | Z | CO₂ azaltımı, t/yıl | 8 üniteyle Re | 8 üniteyle pazar Re |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E-LFP-H10-M0 | 22 | 3.000 / 1.500 / 750 | %99,95 | %99,7 | 500,8 | 8.627 | %97,4 | %93,8 |
| E-LFP-H10-M+ | 24 | 2.500 / 1.500 / 750 | %99,9 | %99,6 | 568,1 | 8.626 | %97,4 | %93,8 |
| E-LFP-H20-M0 | 25 | 3.000 / 1.500 / 750 | %99,9 | %99,6 | 562,0 | 9.410 | %96,1 | %91,1 |
| E-LFP-H20-M+ | 24 | 3.000 / 1.500 / 750 | %99,9 | %99,6 | 635,8 | 9.409 | %96,1 | %91,1 |
| E-NMC-H10-M0 | 24 | 3.000 / 1.250 / 750 | %99,99 | %99,9 | 582,5 | 8.628 | %96,8 | %92,3 |
| E-NMC-H10-M+ | 24 | 3.000 / 1.250 / 750 | %99,99 | %99,9 | 667,1 | 8.628 | %96,8 | %92,3 |
| E-NMC-H20-M0 | 26 | 3.000 / 1.250 / 750 | %99,9 | %99,3 | 669,5 | 9.407 | %95,5 | %90,1 |
| E-NMC-H20-M+ | 26 | 3.000 / 1.250 / 750 | %99,9 | %99,3 | 755,5 | 9.407 | %95,5 | %90,1 |
| H-LFP-H10-M0 | 17 | 2.000 / 1.000 / 500 | %97,6 | %93,3 | 438,6 | 8.480 | %94,9 | %88,9 |
| H-LFP-H10-M+ | 17 | 1.500 / 1.000 / 500 | %93,7 | %87,7 | 483,2 | 8.151 | %92,0 | %86,2 |
| H-LFP-H20-M0 | 18 | 2.000 / 1.000 / 500 | %96,8 | %91,4 | 474,2 | 9.211 | %93,1 | %86,9 |
| H-LFP-H20-M+ | 17 | 2.000 / 1.000 / 500 | %95,9 | %89,6 | 522,1 | 9.161 | %89,5 | %82,3 |
| H-NMC-H10-M0 | 17 | 1.500 / 750 / 500 | %92,9 | %88,0 | 493,9 | 8.102 | %88,3 | %82,3 |
| H-NMC-H10-M+ | 18 | 1.500 / 750 / 250 | %91,6 | %86,5 | 537,5 | 8.038 | %85,7 | %79,5 |
| H-NMC-H20-M0 | 19 | 1.500 / 750 / 500 | %91,4 | %85,5 | 540,1 | 8.699 | %88,6 | %82,9 |
| H-NMC-H20-M+ | 18 | 1.500 / 750 / 250 | %88,9 | %82,9 | 584,7 | 8.587 | %82,6 | %75,7 |

* **Temel hipotez 16 senaryonun 16'sında destekleniyor:** 8 üniteyle (%20) yıllık Re en az %82,6. En zayıf senaryolarda tek tek günler %80'in
  altına iniyor: H-NMC-H20-M+ cumartesi %78,6 ve pazar %75,7; H-NMC-H10-M+ pazar %79,5.
* Tam elektrikli senaryolar 22–26 ünite, hibritler 17–19 ünite istiyor. Hibritte eksik enerji dizelle (≈ 12 TL/kWh) karşılandığı için
  daha küçük batarya seçiliyor ve Re düşüyor.
* 16 iskele, ünite sınırı olmadan çözülen bütün senaryolarda seçiliyor: Anadolu Kavağı, Aşiyan, Beşiktaş, Bostancı, Büyükada, Çengelköy,
  Eminönü, Eyüp Sultan, Heybeliada, İstinye, Kabataş, Kadıköy, Maltepe, Rumeli Kavağı, Sarıyer, Üsküdar.
* NMC, LFP'den %11,2–19,1 pahalı.
* 32 çözümün 23'ü kanıtlı en iyi. H-LFP-H10-M0 en iyiden en çok %0,3, 8 üniteli hibrit çözümler en çok %4,4 pahalı olabilir (10 dakikalık süre
  sınırı); hepsi kısıtları sağlıyor.

**Yalnızca hafta içi** (önceki model): `senaryolar_tum_ag.csv`. Özet: Z 432–665 milyon TL/yıl; Ri %40–45. NMC,
LFP'den %12,6–24,0 pahalı (birim maliyet ve dar kullanılabilir aralık). Hibritte (dizel ≈ 12 TL/kWh)
Re %90,5–98,2'ye iniyor, tam elektrikli senaryolarda %99,95–100.

## 5. AIS

Donanım kurulamadı. Önerideki 300 sefer hedefi kadar sentetik AIS kaydı (her sınıftan 100 bacak,
30.704 mesaj) üretilip Ek 4 kalite kontrol kurallarından geçirildi; kurallar ve süre ölçümü
çalışıyor (117 aykırı mesaj elendi, 11 bacak boşluk nedeniyle dışarıda, süre MAPE %8,5). Bu bir
**hat sınaması**dır; enerji modeli doğrulaması gerçek kayıt gerektirir.

## Sonraki dönem için öneriler

1. Şehir Hatları'ndan ya da AIS'ten gerçek gemi-sefer eşleşmesi: filo büyüklüğü (69 → ~30) batarya maliyetini en çok değiştirecek girdi.
2. Gemi sınıfı teknik verisi (güç, hız, otel yükü, batarya için yer/ağırlık sınırı).
3. İBB hat vektörleriyle gerçek rota uzunlukları (kıvrım katsayısını kaldırmak için).
4. Ceza maliyetinin ve batarya üst sınırlarının duyarlılık analizi; Re'ye ek olarak karşılanamayan enerji göstergesi.
