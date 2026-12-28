# Her sabah Seferihisar hava durumu

Instagram için Türkiye saati **08:00** hedefiyle günde bir bağımsız story.
24 Ekim kullanıcı kararıyla haber akışında üç gönderi ve üç eşleşen story tavanı vardır; hava story'si bu bütçeye dahil değildir.
Bu istek Instagram içindir; Facebook'a yeni bir hava durumu yayını eklenmez.

Kaynak MGM İzmir Bölgesel Tahmin ve Uyarı Merkezi'nin açık ilçe tablosudur:
https://www.mgm.gov.tr/tahmin/gunluk-tahmin.aspx?b=3
Yalnız Seferihisar satırı, açık başlangıç/bitiş tarihleri ve sayısal en düşük/
en yüksek sıcaklık alınır. MGM sabah bülteninde en düşük sıcaklığı boş bırakırsa
yalnız mevcut en yüksek değer gösterilir; en yüksek boşsa yalnız en düşük
gösterilir. İkisi de boşsa yayın engellenir. Eksik değer önceki bültenden veya
başka ilçeden doldurulmaz. Başka ilçenin değeri kullanılmaz. Yağış yüzdesi,
rüzgâr veya anlık sıcaklık bu tablodan tahmin edilmez. Görseldeki değerler
günlük tahminin en düşük/en yüksek değerleridir. Kaynak adı/adresi panelde
saklanır; kullanıcının mevcut tercihiyle story görselinde kaynak yazısı yoktur.

Normal bulut araştırması 00:00–11:59 arasında tahmini hazırlayıp story kartını
Pages'e dağıtır (o günün story'si için yayın iddiası kaydedildikten sonra MGM'ye
yeni istek yapılmaz). Robots ve TLS denetimleri korunur. Yayın anında aynı gün
okunmuş, 08:00'ı kapsayan ve MGM'nin yazdığı bitiş saati geçmemiş tahmin ile canlı
Pages manifesti/görsel eşleşmesi zorunludur.
Kaynak bulunamaz veya tarihler doğrulanamazsa hava durumu uydurulmaz.

Geçerli tahmin korunur (27 Aralık 2026): 06:29'da okunan ve 18:00'e kadar geçerli
tahmin, sonraki kontroller MGM'den yanıt alamadığı için engellendi ve o sabah story
çıkmadı. Artık yanıtsız kontrol (`source_timeout`, `source_connection_failed`,
`source_http_error`, `source_unavailable`) aynı gün okunmuş ve süresi dolmamış kartı
engellemez; kart `prepared` kalır, son kontrolün nedeni `last_result` alanında
görünür. MGM yanıt verip tahmini değiştirirse, satırı kaldırırsa veya bülten 08:00'ı
kapsamazsa eskisi gibi engellenir; TLS ve robots hataları da engeller. Önceki 90
dakikalık okuma yaşı sınırı kalktı: ölçü artık aynı gün okuma ve MGM'nin kendi
geçerlilik aralığıdır. 00:00–05:59 arasında geçerli tahmin bulunana kadar her
araştırma bir kez dener, bulununca 06:00'ya kadar yeniden sormaz; gece başarısızlığı
kayda geçmez. 06:00'dan sonra yeni bülten aranmaya devam eder.

Yedek hava kaynağı (28 Aralık 2026): 27 ve 28 Aralık sabahlarında mgm.gov.tr iki
fabrikanın bulut işlerine yanıt vermedi ve story iki sayfada da çıkmadı. Artık
06:00'dan sonra MGM'den geçerli kart alınamazsa aynı turda MET Norway
Locationforecast (`api.met.no`) okunur (`weather_backup.py`). Servis anahtarsız,
ücretsiz ve herkese açıktır. Veri lisansı (CC BY 4.0) kaynağın adını istediği için
yalnız bu karta küçük "Hava verisi: MET Norway" yazısı eklenir; MGM kartı yazısız kalır.
MGM her zaman önce denenir; yanıt verirse yedek sorulmaz, hazır yedek kartın yerini
MGM kartı alır. Yalnız Seferihisar noktasının 06:00–18:00 saatleri okunur; gece
değeri yazılmaz. 12:00–16:59 saatlerinden biri eksikse, model 24 saatten eskiyse veya
yer/birim/simge beklenenden farklıysa kart hazırlanmaz. Hazır yedek kart aynı sabah
değiştirilmez. `last_result` MGM'nin nedenini gösterir. İki kaynak da susarsa story çıkmaz.

