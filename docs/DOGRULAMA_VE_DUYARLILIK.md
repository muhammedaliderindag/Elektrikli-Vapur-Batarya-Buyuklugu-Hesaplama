# Doğrulama ve duyarlılık

Bu belge üç soruyu yanıtlar: batarya kapasitesi neye göre hesaplanıyor, algoritma ne kadar doğru, girdiler
değişince sonuç ne kadar değişiyor. Aynı içerik panelin **Hesap** ve **Doğruluk** sayfalarında da vardır.

> Gemi, enerji ve maliyet verisi sentetiktir. Buradaki sayılar yöntemin davranışını gösterir, İstanbul için öneri değildir.

## Kısa sonuç

* **Eniyileme doğru çalışıyor.** MILP, bütün seçeneklerin denendiği 7 ağın hepsinde aynı en düşük maliyeti buldu.
* **Enerji modelinin gerçek hatası bilinmiyor.** Bunu ölçmek için AIS kaydı ya da gemi yakıt verisi gerekir.
  Yayımlanan makine güçleriyle karşılaştırma, sentetik gücün büyük olasılıkla yüksek olduğunu gösteriyor.
* **Batarya kapasitesini en çok gemi gücü ve sefer planı değiştiriyor.** Birim maliyetler ±%20 değişince batarya ve ünite sayısı aynı kalıyor.
* **11 iskele, denenen 20 durumun hepsinde seçiliyor.**

Yeniden üretmek için:

```bash
python scripts/dogrulama.py      # yaklaşık 4 dk -> cikti/tarife_sentetik/dogrulama.json
python scripts/duyarlilik.py     # yaklaşık 10 dk -> cikti/tarife_sentetik/duyarlilik.csv
```

## 1. Batarya kapasitesi neye göre belirleniyor?

Aynı sınıftaki bütün gemilere aynı batarya takılır. Bu yüzden kapasiteyi **en çok enerji isteyen gemi** belirler.
Tüm ağ, hafta içi, temel senaryo (E-LFP-H10-M0) ve kayıtlı şarj yerleşimi için:

| Sınıf | Belirleyen gemi | Gereken, kWh | Seçilen düzey, kWh | Not |
| --- | --- | --- | --- | --- |
| Büyük | B27 | 2.483 | 2.500 | Üst sınır 3.000 |
| Orta | O04 | 1.475 | 1.500 | Sınıfın fiziksel üst sınırı |
| Küçük | K04 | 677 | 750 | Sınıfın fiziksel üst sınırı |

B27 için hesap (kod: `vapur_opt/batarya.py`):

1. **Hız.** 3,37 deniz mili, 24 dakikada gidilecek. Manevra ve hızlanma payı düşülünce 8,9 knot gerekir.
2. **Güç.** 1.100 × (8,9 / 12)³ = 452 kW.
3. **Bacağın enerjisi.** (163,6 / 0,90 + 24,0) × 1,10 = 226,4 kWh. 0,90 sevk verimi, 24,0 otel yükü, 1,10 kötü hava payıdır.
4. **Gün boyu denge.** Gün başından en düşük doluluğa kadar 3.619 kWh harcanır, beklemelerde 1.632 kWh şarj edilir. Fark 1.987 kWh.
5. **Kapasite.** Bataryanın %10–90 arası kullanılır: 1.987 / (0,90 − 0,10) = 2.483 kWh.
6. **Düzey.** Bir üst standart düzey 2.500 kWh.

Şarj hızı kapasiteye de bağlıdır (kısıt 3). Bu yüzden 5. adım tek seferde değil, ikiye bölmeyle aranır.

## 2. Algoritma ne kadar doğru?

| Sınama | Sonuç |
| --- | --- |
| MILP, bütün seçeneklerin denenmesiyle (Merkez) | 36.864 seçenek, aynı sonuç (99,2 milyon TL) |
| MILP, bütün seçeneklerin denenmesiyle (Haliç, en çok 3 ünite) | 39.426 seçenek, aynı sonuç (27,9 milyon TL) |
| MILP, bütün seçeneklerin denenmesiyle (5 sentetik test ağı) | Her birinde 656.100 seçenek, 5 ağda aynı sonuç |
| Kısıt denetimi (Ek 4) | Kayıtlı 260 çözümün 260'ı geçti |
| Genetik algoritmanın MILP'e farkı, tüm ağ | Ortalama %1,31 (hedef %5'in altı) |
| Önerideki elle hesap (Ek 5) | 5 değerin 5'i tutuyor |
| Hız profilinde 10 sn yerine 1 sn adım | Günlük enerji %0,17 değişiyor |

