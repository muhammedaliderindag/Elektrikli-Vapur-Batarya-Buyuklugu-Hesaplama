# Doğrulama ve duyarlılık

Bu belge üç soruyu yanıtlar: batarya kapasitesi neye göre hesaplanıyor, algoritma ne kadar doğru, girdiler
değişince sonuç ne kadar değişiyor. Aynı içerik panelin **Hesap** ve **Doğruluk** sayfalarında da vardır.

> Gemi, enerji ve maliyet verisi sentetiktir. Buradaki sayılar yöntemin davranışını gösterir, İstanbul için öneri değildir.

## Kısa sonuç

* **Eniyileme doğru çalışıyor.** MILP, bütün seçeneklerin denendiği 8 ağın hepsinde aynı en düşük maliyeti buldu. İki ayrı çözücü (HiGHS ve CBC) de aynı sonucu verdi.
* **Kayıtlı 191 çözümün 191'i** kararlarından baştan hesaplanınca aynı maliyeti ve elektrikli sefer oranını veriyor, bütün kısıtları sağlıyor.
* **Enerji modelinin gerçek hatası bilinmiyor.** Bunu ölçmek için AIS kaydı ya da gemi yakıt verisi gerekir.
* **Maliyeti en çok gemi gücü, sefer planı, batarya fiyatı ve batarya ömrü değiştiriyor.** Elektrikli sefer oranı denenen 35 durumun hepsinde en az %99,0.
* **14 iskele, denenen 35 durumun hepsinde seçiliyor.**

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
| Büyük | B20 | 2.930 | 2.500 | Pazar günü 30 büyük gemiden 1'ine yetmiyor |
| Orta | O09 | 1.250 | 1.250 | Pay neredeyse sıfır |
| Küçük | K08 | 730 | 750 | Sınıfın fiziksel üst sınırı |

Büyük sınıfta model 3.000 kWh yerine 2.500 kWh seçiyor: 42 geminin bataryasını büyütmek, pazar günü bir gemide kalan 301 kWh'lik açığın cezasından
pahalı. Büyük sınıfın ihtiyacı hafta içi 2.125, cumartesi 2.307 kWh'tir. İhtiyaca, gece üniteli iskeleye gidiş ve sabah oradan dönüş de girer; B20'de sabah dönüş yolu yok.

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
| Bütün seçenekleri deneme, Merkez | 36.864 seçenek, aynı sonuç (159,9 milyon TL) |
| Bütün seçenekleri deneme, Haliç, en çok 3 ünite | 39.426 seçenek, aynı sonuç (50,2 milyon TL) |
| Bütün seçenekleri deneme, Adalar, en çok 3 ünite | 134.568 seçenek, aynı sonuç (485,3 milyon TL) |
| Bütün seçenekleri deneme, 5 sentetik test ağı | Her birinde 656.100 seçenek, 5 ağda aynı sonuç |
| İkinci çözücü (CBC), aynı 8 ağ | Fark en çok %0,0000003 |
| Kayıtlı çözümlerin yeniden hesabı (Ek 4) | 191 çözümün 191'i geçti (124 ana sonuç, 32 senaryo, 35 duyarlılık) |
| Genetik algoritmanın MILP'e farkı, alt ağlar | %0 (hedef ortalama %5'in altı) |
| Genetik algoritmanın MILP'e farkı, tüm ağ | Ortalama %1,18, en kötü çalıştırma %6,09 |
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

**Önerideki modelden fark.** Temel model, önerinin Ek 2 modeline beş düzeltme ekler. Veri ve fiyatlar aynı, her satır bir öncekine tek düzeltme ekliyor:

| Model | Z, milyon TL/yıl | Ünite | Büyük / orta / küçük, kWh | Elektrikli sefer |
| --- | --- | --- | --- | --- |
| Öneri Ek 2 modeli | 546,1 | 28 | 1.500 / 1.000 / 500 | %99,82 |
| + gece şarjının elektriği | 632,8 | 28 | 1.500 / 1.000 / 500 | %99,82 |
| + iskelede otel yükü | 686,4 | 27 | 1.500 / 1.000 / 500 | %99,83 |
| + bağlantı süresi | 776,7 | 18 | 2.000 / 1.250 / 750 | %99,87 |
| + gece şarjının yeri ve gücü | 795,0 | 18 | 2.000 / 1.250 / 750 | %99,87 |
| + kullanıma bağlı batarya ömrü (temel model) | 834,2 | 18 | 2.500 / 1.250 / 750 | %99,96 |

Öneri modeli bu beş etkiyi saymadığı için maliyeti yaklaşık %35 düşük gösteriyor (834,2 yerine 546,1). Bağlantı süresi, ünite sayısını azaltıp bataryayı
büyütüyor: kısa beklemelerde şarj etmek değerini kaybediyor. Kullanıma bağlı ömür büyük sınıfta 2.500 kWh'i seçtiriyor: büyük batarya günde daha az çevrim yapıyor, daha uzun ömürlü oluyor.

**Gece şarjı.** Öneri (kısıt 7) her geminin güne dolu bataryayla başladığını varsayar, gemi ünitesiz iskelede gecelese de. Temel model bu varsayımı kullanmaz: gemi yolunu en az uzatan üniteli
iskelede geceler, gidiş dönüş enerjisi bataryadan düşer ve bir iskelede bir gecede en çok ünite gücü × 8 saat × 0,92 verilir (kısıt 9). En yoğun gece cumartesi Çengelköy'dedir: 500 kW'lık ünite
7,9 saat çalışıyor, sınıra çok yakın. Gemilerin bir üniteye gece sırayla bağlanması ve bunun personeli modelde yok.

**Batarya ömrü.** Ömür en çok 10 yıldır; batarya %80 kapasiteye daha erken inerse o süredir. Temel kararda büyük / orta / küçük sınıfta 9,6 / 9,1 / 9,4 yıl. Hesap sınıfın ortalama gemisine göredir, yani
gemilerin dönüşümlü çalıştığı varsayılır. Her batarya kendi gemisinde kalır ve sınıfın en yoğun gemisi ölçü alınırsa maliyet %27 artıyor (bölüm 3).

**Ünitenin paylaşılması ana modelde yok.** Ana karar, güç paylaştırılınca da aynı oranı veriyor. Ayrıntı: [DAYANIKLILIK.md](DAYANIKLILIK.md).

## 3. Girdiler değişince sonuç ne kadar değişiyor?

"Bütün yatırım maliyetleri" dışında her satırda tek girdi değiştirildi ve tüm ağ, üç gün tipi birlikte, MILP ile yeniden çözüldü. 35 çözümün hepsi en iyi olarak kanıtlandı.
"Temel kararla", temel çözümün ünite ve bataryaları hiç değiştirilmezse elektrikli yapılabilen sefer oranıdır.

