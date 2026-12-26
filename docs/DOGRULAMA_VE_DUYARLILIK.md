# Doğrulama ve duyarlılık

Bu belge üç soruyu yanıtlar: batarya kapasitesi neye göre hesaplanıyor, algoritma ne kadar doğru, girdiler
değişince sonuç ne kadar değişiyor. Aynı içerik panelin **Hesap** ve **Doğruluk** sayfalarında da vardır.

> Gemi, enerji ve maliyet verisi sentetiktir. Buradaki sayılar yöntemin davranışını gösterir, İstanbul için öneri değildir.

## Kısa sonuç

* **Eniyileme doğru çalışıyor.** MILP, bütün seçeneklerin denendiği 8 ağın hepsinde aynı en düşük maliyeti buldu. İki ayrı çözücü (HiGHS ve CBC) de aynı sonucu verdi.
* **Kayıtlı 306 çözümün 306'sı** kararlarından baştan hesaplanınca aynı maliyeti ve elektrikli sefer oranını veriyor, bütün kısıtları sağlıyor.
* **Enerji modelinin gerçek hatası bilinmiyor.** Bunu ölçmek için AIS kaydı ya da gemi yakıt verisi gerekir.
* **Maliyeti en çok gemi gücü, sefer planı ve batarya fiyatı değiştiriyor.** Elektrikli sefer oranı denenen 30 durumun hepsinde en az %98,3.
* **14 iskele, denenen 30 durumun hepsinde seçiliyor.**

Yeniden üretmek için (önce `model_calistir.py`, `hafta_sonu.py --senaryolar` ve `duyarlilik.py` çalışmış olmalı):

```bash
python scripts/duyarlilik.py     # -> cikti/tarife_sentetik/duyarlilik.csv
python scripts/dogrulama.py      # -> cikti/tarife_sentetik/dogrulama.json
```

## 1. Batarya kapasitesi neye göre belirleniyor?

Aynı sınıftaki bütün gemilere aynı batarya takılır. Bütün seferleri karşılamak için kapasitenin **en çok enerji isteyen gemiye** yetmesi gerekir.
Temel karar (18 ünite) ve en zor gün olan pazar için:

| Sınıf | Belirleyen gemi | Gereken, kWh | Seçilen düzey, kWh | Not |
| --- | --- | --- | --- | --- |
| Büyük | B20 | 2.930 | 2.000 | Pazar günü 30 büyük gemiden 2'sine yetmiyor |
| Orta | O09 | 1.250 | 1.250 | Pay neredeyse sıfır |
| Küçük | K08 | 705 | 750 | Sınıfın fiziksel üst sınırı |

Büyük sınıfta model 3.000 kWh yerine 2.000 kWh seçiyor: 42 geminin bataryasını büyütmek, pazar günü iki gemide kalan 916 kWh'lik açığın cezasından
pahalı. Hafta içi büyük sınıfın ihtiyacı 1.801 kWh'tir.

B20 için hesap (kod: `vapur_opt/batarya.py`):

1. **Hız.** Büyükdere–İstinye: 3,83 deniz mili, 24 dakika. Manevra ve hızlanma payı düşülünce 10,2 knot gerekir.
2. **Güç.** 590 × (10,2 / 12)³ = 365 kW.
3. **Bacağın enerjisi.** (130,6 / 0,90 + 32,0) × 1,10 = 194,8 kWh. 0,90 sevk verimi, 32,0 otel yükü, 1,10 kötü hava payıdır. İskelede beklerken çekilen otel yükü ayrıca sayılır.
4. **Gün boyu denge.** Gün başından en düşük doluluğa kadar 3.965 kWh harcanır, beklemelerde 1.914 kWh şarj edilir. Fark 2.051 kWh.
5. **Kapasite.** Bataryanın %20–90 arası kullanılır: 2.051 / (0,90 − 0,20) = 2.930 kWh.

Şarj hızı kapasiteye de bağlıdır (kısıt 3 ve 5). Bu yüzden 5. adım tek seferde değil, ikiye bölmeyle aranır.

## 2. Algoritma ne kadar doğru?

