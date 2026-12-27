# Dayanıklılık

Seçilen ünite ve batarya kararı, koşullar değişince de çalışıyor mu? Bu belge panelin **Dayanıklılık** sayfasındaki analizleri açıklar.
Karar her analizde sabittir; yalnızca "yaşlanmaya göre tasarım" ve "paylaşım" satırları MILP ile yeniden çözülür.

> Gemi, enerji ve maliyet verisi sentetiktir. Buradaki sayılar yöntemin davranışını gösterir, İstanbul için öneri değildir.

İncelenen karar, tüm ağın üç gün tipine göre birlikte seçilen temel çözümüdür (E-LFP-H10-M0): 18 ünite, büyük / orta / küçük sınıfta
2.500 / 1.250 / 750 kWh, 834,2 milyon TL/yıl. Karar ortaktır, ama tablolar tek bir günü gösterir. Aksi yazmıyorsa o gün hafta içidir.

## Kısa sonuç

* **Aynı iskeledeki gemilerin üniteyi paylaşması sonucu bozmuyor.** Karar sabitken üç gün tipinde de elektrikli sefer oranı değişmiyor.
  Rapor 2'deki kararda oran %100'den %95,6'ya iniyordu.
* **Batarya payı sınıfa göre çok farklı.** Hafta içi büyük sınıfta %15,0, küçük sınıfta %24,3, orta sınıfta neredeyse sıfır. Pazar günü
  büyük sınıftan 1 gemiye 2.500 kWh yeni bataryayla da yetmiyor.
* **En kritik üniteler Üsküdar ve Eminönü.** Hafta içi bütün gün çalışmazlarsa oran %95,9 ve %96,4 olur.
* **Girdiler birlikte değişince** denemelerin %51'inde hafta içi bütün seferler elektrikli kalıyor. En kötü denemede oran %99,1.

Yeniden üretmek için (`model_calistir.py` çıktısı gerekir):

```bash
python scripts/dayaniklilik.py      # -> cikti/tarife_sentetik/dayaniklilik.json
```

Yaşlanma, arıza ve saatlik yük tabloları panelde seçili karar ve gün için anında hesaplanır; kod: `vapur_opt/dayaniklilik.py`.

## 1. Batarya yaşlanması

| Kalan kapasite | Hafta içi: yetmeyen gemi | Yetmeyen enerji, kWh/gün | Elektrikli sefer | Pazar: yetmeyen gemi | Yetmeyen enerji, kWh/gün | Elektrikli sefer |
| --- | --- | --- | --- | --- | --- | --- |
| %100 | 0 | 0 | %100 | 1 | 301 | %99,76 |
| %98 | 1 | 21 | %99,95 | 3 | 374 | %99,63 |
| %94 | 1 | 64 | %99,84 | 5 | 603 | %99,33 |
| %90 | 1 | 106 | %99,74 | 6 | 908 | %98,84 |
| %80 | 3 | 328 | %99,58 | 14 | 2.110 | %97,50 |

Yaşlanma baştan hesaba katılırsa (MILP, üç gün tipi birlikte, düşmüş kapasiteyle ve yeni bataryanın fiyatıyla):

| Tasarım kapasitesi | Büyük / orta / küçük, kWh (yeni) | Ünite | Maliyet, milyon TL/yıl | Elektrikli sefer, yıl |
| --- | --- | --- | --- | --- |
| %100 | 2.500 / 1.250 / 750 | 18 | 834,2 | %99,96 |
| %90 | 2.500 / 1.500 / 750 | 18 | 863,6 (+%3,5) | %99,91 |
| %80 | 2.500 / 1.500 / 750 | 19 | 908,4 (+%8,9) | %99,81 |

Üç çözüm de en iyi olarak kanıtlandı.

