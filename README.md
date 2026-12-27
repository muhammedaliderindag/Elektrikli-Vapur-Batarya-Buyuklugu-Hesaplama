# vapur-opt

Elektrikli vapur ağlarında batarya kapasitesi ve şarj iskelesi yerleşiminin eş zamanlı optimizasyonu
(TÜBİTAK 2209-A araştırma önerisi, İstanbul örneği). Sürüm 0.2.0: kış tarifesi ve iskele verisiyle
veri hattı; enerji, filo ve maliyet verisi **sentetik**, yayımlanan değerlere göre ayarlı (bkz. [docs/SENTETIK_VERI.md](docs/SENTETIK_VERI.md)).
Her sonuç hafta içi, cumartesi ve pazarı birlikte çözer. Temel model, önerideki (Ek 2) modele gece şarjının elektriğini, iskelede çekilen
otel yükünü, 1 dakikalık bağlanma süresini, gece şarjının yerini ve gücünü, kullanıma bağlı batarya ömrünü ekler; `ag.ONERI` ön ayarı Ek 2 modelini aynen verir.

## İçerik

| Modül | Öneri bölümü | Açıklama |
| --- | --- | --- |
| `vapur_opt/energy.py` | 2.3, Ek 5 | Güç–hız ilişkisi, sefer enerjisi, dizel ve şebeke CO₂ hesabı |
| `vapur_opt/instance.py` | Ek 2 | Problem örneği veri yapısı ve sentetik test ağı |
| `vapur_opt/milp.py` | 2.4, Ek 2 | (1)–(7) kısıtlı MILP modeli, isteğe bağlı ünite paylaşımı (8), temel modelde (7) yerine gece kısıtları (9), PuLP + HiGHS |
| `vapur_opt/cozum.py` | 2.4 | Temel modelin çözümü: gece kısıtları gevşetilmiş model (alt sınır), yerel arama, ardından tam MILP |
| `vapur_opt/simulate.py` | Ek 2 | Açgözlü şarj simülasyonu ("maks" ve "ihtiyac" kuralları) |
| `vapur_opt/ga.py` | 2.4, Ek 2 | Genetik algoritma |
| `vapur_opt/check.py` | Ek 4 | Bağımsız çözüm doğrulama betiği, bütün seçenekleri deneyen arama (ikinci çözücü CBC: `milp.solve_milp(cbc=True)`) |
| `vapur_opt/batarya.py` | 2.4 | Gemi başına gereken batarya kapasitesi ve düzey karşılaştırması |
| `vapur_opt/dayaniklilik.py` | 2.6 | Batarya yaşlanması, ünite arızası, birlikte değişen girdiler, iskele yükü ve paylaşılan ünite |
| `vapur_opt/metrics.py` | Ek 5 | Re (elektrikli sefer), elektrikli gemi hareketi, Ri, optimallik farkı, CO₂ |
| `vapur_opt/schemas.py` | Ek 4 | CSV şemaları ve kalite kontrol kuralları |
| `vapur_opt/tarife.py`, `tarife_tanim.py` | 2.2, İP1 | Kış tarifesi PDF'inin sefer tablosuna dönüştürülmesi |
| `vapur_opt/iskele.py` | 2.2, İP1 | KML'den iskele düğümleri, İBB hat çizgilerinden mesafeler |
| `vapur_opt/zincir.py` | 2.2, İP2 | Tarifeden sefer zincirleri (araç çizelgeleme, boş seyir) |
| `vapur_opt/sentetik.py` | 2.3, İP2 | **Sentetik** gemi sınıfları, hız profilleri, sefer enerjisi, AIS kayıtları |
| `vapur_opt/senaryo.py` | Ek 3 | 16 senaryo ve **sentetik** maliyet parametreleri |
| `vapur_opt/ag.py` | İP3 | İşlenmiş CSV'lerden alt ağ / tüm ağ problem örneği, değiştirilebilir girdiler (`Girdi`) |
| `vapur_opt/veri_katalogu.py` | Ek 1 | Projedeki veri setlerinin listesi, gerçek/sentetik etiketleri |
| `vapur_opt/panel.py`, `panel_web/` | | Web kontrol paneli |

## Kontrol paneli

```bash
docker compose up -d --build     # http://localhost:8000
docker compose down              # kapatır
```

Panel şarj ünitesi ve batarya seçimini haritada denemeyi, sonucu anında görmeyi ve MILP'i tarayıcıdan başlatmayı sağlar.
Sayfaları:

* **Harita:** gün akışı. **Yerleşim:** ünite, batarya ve MILP. **Gemiler:** doluluk.
* **Hesap:** batarya kapasitesinin adım adım hesabı; gemi gücü, hız üssü, maliyet gibi girdiler buradan değiştirilir. Bataryayla yapılamayan seferler nedenleriyle listelenir.
* **Dayanıklılık:** batarya yaşlanınca, bir ünite bozulunca ya da girdiler birlikte değişince ne olur; iskelelerin saatlik elektrik yükü.
* **Senaryolar:** hafta içi, cumartesi ve pazar birlikte çözülen 16 senaryoda maliyet, elektrikli sefer, ünite, batarya ve CO₂ nasıl değişiyor.
* **Karşılaştırma:** ünite sayısı eğrisi ve genetik algoritma. **Doğruluk:** doğrulama sınamaları, öneri modelinden fark, duyarlılık analizi, iskele öncelik listesi.
* **Veriler:** projedeki bütün veri setleri, gerçek/sentetik etiketiyle; arama, sıralama ve CSV indirme.

