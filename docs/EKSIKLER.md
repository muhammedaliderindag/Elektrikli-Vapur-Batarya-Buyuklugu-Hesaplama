# Eksik yazılım işleri

Bu liste, öneri ve İlerleme Raporu 2 ile kodun karşılaştırılmasından çıktı. Yalnızca yazılımla yapılabilecek işleri içerir. AIS alıcısının
kurulması ve İBB'nin işletme verisi (gerçek filo, gemi-sefer eşleşmesi, yakıt kaydı) listede yoktur. Buradaki hiçbir madde kodlanmadı.

Öncelik: **1** öneride söz verildi ya da sonucu doğrudan etkiliyor; **2** raporu güçlendirir; **3** bekleyebilir.

## Öneride söz verilenler

| # | İş | Öneri | Öncelik | Nerede | Ne zaman biter? |
| --- | --- | --- | --- | --- | --- |
| 1 | Her senaryo için batarya–ünite Pareto eğrisi. Bugün eğri yalnızca temel senaryoda var, diğer 15 senaryoda iki nokta var (sınırsız ve 8 ünite). | 2.6 | 1 | `scripts/hafta_sonu.py`, Senaryolar sayfası | 16 senaryonun her birinde en az 6 noktalı eğri CSV'de ve panelde |
| 2 | Elektrikle yapılamayan seferlerin listesi ve nedenleri (batarya sınırı, kısa bekleme, ünitesiz iskele). Bugün yalnızca oran ve toplam kWh veriliyor. | 5 | 1 | `vapur_opt/metrics.py`, yeni CSV | Seçili karar için her yetmeyen sefer hat, saat, eksik kWh ve nedeniyle listeleniyor |
| 3 | Bütün maliyetlerin birlikte %20 düştüğü durum (`M-`). Kod destekliyor, çalıştırılmadı. Duyarlılık tablosu maliyetleri tek tek değiştiriyor. | 2.6, Ek 3 | 1 | `scripts/duyarlilik.py` | Temel senaryonun `M-` satırı duyarlılık tablosunda |
| 4 | Yaz tarifesi. Bütün yıl kış tarifesi sayılıyor. | 3.2, Ek 3 | 1 | `vapur_opt/tarife_tanim.py`; yaz tarifesi PDF'i gerekir | Yaz seferleri tabloda, yıllık model kış ve yaz günlerini ayrı ağırlıklandırıyor |
| 5 | Tarife kapsamı bütün tablolarda %93,1, hedef %95. Eksik olan: Tuzla–Pendik–Büyükada (s. 18), Boğaz turları (s. 35), arabalı İstinye–Çubuklu (s. 37). | 1.2, Ek 4 | 2 | `vapur_opt/tarife_tanim.py`, `iskele.py` (Tuzla ve Pendik konumu) | Tuzla hattı eklenince oran %95'i geçiyor ya da kapsam tanımı raporda gerekçeleniyor |
| 6 | Saatlik şebeke emisyon faktörü. Yıllık ortalama (0,462 kg/kWh) kullanılıyor. | 2.5, Ek 5 (ulusal faktör ya da saatlik faktör) | 3 | `vapur_opt/energy.py`, `metrics.co2_t_per_year` | CO₂ gün içi ve gece şarjı için saatlik faktörle ayrı hesaplanıyor |
| 7 | AIS kaydından sefer, gemi zinciri ve hız profili çıkaran kod. Bugünkü hat, hangi sefere ait olduğu bilinen sentetik kaydın yalnızca süresini ölçüyor. Hız üssü n de AIS kaydına göre ayarlanmıyor. | 2.3, 4 | 1 | `vapur_opt/schemas.py`, yeni modül | Karışık ve etiketsiz sentetik kayıttan seferleri ve zinciri geri buluyor; hız profili `sentetik.leg_energy` yerine kullanılabiliyor |
| 8 | Yolcu sayısı verisi. İBB Açık Veri Portalı'nda iskele bazında yolcu sayıları yayımlanıyor, projede kullanılmıyor; hat–sınıf ataması yolcuya göre denetlenmiyor. | 2.2 | 2 | `data/ham/`, `tarife_tanim.HATLAR` | Hat başına yolcu sayısı sınıf kapasitesiyle karşılaştırılıyor |
| 9 | Bütün sonuç tablolarının panelden indirilmesi. Veriler sayfasında yalnızca `sonuc_senaryo.csv` var; senaryolar, duyarlılık, eğri ve doğrulama yok. | Ek 1 | 2 | `vapur_opt/veri_katalogu.py` | `cikti/tarife_sentetik/` altındaki her tablo Veriler sayfasından CSV olarak iniyor |
| 10 | Tarifenin GTFS benzeri açık veri seti. | 2.2, 4 | 2 | yeni `scripts/` dosyası | `stops`, `routes`, `trips`, `stop_times`, `calendar` dosyaları bir GTFS doğrulayıcısından geçiyor |
| 11 | Saatlik elektrik fiyatı. Tek fiyat (4,09 TL/kWh) kullanılıyor. Gece şarjı ucuzlarsa büyük batarya, puant saati pahalıysa akşam şarjı aleyhine karar değişebilir. | 2.2, 3.3 | 1 | `vapur_opt/senaryo.py`, `milp.py`, `simulate.py` | Amaç fonksiyonu şarj saatinin fiyatını kullanıyor; `ihtiyac` kuralı buna göre güncel |

