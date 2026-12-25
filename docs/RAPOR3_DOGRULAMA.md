# İlerleme Raporu 3 öncesi doğrulama

Bu belge, Rapor 3 yazılmadan önce neyin sınandığını, sonuçların Rapor 2'ye göre neden değiştiğini ve raporda hangi cümlelerin düzeltilmesi
gerektiğini açıklar. Tarih: 26 Aralık 2026.

> Gemi, enerji ve maliyet verisi sentetiktir. Buradaki sayılar yöntemin davranışını gösterir, İstanbul için öneri değildir.

## Kısa sonuç

* **Eski kod kendi sonuçlarını yeniden üretiyor.** Rapor 2 dönemindeki kod baştan çalıştırıldı; kayıtlı sonuçlarla çelişki çıkmadı.
* **Eski sonuçların girdileri yanlıştı.** Hesap doğruydu, ama tarife okumasında üç hata vardı, gemi gücü yayımlanan makine gücünü aşıyordu ve model bazı
  yükleri saymıyordu. Bunlar düzeltildi ve bütün sonuçlar yeniden üretildi.
* **İki hipotez de temel senaryoda destekleniyor.** 8 üniteyle (iskelelerin %20'si) seferlerin %99,3'ü elektrikli. GA'nın alt ağlardaki ortalama farkı en çok %0,60.
* **Hipotez, öneri gereği gece şarjını her iskelede mümkün sayıyor.** Bu varsayım kaldırılınca 8 üniteyle oran %92,8'e iniyor ama %80'in üstünde kalıyor. Raporda yazılmalı.
* **Hibrit senaryolarda sonuç değişti.** Hipotezi sağlayan çözüm var, ama en ucuz çözüm değil.
* **Kalan yazılım işleri** [EKSIKLER.md](EKSIKLER.md) belgesinde; hiçbiri kodlanmadı.

## 1. Ne sınandı?

### Değişmemiş kodun baştan çalıştırılması

| Çıktı | Karşılaştırılan | Sonuç |
| --- | --- | --- |
| Veri hattı (`veri_hazirla.py`) | Bütün dosyalar | Aynı |
| Ana sonuç: 4 MILP, 240 GA | 244 çözüm | Maliyet farkı 0. Bir kayıtta eş maliyetli başka bir iskele seçildi |
| Hafta içi 16 senaryo | 16 çözüm | Fark en çok %0,007, çözücünün toleransı (%0,01) içinde |
| Yıllık 16 senaryo, sınırsız ve 8 üniteli | 32 çözüm | 25'i aynı. 7 hibrit çözüm süre sınırında kaldı; maliyet %0,1–1,4 farklı ve çözücünün kanıtladığı aralıkta |
| Duyarlılık | 20 durum | Aynı |
| Doğrulama, hafta sonu, dayanıklılık | Bütün değerler | Aynı |

### Yeni modelin doğrulanması

| Sınama | Sonuç |
| --- | --- |
| Bütün seçenekleri deneme (3 gerçek alt ağ, 5 test ağı) | 8 ağda MILP ile aynı maliyet |
| İkinci çözücü (CBC) | 8 ağda aynı maliyet |
| Kayıtlı 305 çözümün baştan hesabı ve kısıt denetimi | 305'i geçti |
| Yeni kod, eski ayarlarla | Rapor 2'nin tüm ağ sonucunu aynen veriyor: 449.070.741 TL |
| Birim ve bütünlük testleri | 94 testin 94'ü geçti |
| Önerideki elle hesap (Ek 5) | 5 değerin 5'i tutuyor |
| Tarife PDF'i | Hücreler yeniden okundu; üç okuma hatası bulundu ve düzeltildi |

Rapor 2'deki "bütün çözümler doğrulandı" sayımı, kayıt sırasında yazılmış bir işareti sayıyordu. Artık her çözüm kararından baştan hesaplanıyor.
Ayrıntılar: [DOGRULAMA_VE_DUYARLILIK.md](DOGRULAMA_VE_DUYARLILIK.md).

## 2. Rapor 2'den bu yana ne değişti?

### Veri

| Girdi | Rapor 2 | Şimdi | Neden |
| --- | --- | --- | --- |
| Hafta içi / cumartesi / pazar bacak | 1.899 / 1.773 / 1.634 | 1.893 / 1.778 / 1.642 | H04 gece hattında dönüş bacakları eksikti; H13 ve H28'de parantezli saatler ayrı sefer sayılıyordu |
| Mesafe | Kuş uçuşu × katsayı | İBB hat çizgisinin uzunluğu | Tarifedeki 102 iskele çiftinin hepsinde gerçek veri var. Eski kestirim %2,7 fazlaydı |
| Büyük sınıf gücü (12 kn) | 1.100 kW | 590 kW | Eski değer 14 knotta yayımlanan makine gücünü %58 aşıyordu |
| Orta sınıf gücü (11 kn) | 550 kW | 380 kW | Eski değer 13 knotta yayımlanan gücü %23 aşıyordu |
| Küçük sınıf gücü (10 kn) | 260 kW | 210 kW | Varsayım; ortadan ölçeklendi |
| Otel yükü, büyük / orta / küçük | 60 / 35 / 15 kW | 80 / 30 / 15 kW | Varsayım; duyarlılıkta ±%30 |
| Tarifeye yetişmeyen bacak | Yol eksik kalıyordu | Yol tamamlanıyor, gecikme yazılıyor | Enerji eksik sayılıyordu |
| LFP kullanılabilir aralık | %10–90 | %20–90 | Öneri, Bölüm 2.4 |
| Batarya, LFP / NMC | 2.000 / 2.400 TL/kWh-yıl | 3.838 / 5.756 TL/kWh-yıl | 500 / 750 $/kWh, 10 yıl, %8 reel faiz |
| Ünite, 0,5 / 1 / 2 MW | 0,9 / 1,5 / 2,6 milyon TL/yıl | 1,13 / 2,26 / 4,51 milyon TL/yıl | 430 $/kW, 20 yıl |
| Şarj verimi | 0,95 | 0,92 | Ellen feribotu ölçümü |
| Şebeke emisyon faktörü | 0,474 (2022) | 0,462 (2024) kg CO₂/kWh | Güncel resmî değer |

Kaynaklar ve "yayın / hesap / varsayım" etiketleri: [SENTETIK_VERI.md](SENTETIK_VERI.md). Girdiler sonuca bakılarak ayarlanmadı.

### Model

| Değişiklik | Maliyet, milyon TL/yıl | Ünite |
| --- | --- | --- |
| Öneri Ek 2 modeli, yeni veriyle, üç gün tipi birlikte | 546,1 | 28 |
| + gece şarjının elektriği maliyete girer | 632,8 | 28 |
| + iskelede beklerken çekilen otel yükü | 686,4 | 26 |
| + şarja bağlanma ve ayrılma için 1 dakika (**temel model**) | **776,7** | **18** |

Ana sonuç artık yalnızca hafta içi günü değil, hafta içi, cumartesi ve pazarı birlikte çözüyor. Rapor 2'nin 449,1 milyon TL'si yılın 365 gününü hafta
içi sayıyordu; 776,7 ile doğrudan karşılaştırılmaz. Öneri modeli kodda `ag.ONERI` ayarıyla duruyor.

## 3. Sonuçlar nasıl değişti?

| Temel senaryo, tüm ağ | Rapor 2 | Şimdi |
| --- | --- | --- |
| Üniteli iskele | 16 (%40) | 18 (%45) |
| Batarya, büyük / orta / küçük | 2.500 / 1.500 / 750 kWh | 2.000 / 1.250 / 750 kWh |
| Elektrikli sefer | %100 (yalnızca hafta içi) | %99,87 (yıl), hafta içi %100 |
| 8 üniteyle elektrikli sefer | %99,2 yazıldı, doğrusu %98,3 | %99,3 (yıl) |
| Ünite olmadan elektrikli sefer | %91,8 yazıldı, doğrusu %59,2 | %64,7 (yıl) |
| 8 üniteli çözümün maliyeti, sınırsız çözüme göre | 2,1 kat | 1,3 kat |
| CO₂ azaltımı | yaklaşık 8.900 t/yıl (%19) | 7.229 t/yıl (%20,7) |
| GA'nın tüm ağdaki ortalama farkı | %1,31 | %1,61; en kötü çalıştırma %12,2 |

## 4. Hipotezler

**Temel hipotez.** "İskelelerin en fazla %20'sine şarj ünitesi kurulması, kış tarifesindeki seferlerin en az %80'inin tam elektrikli gemilerle yürütülmesine
yetecektir." Öneri, Ri en fazla %20 iken Re en az %80 olan bir çözüm bulunursa hipotezi desteklenmiş sayıyor.

* **Temel senaryo:** destekleniyor. 8 üniteyle %99,3; %80 sınırı 2 üniteyle aşılıyor. Bütün bacakları elektrikli olan gemi hareketi sayılırsa da oran %98,9.
* **Tam elektrikli diğer 7 senaryo:** destekleniyor. 8 üniteyle en az %98,8.
* **Hibrit 8 senaryo:** ölçütü sağlayan 8 üniteli çözüm var (%98,8–99,6), ama en ucuz hibrit çözümden %51–115 pahalı. Maliyeti en düşük çözümde oran 8 üniteyle %46–69, ünite sınırı
  olmadan %61–79. Rapor 2 döneminde 16 senaryonun hepsinde en ucuz çözüm de hipotezi sağlıyordu.

Hibritteki değişimin nedeni maliyet: batarya fiyatı eskisinin yaklaşık iki katı, eksik enerjiyi dizelle karşılamak ise 13 TL/kWh. Model daha küçük batarya seçiyor.

**Temel hipotezin dayandığı varsayım.** Önerinin (7) numaralı kısıtı her gemiyi sabah gece şarjıyla dolu sayar. Model bunu, gemi ünitesiz iskelede gecelese de uygular; bu gece
şarjı için ünite maliyeti ya da güç sınırı yoktur ve Ri hesabına girmez. 8 üniteli çözümde 179 gemi-günün 82'si ünitesiz iskelede bitiyor. İki sıkı durum denendi:

| 8 üniteli karar, tam elektrikli 8 senaryo | Temel senaryo | En düşük |
| --- | --- | --- |
| Model (öneri varsayımı) | %99,3 | %98,8 |
| Gemi gece üniteli iskeleye boş gidip dönerse | %98,8 | %98,1 |
| Ünitesiz iskelede geceleyen gemi hiç şarj olmazsa | %92,8 | %91,1 |

Hipotez üç durumda da sağlanıyor. Hibritte denenen kararlar aynı fizikle çalıştığı için oranlar onlar için de geçerli. Ayrıntı ve sınırlar:
[DOGRULAMA_VE_DUYARLILIK.md](DOGRULAMA_VE_DUYARLILIK.md).

**İkincil hipotez.** Öneri, MILP optimumunun bilindiği alt ağlarda GA'nın ortalama farkının %5'in altında kalmasını istiyor.

* Destekleniyor: Haliç %0, Merkez %0, Adalar %0,60 (30'ar çalıştırma, iki şarj kuralı).
* Tüm ağda ortalama %1,61 ve %1,43, ama her kuralda 30 çalıştırmanın 3'ü %5'i aşıyor. Rapora ortalamanın yanında en kötü çalıştırma da yazılmalı.

## 5. Rapor 3'te düzeltilecek cümleler

| Rapor 2'deki ifade | Doğrusu |
| --- | --- |
| "8 iskele ile seferlerin %99,2'si" | Rapor 2 verisiyle %98,3, yeni veriyle %99,3 |
| "Hiç şarj ünitesi olmadan da oran %91,8" | Rapor 2 verisiyle %59,2, yeni veriyle %64,7. "Seçenekleri asıl ayıran maliyettir" yorumu geçersiz; ünite gerekiyor |
| "%100 elektrikli sefer" | Yalnızca hafta içi içindi. Aynı karar pazar günü %91,4 veriyordu |
| "Bütün çözümler bağımsız kontrol koduyla doğrulandı" | Yeni sonuçlarda her çözüm kararından baştan hesaplandı (305/305) |
| Tablo 1'deki mesafeler | İBB hat uzunluklarıyla değişti; `seferler.csv` dosyasından alınmalı |
| Tablo 2'de Haliç için GA farkı %0,08 | Kayıtlı çıktıda %0,00 |
| Tarifenin %100'ü aktarıldı (kullanıldıysa) | Kapsam içi tabloların %100'ü, bütün tarifenin %93,1'i. Önerideki %95 hedefi bütün tarifeye göre tutmuyor |

## 6. Kalan sınırlar

* **Filo.** Tarifeden 69 gemi türetiliyor, gerçek filo yaklaşık 30 vapur. Batarya maliyeti gemi sayısıyla doğru orantılı. En önemli belirsizlik bu.
* **Gece şarjı.** Her iskelede mümkün, maliyeti yalnızca elektrik. Gece gereken ünite gücü, sıra ve boş seyir maliyete girmiyor.
* **Enerji modeli gerçek veriyle doğrulanmadı.** Yayımlanan güçle karşılaştırma bağımsız değil, çünkü model o değere ayarlandı.
* **Tarifeye yetişmeyen bacaklar.** Hafta içi bacakların %9'unda gemi, sınıfının en yüksek hızıyla bile geç kalıyor (en çok 2,2 dakika).
* **Batarya ömrü.** Maliyet 10 yıl sayıyor, yaşlanma varsayımı ise 5–6 yılda %80 kapasite veriyor.
* **Bağlantı süresi** (1 dakika) ölçülmedi ve sonucu belirgin değiştiriyor: süre yokken 26 ünite, 686 milyon TL.
* **Hibrit, 8 üniteli çözümler** en iyi olarak kanıtlanmadı; en iyiden en çok %6 pahalı olabilirler ve elektrikli sefer oranları kesin değil.
* **Kış tarifesi bütün yıl geçerli sayıldı.** Yaz tarifesi modelde yok.
