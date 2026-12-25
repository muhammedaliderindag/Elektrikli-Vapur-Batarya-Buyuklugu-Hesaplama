# Dayanıklılık

Seçilen ünite ve batarya kararı, koşullar değişince de çalışıyor mu? Bu belge panelin **Dayanıklılık** sayfasındaki analizleri açıklar.
Karar her analizde sabittir; yalnızca "yaşlanmaya göre tasarım" ve "paylaşım" satırları MILP ile yeniden çözülür.

> Gemi, enerji ve maliyet verisi sentetiktir. Buradaki sayılar yöntemin davranışını gösterir, İstanbul için öneri değildir.

İncelenen karar, tüm ağın üç gün tipine göre birlikte seçilen temel çözümüdür (E-LFP-H10-M0): 18 ünite, büyük / orta / küçük sınıfta
2.000 / 1.250 / 750 kWh, 776,7 milyon TL/yıl. Karar ortaktır, ama tablolar tek bir günü gösterir. Aksi yazmıyorsa o gün hafta içidir.

## Kısa sonuç

* **Aynı iskeledeki gemilerin üniteyi paylaşması sonucu bozmuyor.** Karar sabitken üç gün tipinde de elektrikli sefer oranı değişmiyor.
  Rapor 2'deki kararda oran %100'den %95,6'ya iniyordu.
* **Batarya payı sınıfa göre çok farklı.** Hafta içi büyük sınıfta %9,9, küçük sınıfta %25,4, orta sınıfta neredeyse sıfır. Pazar günü
  büyük sınıftan 2 gemiye 2.000 kWh yeni bataryayla da yetmiyor.
* **En kritik ünite Eminönü.** Bütün gün çalışmazsa hafta içi oran %94,8 olur.
* **Girdiler birlikte değişince** denemelerin %51'inde hafta içi bütün seferler elektrikli kalıyor. En kötü denemede oran %98,7.

Yeniden üretmek için (`model_calistir.py` çıktısı gerekir):

```bash
python scripts/dayaniklilik.py      # -> cikti/tarife_sentetik/dayaniklilik.json
```

Yaşlanma, arıza ve saatlik yük tabloları panelde seçili karar ve gün için anında hesaplanır; kod: `vapur_opt/dayaniklilik.py`.

## 1. Batarya yaşlanması

| Kalan kapasite | Hafta içi: yetmeyen gemi | Yetmeyen enerji, kWh/gün | Elektrikli sefer | Pazar: yetmeyen gemi | Yetmeyen enerji, kWh/gün | Elektrikli sefer |
| --- | --- | --- | --- | --- | --- | --- |
| %100 | 0 | 0 | %100 | 2 | 916 | %99,27 |
| %98 | 1 | 21 | %99,95 | 5 | 1.012 | %99,09 |
| %94 | 1 | 64 | %99,84 | 8 | 1.330 | %98,60 |
| %90 | 2 | 107 | %99,68 | 9 | 1.858 | %97,87 |
| %80 | 4 | 419 | %99,47 | 16 | 4.079 | %95,74 |

Yaşlanma baştan hesaba katılırsa (MILP, üç gün tipi birlikte, düşmüş kapasiteyle ve yeni bataryanın fiyatıyla):

| Tasarım kapasitesi | Büyük / orta / küçük, kWh (yeni) | Ünite | Maliyet, milyon TL/yıl | Elektrikli sefer, yıl |
| --- | --- | --- | --- | --- |
| %100 | 2.000 / 1.250 / 750 | 18 | 776,7 | %99,87 |
| %90 | 2.000 / 1.500 / 750 | 17 | 833,0 (+%7,2) | %99,78 |
| %80 | 2.500 / 1.500 / 750 | 19 | 878,2 (+%13,1) | %99,82 |

Üç çözüm de en iyi olarak kanıtlandı.

**Kaç yılda %80'e iner?** Sınıfın en çok çalışan gemisi her gün hafta içindeki kadar çalışırsa 6,1 yıl (büyük), 6,2 yıl (orta), 5,4 yıl (küçük).
Maliyet hesabındaki batarya ömrü 10 yıldır; bu varsayım altında gereken erken değişimin maliyeti sonuçlarda **yoktur**. Kullanılan yaşlanma varsayımı:

    kayıp (%) = 20 × √(tam çevrim / 6.000) + 1,2 × √(yıl)

