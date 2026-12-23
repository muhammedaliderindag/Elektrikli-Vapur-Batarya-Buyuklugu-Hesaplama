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
| İskeleler arası mesafe | Kuş uçuşu × kıvrım katsayısı | **Sentetik** | `data/islenmis/mesafe_matrisi_nm.csv` |
| Hat → gemi sınıfı | Elle atama | **Sentetik** | `vapur_opt/tarife_tanim.py` (`HATLAR`) |
| Gemi sınıfı güç/hız/otel yükü | Literatür mertebesinde yer tutucu | **Sentetik** | `vapur_opt/sentetik.py` (`SINIFLAR`) |
| Yayımlanan gemi bilgileri (29 gemi) | Şehir Hatları sitesi; modelde kullanılmaz | **Gerçek** (güç birimi varsayım) | `data/ham/gemi_yayin_degerleri.csv` |
| Sefer zincirleri (gemi-sefer eşleşmesi) | Açgözlü araç çizelgeleme | **Sentetik** | `data/islenmis/sefer_zinciri.csv` |
| Hız profilleri ve sefer enerjisi | Trapez hız profili + P∝v³ | **Sentetik** | `data/islenmis/sefer_enerji.csv` |
| AIS kayıtları | Sentetik üretici | **Sentetik** (MMSI'ler 990000xxx) | `data/islenmis/ais_kayit_sentetik.csv.gz` |
| Batarya, şarj ünitesi, elektrik, dizel maliyeti | Yer tutucu | **Sentetik** | `vapur_opt/senaryo.py` |
| Şebeke emisyon faktörü, dizel katsayıları | Öneri kaynakları [13], [16] | Gerçek (resmi değer) | `vapur_opt/energy.py` |

Tüm hattı yeniden üretmek için:

```bash
python scripts/veri_hazirla.py            # kayıtlı PDF hücrelerinden (data/ara/tarife_hucreleri.json)
python scripts/veri_hazirla.py --pdf tarife.pdf   # hücreleri PDF'ten yeniden okur
python scripts/model_calistir.py --runs 30 --senaryolar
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

Sonuç: 29 hat, hafta içi 669 gemi hareketi / 1.899 iskele-iskele bacak; cumartesi 621 / 1.773;
pazar 582 / 1.634 (`data/islenmis/veri_ozeti.json`).

**Varsayımlar (tarifede olmayan saatler):**

1. Ara iskelede yalnızca kalkış saati varsa varış = kalkış − **1 dk** (yanaşma süresi). 3.372 bacak.
2. Tarifede varış saati hiç olmayan bacaklarda (iki iskeleli hatlar, Eminönü'nden Kadıköy'e
   dönüş gibi) süre **sentetiktir**: aynı iskele çifti tarifede başka bir seferde saatli
   geçiyorsa o sürelerin medyanı (664 bacak), yoksa sınıf bazında tarifeden kestirilen
   `süre = a + b × mesafe` doğrusal modeli (224 bacak). Süre, sınıfın en yüksek hızının
   %90'ını aşmayacak şekilde alttan sınırlanır.
3. Gece seferleri (Kadıköy–Karaköy–Beşiktaş) cumartesi ve pazar hizmet günlerine yazıldı
   (tarifede "Cumayı cumartesiye ve cumartesiyi pazara bağlayan geceler"). Hafta içi tasarım
   gününü etkilemez.
4. Kadıköy–Karaköy–Eminönü ve Üsküdar–Karaköy–Eminönü hatlarında son sütun Eminönü
   *kalkışıdır*; gemi Eminönü'nden doğrudan ilk iskeleye döner varsayıldı (dönüş süresi sentetik).
   Aynı satırda iki iskeleden aynı saatte kalkış (ör. Kadıköy 21:00 / Karaköy 21:00) karşılıklı
   iki ayrı sefer olarak okundu.

**Olası mükerrer bacaklar (düzeltilmedi).** Hafta içi 5 bacakta dönüş tablosu, gidiş tablosunun son bacağını aynı saatle yineliyor:
H13 Karaköy–Kabataş 07:50 ve 08:45; H28 Emirgan–İstinye 08:15, 10:15 ve 13:15. Büyük olasılıkla aynı gemidir. Çıkarılınca gemi sayısı
69 kalıyor, maliyet %0,6 artıyor (451,7 milyon TL), 8 üniteyle Re %98,2 oluyor. Tarife bunların tek sefer olduğunu açıkça yazmadığı
için veri değiştirilmedi; Şehir Hatları'na sorulmalı ya da AIS ile doğrulanmalı.

## 2. İskeleler ve mesafeler

**Kaynak (gerçek):** Şehir Hatları aktif iskeleler KML'i (`data/ham/sehir_hatlari_iskeleleri.kml`,
56 yer imi). Aynı iskelenin yanaşma noktaları (Kadıköy-1/-2, Eminönü-1…4, Beşiktaş-1/-2,
Karaköy/-2) tek düğümde birleştirildi; koordinat ortalamaları alındı. Arabalı iskeleler
çıkarıldı. Sonuç 46 iskele; kış tarifesinde 40'ı kullanılıyor ve bunlar şarj adayı
(`charge_candidate`) olarak işaretlendi.

**Mesafe (sentetik):** kuş uçuşu (haversine) uzaklık × kıvrım katsayısı. Katsayı çok kısa
bacaklarda 1,05, 2 deniz milinden uzun bacaklarda 1,15 (arada doğrusal); Kadıköy–Kasımpaşa
ve Üsküdar–Kasımpaşa bacaklarına Sarayburnu dönüşü için ek %10 ve %5. Gerçek rota (İBB hat
vektörleri veya AIS izleri) geldiğinde bu katsayı kaldırılacak.

## 3. Sefer zincirleri (sentetik)

Hangi seferi hangi geminin yaptığı kamuya açık değil. `vapur_opt/zincir.py` önerideki
gibi tarifeden en az gemi sayısını hedefleyen bir araç çizelgeleme kuralıyla zincir kurar:

* Gemi hareketleri kalkış saatine göre işlenir; kalkış iskelesinde en az 3 dk'dır bekleyen
  aynı sınıftan gemi varsa **en uzun süredir bekleyen** seçilir (FIFO).
* Yoksa en fazla 5 deniz mili uzaktaki boş gemi **boş seyirle** getirilir (yolcusuz bacak,
  enerjisi hesaba katılır; hafta içi 18 boş seyir).
* O da yoksa filoya yeni gemi eklenir. Sınıflar arasında gemi paylaşımı yoktur.

Hat → gemi sınıfı ataması (`HATLAR`) sentetiktir: Adalar, Boğaz, Kadıköy/Üsküdar–Eminönü gibi
yoğun ve uzun hatlar "büyük", Haliç ve kısa Boğaz hatları "orta", tek iskele çiftli kısa
hatlar "küçük".

**Bulgu:** Bu kuralla hafta içi filo 69 gemi çıkıyor (42 büyük, 13 küçük, 14 orta). Aynı veride
iki taraflı eşleştirmeyle hesaplanan kesin en az filo 68 (5 nm boş seyirle), yani açgözlü kural
en iyiye çok yakın. Tarifede aynı anda seferde olan gemi sayısı en çok 53. Gerçek filonun
(öneride 30 vapur) bundan küçük olmasının olası nedenleri: sınıflar arası gemi paylaşımı,
daha uzun boş seyirler ve kiralık/özel gemiler. Filo büyüklüğü batarya maliyetini
(n_k × B_k) doğrudan etkilediği için AIS'ten gözlenen gerçek zincirlerle değiştirilmesi en
öncelikli iştir.

## 4. Hız profilleri ve sefer enerjisi (sentetik)

**Gemi sınıfları** (`vapur_opt/sentetik.py`, `SINIFLAR`), literatürdeki kent içi yolcu
gemileri mertebesinde yer tutucu değerler:

| Sınıf | P_ref (kW) | v_ref (kn) | v_max (kn) | Otel yükü (kW) | İvme (m/s²) | Yolcu |
| --- | --- | --- | --- | --- | --- | --- |
| büyük | 1.100 | 12 | 14 | 60 | 0,06 | ~1.500 |
| orta | 550 | 11 | 13 | 35 | 0,08 | ~700 |
| küçük | 260 | 10 | 12 | 15 | 0,10 | ~300 |

**Hız profili:** her bacak için 10 sn aralıklı trapez profil: kalkışta 0,5 dk 3 kn manevra,
sınıf ivmesiyle seyir hızına çıkış, sabit seyir, yavaşlama, varışta 0,5 dk manevra. Seyir hızı,
profil tarifedeki süre içinde bacak mesafesini alacak şekilde ikiye bölme ile bulunur.
Gerekli hız v_max'ı aşarsa v_max'ta kalınır ve bacak `speed_capped` olarak işaretlenir
(5.306 bacağın 457'si; çoğu tarifede 5 dk arayla verilen kısa komşu iskele atlamaları).
Bu bacaklarda enerji biraz düşük kalır.

**Enerji:** önerideki model, `P = P_ref (v/v_ref)³`, sevk zinciri verimi 0,90, sabit otel yükü
(`vapur_opt/energy.py`). `sefer_enerji.csv` hava payı olmadan yazılır; senaryodaki kötü hava
payı (%10/%20) model kurulurken çarpan olarak eklenir. Örnek: büyük vapur, Kadıköy–Karaköy
3,15 nm / 20 dk → ~255 kWh.

**Sentetik AIS denemesi** (önerideki 300 sefer hedefi kadar: her sınıftan 100 bacak):
"gerçek" süre tarifedeki süreden N(0; max(0,5 dk, %8 × süre)) sapar; konum iki iskele arasında
düz çizgide 10 m GPS gürültülü; SOG 0,3 kn gürültülü; mesajların %2'si düşer, %0,5'i 35-60 kn
aykırı hız taşır, bacakların %5'inde 6 dk yayın boşluğu vardır. Bu kayıtlar önerideki Ek 4
kalite kontrol kurallarından geçirildi: 117 aykırı mesaj elendi, 11 bacak boşluk nedeniyle
dışarıda kaldı, kalkış iskelesi eşleşmesi %100. Ölçülen hareket süresinin tarifeye göre
ortalama mutlak yüzde hatası %8,5 (büyük %8,4, küçük %6,2, orta %11,0). Bu sayı enerji
modelinin değil, **AIS işleme hattının** sınamasıdır; sentetik gürültünün büyüklüğünü geri
okur. Gerçek AIS alıcısı kurulduğunda aynı kod gerçek kayıtlarla çalışacak.

## 5. Maliyet ve senaryo parametreleri (sentetik)

`vapur_opt/senaryo.py`:

| Parametre | Değer | Not |
| --- | --- | --- |
| Şarj ünitesi güç düzeyleri | 500 / 1.000 / 2.000 kW | |
| Yıllıklandırılmış şarj ünitesi maliyeti | 0,9 / 1,5 / 2,6 milyon TL/yıl | kurulum + şebeke bağlantısı |
| Batarya (LFP / NMC) | 2.000 / 2.400 TL/kWh-yıl | yıllıklandırılmış |
| Kullanılabilir doluluk (LFP / NMC) | %10–90 / %20–90 | LFP alt sınırı öneri Bölüm 2.4'teki %20'den farklı; Ek 3 kimyaya göre aralığa izin verir ama literatür kaynağı eklenmeli |
| En yüksek şarj oranı (LFP / NMC) | 1,0 C / 1,5 C | |
| Şarj verimi | 0,95 | |
| Elektrik fiyatı | 4,0 TL/kWh | EPİAŞ verisiyle güncellenecek |
| Deniz motorini | 55 TL/L, 0,84 kg/L, motor verimi 0,40 | hibritte karşılanamayan enerji ≈ 12 TL/kWh |
| Tam elektrikli ceza | 1.000 TL/kWh | duyarlılık analizine açık |
| Batarya düzeyleri | 250 … 5.000 kWh (11 düzey) | |
| Sınıf başına batarya üst sınırı | büyük 3.000, orta 1.500, küçük 750 kWh | gemide yer/ağırlık sınırı yerine |
| Yıllık işletme günü | 365 | hafta içi tasarım günü ile; `hafta_sonu.py` 251 hafta içi + 52 cumartesi + 62 pazar ve tatil kullanır |

Senaryo kodu önerideki Ek 3 ile aynıdır (ör. temel senaryo `E-LFP-H10-M0`); `M+` maliyetleri
%20 artırır, `M-` %20 düşürür.

**CO₂:** dizel referansı sevk + otel yükü enerjisinden (dizel gemide otel yükü de dizel
jeneratörden karşılanır), motor verimi 0,40, alt ısıl değer 42.700 kJ/kg ve 3,206 t CO₂/t
yakıt ile; elektrikli işletme, gün içi şarj + gece şarjı (gün sonunda SoC_max'a tamamlama)
şebeke enerjisi × 0,474 kg CO₂/kWh (2022, dağıtım) ile hesaplanır. Hibritte karşılanamayan
enerjinin dizel emisyonu elektrikli işletmeye eklenir. Kayıtlı değerler 365 günü hafta içi sayar; gün tipleriyle azaltım
8.944 yerine 8.493 t/yıl olur (`dogrulama.json`, `gun_tipleri`).

**Otel yükü** yalnızca seyirde hesaplanır, iskelede beklerken sayılmaz (günde yaklaşık 22.400 kWh). Etkisi:
[DOGRULAMA_VE_DUYARLILIK.md](DOGRULAMA_VE_DUYARLILIK.md), Bölüm 2.

## 6. Gerçek veri geldiğinde ne değişecek

| Gerçek veri | Değiştirilecek yer |
| --- | --- |
| İBB iskele/hat vektörleri | `iskele.distance_nm` kıvrım katsayısı yerine rota uzunluğu |
| AIS hız profilleri | `sentetik.speed_profile` yerine ölçülen profil; MAPE gerçek süreyle |
| AIS gemi kimlikleri | `zincir.build_chains` yerine gözlenen zincirler (`source` sütunu) |
| Gemi teknik verisi | `sentetik.SINIFLAR` ve `tarife_tanim.HATLAR` sınıf ataması |
| Maliyet teklifleri, EPİAŞ fiyatları | `senaryo.py` |