| Sınama | Sonuç |
| --- | --- |
| Bütün seçenekleri deneme, Merkez | 36.864 seçenek, aynı sonuç (116,7 milyon TL) |
| Bütün seçenekleri deneme, Haliç, en çok 3 ünite | 39.426 seçenek, aynı sonuç (43,6 milyon TL) |
| Bütün seçenekleri deneme, Adalar, en çok 3 ünite | 134.568 seçenek, aynı sonuç (458,0 milyon TL) |
| Bütün seçenekleri deneme, 5 sentetik test ağı | Her birinde 656.100 seçenek, 5 ağda aynı sonuç |
| İkinci çözücü (CBC), aynı 8 ağ | Fark en çok %0,0000002 |
| Kayıtlı çözümlerin yeniden hesabı (Ek 4) | 306 çözümün 306'sı geçti (244 ana sonuç, 32 senaryo, 30 duyarlılık) |
| Genetik algoritmanın MILP'e farkı, alt ağlar | Ortalama en çok %0,60 (hedef %5'in altı) |
| Genetik algoritmanın MILP'e farkı, tüm ağ | Ortalama %1,61, en kötü çalıştırma %12,22 |
| Önerideki elle hesap (Ek 5) | 5 değerin 5'i tutuyor |
| Hız profilinde 10 sn yerine 1 sn adım | Günlük enerji %0,11 değişiyor |

Deneme (`check.tum_secenekler`) MILP'i kullanmaz; simülasyonla çalışır. İki yöntem batarya dengesi kurallarını paylaştığı için
bu sınama **çözücünün** doğruluğunu kanıtlar, **modelin** gerçeğe uygunluğunu kanıtlamaz.

### Bilinen farklar ve sınırlar

**Gemi gücü.** Büyük ve orta sınıfın gücü, Şehir Hatları'nın yayımladığı makine gücünün %85'ine ayarlandı. Bu yüzden aşağıdaki karşılaştırma bağımsız bir
sınama değildir:

| Sınıf | Karşılaştırılan gemiler | Hız | Yayımlanan güç | Modeldeki güç |
| --- | --- | --- | --- | --- |
| Büyük (1.500 yolcu) | 1.450–1.519 yolculuk 11 gemi | 14 kn | 1.103 kW | 937 kW |
| Orta (700 yolcu) | 700 yolculuk 4 gemi | 13 kn | 736 kW | 627 kW |
| Küçük (300 yolcu) | Karşılığı yok | | | |

Kaynak: <https://sehirhatlari.istanbul/en/ships>, erişim 23 Aralık 2026 (`data/ham/gemi_yayin_degerleri.csv`). Sitede gücün birimi
yazmıyor; "2 X 750" değeri metrik beygir (1 hp = 0,7355 kW) sayıldı. Birim kW ise gerçek güç %36 daha yüksektir.
Bağımsız bir büyüklük karşılaştırması: büyük sınıf 12 knotta deniz mili başına 61 kWh çekiyor, Danimarka'daki elektrikli Ellen feribotunda ölçülen değer 73 kWh.

**Bazı tarife süreleri çok kısa.** Hafta içi 1.893 bacağın 171'inde (%9,0) gemi, sınıfının en yüksek hızıyla bile tarifeye yetişmiyor.
Bu bacaklarda yol en yüksek hızla tamamlanır; gecikme ortanca 0,7, en çok 2,2 dakikadır ve sonraki sefere aktarılmaz.

**Önerideki modelden fark.** Temel model, önerinin Ek 2 modeline üç düzeltme ekler. Veri ve fiyatlar aynı, her satır bir öncekine tek düzeltme ekliyor:

| Model | Z, milyon TL/yıl | Ünite | Büyük / orta / küçük, kWh | Elektrikli sefer |
| --- | --- | --- | --- | --- |
| Öneri Ek 2 modeli | 546,1 | 28 | 1.500 / 1.000 / 500 | %99,82 |
| + gece şarjının elektriği | 632,8 | 28 | 1.500 / 1.000 / 500 | %99,82 |
| + iskelede otel yükü | 686,4 | 26 | 1.500 / 1.000 / 500 | %99,83 |
| + bağlantı süresi (temel model) | 776,7 | 18 | 2.000 / 1.250 / 750 | %99,87 |

Öneri modeli gece şarjının elektriğini, iskelede çekilen otel yükünü ve şarja bağlanma süresini saymadığı için maliyeti yaklaşık %30 düşük gösteriyor
(546,1 yerine 776,7). Bağlantı süresi, ünite sayısını azaltıp bataryayı büyütüyor: kısa beklemelerde şarj etmek değerini kaybediyor.

**Gece şarjının yeri.** Öneri (kısıt 7) her geminin güne dolu bataryayla başladığını varsayar; model bunu, gemi ünitesiz iskelede gecelese de uygular. 8 üniteli çözümde
üç gün tipindeki 179 gemi-günün 82'si böyle bir iskelede bitiyor. Bu yüzden 8 üniteli kararlar iki sıkı durumda yeniden hesaplandı (`dogrulama.json`, `gece_sarji`):

| 8 üniteli karar (M0) | Model | Gemi gece üniteli iskeleye gidip dönerse | Ünitesiz iskelede geceleyen gemi hiç şarj olmazsa |
| --- | --- | --- | --- |
| E-LFP-H10 | %99,3 | %98,8 | %92,8 |
| E-LFP-H20 | %98,8 | %98,1 | %91,1 |
| E-NMC-H10 | %99,6 | %99,2 | %93,8 |
| E-NMC-H20 | %99,2 | %98,7 | %92,6 |