Deneme (`check.tum_secenekler`) MILP'i kullanmaz; simülasyonla çalışır. İki yöntem batarya dengesi kurallarını paylaştığı için
bu sınama **çözücünün** doğruluğunu kanıtlar, **modelin** gerçeğe uygunluğunu kanıtlamaz.

### Bilinen farklar

**Sentetik güç yüksek.** Şehir Hatları'nın sitesinde yayımlanan gemi bilgileriyle karşılaştırma:

| Sınıf | Karşılaştırılan gemiler | Hız | Yayımlanan güç | Sentetik güç | Fark |
| --- | --- | --- | --- | --- | --- |
| Büyük (1.500 yolcu) | 1.450–1.519 yolculuk 11 gemi | 14 kn | 1.103 kW | 1.747 kW | +%58 |
| Orta (700 yolcu) | 700 yolculuk 4 gemi | 13 kn | 736 kW | 908 kW | +%23 |
| Küçük (300 yolcu) | Karşılığı yok | | | | |

Kaynak: <https://sehirhatlari.istanbul/en/ships>, erişim 23 Aralık 2026 (`data/ham/gemi_yayin_degerleri.csv`). Sitede gücün birimi
yazmıyor; "2 X 750" değeri metrik beygir (1 hp = 0,7355 kW) sayıldı. Birim kW ise yayımlanan güç 1.500 kW, fark +%16 olur.
Yayımlanan değer kurulu makine gücüdür, o hızda çekilen güç bundan düşük olabilir. Girdiler bu karşılaştırmaya göre
değiştirilmedi; etkisi duyarlılık tablosundadır.

**Bazı tarife süreleri çok kısa.** Hafta içi 1.899 bacağın 168'inde (%8,8) gemi, sınıfının en yüksek hızıyla bile tarifeye yetişmiyor.
Bu bacaklarda hız sınırda tutulur, enerji olduğundan düşük hesaplanır.

**Gece şarjının elektriği maliyette yok.** Amaç fonksiyonu (öneri Ek 2) yalnızca gün içi şarjı fiyatlar. Eksik kalan tutar
163,8 milyon TL/yıl. Sayılsaydı:

| | Kayıtlı çözüm | Gece şarjı sayılırsa |
| --- | --- | --- |
| Üniteli iskele | 16 | 20 |
| Batarya (büyük / orta / küçük), kWh | 2.500 / 1.500 / 750 | 2.500 / 1.250 / 750 |
| Yatırım + ceza, milyon TL/yıl | 292,9 | 291,3 |
| Gün içi + gece elektriği, milyon TL/yıl | 320,0 | 320,0 |
| Toplam, milyon TL/yıl | 612,9 | 611,3 |

Karar biraz değişiyor, gerçek toplam ise yalnızca 1,6 milyon TL (%0,3) düşüyor. Formül öneride tanımlandığı için
varsayılan değiştirilmedi; gece şarjı Hesap sayfasından isteğe bağlı olarak maliyete katılabilir. Rapor 3'te bir model sınırı olarak yazılmalı.

**Ünitenin paylaşılması önerideki modelde yok.** Kısıt (4) şarj gücünü gemi başına sınırlar. Aynı iskeledeki gemiler üniteyi paylaşırsa kayıtlı
yerleşimde elektrikli sefer oranı en çok %95,6 olur. Paylaşım isteğe bağlı olarak modele katılabilir. Ayrıntı: [DAYANIKLILIK.md](DAYANIKLILIK.md).

**Öneriden ayrılan iki varsayım.** Tüm ağ, temel senaryo; ikisi de ayrı ayrı MILP ile yeniden çözüldü (`dogrulama.json`, `oneriden_fark`):