| Girdi | Değer | Gemi | Z, milyon TL/yıl | Fark | Büyük / orta / küçük, kWh | Ünite | Elektrikli sefer | Temel kararla | En iyiden en çok |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Temel |  | 69 | 834,2 | – | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Gemi gücü | −%20 | 69 | 710,4 | −%14,8 | 2.000 / 1.250 / 500 | 18 | %99,98 | %100 | %0,01 |
| Gemi gücü | +%20 | 69 | 961,6 | +%15,3 | 3.000 / 1.500 / 750 | 17 | %99,95 | %99,17 | %0,01 |
| Gemi gücü | Rapor 2 değerleri | 69 | 1.719,0 | +%106,1 | 3.000 / 1.500 / 750 | 18 | %99,14 | %94,83 | %0,01 |
| Gemi gücü | yalnızca küçük sınıf +%50 | 69 | 865,7 | +%3,8 | 2.500 / 1.250 / 750 | 20 | %99,89 | %99,76 | %0 |
| Hız üssü n | 2,5 | 69 | 918,5 | +%10,1 | 2.500 / 1.500 / 750 | 19 | %99,88 | %99,58 | %0,01 |
| Hız üssü n | 3,5 | 69 | 773,9 | −%7,2 | 2.000 / 1.250 / 750 | 18 | %99,92 | %99,98 | %0,01 |
| Otel yükü | −%30 | 69 | 749,9 | −%10,1 | 2.000 / 1.250 / 750 | 18 | %99,92 | %99,98 | %0,01 |
| Otel yükü | +%30 | 69 | 924,9 | +%10,9 | 2.500 / 1.500 / 750 | 19 | %99,86 | %99,71 | %0,01 |
| Batarya maliyeti | −%20 | 69 | 729,4 | −%12,6 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0 |
| Batarya maliyeti | +%20 | 69 | 939,0 | +%12,6 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Batarya maliyeti | −%35 (325 $/kWh) | 69 | 650,8 | −%22 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Batarya maliyeti | +%60 (800 $/kWh) | 69 | 1.146,6 | +%37,4 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,96 | %0 |
| Şarj ünitesi maliyeti | −%40 | 69 | 817,1 | −%2,1 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0 |
| Şarj ünitesi maliyeti | iki katı | 69 | 877,1 | +%5,1 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Bütün yatırım maliyetleri | −%20 (M−) | 69 | 720,9 | −%13,6 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Reel faiz | %5 | 69 | 758,9 | −%9 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Reel faiz | %10 | 69 | 887,2 | +%6,4 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0 |
| Elektrik fiyatı | −%20 | 69 | 784,4 | −%6 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0 |
| Elektrik fiyatı | +%20 | 69 | 884,1 | +%6 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Ceza | 100 TL/kWh | 69 | 785,9 | −%5,8 | 2.000 / 1.250 / 500 | 19 | %99,55 | %99,96 | %0,01 |
| Ceza | 10.000 TL/kWh | 69 | 879,1 | +%5,4 | 3.000 / 1.250 / 750 | 18 | %100 | %99,96 | %0,01 |
| En kısa bekleme | 1 dk | 65 | 1.271,4 | +%52,4 | 3.000 / 1.250 / 750 | 17 | %99,01 | %96,64 | %0 |
| En kısa bekleme | 5 dk | 71 | 837,3 | +%0,4 | 2.500 / 1.250 / 750 | 17 | %99,95 | %99,96 | %0,01 |
| Bağlantı süresi | yok | 69 | 785,8 | −%5,8 | 2.000 / 1.250 / 750 | 18 | %99,99 | %100 | %0,01 |
| Bağlantı süresi | 2 dk | 69 | 850,1 | +%1,9 | 2.500 / 1.500 / 750 | 19 | %99,94 | %99,73 | %0,01 |
| LFP şarj oranı | en çok 0,5C | 69 | 897,6 | +%7,6 | 3.000 / 1.500 / 750 | 19 | %99,97 | %99,29 | %0,01 |
| LFP alt doluluk sınırı | %10 | 69 | 809,7 | −%2,9 | 2.000 / 1.250 / 750 | 18 | %99,91 | %99,98 | %0,01 |
| Gece şarj süresi | 6 saat | 69 | 834,2 | aynı | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Gece şarj süresi | 10 saat | 69 | 834,2 | aynı | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0 |
| Sabah devri | gemi kendi seferine döner | 69 | 857,1 | +%2,7 | 2.500 / 1.500 / 750 | 18 | %99,96 | %99,79 | %0,01 |
| Batarya ömrü | hep 10 yıl | 69 | 795,0 | −%4,7 | 2.000 / 1.250 / 750 | 18 | %99,87 | %99,96 | %0,01 |
| Batarya ömrü | en yoğun gemiye göre | 69 | 1.061,0 | +%27,2 | 2.500 / 1.250 / 750 | 18 | %99,96 | %99,96 | %0,01 |
| Boş seyir | yok | 76 | 794,8 | −%4,7 | 2.000 / 1.250 / 750 | 18 | %99,98 | %99,98 | %0 |
| Boş seyir | en çok 10 mil | 68 | 909,1 | +%9 | 3.000 / 1.250 / 750 | 19 | %99,93 | %99,63 | %0,01 |