## Yayın ve tekrarlanabilirlik

| # | İş | Öncelik | Ne zaman biter? |
| --- | --- | --- | --- |
| 12 | `LICENSE` dosyası ve veri lisansı notu (OpenStreetMap ODbL, İBB Açık Veri Lisansı, Şehir Hatları tarifesi). | 1 | Depo kökünde lisans var, her ham verinin lisansı yazılı |
| 13 | `CITATION.cff` ve sürüm etiketi. | 2 | GitHub "Cite this repository" düğmesi görünüyor |
| 14 | Her gönderimde testleri çalıştıran CI. | 2 | GitHub Actions, `pytest` ile yeşil |
| 15 | `requirements.txt` içinde `numpy` ve `pydantic` sürümü yok; başka paketlerle dolaylı geliyor. | 2 | İkisi de sabitlendi, temiz ortamda testler geçiyor |

## Model

| # | İş | Öncelik | Neden önemli? |
| --- | --- | --- | --- |
| 16 | Gece konumu ve gece şarjı. Hafta içi 69 geminin 51'i günü başladığı iskeleden başka yerde bitiriyor; gece dönüşü modelde yok. Gemi, ünitesiz iskelede gecelese de sabah dolu sayılıyor (öneri, kısıt 7). | 1 | Gece şarjının yeri, ünite gücü ve boş seyir maliyete girmiyor. Sıkı durumlarda 8 üniteyle oran %99,3'ten %92,8'e iniyor; karar bu durumlara göre yeniden eniyilenmedi |
| 17 | Yıllık modelde ünite paylaşımı (kısıt 8). Bugün paylaşım yalnızca hafta içi gününde çözülebiliyor. | 2 | Ana karar, güç paylaştırılınca üç gün tipinde de aynı oranı veriyor (denendi). Senaryo ve duyarlılık kararları paylaşımla denenmedi |
| 18 | Sınıflar arası gemi paylaşımı. Ön denemede hafta içi filo 69'dan 61–64 gemiye iniyor. | 2 | Batarya maliyeti gemi sayısıyla doğru orantılı |
| 19 | Yetişemeyen bacağın gecikmesi (en çok 2,2 dk) sonraki sefere aktarılmıyor. | 2 | Bu bacakların bir bölümünde gemi, sonraki kalkış saatinden sonra varıyor; tarife o iskelelerde sınıfın hızıyla uygulanamıyor. Şarja etkisi küçük |
| 20 | Cumayı cumartesiye bağlayan gece seferleri (H04). Gece seferleri cumartesi ve pazar gününe yazılı; yılda 114 gece sayılıyor, doğrusu yaklaşık 104. | 3 | Etkisi küçük; hafta içi cuma günü için ayrı gün tipi gerekir |
| 21 | Tarife bozulması: sefer iptali, geç kalma, ünite arızasına göre yeniden çizelgeleme. | 3 | Dayanıklılık sayfası bugün tarifeyi sabit tutuyor |
| 22 | İki hatta aynı dakikada yazılı bacaklar (ör. H13/H25 Kabataş–Karaköy 17:30). Tarife tek gemi olup olmadığını söylemiyor. | 3 | Etkisi ölçülmedi: çoğu çok bacaklı seferin parçası, silinince gemi zinciri kopuyor. Şehir Hatları'na sorulabilir |
| 23 | H01'deki `***` dipnotu (Karaköy'den yolcu alınmaz) veri setinde işaretli değil. | 3 | Enerjiyi etkilemez, veri seti yayımlanırsa gerekir |
| 24 | Batarya ömrü maliyette 10 yıl; yaşlanma varsayımı ise yoğun çalışan gemilerde 5–6 yılda %80 kapasite veriyor. Ömür, kullanıma göre hesaplanıp maliyete bağlanmalı. | 1 | Batarya en büyük maliyet kalemi; erken değişim yıllık maliyeti artırır |