| Durum | Maliyet, milyon TL/yıl | Ünite | Büyük / orta / küçük, kWh | Re |
| --- | --- | --- | --- | --- |
| Kayıtlı çözüm | 449,1 | 16 | 2.500 / 1.500 / 750 | %100 |
| LFP alt doluluk sınırı %20 (öneri Bölüm 2.4), kayıtlı %10 | 491,5 (+%9,4) | 17 | 3.000 / 1.500 / 750 | %100 |
| İskelede beklerken otel yükü de bataryadan | 491,3 (+%9,4) | 17 | 2.500 / 1.500 / 750 | %99,95 |

Kayıtlı sonuçlar bu iki yönden iyimserdir. Varsayılanlar değiştirilmedi; Rapor 3'te model sınırı olarak yazılmalı.

**Tasarım günü hafta içi.** Kayıtlı karar cumartesi %97,0, pazar %91,4 Re veriyor. Üç gün birlikte çözülünce 22 ünite gerekiyor. Ayrıntı:
[SONRAKI_ADIMLAR_SONUCLARI.md](SONRAKI_ADIMLAR_SONUCLARI.md), "Hafta sonu".

## 3. Girdiler değişince sonuç ne kadar değişiyor?

Her satırda tek girdi değiştirildi ve tüm ağ MILP ile yeniden çözüldü. 20 çözümün hepsinde en iyi olduğu kanıtlandı. "Temel kararla
Re", temel çözümün ünite ve bataryaları hiç değiştirilmezse elektrikli yapılabilen sefer oranıdır.

| Girdi | Değer | Gemi | Maliyet, milyon TL/yıl | Fark | Büyük / orta / küçük, kWh | Ünite | Re | Temel kararla Re |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Temel |  | 69 | 449,1 | – | 2.500 / 1.500 / 750 | 16 | %100 | %100 |
| Gemi gücü | −%20 | 69 | 371,9 | −%17,2 | 2.000 / 1.250 / 750 | 14 | %100 | %100 |
| Gemi gücü | +%20 | 69 | 531,6 | +%18,4 | 3.000 / 1.500 / 750 | 19 | %99,95 | %97,76 |
| Gemi gücü | yayımlanan değer (−%37) | 69 | 305,6 | −%32,0 | 1.500 / 1.000 / 500 | 15 | %99,95 | %100 |
| Hız üssü n | 2,5 | 69 | 493,3 | +%9,8 | 2.500 / 1.500 / 750 | 16 | %100 | %98,9 |
| Hız üssü n | 3,5 | 69 | 421,1 | −%6,2 | 2.500 / 1.500 / 750 | 15 | %99,9 | %99,9 |
| Otel yükü | −%20 | 69 | 440,4 | −%1,9 | 2.500 / 1.500 / 750 | 15 | %100 | %100 |
| Otel yükü | +%20 | 69 | 458,3 | +%2,1 | 2.500 / 1.500 / 750 | 17 | %100 | %99,74 |
| Batarya maliyeti | −%20 | 69 | 394,8 | −%12,1 | 2.500 / 1.500 / 750 | 16 | %100 | %100 |
| Batarya maliyeti | +%20 | 69 | 503,4 | +%12,1 | 2.500 / 1.500 / 750 | 16 | %100 | %100 |
| Şarj ünitesi maliyeti | −%20 | 69 | 444,8 | −%1,0 | 2.500 / 1.500 / 750 | 16 | %100 | %100 |
| Şarj ünitesi maliyeti | +%20 | 69 | 453,4 | +%1,0 | 2.500 / 1.500 / 750 | 16 | %100 | %100 |
| Elektrik fiyatı | −%20 | 69 | 417,8 | −%7,0 | 2.500 / 1.500 / 750 | 16 | %100 | %100 |
| Elektrik fiyatı | +%20 | 69 | 480,3 | +%7,0 | 2.500 / 1.500 / 750 | 16 | %100 | %100 |
| Ceza | 100 TL/kWh | 69 | 448,9 | aynı | 2.500 / 1.500 / 750 | 15 | %99,95 | %100 |
| Ceza | 10.000 TL/kWh | 69 | 449,1 | aynı | 2.500 / 1.500 / 750 | 16 | %100 | %100 |
| En kısa bekleme | 1 dk | 66 | 1.590,6 | +%254,2 | 3.000 / 1.500 / 750 | 15 | %98,54 | %94,42 |
| En kısa bekleme | 5 dk | 71 | 457,5 | +%1,9 | 2.500 / 1.500 / 750 | 16 | %100 | %99,37 |
| Boş seyir | yok | 78 | 465,6 | +%3,7 | 2.500 / 1.250 / 750 | 17 | %100 | %99,79 |
| Boş seyir | en çok 10 mil | 69 | 478,1 | +%6,5 | 3.000 / 1.500 / 750 | 15 | %100 | %99,48 |

