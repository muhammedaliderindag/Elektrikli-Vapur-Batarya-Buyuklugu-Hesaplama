# Dayanıklılık

Seçilen ünite ve batarya kararı, koşullar değişince de çalışıyor mu? Bu belge panelin **Dayanıklılık** sayfasındaki analizleri açıklar.
Karar her analizde sabittir; yalnızca "yaşlanmaya göre tasarım", "paylaşım" ve "gece şarjı" satırları MILP ile yeniden çözülür.

> Gemi, enerji ve maliyet verisi sentetiktir. Buradaki sayılar yöntemin davranışını gösterir, İstanbul için öneri değildir.

Sayılar tüm ağ, hafta içi, temel senaryo (E-LFP-H10-M0) ve kayıtlı MILP çözümü içindir (16 ünite, 449,1 milyon TL/yıl).

## Kısa sonuç

* **Model, iskeledeki ünitenin paylaşıldığını hesaba katmıyor.** Üniteler paylaşılırsa kayıtlı yerleşimde elektrikli sefer oranı
  %100'den %95,6'ya iner. Paylaşım modele katılınca MILP yine 16 üniteyle %100'ü buluyor (+1,1 milyon TL/yıl, +%0,24).
* **Batarya payı çok dar.** Büyük sınıfta %0,7, orta sınıfta %1,7. Kapasite %98'e inince ilk 2 gemi yetersiz kalır.
* **En kritik üniteler Eminönü ve Kabataş.** Biri bütün gün çalışmazsa oran %94,9 ya da %96,6 olur.
* **Girdiler birlikte değişince** denemelerin %46'sında bütün seferler elektrikli kalır; oran denemelerin %90'ında %97,1 ile %100 arasındadır.

Yeniden üretmek için (en çok 20 dk; süreyi paylaşımlı MILP belirler):

```bash
python scripts/dayaniklilik.py      # -> cikti/tarife_sentetik/dayaniklilik.json
```

Yaşlanma, arıza ve saatlik yük tabloları panelde seçili karar için anında hesaplanır; kod: `vapur_opt/dayaniklilik.py`.

## 1. Batarya yaşlanması

| Kalan kapasite | Yetmeyen gemi | Yetmeyen enerji, kWh/gün | Re |
| --- | --- | --- | --- |
| %100 | 0 | 0 | %100 |
| %98 | 2 | 31 | %99,90 |
| %94 | 5 | 237 | %99,63 |
| %90 | 12 | 878 | %99,01 |
| %80 | 18 | 3.496 | %97,76 |

Yaşlanma baştan hesaba katılırsa (MILP, düşmüş kapasiteyle, yeni bataryanın fiyatıyla):

| Tasarım kapasitesi | Büyük / orta / küçük, kWh | Üniteli iskele | Maliyet, milyon TL/yıl | Re |
| --- | --- | --- | --- | --- |
| %100 | 2.500 / 1.500 / 750 | 16 | 449,1 | %100 |
| %90 | 3.000 / 1.500 / 750 | 17 | 486,5 (+%8,3) | %100 |
| %80 | 3.000 / 1.500 / 750 | 22 | 528,2 (+%17,6) | %99,90 |

Mevcut yerleşimle %80 kapasitede hiçbir sınıfta fiziksel üst sınır yetmiyor; açık ancak daha çok üniteyle kapanıyor.

**Kaç yılda %80'e iner?** Sınıfın en çok çalışan gemisi için 4,7 yıl (büyük), 6,2 yıl (orta), 4,4 yıl (küçük). Bu bir ölçüm değildir. Kullanılan varsayım:

    kayıp (%) = 20 × √(tam çevrim / 6.000) + 1,2 × √(yıl)