Ayrı günlük zamanlama 07:35'te yayın işini erken başlatmayı, 08:00'da paylaşmayı
hedefler; 08:00, 08:17, 08:32 ve 08:47'de sınırlı yedek tetiklemeler vardır.
Başarılı güvenilir sabah araştırmaları da aynı işi tetikler. İş 07:35–07:59'da
başlarsa yalnız 08:00'da da güncel olacak, kontrol edilmiş ve Pages'e dağıtılmış
kartla bekler. Eksik veya başarısız hazırlıkta beklemeden çıkar; normal araştırma
devam edebilir. Bekleme en fazla 25 dakikadır; ortak üretim kilidi ve kalıcı durum
korunur. 08:00'da kaynak geçerliliği, güncellik, hazırlık kaydı ve canlı görsel
eşleşmesi yeniden kontrol edilir; ardından mevcut tek günlük yayın yolu kullanılır.
07:35'ten önceki işler beklemez. Yeni kaynak isteği veya görsel üretimi bu beklemenin
parçası değildir. GitHub kuyruğu veya Meta erişimi nedeniyle tam dakika garanti
değildir.

Aynı gün geç yedek (8 Aralık 2026): GitHub zamanlayıcısı o sabah 02:43–11:37
arasında hiç araştırma çalıştırmadı, hava zamanlamaları da hiç ateşlenmedi; story
çıkmadı. Bu yüzden hedef 08:00 kalır, ama sabah tetikleri düşer veya gecikirse
aynı günün story'si **11:59'a kadar** bir kez yayımlanabilir. Geç yedeği,
oluşturulma zamanı 06:00–08:59 UTC (09:00–11:59 TR) olan başarılı ana dal
araştırmaları tetikler; yeni cron veya elle tetikleme eklenmez. Geç yayında da
aynı kapılar geçerlidir: tahmin aynı güne ait ve 08:00'ı kapsamalı, aynı gün
okunmuş ve geçerlilik süresi dolmamış olmalı, kart Pages'te
sunuluyor olmalı, gün için `publishing`/`published`/`uncertain` kaydı olmamalı.
Gün içinde yeni MGM bülteni 08:00'ı kapsamıyorsa kayıt engellenir, tahmin
uydurulmaz. 07:35–07:59 bekleyen iş yalnız 08:00 saatini tamamlar; uyanışı
09:00'ı geçerse çıkar ve geç yayını yeni tetiklenen işe bırakır. 12:00 ve
sonrasında story gönderilmez; önceki günün kartı hiçbir zaman yayımlanmaz.
`ops_watch` `weather_missing` uyarısını 12:20'den sonra açar.
Bilgisayarın açık olması gerekmez. Yeni anahtar/izin veya ücretli servis yoktur.

1080×1920 kart sıcak açık zemin, sabit logo/renkler, ince şerit, tarihle birlikte
“Günaydın, Seferihisar!” ve kutusuz sıcaklıkları gösterir. Özgün salyangozlu
manzara yalnız alt bölümde küçük yatay bir sahnedir. Kullanıcının tercihiyle
salyangoz ve çevresi hacimli, yumuşak ışıklı 3D CGI görünümündedir; çizim,
suluboya ve kâğıt dokusu kullanılmaz. Aynı karakterin güneşli,
parçalı bulutlu, kapalı, yağmurlu, rüzgârlı, fırtınalı, karlı ve sisli sahneleri
bir kez hazırlanmış yerel varlıklardır; günün gerçek tahminine göre seçilir.
Google kurbağası veya resmî Cittaslow logosu kullanılmaz. Günlük kartın hazırlanması
görsel üretim isteği yapmaz ve bulut görsel kotası tüketmez.
Eski veya belirsiz yayınlar yeniden gönderilmez. Her günün ayrı kalıcı kaydı,
Meta çağrısından önce otomasyon durumuna yazılır. Kaynak sonradan değişse de
başlamış/tamamlanmış iddialar değiştirilmez. Meta belirsizliğinde insan kontrolü
gerekir. Panelde hazırlık ve gerçek yayın sonucu ayrı gösterilir. Kaynak erişimi,
eksik sıcaklık/satır ve tarih okuma hataları sabit güvenli kodlarla ayrılır;
ham hata veya erişim anahtarı kaydedilmez. Saat dışı iş, sabahın hata nedenini silmez.