18 üniteli ana kararda oran %99,87'den %99,7 ve %99,6'ya iner. Son sütunda gemi, güne bir önceki günün sonundaki dolulukla başlar. Kararlar bu durumlara göre yeniden
eniyilenmedi, maliyetleri de hesaplanmadı. Gece aynı üniteyi bekleyen gemilerin sırası da modelde yok: gemiler en yakın ünitelere giderse Bostancı'daki 500 kW'lık ünitenin hafta içi
geceleri 29 saat çalışması gerekirdi, yani orada daha güçlü ya da birden çok ünite gerekir.

**Ünitenin paylaşılması ana modelde yok.** Ana karar, güç paylaştırılınca da aynı oranı veriyor. Ayrıntı: [DAYANIKLILIK.md](DAYANIKLILIK.md).

## 3. Girdiler değişince sonuç ne kadar değişiyor?

"Bütün yatırım maliyetleri" dışında her satırda tek girdi değiştirildi ve tüm ağ, üç gün tipi birlikte, MILP ile yeniden çözüldü. 30 çözümün 29'u en iyi olarak kanıtlandı; "bağlantı süresi yok" satırı süre sınırında durdu ve en iyiden en çok %0,04 pahalı olabilir.
"Temel kararla", temel çözümün ünite ve bataryaları hiç değiştirilmezse elektrikli yapılabilen sefer oranıdır.

| Girdi | Değer | Gemi | Z, milyon TL/yıl | Fark | Büyük / orta / küçük, kWh | Ünite | Elektrikli sefer | Temel kararla | En iyiden en çok |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Temel |  | 69 | 776,7 | – | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0,01 |
| Gemi gücü | −%20 | 69 | 670,3 | −%13,7 | 2.000 / 1.000 / 500 | 18 | %99,93 | %99,98 | %0,01 |
| Gemi gücü | +%20 | 69 | 919,6 | +%18,4 | 2.500 / 1.500 / 750 | 17 | %99,87 | %98,9 | %0,01 |
| Gemi gücü | Rapor 2 değerleri | 69 | 1.550,3 | +%99,6 | 3.000 / 1.500 / 750 | 18 | %99,18 | %93,6 | %0,01 |
| Gemi gücü | yalnızca küçük sınıf +%50 | 69 | 799,6 | +%2,9 | 2.000 / 1.250 / 750 | 20 | %99,8 | %99,67 | %0,01 |
| Hız üssü n | 2,5 | 69 | 874,7 | +%12,6 | 2.000 / 1.500 / 750 | 16 | %99,77 | %99,4 | %0,01 |
| Hız üssü n | 3,5 | 69 | 726,8 | −%6,4 | 2.000 / 1.250 / 750 | 16 | %99,91 | %99,92 | %0,01 |
| Otel yükü | −%30 | 69 | 712,9 | −%8,2 | 2.000 / 1.250 / 500 | 19 | %99,8 | %99,92 | %0,01 |
| Otel yükü | +%30 | 69 | 866,1 | +%11,5 | 2.000 / 1.250 / 750 | 17 | %99,74 | %99,52 | %-0 |
| Batarya maliyeti | −%20 | 69 | 691,4 | −%11 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0,01 |
| Batarya maliyeti | +%20 | 69 | 862,1 | +%11 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0 |
| Batarya maliyeti | −%35 (325 $/kWh) | 69 | 627,3 | −%19,2 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0 |
| Batarya maliyeti | +%60 (800 $/kWh) | 69 | 1.032,9 | +%33 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0,01 |
| Şarj ünitesi maliyeti | −%40 | 69 | 758,7 | −%2,3 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0,01 |
| Şarj ünitesi maliyeti | iki katı | 69 | 821,9 | +%5,8 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0 |
| Bütün yatırım maliyetleri | −%20 (M−) | 69 | 682,3 | −%12,2 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0,01 |
| Reel faiz | %5 | 69 | 711,2 | −%8,4 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0,01 |
| Reel faiz | %10 | 69 | 822,9 | +%5,9 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0 |
| Elektrik fiyatı | −%20 | 69 | 727,6 | −%6,3 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0,01 |
| Elektrik fiyatı | +%20 | 69 | 825,9 | +%6,3 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0,01 |
| Ceza | 100 TL/kWh | 69 | 664,7 | −%14,4 | 1.500 / 1.000 / 500 | 19 | %98,3 | %99,87 | %0,01 |
| Ceza | 10.000 TL/kWh | 69 | 869,8 | +%12 | 3.000 / 1.250 / 750 | 16 | %100 | %99,87 | %0 |
| En kısa bekleme | 1 dk | 65 | 1.242,6 | +%60 | 3.000 / 1.250 / 750 | 17 | %99,05 | %95,95 | %0 |
| En kısa bekleme | 5 dk | 71 | 786,3 | +%1,2 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,87 | %0 |
| Bağlantı süresi | yok | 69 | 686,4 | −%11,6 | 1.500 / 1.000 / 500 | 26 | %99,83 | %99,96 | %0,04 |
| Bağlantı süresi | 2 dk | 69 | 812,4 | +%4,6 | 2.000 / 1.250 / 750 | 18 | %99,76 | %99,57 | %0,01 |
| LFP şarj oranı | en çok 0,5C | 69 | 890,8 | +%14,7 | 2.500 / 1.500 / 750 | 18 | %99,82 | %98,96 | %0,01 |
| LFP alt doluluk sınırı | %10 | 69 | 738,5 | −%4,9 | 2.000 / 1.250 / 500 | 18 | %99,91 | %99,93 | %0,01 |
| Boş seyir | yok | 76 | 746,3 | −%3,9 | 2.000 / 1.250 / 500 | 19 | %99,93 | %99,97 | %0,01 |
| Boş seyir | en çok 10 mil | 68 | 894,2 | +%15,1 | 2.500 / 1.250 / 750 | 19 | %99,77 | %99,31 | %0 |