Kaynak: M. Baditz, *Electrification of Short-Haul Ferries: Modelling Battery Degradation, Lifetime, and Total Cost of Ownership*,
Aalborg Üniversitesi yüksek lisans tezi, 2026, Bölüm 3.3
(<https://projekter.aau.dk/projekter/files/840234092/Mate_Baditz_APEL4_thesis.pdf>). Tezdeki değerler belirli bir LFP hücresinin değil,
genel lityum iyon bataryaların varsayımıdır; sıcaklık ve şarj hızı etkisi yoktur. Üretici verisi bulununca değiştirilmelidir.

## 2. Şarj ünitesi arızası

Ünite bütün gün devre dışı, tarife ve diğer üniteler aynı. 16 ünitenin en etkili beşi:

| Bozulan ünite | Yetmeyen enerji, kWh/gün | Yetmeyen gemi | Re |
| --- | --- | --- | --- |
| Eminönü | 10.494 | 11 | %94,94 |
| Kabataş | 9.033 | 17 | %96,61 |
| Bostancı | 5.111 | 8 | %98,54 |
| Üsküdar | 4.936 | 8 | %96,30 |
| Büyükada | 3.996 | 9 | %98,59 |

Kalan 11 ünitenin her birinde oran en az %99,3 kalıyor.

## 3. Girdilerin birlikte değişmesi

1.000 denemede gemi gücü ve otel yükü ±%20, hız üssü 2,5–3,5 aralığında birbirinden bağımsız ve düzgün dağılımla seçildi (tohum 2026).
En kötü denemede Re %94,99.

| Sınıf | Seçili, kWh | Gereken, kWh: %5 / orta / %95 | Seçili batarya yetti | Sınıfın üst sınırı yetti |
| --- | --- | --- | --- | --- |
| Büyük | 2.500 | 2.055 / 2.543 / 3.351 | %46,1 | %85,9 |
| Orta | 1.500 | 1.200 / 1.479 / 1.867 | %52,5 | %52,5 |
| Küçük | 750 | 540 / 673 / 811 | %76,1 | %76,1 |

Girdilerin gerçek dağılımı bilinmiyor. Bu yüzden oranlar gerçek bir olasılık değildir.

## 4. İskelelerin elektrik yükü ve paylaşılan ünite

Şarj, bekleme süresine eşit yayılmış sayılır; gerçek tepe daha yüksek olabilir. Bütün iskelelerin toplamı en çok 19,6 MW (saat 09:59).
Gece şarjı (112 MWh) bu tabloya girmez; gemilerin geceyi geçirdiği 22 iskelenin 6'sında ünite yoktur, model şarjı orada da mümkün sayar.

Öneri Ek 2'deki kısıt (4) şarj gücünü **gemi başına** sınırlar. Aynı iskelede bekleyen her gemi ünitenin tam gücünü alır:

| İskele | Kurulu ünite, kW | Tepe, kW | Aynı anda bağlı gemi |
| --- | --- | --- | --- |
| Kabataş | 1.000 | 4.582 | 8 |
| Üsküdar | 2.000 | 4.130 | 6 |
| Beşiktaş | 1.000 | 3.275 | 5 |
| Bostancı | 2.000 | 3.087 | 3 |
| Büyükada | 1.000 | 2.901 | 4 |
| Eminönü | 500 | 2.555 | 10 |
| Kadıköy | 500 | 2.008 | 5 |

### Paylaşımın modele eklenmesi

Hesap sayfasındaki "Gemiler iskeledeki ünitelerin gücünü paylaşsın" seçeneği (`Girdi.paylasim`) modele şunları ekler. Varsayılan kapalıdır,
kayıtlı sonuçlar değişmez.

* **Ünite sayısı.** Her iskele için karar, ünite gücü ve adedidir (en çok 4 adet). Maliyet adetle çarpılır.
* **Kısıt (8).** İskelenin günü varış ve kalkış anlarıyla aralıklara bölünür. Her aralıkta o iskeledeki gemilerin aldığı toplam enerji,
  ünite gücü × adet × süre × şarj verimini aşamaz. Gemi başına sınırlar, (4) ve (5), her aralıkta da geçerlidir.
* **Varsayım.** Bir ünitenin gücü aynı anda birden çok gemiye bölünebilir. Tek bağlantılı ünitelerde gemiler sıraya girer, sonuç daha kötü olabilir.

Verilen bir yerleşimin sonucu, gücü en ucuz biçimde paylaştıran bir doğrusal programla (LP) bulunur.

| Durum | Ünite | Re | Yetmeyen gemi | Maliyet, milyon TL/yıl |
| --- | --- | --- | --- | --- |
| Paylaşım yok (öneri Ek 2) | 16 | %100 | 0 | 449,1 |
| Aynı yerleşim, güç en iyi biçimde paylaşılıyor | 16 | %95,6 | 15 | aynı yatırım, günde 8.178 kWh eksik |
| MILP paylaşımı bilerek seçiyor | 16 | %100 | 0 | 450,2 (+1,1; +%0,24) |

MILP ek ünite kurmuyor, güçleri değiştiriyor: Kabataş 1.000 → 2.000 kW, Eminönü 500 → 1.000 kW, Beşiktaş 1.000 → 500 kW. Bataryalar aynı kalıyor.
Kınalıada ile Maltepe yine eş maliyetlidir. Çözüm 20 dakikalık süre sınırında durdu; en iyi olduğu kanıtlanmadı, en iyi çözümden en çok %0,25 pahalıdır.

Sınamalar (`tests/test_dayaniklilik.py`): küçük bir ağda MILP bütün seçeneklerin en iyisini buluyor; ünite sayısı çok büyük verilince sonuç
paylaşımsız modelle aynı oluyor; bağımsız denetim iskele gücünü dakika dakika kontrol ediyor.

## 5. Gece şarjını maliyete katmak

Hesap sayfasındaki "Gece şarjının elektriğini maliyete kat" seçeneği (`Girdi.gece_sarji`) amaç fonksiyonuna gün sonunda bataryayı üst sınıra
tamamlayan elektriği ekler. Varsayılan kapalıdır, bu yüzden kayıtlı sonuçlar değişmez. Açıkken MILP 20 ünite, 2.500 / 1.250 / 750 kWh ve
611,3 milyon TL/yıl bulur; kayıtlı kararın aynı hesapla maliyeti 612,9 milyon TL/yıldır. Değerler `dogrulama.json` içindeki ayrı hesapla aynıdır.

## Rapor 3 için notlar

* Kısıt (4)'ün gemi başına yazılmış olması öneri modelinin bir eksiği olarak belirtilmeli; kısıt (8) ile giderildi. Ünite sayısı 16 kalıyor, Kabataş ve Eminönü'ne daha güçlü ünite gerekiyor.
* Kayıtlı senaryo, duyarlılık ve genetik algoritma sonuçları paylaşımsız modelle üretildi. Paylaşım yalnızca temel senaryoda denendi.
* Denenmeyenler: iki ünitenin birlikte arızası, yaşlanma ile girdi değişiminin birlikte etkisi, tarifenin arızaya göre uyarlanması.