Yalnızca bu bilgisayardan erişilir. `data/` ve `cikti/` salt okunur bağlanır; `model_calistir.py` yeniden çalıştırılınca sayfayı
yenilemek yeter, `veri_hazirla.py` sonrasında `docker compose restart` gerekir. Kod: `vapur_opt/panel.py` (API) ve `vapur_opt/panel_web/` (arayüz).

Harita verisi `data/islenmis/harita.json`: kıyı çizgisi © OpenStreetMap katkıcıları (ODbL). `scripts/harita_hazirla.py` üretir;
rotalar şematiktir, yalnızca çizimde kullanılır.

## Çalıştırma

```bash
pip install -r requirements.txt
python -m pytest -q tests
python scripts/demo_sentetik.py --runs 30           # 8 iskeleli oyuncak ağ (v0.1.0)
python scripts/veri_hazirla.py                      # tarife + KML -> data/islenmis/*.csv
python scripts/model_calistir.py --runs 30          # alt ağlar, tüm ağ, ünite sayısı eğrisi, genetik algoritma
python scripts/hafta_sonu.py                        # yalnızca hafta içine göre seçilen kararla fark, yapılamayan seferlerin listesi
python scripts/hafta_sonu.py --senaryolar           # 16 senaryo, sınırsız ve en fazla 8 ünite
python scripts/duyarlilik.py                        # 35 durumlu duyarlılık analizi
python scripts/dogrulama.py                         # kayıtlı çözümlerin yeniden hesabı, en iyilik (iki çözücü ve tam deneme), enerji
python scripts/dayaniklilik.py                      # yaşlanma, 1.000 rastgele deneme, paylaşılan ünite
```

`veri_hazirla.py` kayıtlı PDF hücrelerini (`data/ara/tarife_hucreleri.json`) kullanır; tarifeyi PDF'ten
yeniden okumak için `--pdf tarife.pdf` verin (`pip install pdfplumber`). Betikleri bu sırayla çalıştırın: sonrakiler öncekilerin çıktısını okur; hepsi 6 çekirdekle yaklaşık 4 saat sürer.

## Veri

| Dosya | İçerik | Gerçek / sentetik |
| --- | --- | --- |
| `data/ham/sehir_hatlari_iskeleleri.kml` | Şehir Hatları aktif iskeleleri | gerçek |
| `data/ham/gemi_yayin_degerleri.csv` | Şehir Hatları sitesindeki 29 geminin bilgileri; büyük ve orta sınıfın gücü buradan | gerçek |
| `data/ham/deniz_ulasim_hatlari.geojson` | İBB Açık Veri Portalı, Deniz Ulaşım Hatları Vektör Verisi | gerçek |
| `data/ara/tarife_hucreleri.json` | Kış tarifesi PDF'indeki saat hücreleri (konumlu) | gerçek |
| `data/islenmis/seferler.csv` | 29 hat, 3 gün tipi, iskele-iskele bacaklar | saatler gerçek, bazı varışlar sentetik (`arr_time_source`) |
| `data/islenmis/iskeleler.csv`, `mesafe_matrisi_nm.csv` | 46 iskele, 40 aday; mesafeler | konum gerçek; hattı olan çiftlerin mesafesi gerçek (`hat_mesafeleri.csv`), diğerleri kestirim |
| `data/islenmis/sefer_zinciri.csv`, `bos_seyirler.csv` | Gemi-sefer zincirleri | sentetik |
| `data/islenmis/sefer_enerji.csv` | Bacak enerjisi (hava payı hariç) | sentetik |
| `data/islenmis/ais_kayit_sentetik.csv.gz` | Sentetik AIS kayıtları (300 bacak) | sentetik |
| `data/islenmis/harita.json` | Panel haritası: kıyı çizgisi ve şematik rotalar | kıyı gerçek, rotalar sentetik |
| `data/islenmis/veri_ozeti.json` | Kapsam, filo, kalite kontrol özeti | |

Sonuçlar `cikti/tarife_sentetik/` altında, özetleri [docs/SONRAKI_ADIMLAR_SONUCLARI.md](docs/SONRAKI_ADIMLAR_SONUCLARI.md) dosyasındadır. Bu sonuçlar yöntemin gerçek tarife ölçeğinde
çalıştığını gösterir; enerji, filo ve maliyet sentetik olduğu için İstanbul için öneri değildir. Algoritmanın doğruluğu ve
girdilere duyarlılığı: [docs/DOGRULAMA_VE_DUYARLILIK.md](docs/DOGRULAMA_VE_DUYARLILIK.md). Kararın dayanıklılığı: [docs/DAYANIKLILIK.md](docs/DAYANIKLILIK.md).
Rapor 3 öncesi denetim ve Rapor 2 ile farklar: [docs/RAPOR3_DOGRULAMA.md](docs/RAPOR3_DOGRULAMA.md). Kalan yazılım işleri: [docs/EKSIKLER.md](docs/EKSIKLER.md).