Tablodan çıkanlar:

* **Gemi gücü** hem maliyeti hem bataryayı değiştiriyor. Rapor 2'deki güç değerleriyle maliyet iki katına çıkıyor.
* **En kısa bekleme** en belirleyici varsayımlardan. 1 dakikada gemi sayısı 69'dan 65'e iner, gemi başına sefer artar; büyük sınıfa 3.000 kWh gerekir
  ve maliyet %60 artar.
* **Birim maliyetler, faiz ve elektrik fiyatı** maliyeti değiştiriyor; batarya düzeyleri ve ünite sayısı (18) aynı kalıyor.
* **Yatırım maliyetleri birlikte %20 değişince** (öneri Ek 3) maliyet 682,3 ile 871,2 milyon TL/yıl arasında kalıyor; ünite sayısı (18) ve bataryalar değişmiyor. Üst uç
  `senaryolar_yillik.csv` dosyasındaki `E-LFP-H10-M+` senaryosudur. Elektrik fiyatı bu değişime girmiyor; etkisi ayrı satırda.
* **Bağlantı süresi** olmadan 26 ünite ve daha küçük bataryalar seçiliyor. Bu süre ölçülmedi; gerçek değeri sonucu değiştirir.
* **LFP 0,5C ile sınırlanırsa** maliyet %14,7 artıyor. Kullanılan fizibilite çalışması sürekli şarj için bu sınırı yazıyor.
* **Temel karar** 30 durumun 28'inde seferlerin en az %98,9'unu elektrikli tutuyor. İstisnalar: Rapor 2 güç değerleri (%93,6) ve 1 dakikalık bekleme (%95,95).

### Şarj iskelesi öncelik listesi

30 çözümün kaçında iskeleye ünite kuruldu:

| Seçildiği çözüm | İskeleler |
| --- | --- |
| 30 / 30 | Anadolu Kavağı, Aşiyan, Beykoz, Beşiktaş, Bostancı, Büyükada, Eminönü, Eyüp Sultan, Kabataş, Kadıköy, Maltepe, Rumeli Kavağı, Sarıyer, Üsküdar |
| 28 / 30 | Heybeliada |
| 27 / 30 | Çengelköy |
| 23 / 30 | İstinye |
| 21 / 30 | Kınalıada |
| 10 / 30 | Küçüksu |
| 7 / 30 | Emirgan |
| 4 / 30 | Bebek |
| 1 / 30 | Beylerbeyi, Büyükdere, Kanlıca, Ortaköy, Çubuklu |

Sayı bir olasılık değildir. Maliyet satırları temel çözümle aynı ya da ona eş maliyetli yerleşim verdiği için listede ağırlık taşır.

## 4. Rapor 3 için notlar

* Rapor 2 ile farklar ve düzeltilecek sayılar: [RAPOR3_DOGRULAMA.md](RAPOR3_DOGRULAMA.md).
* Filo verisi gelmediği için önerideki B planı uygulandı: sonuçlar tek sayı yerine aralık olarak verilebilir.
* Yaşlanma, ünite arızası, birlikte değişen girdiler ve iskele yükü: [DAYANIKLILIK.md](DAYANIKLILIK.md).
* Denenmeyenler: yaz tarifesi, saatlik emisyon faktörü, AIS ile gerçek doğrulama.