Kaynak: M. Baditz, *Electrification of Short-Haul Ferries: Modelling Battery Degradation, Lifetime, and Total Cost of Ownership*,
Aalborg Üniversitesi yüksek lisans tezi, 2026, Bölüm 3.3
(<https://projekter.aau.dk/projekter/files/840234092/Mate_Baditz_APEL4_thesis.pdf>). Tezdeki değerler belirli bir LFP hücresinin değil,
genel lityum iyon bataryaların varsayımıdır; sıcaklık ve şarj hızı etkisi yoktur. Üretici verisi bulununca değiştirilmelidir.

## 2. Şarj ünitesi arızası

Ünite bütün gün devre dışı, tarife ve diğer üniteler aynı. Hafta içi 18 ünitenin en etkili beşi:

| Bozulan ünite | Yetmeyen enerji, kWh/gün | Yetmeyen gemi | Elektrikli sefer |
| --- | --- | --- | --- |
| Eminönü | 7.373 | 13 | %94,82 |
| Üsküdar | 2.993 | 6 | %97,15 |
| Bostancı | 2.800 | 5 | %98,89 |
| Kabataş | 2.590 | 5 | %98,84 |
| Büyükada | 2.262 | 7 | %98,94 |

Kalan 13 ünitenin her birinde hafta içi oran en az %98,5 kalıyor. Pazar günü en düşük oran Üsküdar arızasında: %94,5.

## 3. Girdilerin birlikte değişmesi

1.000 denemede gemi gücü ±%20, otel yükü ±%30 ve hız üssü 2,5–3,5 aralığında birbirinden bağımsız ve düzgün dağılımla seçildi (tohum 2026).
Hafta içi günü kullanıldı. Oran denemelerin %95'inde en az %99,5; en kötü denemede %98,7.

| Sınıf | Seçili, kWh | Gereken, kWh: %5 / orta / %95 | Seçili batarya yetti | Sınıfın üst sınırı yetti |
| --- | --- | --- | --- | --- |
| Büyük | 2.000 | 1.455 / 1.793 / 2.201 | %79,9 | %100 |
| Orta | 1.250 | 1.024 / 1.244 / 1.502 | %51,3 | %94,8 |
| Küçük | 750 | 462 / 556 / 654 | %100 | %100 |

Girdilerin gerçek dağılımı bilinmiyor. Bu yüzden oranlar gerçek bir olasılık değildir.

## 4. İskelelerin elektrik yükü ve paylaşılan ünite

Şarj, bekleme süresine eşit yayılmış sayılır; gerçek tepe daha yüksek olabilir. Bütün iskelelerin toplamı en çok 14,7 MW (saat 09:58).
Gece şarjı (84 MWh) bu tabloya girmez. Gemilerin geceyi geçirdiği 22 iskelenin 4'ünde ünite yoktur; model şarjı orada da mümkün sayar.

Öneri Ek 2'deki kısıt (4) şarj gücünü **gemi başına** sınırlar. Aynı iskelede bekleyen her gemi ünitenin tam gücünü alabilir:

| İskele | Kurulu ünite, kW | Tepe, kW | Aynı anda bağlı gemi |
| --- | --- | --- | --- |
| Kabataş | 1.000 | 3.655 | 7 |
| Kadıköy | 1.000 | 2.982 | 5 |
| Sarıyer | 2.000 | 2.815 | 3 |
| Eminönü | 2.000 | 2.802 | 10 |
| Üsküdar | 1.000 | 2.137 | 5 |
| Beşiktaş | 1.000 | 1.849 | 3 |

### Paylaşımın modele eklenmesi

Hesap sayfasındaki "Gemiler iskeledeki ünitelerin gücünü paylaşsın" seçeneği (`Girdi.paylasim`) modele şunları ekler. Varsayılan kapalıdır.

* **Ünite sayısı.** Her iskele için karar, ünite gücü ve adedidir (en çok 4 adet). Maliyet adetle çarpılır.
* **Kısıt (8).** İskelenin günü varış ve kalkış anlarıyla aralıklara bölünür. Her aralıkta o iskeledeki gemilerin aldığı toplam enerji,
  ünite gücü × adet × süre × şarj verimini aşamaz. Gemi başına sınırlar, (4) ve (5), her aralıkta da geçerlidir.
* **Varsayım.** Bir ünitenin gücü aynı anda birden çok gemiye bölünebilir. Tek bağlantılı ünitelerde gemiler sıraya girer, sonuç daha kötü olabilir.

**Ana karar paylaşımda da çalışıyor.** Verilen bir yerleşimin sonucu, gücü en ucuz biçimde paylaştıran bir doğrusal programla (LP) bulunur.
18 ünitelik kararda gemiler gücü en iyi biçimde paylaşınca elektrikli sefer oranı hafta içi %100, cumartesi %99,9 ve pazar %99,3 kalıyor; paylaşımsız
modeldeki değerlerle aynı. Yukarıdaki tepeler bu nedenle zorunlu değil: gemiler şarjı günün başka beklemelerine kaydırabiliyor.

**Paylaşım kararı bilerek seçilirse.** Kısıt (8) üç gün tipini birlikte çözen modelle kullanılamıyor. Etkisi yalnızca hafta içi günüyle ölçüldü:

| Hafta içi modeli | Ünite | Büyük / orta / küçük, kWh | Maliyet, milyon TL/yıl | Elektrikli sefer |
| --- | --- | --- | --- | --- |
| Paylaşım yok | 16 | 2.000 / 1.250 / 750 | 715,1 | %100 |
| Paylaşım var | 16 | 2.000 / 1.250 / 750 | 717,4 (+%0,3) | %100 |

İki çözüm de en iyi olarak kanıtlandı. Ünite sayısı aynı; paylaşımda Eminönü 1.000 yerine 2.000 kW alıyor, Maltepe ve Küçüksu yerine Kınalıada ve İstinye
seçiliyor. Bu iki maliyet 365 günü hafta içi saydığı için ana sonuçla (776,7) karşılaştırılmaz.

Sınamalar (`tests/test_dayaniklilik.py`): küçük bir ağda MILP bütün seçeneklerin en iyisini buluyor; ünite sayısı çok büyük verilince sonuç
paylaşımsız modelle aynı oluyor; bağımsız denetim iskele gücünü dakika dakika kontrol ediyor.

## Rapor 3 için notlar

* Kısıt (4)'ün gemi başına yazılmış olması öneri modelinin bir eksiği olarak belirtilmeli. Yeni kararda sonucu değiştirmediği LP ile gösterildi.
* Senaryo, duyarlılık ve genetik algoritma sonuçları paylaşımsız modelle üretildi. Paylaşım yalnızca temel senaryoda denendi.
* Batarya ömrü 10 yıl sayılıyor, yaşlanma varsayımı ise 5–6 yılda %80 kapasite veriyor. Bu tutarsızlık bir model sınırı olarak yazılmalı.
* Denenmeyenler: iki ünitenin birlikte arızası, yaşlanma ile girdi değişiminin birlikte etkisi, tarifenin arızaya göre uyarlanması.