Tablodan çıkanlar:

* **Gemi gücü** hem maliyeti hem bataryayı değiştiriyor. "Yayımlanan değer" satırında büyük sınıfın çarpanı (1.103 / 1.747 = 0,63)
  bütün sınıflara uygulandı; orta sınıf için bu fazla düşüktür.
* **En kısa bekleme** en belirleyici varsayım. 1 dakikada gemi sayısı 69'dan 66'ya iner ve gemi başına sefer artar. En büyük batarya
  (3.000 kWh) bile 3 büyük gemiye yetmez. 1.590,6 milyon TL'nin 1.128,5 milyonu bu eksik enerjinin cezasıdır, yatırım değildir.
* **Birim maliyetler ve elektrik fiyatı** ±%20 değişince maliyet değişiyor, batarya ve ünite sayısı değişmiyor.
* **En iyi çözüm tek değil.** Bazı maliyet satırlarında yerleşim biraz farklıdır, ancak temel girdilerle hepsi tam olarak aynı maliyeti
  (449.070.741 TL) verir. Örneğin Kınalıada yerine Maltepe'ye 1.000 kW ünite kurmak maliyeti değiştirmez; Beykoz ile Üsküdar'ın
  güçleri (1.000 ve 2.000 kW) de yer değiştirebilir.
* **Ceza katsayısı** 100 ile 10.000 TL/kWh arasında kararı neredeyse hiç etkilemiyor.
* **Temel karar** 20 durumun 19'unda seferlerin en az %97'sini elektrikli tutuyor. İstisna 1 dakikalık bekleme (%94,42).

### Şarj iskelesi öncelik listesi

20 çözümün kaçında iskeleye ünite kuruldu:

| Seçildiği çözüm | İskeleler |
| --- | --- |
| 20 / 20 | Anadolu Kavağı, Aşiyan, Beykoz, Bostancı, Büyükada, Eminönü, Eyüp Sultan, Heybeliada, Kabataş, Kadıköy, Üsküdar |
| 18 / 20 | İstinye, Rumeli Kavağı |
| 15 / 20 | Beşiktaş |
| 13 / 20 | Kınalıada, Sarıyer |
| 8 / 20 | Maltepe |
| 4 / 20 ve altı | Çengelköy, Anadolu Hisarı, Kanlıca, Çubuklu, Karaköy, Küçüksu, Paşabahçe |

Sayı bir olasılık değildir. Maliyet satırları temel çözümle aynı ya da ona eş maliyetli yerleşim verdiği için listede ağırlık taşır.
Kınalıada ve Maltepe birbirinin yerine geçebildiği için ikisi birlikte okunmalıdır.

## 4. Rapor 3 için notlar

* **Rapor 2'deki iki değer düzeltilmeli.** Re hesabındaki hata kodda giderildi (commit `4a7fc53`): 8 üniteyle %99,2 değil **%98,3**,
  ünitesiz %91,8 değil **%59,2**. Hipotez yine destekleniyor. "Şarj ünitesi olmadan da oran yüksek" yorumu ise geçersiz.
* Filo verisi gelmediği için önerideki B planı uygulandı: sonuçlar tek sayı yerine aralık olarak verilebilir.
* Yaşlanma, ünite arızası, birlikte değişen girdiler ve iskele yükü: [DAYANIKLILIK.md](DAYANIKLILIK.md).
* Denenmeyenler: yaz tarifesi, saatlik emisyon faktörü, AIS ile gerçek doğrulama.
