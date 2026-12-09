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

* 29 hat, 40 iskele. Kapsam içi tablolardaki 2.908 saat hücresinin **%100'ü** sefere eşlendi
  (öneri hedefi %95). Kapsam dışı: Tuzla–Pendik–Büyükada, Boğaz Turları, İstinye–Çubuklu (arabalı).
* Hafta içi 669 gemi hareketi / 1.899 iskele-iskele bacak; cumartesi 621 / 1.773; pazar 582 / 1.634.
* Varış saatlerinin 1.046'sı doğrudan tarifeden, 3.372'si "sonraki kalkış − 1 dk", 888'i sentetik
  (aynı iskele çiftinin tarifedeki medyan süresi ya da mesafe modeli).
* Tarifeden kestirilen eşdeğer servis hızları: büyük 12,0 kn, orta 9,9 kn (sabit manevra payıyla).

## 2. İskeleler ve mesafeler

KML'deki 56 yer iminden arabalı iskeleler çıkarılıp çok yanaşmalı iskeleler birleştirilince
46 iskele kaldı; kış tarifesinde 40'ı kullanılıyor (şarj adayı).

## 3. Sefer zincirleri ve enerji

* Hafta içi filo: **69-70 gemi** (büyük 42-43, orta 14, küçük 13), 21 boş seyir. Kesin en az filo
  68; tarifede aynı anda seferde olan gemi sayısı en çok 53. Gerçek filodan (~30 vapur) büyük:
  sınıflar arası paylaşım ve gerçek gemi-sefer eşleşmesi bilinmediği için. **En önemli belirsizlik.**
* Bacak enerjisi: trapez hız profili + P ∝ v³ + otel yükü; büyük vapur Kadıköy–Karaköy ≈ 255 kWh.

## 4. Model sonuçları (temel senaryo E-LFP-H10-M0, hafta içi tasarım günü)

| Ağ | İskele | Gemi | Bacak | MILP süresi | Z (milyon TL/yıl) | Şarj iskelesi | Batarya (kWh) | Re | GA-ihtiyaç ort. fark | GA-maks ort. fark |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haliç | 12 | 6 | 380 | 0,8 s | 27,9 | 2 (%16,7) | orta 1.000 | %100 | %0,08 | %8,0 |
| Adalar | 11 | 14 | 312 | 1,8 s | 140,1 | 6 (%54,5) | büyük 2.500, küçük 250 | %100 | %0,14 | %10,6 |
| Merkez | 6 | 13 | 393 | 3,9 s | 99,2 | 3 (%50,0) | büyük 1.500 | %100 | %0,08 | %14,2 |
| **Tüm ağ** | 40 | 69 | 1.917 | 26 s | 449,1 | 16 (%40,0) | büyük 2.500, orta 1.500, küçük 750 | %100 | **%1,31** | %20,2 |

* Tüm MILP ve 240 GA çözümü bağımsız kontrol betiğinden geçti (kısıt (1)-(7) ve batarya üst sınırı).
* MILP (HiGHS) **tüm ağı** 26 saniyede optimal çözdü. Önerideki "MILP yalnız alt ağlarda" varsayımı
  bu boyutta gerekmiyor; gerçek veride (daha çok sefer, yaz tarifesi) yeniden bakılmalı.
* GA "ihtiyaç" şarj kuralıyla tüm ağda ortalama optimallik farkı %1,31 (en kötü %4,08), çalıştırma
  başına ~22 s: **ikincil hipotez (< %5) sağlanıyor.** "Maks" kuralı gün sonunda gereksiz şarj
  ettiği için %8-20 fark veriyor; "ihtiyaç" kuralı varsayılan yapılmalı.
* Yıllık CO₂ (tüm ağ): dizel referansı 46.864 t, elektrikli işletme 37.920 t, **azaltım 8.944 t (%19)**.
  Azaltım, 2022 şebeke emisyon faktörünün (0,474 kg/kWh) yüksekliği nedeniyle sınırlı.

### Temel hipotez (ödünleşim eğrisi, tüm ağ)

| En fazla ünite | Ri | Re | Z (milyon TL/yıl) |
| --- | --- | --- | --- |
| 0 | %0 | %91,8 | 31.564 |
| 4 | %10 | %97,5 | 5.623 |
| **8** | **%20** | **%99,2** | **959** |
| 12 | %30 | %100 | 466 |
| 16 (kısıtsız) | %40 | %100 | 449 |

İskelelerin %20'sine (8 iskele) ünite kurulduğunda seferlerin %99,2'si tam elektrikli: hipotez bu
sentetik veride **destekleniyor**. Ancak sınıf başına batarya üst sınırları (büyük 3.000, orta 1.500,
küçük 750 kWh) içinde hiç şarj ünitesi olmadan bile Re %91,8 çıkıyor; yani Re göstergesi tek başına
ayırt edici değil, ayrımı maliyet yapıyor (%20 sınırında Z, kısıtsız optimumun 2,1 katı). Gerçek
veriyle Re'nin yanında karşılanamayan enerji miktarı (kWh) da raporlanmalı.

### 16 senaryo (Ek 3, tüm ağ, MILP)

`cikti/tarife_sentetik/senaryolar_tum_ag.csv`. Özet: Z 432–665 milyon TL/yıl; Ri %40–45. NMC,
LFP'den %15-23 pahalı (birim maliyet ve dar kullanılabilir aralık). Hibritte (dizel ≈ 12 TL/kWh)
Re %94,5–98,9'a iniyor, tam elektrikli senaryolarda %99,95–100.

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