**Kaç yılda %80'e iner?** Sınıfın en çok çalışan gemisi her gün hafta içindeki kadar çalışırsa 7,4 yıl (büyük), 6,2 yıl (orta), 5,4 yıl (küçük).
Maliyet hesabı sınıfın ortalama gemisini kullanır ve ömrü 10 yılla sınırlar: 9,6 / 9,1 / 9,4 yıl. Gemiler dönüşümlü çalışmazsa en yoğun geminin bataryası daha erken değişir;
bu durumda maliyet %27 artıyor ([DOGRULAMA_VE_DUYARLILIK.md](DOGRULAMA_VE_DUYARLILIK.md), bölüm 3). Kullanılan yaşlanma varsayımı:

    kayıp (%) = 20 × √(tam çevrim / 6.000) + 1,2 × √(yıl)

Kaynak: M. Baditz, *Electrification of Short-Haul Ferries: Modelling Battery Degradation, Lifetime, and Total Cost of Ownership*,
Aalborg Üniversitesi yüksek lisans tezi, 2026, Bölüm 3.3
(<https://projekter.aau.dk/projekter/files/840234092/Mate_Baditz_APEL4_thesis.pdf>). Tezdeki değerler belirli bir LFP hücresinin değil,
genel lityum iyon bataryaların varsayımıdır; sıcaklık ve şarj hızı etkisi yoktur. Üretici verisi bulununca değiştirilmelidir.

## 2. Şarj ünitesi arızası

Ünite bütün gün devre dışı, tarife ve diğer üniteler aynı. Hafta içi 18 ünitenin en etkili beşi:

| Bozulan ünite | Yetmeyen enerji, kWh/gün | Yetmeyen gemi | Elektrikli sefer |
| --- | --- | --- | --- |
| Eminönü | 5.051 | 10 | %96,41 |
| Üsküdar | 4.437 | 7 | %95,93 |
| Kabataş | 3.102 | 10 | %98,47 |
| Bostancı | 1.663 | 4 | %99,31 |
| Kadıköy | 1.036 | 3 | %99,10 |

Kalan 13 ünitenin her birinde hafta içi oran en az %98,5 kalıyor. Pazar günü en düşük oran Üsküdar arızasında: %94,0. Arızalı ünitede geceleyen gemiler geceyi bir sonraki
en uygun üniteli iskelede geçirir.

## 3. Girdilerin birlikte değişmesi

1.000 denemede gemi gücü ±%20, otel yükü ±%30 ve hız üssü 2,5–3,5 aralığında birbirinden bağımsız ve düzgün dağılımla seçildi (tohum 2026).
Hafta içi günü kullanıldı. Oran denemelerin %95'inde en az %99,5; en kötü denemede %99,1.

| Sınıf | Seçili, kWh | Gereken, kWh: %5 / orta / %95 | Seçili batarya yetti | Sınıfın üst sınırı yetti |
| --- | --- | --- | --- | --- |
| Büyük | 2.500 | 1.552 / 2.103 / 2.774 | %83,4 | %98,6 |
| Orta | 1.250 | 1.024 / 1.244 / 1.502 | %51,3 | %94,8 |
| Küçük | 750 | 469 / 564 / 663 | %100 | %100 |

Girdilerin gerçek dağılımı bilinmiyor. Bu yüzden oranlar gerçek bir olasılık değildir.

## 4. İskelelerin elektrik yükü ve paylaşılan ünite

Şarj, bekleme süresine eşit yayılmış sayılır; gerçek tepe daha yüksek olabilir. Bütün iskelelerin toplamı en çok 15,3 MW (saat 18:18).
Gece şarjı (28 MWh) bu tabloya girmez. Gemiler geceyi 18 üniteli iskelede geçirir. Hafta içi en uzun gece şarjı Büyükada ve Bostancı'da 4,7 saat, cumartesi Çengelköy'de 7,9 saattir; sınır 8 saat.

Öneri Ek 2'deki kısıt (4) şarj gücünü **gemi başına** sınırlar. Aynı iskelede bekleyen her gemi ünitenin tam gücünü alabilir:

| İskele | Kurulu ünite, kW | Tepe, kW | Aynı anda bağlı gemi |
| --- | --- | --- | --- |
| Kabataş | 2.000 | 6.000 | 9 |
| Eminönü | 2.000 | 3.962 | 10 |
| Kadıköy | 1.000 | 3.590 | 7 |
| Sarıyer | 2.000 | 2.815 | 3 |
| Üsküdar | 1.000 | 2.261 | 5 |
| Büyükada | 1.000 | 1.926 | 4 |

### Paylaşımın modele eklenmesi

Hesap sayfasındaki "Gemiler iskeledeki ünitelerin gücünü paylaşsın" seçeneği (`Girdi.paylasim`) modele şunları ekler. Varsayılan kapalıdır.

* **Ünite sayısı.** Her iskele için karar, ünite gücü ve adedidir (en çok 4 adet). Maliyet adetle çarpılır.
* **Kısıt (8).** İskelenin günü varış ve kalkış anlarıyla aralıklara bölünür. Her aralıkta o iskeledeki gemilerin aldığı toplam enerji,
  ünite gücü × adet × süre × şarj verimini aşamaz. Gemi başına sınırlar, (4) ve (5), her aralıkta da geçerlidir.
* **Varsayım.** Bir ünitenin gücü aynı anda birden çok gemiye bölünebilir. Tek bağlantılı ünitelerde gemiler sıraya girer, sonuç daha kötü olabilir.

**Ana karar paylaşımda da çalışıyor.** Verilen bir yerleşimin sonucu, gücü en ucuz biçimde paylaştıran bir doğrusal programla (LP) bulunur.
18 ünitelik kararda gemiler gücü en iyi biçimde paylaşınca elektrikli sefer oranı hafta içi ve cumartesi %100, pazar %99,8 kalıyor; paylaşımsız
modeldeki değerlerle aynı. Yukarıdaki tepeler bu nedenle zorunlu değil: gemiler şarjı günün başka beklemelerine kaydırabiliyor.

**Paylaşım kararı bilerek seçilirse.** Kısıt (8) üç gün tipini birlikte çözen modelle kullanılamıyor. Etkisi yalnızca hafta içi günüyle ölçüldü:

| Hafta içi modeli | Ünite | Büyük / orta / küçük, kWh | Maliyet, milyon TL/yıl | Elektrikli sefer |
| --- | --- | --- | --- | --- |
| Paylaşım yok | 18 | 2.000 / 1.250 / 750 | 793,2 | %100 |
| Paylaşım var | 17 | 2.000 / 1.250 / 750 | 795,9 (+%0,3) | %100 |

İki çözüm de en iyi olarak kanıtlandı. Paylaşımda Eminönü 1.000 yerine 2.000, Kadıköy 500 yerine 1.000 kW alıyor, Sarıyer'e ünite gerekmiyor.
Bu iki maliyet 365 günü hafta içi saydığı için ana sonuçla (834,2) karşılaştırılmaz.

Sınamalar (`tests/test_dayaniklilik.py`): küçük bir ağda MILP bütün seçeneklerin en iyisini buluyor; ünite sayısı çok büyük verilince sonuç
paylaşımsız modelle aynı oluyor; bağımsız denetim iskele gücünü dakika dakika kontrol ediyor.

## Rapor 3 için notlar

* Kısıt (4)'ün gemi başına yazılmış olması öneri modelinin bir eksiği olarak belirtilmeli. Yeni kararda sonucu değiştirmediği LP ile gösterildi.
* Senaryo, duyarlılık ve genetik algoritma sonuçları paylaşımsız modelle üretildi. Paylaşım yalnızca temel senaryoda denendi.
* Batarya ömrü artık kullanıma bağlı, ama sınıf ortalamasına göre. En yoğun geminin bataryası 5–7 yılda %80'e iner; bu bir model sınırı olarak yazılmalı.
* Denenmeyenler: iki ünitenin birlikte arızası, yaşlanma ile girdi değişiminin birlikte etkisi, tarifenin arızaya göre uyarlanması.