Tablodan çıkanlar:

* **Gemi gücü** hem maliyeti hem bataryayı değiştiriyor. Rapor 2'deki güç değerleriyle maliyet iki katına çıkıyor.
* **En kısa bekleme** en belirleyici varsayımlardan. 1 dakikada gemi sayısı 69'dan 65'e iner, gemi başına sefer artar; büyük sınıfa 3.000 kWh gerekir
  ve maliyet %52 artar.
* **Batarya ömrü** önemli bir varsayım. Hep 10 yıl sayılırsa maliyet %4,7 azalıyor, sınıfın en yoğun gemisine göre hesaplanırsa %27 artıyor.
* **Gece şarj süresi** 6 ya da 10 saat olunca sonuç değişmiyor. Gemi her sabah kendi seferine dönmek zorunda kalırsa maliyet %2,7 artıyor.
* **Birim maliyetler, faiz ve elektrik fiyatı** maliyeti değiştiriyor; ünite sayısı (18) hep aynı kalıyor, bataryalar yalnızca batarya fiyatı %60 artınca küçülüyor (büyük sınıf 2.000 kWh).
* **Yatırım maliyetleri birlikte %20 değişince** (öneri Ek 3) maliyet 720,9 ile 947,6 milyon TL/yıl arasında kalıyor; ünite sayısı (18) ve bataryalar değişmiyor. Üst uç
  `senaryolar_yillik.csv` dosyasındaki `E-LFP-H10-M+` senaryosudur. Elektrik fiyatı bu değişime girmiyor; etkisi ayrı satırda.
* **Bağlantı süresi** olmadan maliyet %5,8 düşüyor. Bu süre ölçülmedi.
* **LFP 0,5C ile sınırlanırsa** maliyet %7,6 artıyor. Kullanılan fizibilite çalışması sürekli şarj için bu sınırı yazıyor.
* **Temel karar** 35 durumun 33'ünde seferlerin en az %99,1'ini elektrikli tutuyor. İstisnalar: Rapor 2 güç değerleri (%94,8) ve 1 dakikalık bekleme (%96,6).

### Şarj iskelesi öncelik listesi

35 çözümün kaçında iskeleye ünite kuruldu:

| Seçildiği çözüm | İskeleler |
| --- | --- |
| 35 / 35 | Anadolu Kavağı, Aşiyan, Beykoz, Beşiktaş, Bostancı, Büyükada, Eminönü, Eyüp Sultan, Heybeliada, Kabataş, Kadıköy, Rumeli Kavağı, Sarıyer, Üsküdar |
| 34 / 35 | Çengelköy |
| 33 / 35 | Maltepe |
| 31 / 35 | Kınalıada |
| 30 / 35 | İstinye |
| 9 / 35 | Emirgan |
| 5 / 35 | Küçüksu |
| 1 / 35 | Bebek, Kanlıca, Ortaköy |

Sayı bir olasılık değildir. Maliyet satırları temel çözümle aynı ya da ona eş maliyetli yerleşim verdiği için listede ağırlık taşır.

## 4. Rapor 3 için notlar

* Rapor 2 ile farklar ve düzeltilecek sayılar: [RAPOR3_DOGRULAMA.md](RAPOR3_DOGRULAMA.md).
* Filo verisi gelmediği için önerideki B planı uygulandı: sonuçlar tek sayı yerine aralık olarak verilebilir.
* Yaşlanma, ünite arızası, birlikte değişen girdiler ve iskele yükü: [DAYANIKLILIK.md](DAYANIKLILIK.md).
* Denenmeyenler: yaz tarifesi, saatlik emisyon faktörü, AIS ile gerçek doğrulama.
