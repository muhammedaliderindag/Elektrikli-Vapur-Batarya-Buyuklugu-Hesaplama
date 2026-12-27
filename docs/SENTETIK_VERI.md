# Sentetik veri: nasıl üretildi, hangi varsayımlara dayanıyor

İBB'den gerçek işletme verisi (gemi teknik özellikleri, hangi seferi hangi geminin yaptığı,
AIS hız kayıtları) bu dönem alınamadı. İlerleme Raporu 1'deki "Sonraki Adımlar" bu nedenle
**gerçek tarife ve gerçek iskele konumları** ile **sentetik enerji, filo ve maliyet verisi**
birleştirilerek yapıldı. Bu belge hangi değerin gerçek, hangisinin sentetik olduğunu ve
sentetik değerlerin nasıl üretildiğini tek tek açıklar.

> Bu verilerden çıkan sayılar (batarya kapasitesi, şarj iskelesi sayısı, maliyet, CO₂)
> **yöntemin çalıştığını gösterir, İstanbul için öneri değildir.** Gerçek veri geldiğinde
> yalnızca `vapur_opt/sentetik.py`, `vapur_opt/senaryo.py` ve zincir adımı değişecek;
> veri hattı ve model aynı kalacak.

## Özet tablo

| Veri | Kaynak | Gerçek mi? | Dosya |
| --- | --- | --- | --- |
| Sefer saatleri (kış tarifesi 2026-2027) | Şehir Hatları tarife PDF'i | **Gerçek** (PDF'ten okundu) | `data/islenmis/seferler.csv` |
| Ara iskelelerde varış saati | Kalkış saati − 1 dk | Varsayım | `arr_time_source` sütunu |
| Tarifede hiç olmayan varış saatleri | İskele çifti medyanı / mesafe modeli | **Sentetik** | `arr_time_source` sütunu |
| İskele konumları | Şehir Hatları aktif iskeleler KML | **Gerçek** | `data/islenmis/iskeleler.csv` |
| Tarifedeki iskele çiftlerinin mesafesi | İBB Açık Veri Portalı, Deniz Ulaşım Hatları Vektör Verisi | **Gerçek** hat çizgisi | `data/islenmis/hat_mesafeleri.csv` |
| Diğer iskele çiftlerinin mesafesi (boş seyir) | Kuş uçuşu × kıvrım katsayısı | **Sentetik** | `data/islenmis/mesafe_matrisi_nm.csv` |
| Hat → gemi sınıfı | Elle atama | **Sentetik** | `vapur_opt/tarife_tanim.py` (`HATLAR`) |
| Büyük ve orta sınıfın gücü | Yayımlanan makine gücünün %85'i | Yayından hesap | `vapur_opt/sentetik.py` (`SINIFLAR`) |
| Küçük sınıfın gücü, bütün sınıfların otel yükü | Varsayım | **Sentetik** | `vapur_opt/sentetik.py` (`SINIFLAR`) |
| Yayımlanan gemi bilgileri (29 gemi) | Şehir Hatları sitesi; büyük ve orta sınıfın gücü buradan | **Gerçek** (güç birimi varsayım) | `data/ham/gemi_yayin_degerleri.csv` |
| Sefer zincirleri (gemi-sefer eşleşmesi) | Açgözlü araç çizelgeleme | **Sentetik** | `data/islenmis/sefer_zinciri.csv` |
| Hız profilleri ve sefer enerjisi | Trapez hız profili + P∝v³ | **Sentetik** | `data/islenmis/sefer_enerji.csv` |
| AIS kayıtları | Sentetik üretici | **Sentetik** (MMSI'ler 990000xxx) | `data/islenmis/ais_kayit_sentetik.csv.gz` |
| Batarya, şarj ünitesi, elektrik, dizel maliyeti | Yayımlanan örneklerden hesap, bazıları varsayım (Bölüm 5) | **Sentetik** | `vapur_opt/senaryo.py` |
| Şebeke emisyon faktörü (2024), dizel katsayıları | Enerji Bakanlığı bilgi formu, IMO [16] | Gerçek (resmi değer) | `vapur_opt/energy.py` |

Tüm hattı yeniden üretmek için:

```bash
python scripts/veri_hazirla.py            # kayıtlı PDF hücrelerinden (data/ara/tarife_hucreleri.json)
python scripts/veri_hazirla.py --pdf tarife.pdf   # hücreleri PDF'ten yeniden okur
python scripts/model_calistir.py --runs 30
```

Rastgele adımlar sabit tohumla çalışır (`--seed 2026`); aynı komut aynı dosyaları üretir.

---

## 1. Kış tarifesinin tabloya dökülmesi (gerçek veri + iki küçük varsayım)

**Kaynak:** Şehir Hatları "Kış Tarifesi, 7 Eylül 2026 – 27 Haziran 2027" (40 sayfa PDF).

**Yöntem.** `vapur_opt/tarife.py` PDF'teki her saat ve "-" hücresini sayfa ve x-y konumuyla
okur (`pdfplumber`, yazı tipine göre sözcük ayırma; kalın yazının çift basılmış karakterleri
temizlenir). Tablo başlıkları PDF'te döndürülmüş ya da çift basılmış olduğundan otomatik
okunamıyor; bu yüzden her tablonun sütunlarının hangi iskeleye ait olduğu, hangi günlerde
geçerli olduğu ve dipnot kuralları sayfa görüntülerinden okunup `vapur_opt/tarife_tanim.py`
dosyasına elle yazıldı. Üç tablo biçimi var:

* **satır:** her satır bir gemi hareketidir, dolu hücreler uğranan iskelelerdir (ör. Kabataş–Adalar).
* **çift:** iki iskeleli hatlarda her sütun bir iskeleden diğerine kalkışları listeler (ör. Kadıköy–Kabataş).
* **elle:** sütun sırası ile saat sırası tutmayan tek tablo (Küçüksu–Beşiktaş–Kabataş, s. 24) sayfa görüntüsünden elle yazıldı.

Dipnotlar gün tiplerine çevrildi (`hafta_ici`, `cumartesi`, `pazar`): "Pazar ve resmi tatil
günleri yapılmaz", "Sadece pazar günleri yapılır" vb. Parantezli saatler bağlı seferin
saatini tekrarladığı için çift sayılmaz. 04:30'dan önceki saatler önceki hizmet gününe
yazılır (gece seferleri).

**Kapsam.** Kapsam içi tablolardaki 2.908 saat hücresinin tamamı seferlere eşlendi. 215 hücre kapsam dışı bırakıldı;
onlar da sayılınca oran **%93,1**, yani önerideki %95 hedefinin altında. Kapsam dışı tablolar:

| Tablo | Neden |
| --- | --- |
| Tuzla – Pendik – Büyükada (s. 18) | Tuzla ve Pendik iskeleleri aktif iskele KML'inde yok (İDO iskeleleri) |
| Boğaz Turları (s. 35) | Turistik tur, düzenli yolcu taşımacılığı değil |
| İstinye – Çubuklu (s. 37) | Arabalı vapur (feribot); öneride feribotlar kapsam dışı |

PDF hücreleri yeniden okundu ve sayfa görüntüleriyle karşılaştırıldı. Rapor 2'den sonra üç hata düzeltildi:

* **H04 gece hattı.** Beşiktaş sütunu varış değil kalkış saatidir. Dönüş bacakları (Beşiktaş–Kadıköy) eksikti, 04:55 kalkışı da günün başına yazılıyordu.
* **H13 ve H28.** PDF'te ayrı basılan parantezler okunmuyordu. Bağlı seferi yineleyen 6 saat ayrı sefer sayılıyordu.

Sonuç: 29 hat, hafta içi 669 gemi hareketi / 1.893 iskele-iskele bacak; cumartesi 621 / 1.778;
pazar 582 / 1.642 (`data/islenmis/veri_ozeti.json`).

**Varsayımlar (tarifede olmayan saatler):**

1. Ara iskelede yalnızca kalkış saati varsa varış = kalkış − **1 dk** (yanaşma süresi). 3.380 bacak. Gemi ara iskelede daha uzun kalıyorsa bu süre seyre sayılır.
2. Tarifede varış saati hiç olmayan bacaklarda (iki iskeleli hatlar, Eminönü'nden Kadıköy'e
   dönüş gibi) süre **sentetiktir**: aynı iskele çifti tarifede başka bir seferde saatli
   geçiyorsa o sürelerin medyanı (680 bacak), yoksa sınıf bazında tarifeden kestirilen
   `süre = a + b × mesafe` doğrusal modeli (224 bacak). Süre, sınıfın en yüksek hızının
   %90'ını aşmayacak şekilde alttan sınırlanır.
3. Gece seferleri (Kadıköy–Karaköy–Beşiktaş) cumartesi ve pazar hizmet günlerine yazıldı
   (tarifede "Cumayı cumartesiye ve cumartesiyi pazara bağlayan geceler"). Tarife "cumayı
   cumartesiye" gecesini de içerir; bu gece pazar gün tipiyle temsil edilir, yılda 104 yerine 114 gece sayılır.
4. Kadıköy–Karaköy–Eminönü ve Üsküdar–Karaköy–Eminönü hatlarında son sütun Eminönü
   *kalkışıdır*; gemi Eminönü'nden doğrudan ilk iskeleye döner varsayıldı (dönüş süresi sentetik).
   Aynı satırda iki iskeleden aynı saatte kalkış (ör. Kadıköy 21:00 / Karaköy 21:00) karşılıklı
   iki ayrı sefer olarak okundu.

**Aynı anda iki hatta yazılı bacaklar (düzeltilmedi).** Bazı bacaklar iki ayrı hat tablosunda aynı kalkış dakikasıyla geçiyor; ör.
H13/H25 Kabataş–Karaköy 17:30, H25/H26 Beşiktaş–Kabataş 07:15 ve 11:15, H15/H23 Beykoz 07:00. Tarife tek gemi mi iki gemi mi olduğunu
yazmıyor. Üç gün tipinde 18 böyle çift var (5.313 bacağın 36'sı). Çoğu çok bacaklı seferin parçası olduğu için silinemiyor, etkisi ölçülmedi.

## 2. İskeleler ve mesafeler

**Kaynak (gerçek):** Şehir Hatları aktif iskeleler KML'i (`data/ham/sehir_hatlari_iskeleleri.kml`,
56 yer imi). Aynı iskelenin yanaşma noktaları (Kadıköy-1/-2, Eminönü-1…4, Beşiktaş-1/-2,
Karaköy/-2) tek düğümde birleştirildi; koordinat ortalamaları alındı. Arabalı iskeleler
çıkarıldı. Sonuç 46 iskele; kış tarifesinde 40'ı kullanılıyor ve bunlar şarj adayı
(`charge_candidate`) olarak işaretlendi.

**Mesafe.** İBB Açık Veri Portalı'nın "Deniz Ulaşım Hatları Vektör Verisi" (`data/ham/deniz_ulasim_hatlari.geojson`, 4 Kasım 2026 tarihli
dosya) her hattın çizgisini verir. İki iskele arasındaki mesafe, ikisine de 250 m'den yakın geçen en kısa çizgi parçasının uzunluğudur
(`iskele.hat_mesafeleri`). Tarifedeki 102 iskele çiftinin hepsi eşleşti:

* 86 çiftte (bacakların %91,5'i) çizgi doğrudan gider. Çizgi uzunluğu kuş uçuşunun ortalama 1,10 katıdır.
* 16 çiftte çizgi başka bir iskeleye uğrar. Bu çiftlerde uzunluk, aşağıdaki kestirimle üstten sınırlandı.

Ortak hattı olmayan çiftlerde (yalnızca boş seyir) mesafe kestirimdir: kuş uçuşu × 1,05 (çok kısa) ile 1,15 (2 deniz milinden uzun) arası
katsayı. Eski kestirim, bacak sayısıyla ağırlıklı ortalamada hat uzunluğundan %2,7 fazlaydı.

## 3. Sefer zincirleri (sentetik)

Hangi seferi hangi geminin yaptığı kamuya açık değil. `vapur_opt/zincir.py` önerideki
gibi tarifeden en az gemi sayısını hedefleyen bir araç çizelgeleme kuralıyla zincir kurar:

* Gemi hareketleri kalkış saatine göre işlenir; kalkış iskelesinde en az 3 dk'dır bekleyen
  aynı sınıftan gemi varsa **en uzun süredir bekleyen** seçilir (FIFO).
* Yoksa en fazla 5 deniz mili uzaktaki boş gemi **boş seyirle** getirilir (yolcusuz bacak,
  enerjisi hesaba katılır; hafta içi 18, cumartesi 13, pazar 20 boş seyir).
* O da yoksa filoya yeni gemi eklenir. Sınıflar arasında gemi paylaşımı yoktur.

Hat → gemi sınıfı ataması (`HATLAR`) sentetiktir: Adalar, Boğaz, Kadıköy/Üsküdar–Eminönü gibi
yoğun ve uzun hatlar "büyük", Haliç ve kısa Boğaz hatları "orta", tek iskele çiftli kısa
hatlar "küçük".

**Bulgu:** Bu kuralla hafta içi filo 69 gemi çıkıyor (42 büyük, 13 küçük, 14 orta). Aynı veride
iki taraflı eşleştirmeyle hesaplanan kesin en az filo 67 (5 nm boş seyirle), yani açgözlü kural
en iyiye çok yakın. Tarifede aynı anda seferde olan gemi sayısı en çok 51. Gerçek filonun
(öneride 30 vapur) bundan küçük olmasının olası nedenleri: sınıflar arası gemi paylaşımı,
daha uzun boş seyirler ve kiralık/özel gemiler. Filo büyüklüğü batarya maliyetini
(n_k × B_k) doğrudan etkilediği için AIS'ten gözlenen gerçek zincirlerle değiştirilmesi en
öncelikli iştir.

## 4. Hız profilleri ve sefer enerjisi (sentetik)

**Gemi sınıfları** (`vapur_opt/sentetik.py`, `SINIFLAR`):

| Sınıf | P_ref (kW) | v_ref (kn) | v_max (kn) | Otel yükü (kW) | İvme (m/s²) | Yolcu |
| --- | --- | --- | --- | --- | --- | --- |
| büyük | 590 | 12 | 14 | 80 | 0,06 | ~1.500 |
| orta | 380 | 11 | 13 | 30 | 0,08 | ~700 |
| küçük | 210 | 10 | 12 | 15 | 0,10 | ~300 |

* **Büyük ve orta sınıfın gücü (yayından hesap).** Şehir Hatları'nın yayımladığı makine gücü 14 knotta 1.103 kW (1.450–1.519 yolculuk 11 gemi) ve 13 knotta
  736 kW'tır (700 yolculuk 4 gemi). Yayımlanan hızda motorun %85 yükte çalıştığı varsayıldı ve küp yasasıyla referans hıza inildi:
  0,85 × 1.103 × (12/14)³ = 590 kW, 0,85 × 736 × (11/13)³ ≈ 380 kW. Rapor 2'deki değerler (1.100 ve 550 kW) kurulu makine gücünü aşıyordu.
* **Küçük sınıfın gücü (varsayım).** Yayımlanmış karşılığı yok; orta sınıftan ölçeklendi. Etkisi duyarlılık tablosunda.
* **Otel yükü (varsayım).** Elektrikli Ellen feribotunda (Danimarka, 60 m) yaklaşık 55 kW ölçülmüştür
  (<https://hrcak.srce.hr/file/410688>). Büyük sınıfta güvenli tarafta 80 kW alındı; duyarlılıkta %70'i ve %130'u denendi.
* **Karşılaştırma.** Büyük sınıf 12 knotta deniz mili başına 61 kWh çeker. Ellen'de ölçülen değer 22 mil gidiş dönüş için 1.600 kWh, yani 73 kWh'tir. Aynı mertebededir.
  Rapor 2'deki değer yaklaşık 107 kWh idi.

**Hız profili:** her bacak için 10 sn aralıklı trapez profil: kalkışta 0,5 dk 3 kn manevra,
sınıf ivmesiyle seyir hızına çıkış, sabit seyir, yavaşlama, varışta 0,5 dk manevra. Seyir hızı,
profil tarifedeki süre içinde bacak mesafesini alacak şekilde ikiye bölme ile bulunur.
Gerekli hız v_max'ı aşarsa bacak `speed_capped` olarak işaretlenir; gemi yolu v_max ile tamamlar, enerji eksik sayılmaz ve
tarifeye gecikme `delay_min` sütununa yazılır (5.364 bacağın 466'sı; gecikme ortanca 0,7, en çok 2,2 dk). Gecikme sonraki sefere aktarılmaz.

**Enerji:** önerideki model, `P = P_ref (v/v_ref)³`, sevk zinciri verimi 0,90, sabit otel yükü
(`vapur_opt/energy.py`). `sefer_enerji.csv` hava payı olmadan yazılır; senaryodaki kötü hava
payı (%10/%20) model kurulurken çarpan olarak eklenir. Örnek: büyük vapur, Kadıköy–Karaköy
2,87 nm / 24 dk → ~91 kWh.

**Sentetik AIS denemesi** (önerideki 300 sefer hedefi kadar: her sınıftan 100 bacak):
"gerçek" süre tarifedeki süreden N(0; max(0,5 dk, %8 × süre)) sapar; konum iki iskele arasında
düz çizgide 10 m GPS gürültülü; SOG 0,3 kn gürültülü; mesajların %2'si düşer, %0,5'i 35-60 kn
aykırı hız taşır, bacakların %5'inde 6 dk yayın boşluğu vardır. Bu kayıtlar önerideki Ek 4
kalite kontrol kurallarından geçirildi: 97 aykırı mesaj elendi, 11 bacak boşluk nedeniyle
dışarıda kaldı, kalkış ve varış iskelesi 46 iskele arasından seçildiğinde eşleşme %100. Ölçülen hareket süresinin tarifeye göre
ortalama mutlak yüzde hatası %8,5 (büyük %8,9, küçük %5,3, orta %11,1). Bu sayı enerji
modelinin değil, **AIS işleme hattının** sınamasıdır; sentetik gürültünün büyüklüğünü geri
okur. Gerçek AIS alıcısı kurulduğunda aynı kod gerçek kayıtlarla çalışacak.

## 5. Maliyet ve senaryo parametreleri

`vapur_opt/senaryo.py`. Yıllık maliyet = yatırım × r / (1 − (1 + r)^−ömür), r = %8 reel faiz. Kur 51,5 TL/$ (TCMB satış, 25 Aralık 2026).
"Etiket" sütunu: **yayın** (kaynakta yazan değer), **hesap** (yayından türetildi), **varsayım** (kaynak bulunamadı).

| Parametre | Değer | Etiket | Kaynak ve not |
| --- | --- | --- | --- |
| Batarya yatırımı, LFP / NMC | 500 / 750 $/kWh | yayın | Casco Bay Lines elektrikli feribot fizibilite çalışması, Kasım 2025, s. 49 (<https://www.cascobaylines.com/uploads/23494-099-1-R0-Ferry-Propulsion-Option-Feasibility-Study.pdf>). T&E'nin Şubat 2026 raporu NMC için 300 €/kWh yazar; düşük ve yüksek uçlar duyarlılıkta |
| Batarya ömrü | en çok 10 yıl | varsayım | 10 yılda yıllık maliyet LFP 3.838, NMC 5.756 TL/kWh. Batarya %80 kapasiteye daha erken inerse ömür o süredir (yaşlanma varsayımı: [DAYANIKLILIK.md](DAYANIKLILIK.md)). Günlük kullanım sınıf ortalamasıdır; duyarlılıkta sabit 10 yıl ve en yoğun gemi |
| Şarj ünitesi yatırımı | 430 $/kW | hesap + varsayım | Ünite ≈ 330 $/kW: Norled'in 3 × 4 MW ihalesi ≈ 40 milyon NOK (<https://www.electrive.com/2025/04/29/norled-orders-mcs-onshore-chargers-for-battery-hybrid-ferries/>). Şebeke bağlantısı 100 $/kW varsayımdır; Ellen'de 1,38 milyon € ödenmiştir, yere göre çok değişir |
| Ünite ömrü | 20 yıl | varsayım | 500 / 1.000 / 2.000 kW için yılda 1,13 / 2,26 / 4,51 milyon TL |
| Reel faiz | %8 | varsayım | Türkiye için resmî bir proje iskonto oranı bulunamadı; duyarlılıkta %5 ve %10 |
| Kullanılabilir doluluk | %20–90 | öneri | Bölüm 2.4. Rapor 2'de LFP için %10–90 kullanılmıştı |
| En yüksek şarj oranı, LFP / NMC | 1,0 C / 1,5 C | yayın / varsayım | Casco Bay çalışması LFP için kısa süreli 1 C, sürekli 0,5 C yazar; 0,5 C duyarlılıkta |
| Şarj verimi | 0,92 | yayın | Ellen: şebekeden 1.739 kWh, bataryaya 1.600 kWh |
| Elektrik | 4,09 TL/kWh | yayın | Orta gerilim sanayi, 2,91 enerji + 1,18 dağıtım, 4 Nisan 2026 (<https://blueenergy.com.tr/elektrik-tarifeleri>, üçüncü taraf) |
| Deniz motorini | 58 TL/L | hesap | Pompa 89,10 TL, KDV ve ÖTV düşülerek (25 Aralık 2026). Kabotajda ÖTV'siz yakıt varsayıldı |
| Motorin yoğunluğu, motor verimi | 0,84 kg/L, 0,40 | varsayım | Hibritte karşılanamayan enerji ≈ 13 TL/kWh |
| Tam elektrikli ceza | 1.000 TL/kWh | model | Maliyet değil, eksik enerjiyi önleyen katsayı; duyarlılıkta 100 ve 10.000 |
| Batarya düzeyleri | 250 … 5.000 kWh (11 düzey) | model | |
| Sınıf başına batarya üst sınırı | büyük 3.000, orta 1.500, küçük 750 kWh | varsayım | Gemide yer ve ağırlık sınırı yerine |
| Şarja bağlanma ve ayrılma | 1 dk | varsayım | Her beklemeden düşülür; duyarlılıkta 0 ve 2 dk |
| Gece şarj süresi | 8 saat | varsayım | Bir ünitenin bir gecede verebildiği enerji = güç × 8 saat × 0,92; duyarlılıkta 6 ve 10 saat |
| Gece boş seyir hızı | 9 knot | varsayım | Üniteli iskeleye gidiş ve sabah ilk iskeleye dönüş |
| Yıldaki günler | 251 hafta içi, 52 cumartesi, 62 pazar ve tatil | hesap | Bütün yıl kış tarifesi sayılır |

Senaryo kodu önerideki Ek 3 ile aynıdır (ör. temel senaryo `E-LFP-H10-M0`); `M+` maliyetleri %20 artırır, `M-` %20 düşürür.

**CO₂.** Dizel referansı sevk ve otel yükü enerjisinden (iskelede beklerken de) hesaplanır: motor verimi 0,40, alt ısıl değer 42.700 kJ/kg,
3,206 t CO₂/t yakıt. Elektrikli işletme, gündüz ve gece şarjının şebeke enerjisi × 0,462 kg CO₂/kWh'tir (2024, dağıtım hattı;
Enerji Bakanlığı değeri, <https://yesilhaber.net/elektrik-emisyon-faktorleri-2024/> üzerinden okundu). Hibritte karşılanamayan
enerjinin dizel emisyonu eklenir. Önerinin Ek 5'indeki elle örnek 2022 değeriyle (0,474) sınanır.

**Otel yükü** seyirde ve iskelede beklerken sayılır. Bekleyen gemi üniteli iskeledeyse bu yük şarj sırasında üniteden, değilse bataryadan
karşılanır. Kötü hava payı yalnızca seyir enerjisine uygulanır.

**Gece şarjı (varsayım).** Öneri (kısıt 7) her gemiyi sabah dolu sayar. Temel model bunun yerine şunları kullanır:

* Gemi, yolunu en az uzatan üniteli iskelede geceler. Gidiş ve dönüşün enerjisi bataryadan düşer.
* Aynı sınıftan gemiler ertesi sabah birbirinin seferlerini devralabilir. Eşleşme, toplam boş yolu en aza indirir ve her gemiye gece en az 5 saat bırakır.
* Bir iskelede bir gecede verilen toplam enerji, ünitenin 8 saatte verebildiğini aşamaz. Gemi güne yalnızca gece alabildiği enerjiyle başlar.
* Hiç ünite yoksa gece şarjı da yoktur.

Modelde olmayanlar: gece personel gideri, gemilerin üniteye hangi sırayla bağlanacağı ve gün tipleri arasındaki geçiş (her gün tipi kendini izleyen gün sayılır).

## 6. Gerçek veri geldiğinde ne değişecek

| Gerçek veri | Değiştirilecek yer |
| --- | --- |
| AIS hız profilleri | `sentetik.speed_profile` yerine ölçülen profil; MAPE gerçek süreyle |
| AIS gemi kimlikleri | `zincir.build_chains` yerine gözlenen zincirler (`source` sütunu) |
| Gemi teknik verisi | `sentetik.SINIFLAR` ve `tarife_tanim.HATLAR` sınıf ataması |
| Maliyet teklifleri, EPİAŞ fiyatları | `senaryo.py` |
