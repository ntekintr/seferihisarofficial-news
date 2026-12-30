# Sistem rehberi ve öğrenilenler

Son gözden geçirme: **26 Ekim 2026**. Bu dosya kod haritası ve kalıcı çalışma
notudur. Anlık sağlık/teslim kanıtı zaman damgalı çıktılardan alınır; burada bir
kez başarılı olması sonraki ay kesintisiz çalışacağı anlamına gelmez.

### 25 Aralık: dolu fotoğraf önbelleği haberleri fotoğrafsız bırakıyordu

`source_photos` tablosu 15 Aralık 09:23'te 80 fotoğraf sınırına dayandı: 72'si
yayımlanmış, 7'si süresi geçmiş, 1'i sonucu belirsiz karta aitti ve hiçbiri
silinmiyordu. Her tur altı makale fotoğrafı okundu, hiçbiri kaydedilemedi ve panelde
yalnız `deferred` arttı. Üretilmiş görseller 23 Aralık'ta kapanınca akış durdu.

- Yayımlanmış kartın fotoğraf baytları son tesliminden (story ve Facebook aynası
  dahil) 24 saat sonra silinir; üretilmiş sahnelerle aynı kural
  (`illustration_retention.py`). `uncertain` ve bitmemiş teslim korunur.
- Fotoğrafın kanıtı (adres, parmak izi, kaynak) `source_photo_uses` tablosunda kalır;
  aynı fotoğraf başka bir karta yine bağlanmaz. Panel önizlemesi eski yayımlanmış
  kartı fotoğrafsız çizer; Instagram ve Facebook'taki gönderi değişmez.
- Süresi geçmiş ya da yerini yenisi almış taslak yer tutmaz.
- Önbellek gerçekten doluysa sayfa hiç okunmaz ve `source_photos.cache_full` artar.
  80 fotoğraf / 12 MiB sınırı değişmedi.
- Dosya adı görsel üreticisini söyleyen resim (`Gemini_Generated_Image`,
  `ChatGPT-Image`, `midjourney`) makalenin fotoğrafı sayılmaz.
- Geri alma: eski kod `source_photo_uses` tablosunu tanımaz ve durumu reddeder;
  PR geri alınırsa tablo adı `security.validate_state` listesinde kalmalıdır.

### 23 Aralık: haber ve etkinliklerde yapay zekâ görseli tamamen kapalı

Sahip kararı: "fotoğrafsız paylaşım olmasın alakasız ai görseli de olmasın istiyorum."

- `illustrations.GENERATED_SCENES_ENABLED = False`: konu listesi sahneleri, takvim
  kapağı, sahip sahnesi ve depodaki üretilmiş stok sahneler dahil hiçbir habere ya
  da etkinliğe üretilmiş görsel bağlanmaz; yeni Cloudflare isteği yapılmaz (panelde
  `illustrations.generated_scene_disabled`). Kart kaynağın kendi doğrulanmış
  fotoğrafını bekler; fotoğraf gelmezse paylaşım çıkmaz.
- Araştırma adımı Cloudflare kimliğini artık almaz; `SOURCE_PHOTOS_ENABLED: 'true'`
  açıkça yazılır. `ILLUSTRATIONS_ENABLED: 'true'` yalnız araştırma tarafı anahtarı
  olarak kalır (kartı yeniden inceler ve eski sahne bağını düşürür); `false`
  yapılsaydı araştırma yayımcı kipine geçer, eski inceleme kanıtı korunurdu.
- Elle çalışan `illustration-check.yml` önizleme iş akışı kaldırıldı.
- Kuyrukta hâlâ sahneye bağlı hazır kart ya da story `generated_scene_retired` ile
  bekler (hata sayılmaz). Yayımlanmış sahneli bir kartın story'si de seçilmez.
  Yayımlanmış kartlar yalnız kendi web sayfalarında dondurulmuş görselini korur.
- Hava durumu salyangozu, eczane arka planı ve logo sabit marka varlıklarıdır;
  haber/etkinlik görseli değildir, bu karar onları değiştirmez.

### 26 Kasım: serbest yapay zekâ sahnesi kapalı, kısa başlık ve cep numaralı çağrı tutulur

Sahip kararı: "Bu tarz içerikler olmasın alakasız anlamsız görsel." SEHAYDER'in
"Barınakta" gönderisi (tek kelimelik başlık, sahiplendirme çağrısı ve kişisel cep
numarası) habere özel sahneyle (tekerlekli sandalye, badminton raketi, çaydanlık)
yayımlanmıştı; alaka puanı 7'yi geçmişti.

- `illustrations.ARTICLE_SCENES_ENABLED = False`: gözden geçirilmiş konu listesinde
  olmayan haber için sahne üretilmez, önbellekteki hazır sahne de kullanılmaz
  (panelde `illustrations.article_scene_disabled`). Kart kaynağın kendi fotoğrafını
  bekler; bilgi kartı yayınlanmadığından fotoğraf gelmezse haber çıkmaz. Kaynak
  fotoğrafı ve konu listesi sahneleri değişmedi. Kod yolu silinmedi.
- Kuyrukta eski sahneye bağlı hazır kart `article_scene_retired` ile bekler (hata
  sayılmaz); sonraki araştırma turu kartı sahnesiz yeniden çizer.
- `quality.news_editorial_reason` yeni tutma kodları: `personal_mobile_number`
  (05xx / +90 5xx / 5xx cep numarası; 0232..., 444..., 153, 112 engellemez),
  `headline_caption_fragment` (üç noktayla biten ya da Instagram/Facebook açıklamasının
  ilk satırından kesilmiş başlık), `headline_too_short` (3 kelimeden kısa başlık).
  Sayılar `operations.editorial_holds` altında.

### 13 Aralık: kaynak artan bekleme, okunamayan kaynak uyarısı, TeosFest kapatıldı

Art arda zaman aşımı veren okuyucu 2/4/8 tur bekletilir (`source_backoff.py`,
`source_deferred`); toplama 9 dakikayı geçince son turda düşmüş okuyucular o turu
atlar. 2 gün hiç okunamayan kaynak panelde `unreadable_sources` ile görünür. eshot,
izmir-tarim ve aynı turlarda birlikte düşen beş kaynak bulut IP engeli olarak
işaretlendi (`cloud_blocked`); engel aşılmaz. teosfest.com park alan adı oldu,
okuyucusu kapandı. Ayrıntı: [kaynak kendini onarma](source-self-healing.md).

### 16 Kasım: şehir köşesi (tarih gönderileri ve yanıt isteyen story'ler)

Kullanıcı 14 Kasım'da kaynak haberlerinin yanında etkileşim alacak şehir içerikleri
istedi. Metinler `config/city-features.json` içindeki gözden geçirilmiş girişlerden,
fotoğraflar `seferihisar/assets/city-features/` içindeki lisanslı Wikimedia Commons
dosyalarından gelir. Çalışma sırasında hiçbir metin veya görsel üretilmez.

- **Gönderi (Salı ve Cumartesi, 19:30–22:30):** "Şehir hafızası" kartı. Kaynaklı bir
  bilgi ve yorum isteyen bir soru içerir. Açıklamada kaynak, fotoğrafçı ve lisans yazar.
- **Story (Pazartesi, Çarşamba, Cuma, 20:30–23:30):** "Size soruyoruz" kartı. API
  anket veya soru çıkartması ekleyemez; story yanıt ister, yanıtlar mesaj olarak gelir.
- **Fotoğraf:** Fotoğrafçı ve lisans kartın üzerinde ve açıklamada yazar. Her dosya
  SHA-256 ile sabitlenir; değişen dosya reddedilir.
- **Sıra ve güvenlik:** Her gün bankadaki sıradaki kullanılmamış giriş paylaşılır;
  paylaşılan giriş tekrar edilmez. Kart Pages'te yayınlanıp hash'i doğrulanmadan
  gönderilmez, talep Meta'dan önce kaydedilir, belirsiz teslim asla yeniden
  gönderilmez ve seriyi durdurur. Banka biterse `bank_empty` görünür.
- **Facebook:** Şehir köşesi şimdilik yalnız Instagram'da yayınlanır.
- **Durdurma:** `seferihisar/city_features.py` içinde `ENABLED = False`.

### 13 Aralık: süresi geçen tutulmuş kart, başka il haberi, kurulum tekrarı

Tutulmuş kart da süresi geçince `expired` olur (`timeliness.deadline_passed`).
Seferihisar kanıtı olmayan ve başka il geçen haber `news_outside_district` ile tutulur
(Tekirdağ örneği). Araştırma işinin apt/pip kurulum adımları bir kez daha denenir;
yayın komutu tekrarlanmaz. Kuyruktaki kesinti kayıtları 14–15 Aralık kesintileri
içindir, bayat değildir. Ayrıntı: [kuyruk hijyeni](queue-hygiene.md).

### 15 Kasım: günlük sınır yok, güncel haber bulunduğu turda paylaşılır

Kullanıcı 14 Kasım'da iki fabrika için de kuralı değiştirdi: günlük paylaşım sınırı
yoktur. Güncel bir haber bulunduğu turda, sıraya girmeden ve saat dilimi beklemeden
kendi story'siyle paylaşılır. Aynı turda Facebook'a da aktarılır.

- **Güncel haber:** Kaynağın tarihi son 24 saat içinde olmalı ve fabrika haberi son
  8 saatte ilk kez görmüş olmalı (`immediate_news_item`). Eski birikmiş haberler
  topluca paylaşılmaz.
- **Saat ve sayı:** Yayın 07:00–23:30 arasında yapılır. Tur başına en fazla 4 haber
  çifti paylaşılır, çiftler arasında 90 saniye bırakılır; kalanlar sonraki turda çıkar.
- **Kontroller ve belirsiz teslim:** Kaynak, görsel, tekrar ve medya kontrolleri
  aynen geçerlidir. Sonucu belirsiz bir teslim turu durdurur ve o haber asla yeniden
  gönderilmez.
- **Diğer içerikler:** Etkinlik, özet ve eski haberler saat dilimlerinde kalır.
  Hemen paylaşılan haber (`immediate`) bir saat dilimini doldurmaz.
- **Kalkan sınırlar:** Günlük haber ve elektrik kesintisi story sınırları kalktı.
  Facebook aynası da günlük sınır uygulamaz.
- **Süre:** Yayın işinin süre sınırı 20 dakikaya çıktı.

### 14 Kasım: belediye takvimi ve İzmir Art etkinlikleri kendi afişiyle

13 Kasım 15:21'de "26. Seferihisar Mandalina Şenliği" duyurusu, içinde mandalina bile
olmayan bir yapay zekâ yemek masasıyla çıktı. Belediyenin etkinlik sayfasında resmî
afiş vardı. `seferihisar-calendar` ve `izmir-art` kaynaklarının afiş okuyucusu yoktu;
etkinlikleri doğrudan sahneye gidiyordu (izmir.art'ta 2 gösteri de sahneyle bekliyordu).

- İki kaynak `event_page_source` ile afiş kaynağıdır. Sayfadaki görünen etkinlik adı
  kayıttakiyle aynı olmalıdır. Aday yalnızca sayfanın ana görseli ve OpenGraph görseli,
  o da şablonun kendi yükleme klasöründen (`/assets/img/sayfalar/`,
  `/<g>/<y>/img/uploads/image-<sha1>`) ve aynı sunucudan. Başka bir görsel (sitenin
  varsayılan paylaşım logosu) etkinliğin görseli sayılmaz; o zaman sahne üretilebilir.
- Biletinial gibi: kontroller afişi reddetmez, sıralar; afiş okunamıyorsa kart sahnesiz
  bekler; afişlerin ayrı okuma hakkı vardır. Bir gösterinin İzmir Art seansları
  (`?seans=`) aynı afişi kullanabilir.
- İzmir Art'ın görsel sunucusu WebP dosyalarını hiç `Content-Type` göndermeden verir.
  Yalnızca `untyped_images` işaretli kaynakta, tür başlığı *hiç yoksa* dosyanın imzası
  (JPEG/PNG/WebP) okunur. Yanlış bildirilen tür ve diğer sunucular kapalı kalır; her
  görsel ayrıca çözülüp denetlenir.
- Başlığında mandalina/satsuma geçen gıda, pazar ve şenlik içeriklerinde sahne gerekirse
  mandalina sepetidir (`citrus_basket`).
- Durum kopyasında canlı sayfalarla deneme: Mandalina Şenliği ve 3 İzmir Art gösterisi
  (Kürk Mantolu Madonna, Sefiller, Ölü'n Bizi Ayırana Dek) kendi afişlerine bağlandı.

### 13 Kasım: Biletinial etkinlikleri kendi afişiyle

13 Kasım 08:51'de Bademler'deki "Ayşin Koruk ile Çini Atölyeleri" akışa ve story'ye
yapay zekâ sahnesiyle çıktı; Biletinial'da etkinliğin kendi afişi vardı. Afiş bağlama
yalnızca Bubilet'i tanıyordu.

- Biletinial kaynakları (`biletinial`, `biletinial-bademler`, `biletinial-sahne`)
  `ticket_artwork_source` ile afiş kaynağıdır: kimlik `ticket_items` ile doğrulanır,
  afiş seansın kendi `Event` kaydından alınır. Bir etkinliğin bütün seansları aynı
  afişi kullanabilir (`same_event_artwork`).
- Afiş Biletinial'ın görsel sunucusundadır (`b6s54eznn8xq.merlincdn.net`). Sunucu her
  afişi herkese açık verir ama sahip olmadığı `robots.txt` için 403 döner. Kullanıcı
  kararıyla (12 Kasım) yalnızca bu sunucu için 403 "robots dosyası yok" sayılır
  (`robots_absent_as_403`). Başka her sunucu ve 401/429/5xx yanıtları kapalı kalır.
- OCR ve konu kontrolü afişi reddetmez, yalnızca sıralar. Seans kaydında hiç afiş
  yoksa sahne üretilebilir; afiş varsa ama okunamıyorsa kart bekler.
- Afişlerin her turda haberlerden ayrı okuma hakkı vardır (`MAX_ARTWORK_READS` 4):
  Isparta'da altı okuma hakkının hepsi haber görsellerine gidiyor, hiçbir gösteri afiş
  alamıyordu.
- Bubilet'in görsel adreslerine eklenen `format=auto` seçeneği tanındı.

### 12 Kasım: haberin kendi görseli varken yapay zekâ sahnesi üretilmez

Kullanıcı kararı: yapay zekâ sahnesi yalnızca haberin kaynağında hiç görsel yoksa
kullanılır. İki haftada Seferihisar'da 5, Isparta'da 14 haber, kaynağında okunabilir
bir görsel olduğu hâlde sahneyle çıkmıştı; çoğu başlık bantlı haber görseli ya da
tek kişilik portreydi ve "fotoğraf mı" kontrolünde eleniyordu.

- Haberin tam kimliği doğrulanmış sayfasındaki kendi görseli, biçimi uygunsa her
  zaman kullanılır. CLIP/OCR kontrolü artık yalnızca birden çok aday arasında
  sıralama yapar, hiçbirini reddetmez (`SourcePhotos.article_image`). Başka
  kaynaktan alınan fotoğraf ve etkinlik afişleri eski kontrollerine bağlıdır.
- Sahne yalnızca sayfa okunup görsel bulunmadığında üretilir
  (`NoArticleImage`, bekleme aşaması `no_image`). Sayfa ya da görsel okunamadıysa,
  görsel küçükse ya da incelenmemiş bir sunucudaysa gönderi sahnesiz bekler
  (`SourcePhotos.awaits_original`, `awaiting_content_visual`) ve sonraki turlarda
  yeniden denenir.
- Gövdesi bulunmayan video/galeri düzeninde sayfanın kendi OpenGraph görseli alınır.
  Birden çok görsel varsa sayfa sırasıyla ilk ikisi denenir.
- Haberler.com'un fotoğraf sunucusu `foto.haberler.com` incelendi ve eklendi.
- Yayıncının fotoğrafın üstüne ve altına bastığı manşet bantları kırpılır
  (`headline_band.py`). OCR (renkli ve siyah-beyaz görünüm) üstte ya da altta
  çerçeveyi kapatan büyük yazı bulursa görsel bandın bittiği satırdan kesilir; üst
  bandın hemen altındaki site adı da gider. OCR'nin okuyamadığı kenarlıklı renkli
  başlıklar (Ajans32) piksellerinden tanınır: altta siyah adres şeridi, hemen üstünde
  hem doygun renkli hem beyaz kenarlıklı satırlar. Yalnızca kırpmadır, hiçbir piksel
  yeniden çizilmez; fotoğrafın ortasındaki yazılar ve kırpınca karta küçük kalacak
  görsel olduğu gibi kullanılır. OCR yoksa görsel bekletilmez.

### 1 Kasım: önce gerçek fotoğraf, sonra aynı haberin diğer kaynakları

Sıra artık şöyle: haberin kendi fotoğrafı; aynı haberi yazan başka kaynağın fotoğrafı;
habere özel yapay zekâ sahnesi. Hiçbiri olmazsa gönderi görsel bekler.

- Haberin kendi fotoğrafı önce konu etiketiyle denenir. Etiket tutmazsa yalnızca
  gerçek fotoğraf olup olmadığına bakılır (`SourcePhotos.bind`).
- `same_story.reports` aynı haberi kaynak listesindeki diğer kayıtlarda arar: en az 7
  ortak ayırt edici kök ve başlıkta en az 3 eşleşme. Kayıt birleştirmez; alınan
  fotoğraf `source-photo-story-v1` olarak saklanır, açıklamaya `Fotoğraf: <kaynak>`
  yazılır. Bir fotoğraf iki yayımlanmış kartta kullanılmaz.
- Masa ve boş pano sahnesi kaldırıldı. Belediye haberleri `article_scenes` ile
  yazılan sahneye gider; yargıç puanı 7'nin altındaysa görsel üretilmez.
- Kart metni bütün cümlelerden oluşur (`schedule.card_summary`), "Dr." gibi
  kısaltmalar cümle sonu sayılmaz. Kısa metinde boşluğu görsel doldurur (`editorial-cream-v3`).

### 1 Kasım: takvimler feed'de yer buluyor

`weekly`, `monthly`, `weekend` ve `free_week` en alttaki sıradaydı; haber olan her
gün geride kalıp süresi doluyordu. Ekimde çıkan tek haftalık ve aylık takvim, sırası
boş günlere denk gelenlerdi. Artık uyarı ve iptallerden sonra, sıradan haberin
önünde gelirler (`selection.EDITIONS`). Günde en fazla biri çıkar, kalan iki hak
haberindir. Yayımlanamayacak baskı (medya yok, görsel kanıt bayat) sırayı tutmaz,
aynı aralıkta sıradaki gönderi çıkar (`instagram.edition_ready`).

### 1 Kasım: güncelleme kartları story, kaynak fotoğrafı önce

Kullanıcı kararı: duyurulmuş etkinliğin güncellemesi feed'e girmez, yalnız story
olur (`story_only`, `kind='update'`; su kesintisi güncellemesi kapsam dışı). Yayın
yolu elektrik kesintisiyle aynıdır, günde 2 story hakkını paylaşır. Takipçiye hiç
duyurulmamış etkinliğin yeni revizyonu güncelleme değil normal duyurudur.
Kartta görünen bilgi değişmediyse `unchanged_update` story'yi de tutar: Isparta ve
Seferihisar kayıtlarında duyurulmuş 10 güncellemenin hiçbirinde kart bilgisi
değişmemişti.

Fotoğraf: kaynağın o habere bağlı kendi fotoğrafı konu etiketine uymadı diye
elenmesin diye `OCCASION_SUBJECTS` genişledi ve konusu sınıflanmayan haberlere
`article_photo` eklendi. Manşet yazılı görsel OCR ile, poster ve logo CLIP ile
elenir. Toplantı, tören, etkinlik gibi insanla anlatılan konularda fotoğrafta
insan aranır: toplantı haberindeki sokak ya da boş salon yanlış fotoğraftır, bu
yüzden elenir. Yer ve nesne konuları (`SCENE_SUBJECTS`) insansız da geçer. Sel,
trafik, yol çalışması, hasat ve maç gibi olay konuları hâlâ kendi kanıtını ister.

### 31 Ekim: elektrik kesintisi yalnız story

**Sahip kararı, 24 Aralık 2026: "kesinti story'leri paylaşılmasın".**
`publication_policy.OUTAGE_STORIES_ENABLED = False`: planlı elektrik/su kesintisi
etkinlikleri artık kuyruğa alınmaz; bekleyen kesinti kartı ve story'si
`outage_stories_disabled` nedeniyle `superseded` olur; `publish_outage_story` ve
Facebook aynası bu durumu yazar, panel `operations.outage_stories_enabled`
değerini gösterir. Tiyatro ve değişen etkinlik story'leri (aynı yol), hava ve
nöbetçi eczane story'leri etkilenmez. Aşağıdaki kesinti kuralları kapalı
mekanizmayı anlatır.

Kullanıcı kararı: elektrik kesintileri feed'e girmez, yalnız story olur. Bu karar
gelmeden son 30 feed'in 11'i kesintiydi. Kural `publication_policy.story_only`
içindedir; başlığında elektrik geçen `outage` kayıtlarını kapsar, su kesintisi
eskisi gibi feed ve story olarak çıkar. Sahibin elle istediği yayın da feed'e
çıkaramaz.

`publish_outage_story` her otomatik yayın kontrolünde, 08:30–21:00 arasında en
fazla bir story dener. Bugünkü ve yarınki kesintiler alınır, yakın bölge önce
gelir, günde en fazla 2 story çıkar. Haberlerin 3 story hakkını tüketmez ve hava
ile eczane gibi haberi geciktirmez; kendisi haberden sonra 45 dakika bekler.
Facebook'a aynı story yansıtılır. Feed çıkmadığı için üst kayıt `prepared` kalır
ve kesinti bitince süresi dolar. Sıradaki sayısında görünmesi bu yüzdendir.

GDZ aynı kesintiyi yüzlerce kez revize eder, ama kart metni değişmez (bir kayıtta
165 revizyon, tek metin). `duplicate_reason` bunları tek story'de tutar. Saat,
bölge veya iptal gibi gerçek değişiklik kartı değiştirir ve yeni story olur.

### 30 Ekim: Bubilet yerine Biletinial etkinlik kaynakları

Bubilet bulut sunucularına 403 verdiği için Bademler etkinlikleri Biletinial
mekân sayfasından okunur; İzmir tiyatro listesinin dört sayfası ve müzik/etkinlik
listeleri de bağlandı. Biletinial'ın `?cinemaBranchId=` sürümü seans saatini 3
saat kaydırır; Bademler okuyucusu sorgusuz adresi kullanır. Kanıt ve sınırlar:
[kaynak kapsamı](source-coverage.md), 30 Ekim bölümü;
testler `tests/test_biletinial_sources.py`.

Araştırma işinin süre sınırı 14 dakikadan 20 dakikaya çıkarıldı. 30 Ekim'de
"Collect" adımı 506–736 saniye sürdü; 08:53 UTC turu 14. dakikada kesildi ve o
turun durumu kaydedilmedi. Turlar sıraya girdiği için (`cancel-in-progress:
false`) daha uzun sınır yalnız yavaş bir taramanın bitmesine izin verir.

### 26 Ekim: kaynak fotoğrafı, uygun üretim ve görselsiz yayını bekletme

[Yeni görsel sözleşmesi](visual-first-publication.md), yalnız sonraki yayınlara
uygulanır. İzmir Belediyesi RSS kaydı aynı sayfa/başlık/tarihle HTML galerisine
bağlanır. Konu yolları genişletildi; doğrulanmış kapak görseli olmayan yeni
feed bekler. Eski SQL iddiaları ve sosyal teslimler yeniden yazılmaz.
Görselsiz kaynak sayfası iki dosyalık görsel hakkını tüketmez; turda en fazla
altı kaynak kimliği ve iki gerçek görsel dosyası kontrol edilir. Görsel bekleme
sonucu işletim raporunda `awaiting_content_visual` olarak korunur; bilinmeyen
durum sayılıp `check_failed` etiketine çevrilmez. Bütçe ve durum regresyonları
`tests/test_source_photo_queue.py` ile sınanır.
Canlı Isparta turunda aynı uyumsuz görsellerin sonraki turları da meşgul ettiği
görüldü. `source_photo_retry.py` yalnız içerik/revizyon, aşama ve zamanla sınırlı
bekleme tutar; kaynak ve görsel kotası artmadan diğer adaylar ilerler. Şema,
yeniden başlatma, süre dolumu ve yeni revizyon davranışı ayrıca test edilir.

### 24 Ekim akşamı: yeni habere dördüncü çift istisnası

Kullanıcı 20:00–22:59 arasında yayımlanan yeni haber için üçlük sınır dolsa da
dördüncü gönderi ve eşleşen ilk story'ye izin verdi. `publication_policy.py`
normal üç, mutlak dört sınırını; aynı akşamki gerçek kaynak yayım zamanı,
ilk görülme ve ilk revizyon gereğini uygular. Yeni 20:00/22:00 pencereleri yalnız
akşam haberlerini işler; 22:00 penceresi son araştırmanın tamamlanması için en
geç 23:30'da kapanır. Bu pay kaynakta 23:00 sonrası yayımlanmış haberi kapsamaz.
Mevcut aynı pencerenin tamamlanmış üçüncü parent'ı daha sonra gelen dördüncüyü
gizlememelidir; Instagram ve Facebook sıradaki eksik doğru parent'ı seçer.
[Yayın sözleşmesi](automatic-publication.md) hızlı revizyonların neden ek hakka
alınmadığını ve dördüncü story'nin yalnız dördüncü parent'a bağlılığını açıklar.
Eski iddialar değişmez; çalışma anı ve gerçek doğal teslim ayrıca doğrulanır.

### 24 Ekim: yayın sayısı ve aynı kartın ikinci revizyonu

Kullanıcı iki sayfa için üç haber gönderisi ve üç haber story'si istedi; hava ve
eczane story'lerinin buna ek olduğunu ayrıca seçti. Haber tavanı her giriş
noktasında, başarılı/devam eden/belirsiz iddiaları sayarak uygulanır. Kaynakta
metadata değişimi aynı kesinti kartını revizyon 2 olarak yeniden kuyruklayabilir:
yayımlanmış kartın değişmez metin alanları ve story JPEG özeti de karşılaştırılır.
Yeni bir içerik kimliği veya revizyon tek başına yeni haber sayılmaz. Gerçek tarih,
mekân ve iptal değişikliği görünür kartta farklıysa uygundur. Her parent'ın yalnız
ilk story'si, aynı gün ve son bir saat içinde tamamlanır; geçmiş parent yenilenmez.
Canan Tutal ile Hatha Yoga yeni gönderi/story/seçkilerden kullanıcı kararıyla
çıkarılır. 17 Kasım 2026 kararıyla başlığında tam kelime olarak "çini" geçen
etkinlikler de hiçbir yayın türünde ve seçkide yer almaz.
[Güncel yayın kuralları](automatic-publication.md). Geçmiş iddialar
değişmez; bu kod notu dağıtım veya doğal yeni teslim kanıtı değildir.

### 22 Ekim: günlük nöbetçi eczane listesi

[Eczane story akışı](daily-pharmacy-story.md) ayrı günlük iddia, yalnız doğru
günün resmî listesi, adres/işletme telefonu, kaynak saat notlarını kaybetmeme,
17:00 hedefi, aynı saatle sınırlı yedekler ve doğrudan JPEG denetimini açıklar.
Kullanıcı artı yerine kırmızı E, Seferihisar'da 3D salyangoz, Isparta'da açık
gri/beyaz ve mevcut logo istedi. Hazır örnek doğal teslim değildir; geçmiş
haber/FB/hava iddiaları değişmez. Yeni izin, token veya ücretli servis yoktur.

### 20 Ekim: otonom üretim kapsamı

Kullanıcı rutin üretim için ayrıca kontrol/teyit beklenmemesini; performanstan
öğrenme ve sürekli yeni kaynak aramasını istedi. `learning.py`,
`source_discovery.py`, `factory.py` ve `automation.yml` içindeki ölçüm işi bu akışı mevcut
üretim kilidiyle tamamlar. [Otonom üretim sözleşmesi](autonomous-factory.md)
asgari örneklem, ham özel ölçümlerin saklanmaması, kontrollü konu tercihi,
aynı güvenilir kökende veya iki referanslı yeni resmî kurumda üç günlük RSS kabulü
ve diğer dış sitelerin karantinasını açıklar.
Yeni tablo eklemek eski yayınları yeniden yazma izni değildir. Yeni canlı sonuç
gözlenene kadar kod yeteneği ile doğrulanmış üretim sonucu ayrı raporlanır.

### 21 Ekim: onaylanan başlık renkleri ve ayrı metin alanları

Kullanıcı krem karttaki lacivert–koyu turkuaz başlığı kalıcı düzen olarak seçti.
`editorial-cream-v1`, yalnız yeni/henüz sahiplenilmemiş haber, etkinlik ve takvim
hazırlıklarına uygulanır. [Kart yerleşimi](editorial-card-layout.md) kodun
gerçek yazı sınırlarıyla başlık, tarih, içerik ve açıklama notunu ayırmasını
açıklar. Eski `caption-note-v1` dahil bütün başlamış/yayımlanmış/belirsiz kartlar
önceki sürüm ve dosyalarını korur. Günlük hava kartı bu değişikliğe dahil değildir.

### 21 Ekim: kullanıcı tarafından eklenen Gerçek İzmir

[Kaynak ve açık haber seçimi](gercek-izmir.md), ASP yayın tarihini, özeti,
makaleye bağlı mandalina hasadı fotoğrafını ve kaynaklar arası sezon açılışı
tekrarını açıklar. Yeni kaynakla yapılandırma 52 okuyucudur (43 web/özel ve 9
Instagram); önceki 51 sayısı 19 Ekim'in tarihli durumudur. Hesap sahibinin belirli
haber isteği `post_id` ile günlük bütçe ve bütün yayın öncesi kontroller korunarak
uygulanır. Otomatik çalışma bu alanı dolduramaz; belirli kaynak önerisi tek
başına eski haberleri toplu yayımlama veya günlük sınır artırma yetkisi değildir.

### 21 Ekim: her paylaşımda ilgili görsel önceliği

[İlgili görsel politikası](relevant-visual-first.md) kaynak görselini önce deneme,
aynı slayt için gereksiz üretim çağrısını önleme, deneme bütçesini sıradaki
editoryal adaylara ayırma ve güvenilir HTML/RSS etkinlik görselinde başlık/
tarih/saat/OCR/konu kontrolünü açıklar. Desteklenmeyen kaynak/konu veya belirsiz
görselde bilgi kartı sürer. “Görsel önceliği” her haberde kesin fotoğraf veya
daha çok erişim garantisi değildir. Donmuş yayınlar ve hava stokları değişmez.

## Akış ve kod haritası

| Adım | Kod / ayar | Görevi ve sınırı |
|---|---|---|
| Kaynak tanımı | `config/sources.json`, `config/source_catalog.json` | Etkin/güvenilir kaynak ile incelenmiş adayları ayırır. |
| Instagram metni | `seferihisar/instagram_sources.py` | Mevcut yetkiyle GET; doğrulanmış kamu manifesti. Araştırmaya Meta anahtarı taşımaz. |
| Instagram fotoğrafı | `seferihisar/instagram_source_photos.py` | Ayrı isteğe bağlı GET, en fazla iki yayına uygun tek-fotoğraf adayı. Video/reel/albüm kullanılmaz. İmzalı CDN adresi yalnız bellekte. |
| Web/özel okuyucu | `seferihisar/collect.py`, `.github/workflows/automation.yml` | Robots, TLS, onaylı sunucu, tarih/konum ve sınırlı tarama. Her boş sonuç arıza değildir. |
| Kaynak doğrulama | `seferihisar/editor.py`, `timeliness.py`, `quality.py` | Ham kaynak metni, haber yaşı, etkinlik/uyarı bitişi ve editoryal uygunluk. Kaynağın okunması otomatik yayın onayı değildir. |
| Kalıcı kimlik | `seferihisar/store.py`, `schedule.py` | Kaynak revizyonları ve yayın kuyruğu. Yeni tarama eski haberi yeniden doğurmaz. |
| Fotoğraf/görsel | `source_photos.py`, `illustrations.py`, `image_safety.py`, `visual_match.py` | Kaynak bağı, temiz JPEG, konu/OCR ve gerçek kart yerleşimi. Model kişi/olay doğruluğunu kanıtlamaz. |
| Kart ve açıklama | `render.py`, `editorial_voice.py`, `text_quality.py`, `media_caption.py` | Sabit kimlik, Türkçe karakterler, okunabilir ve tarafsız metin, kaynak yalnız açıklamada. |
| Araştırma/panel | `pipeline.py`, `site/` | Araştırma, hazırlık ve temiz Pages çıktısı. Hazırlık işi paylaşım yapmaz. |
| Kalıcı durum | `state_git.py`, `security.py`, `automation-state` | SQLite bütünlüğü ve kamuya açık veri sınırı. Artifact tek kalıcı veritabanı sayılmaz. |
| Haber yayını | `instagram.py`, `facebook.py`, `.github/workflows/publish.yml` | İddia Meta yazımından önce kalıcıdır. Eşleşen story ve Facebook teslimleri aynı içeriğe bağlıdır. |
| Son görsel kontrolü | `visual_gate.py` | İçerik/revizyon, canlı Pages manifesti ve gerçek JPEG özetini yazımdan önce denetler. HEAD 200 yeterli değildir. |
| Günlük hava | `weather.py`, `weather_data.py`, `weather_copy.py`, `weather_render.py` | MGM Seferihisar satırı, açık geçerlilik, okunabilir metin ve yerel 3D salyangoz sahnesi; ayrı günlük IG story. |
| Bağlantı testi | `connection_health.py` | Var olan anahtarla hesap/kota/eşleşme GET testi. Yayın yapmaz; anahtarın gelecekteki bitişini göstermez. |
| Zamanlama yedeği | `ops/cron-worker.mjs` | Mevcut araştırma eskiyse/aktif iş yoksa ana dal araştırmasını başlatır; yayın veya yeni yetki oluşturmaz. |

19 Ekim yapılandırmasında **51 okuyucu** vardır: **42 web/özel okuyucu ve 9
Instagram hesabı**. Bu, 51 kaynağın her turda veri okuduğu anlamına gelmez.
24 Kasım 2026 yapılandırmasında 49 etkin web/özel okuyucu ve 8 etkin Instagram
hesabı vardır: Ege'de Son Söz, İz Gazete ve @shisarbel eklendi; @urlabelediyesi
ile Rotary 2440 yalnız Seferihisar kuralıyla devre dışı (ayrıntı:
[kaynak kapsamı](source-coverage.md), 24 Kasım bölümü).
Sayıyı sohbet hafızasındaki eski 37/8 gibi değerlerden taşımak yerine yapılandırma
ve son sağlık tablosundan yeniden çıkarın. `ok`: veri ayrıştırıldı; `empty`:
o yanıt penceresinde uygun kayıt yok; `partial`: bazı ayrıntılar okunamadı;
`failed`: kaynak okuma başarısız. `ok` da eksiksiz ilçe kapsamının kanıtı değildir.

## İşletim sözleşmesi

- Haber 48 saati geçince yeni paylaşım yapılmaz. `last_seen` tazeliği kaynak
  kontrolü içindir; ham `published_at` yaşını yenilemez. Kaynak sağlığı ve bir
  saatlik son başarılı görme kontrolü ayrıca gerekir.
- Etkinlik tarihi kaynak haberin yayım tarihi değildir. Bitişi geçen, iptal/
  ertelemenin eski seansı olan veya saati bilinmeyen son günündeki etkinlik
  yeni paylaşıma girmez. Saat/yıl/ücret/organizatör tahmin edilmez; bilet platformu
  otomatik olarak organizatör sayılmaz.
- Hava/kesinti ve süreli uyarılarda doğrulanmış geçerlilik bitişi gerekir.
  Göreli/çelişkili/eksik tarih kendiliğinden tamamlanmaz.
- Haber pencereleri Türkiye saati 08:30, 12:30, 15:00, 18:30 ve 21:00; her biri
  bir saat. Günde en fazla üç haber gönderisi ve üç ilk eşleşen story;
  farklı içerikler için 45 dakika aralığı korunur. Kaçırılan pencere için toplu
  eski yayın veya günlük sınır artışı yoktur.
- Hava story'si bağımsız, günde bir IG story'dir; Facebook hava yayını yoktur.
  07:35 erken tetikleme ve sabah araştırması yedeği, hazır/geçerli/dağıtılmış
  kartla en fazla 25 dakika bekleyip 08:00'da yeniden kontrol eder. Hedef
  08:00; sabah tetikleri düşerse (8 Aralık 2026) aynı gün 11:59'a kadar
  09:00–11:59 TR araştırmalarından tetiklenen tek geç yayın; 12:00 sonrası
  telafi yok, önceki günün kartı hiç gönderilmez. Tahmin aynı gün
  okunmuş ve MGM'nin bitiş saati geçmemiş olmalı; yanıtsız kalan sonraki kontrol
  geçerli kartı düşürmez (27 Aralık 2026). Boş sıcaklık başka değerle doldurulmaz.
- Araştırma, yayın ve hava işleri aynı üretim eşzamanlılık grubunu kullanır.
  Bütün SQLite'ı kalıcılaştıran kilidi tablo bazlı birleştirme tasarlamadan
  ayırmak güncellemelerin kaybolmasına yol açabilir. Aynı grupta bekleyen işin
  yer değiştirebilmesi de zamanlamayı etkiler. Yeşil iş yeni teslim değildir.
- `publishing`/`uncertain` sonuç tekrar gönderilmez. Durumu anlamadan iddiayı
  silmek veya sıfırlamak çift yayın oluşturabilir. `published_at`, özellikle
  hava tablosunda Meta çağrısından önceki iddia zamanıdır; tamamlanma saatiyle
  karıştırılmamalıdır.
- `container_id` boş bir `uncertain` haber iddiası Meta'ya hiç yayımlatılmadı:
  `instagram.deliver` kapsayıcı kimliğini Meta döndürür döndürmez kaydeder ve
  `media_publish` ancak ondan sonra çağrılır; hata kapsayıcı oluşturulurken
  çıkmıştır. Bu iddia yerinde kalır (saat dilimini ve günlük bütçeyi tüketir,
  tekrar gönderilmez), ama `operations.unresolved` yerine `not_sent` sayısına
  girer ve panelde `not_published` olarak görünür. 30 Ekim 15:16'daki Urla
  elektrik kesintisi duyurusu böyle kaldı; herkese açık profilde de yoktu.
  Kapsayıcı oluştuktan sonraki hata `unresolved` kalır; yayım olmuş olabilir.
- 4 Kasım 2026, 12:30–14:20 TR: GitHub iki şehir deposunda da
  `automation-state` yazmalarını reddetti; kira başı değişmemişti, eşzamanlı
  yazan yoktu. Beş yayın işi kırmızı bitti; kalıcı kayıp olmadı, ama yayımdan
  sonraki son kayıt da yazılamasaydı yayım kaydı kaybolup aynı içerik ikinci
  kez gönderilebilirdi. Isparta'da bir iddia konteynerden sonra, `media_publish`
  öncesinde `publishing` olarak takıldı. Bu yüzden:
  - `state_git.persist` yazmayı 3, 10 ve 30 saniye arayla en çok dört kez
    dener. Her ret sonrası uzak baş okunur: bizim commit oradaysa önceki deneme
    yazılmıştır, tekrar edilmez; baş değişmişse eşzamanlı yazan vardır ve iş
    durur. `ls-remote` ve `fetch` okumaları da tekrarlanır.
  - `media_publish` öncesindeki kayıt yazılamazsa iddia `uncertain` ve
    `delivery_error: state_unsaved` olur; iş yine kırmızı biter, son `persist`
    adımı bu durumu saklar.
  - Otomatik yayın işi 25 saatten eski, `media_id` almamış konteynerli iddialar
    için Meta'dan yalnız `status_code` okur. Meta kullanılmamış konteyneri 24
    saatte `EXPIRED` yapar; bu, gönderinin çıkmadığını kanıtlar ve iddia
    `delivery_error: container_expired` olur. Başka yanıtta bir şey değişmez.
  - `state_unsaved` ve `container_expired` da `never_sent` sayılır: hakkını
    korur, tekrar gönderilmez, `unresolved` yerine `not_sent` olur.
- 5 Kasım 2026: "Mavişehir Baba Kelebek Avcısı"nın 12 Kasım 15:30 ve 19:00
  seansları 08:49 ve 12:32'de iki ayrı, aynı görünen gönderi olarak çıktı.
  Aynı gün Böcek Oteli'nin ikinci seansı ve sitede olmayan bir Neşe-i Muhabbet
  23:00 seansı da sıradaydı. Bu yüzden:
  - Aynı sayfa, aynı mekân ve aynı gündeki seanslar tek gösteri sayılır
    (`schedule.show_key`). Duyuru, 3 gün ve gün hatırlatması gösteri başına
    bir kez çıkar; kartı en erken güncel seans taşır ve son okumada görülen
    bütün saatleri yazar ("Seanslar 15:30 ve 19:00", `session_ids`). Diğer
    seansların yayımlanmamış kartları `superseded` olur. Başka gün veya başka
    mekândaki seanslar ayrı kalır.
  - Biletinial şema saati bazen 3 saat ileri gidiyor (Isparta 31 Ekim'de de
    gördü). Sayfadaki görünür seans satırı karar verir: şema saatinin 3 saat
    öncesi bir satırla eşleşiyorsa kayıt o seansa çekilir ve tekrar oluşmaz
    (`source_readers.shown_clock`). Satırı olmayan kayıt şema saatini korur.
- 7 Kasım 2026: 09:43 ve 10:16 yayın turları kesinti hikâyesi için
  `visual_review_stale`, 07:45 hava turu `media_not_deployed` ile kırmızı bitti
  ve her biri sahibine e-posta attı. Kart yeni üretilmiş, Pages henüz
  sunmuyordu; sonraki tur yayımladı. Bu yüzden:
  - Yayın işi yalnız `media_not_deployed`, `visual_review_missing` veya
    `visual_review_stale` bekliyorsa yeşil biter (`operations.alarming`).
    Aynı bekleme, arada temiz kontrol olmadan 2 saat sürerse yine kırmızıdır.
    Diğer başarısız durumlar ilk turda kırmızıdır.
  - Hava ve eczane işleri `media_not_deployed` için kırmızı bitmez; pencere
    içindeki sonraki tur dener. Gün kaçarsa `ops_watch` `weather_missing`
    veya (yeni) `pharmacy_missing` uyarısını bir kez açar.
- 9 Kasım 2026: seferihisarlife, 8 Kasım 15:00'te paylaşılan taekwondo
  haberinin başlığını değiştirdi. Revizyon 2 yeni kart metni aldı ve ertesi
  sabah 08:32'de aynı haber ikinci kez akışa ve hikâyeye çıktı (geçmişteki tek
  örnek). Haberin "güncelleme" gönderisi yoktur: bir revizyonu yayımlanan haber
  (`kind=news`) artık sonraki revizyonlarla yeniden paylaşılmaz
  (`duplicate_reason`). Henüz yayımlanmamış kart yeni revizyonla yenilenmeye
  devam eder; elektrik kesintisi hikâyelerinin gerçek değişiklik kuralı aynıdır.
- 9 Kasım 2026: `ops_watch`, `seferihisar-calendar` kaynağını 6 Kasım'dan beri
  sessiz bildirdi. Takvim okunuyordu ve "26. SEFERİHİSAR MANDALİNA ŞENLİĞİ"
  (6–7 Aralık) içeriyordu, ama `str.casefold()` İ harfini i + U+0307 yaptığı
  için hiçbir terim eşleşmedi ve satır haber sayılıp atlandı. Takvim okuyucusu
  kategoriyi artık Türkçe küçük harfle bulur. Genel `category()` değiştirilmedi:
  kategori kayıtta saklandığından, değişiklik eski büyük harfli kayıtlara yeni
  revizyon (ve "güncellendi" gönderisi) verirdi. Başlığında yer adı olmayan
  takvim satırları ("ORİJİNAL GAZETELER SERGİSİ") yerellik kuralı gereği hâlâ
  alınmaz.
- 10 Kasım 2026: Mandalina Şenliği sayfası saati "🕒 14:00" satırında
  veriyordu, ama takvim okuyucusu yalnız yer/düzenleyen/ücret etiketlerini
  okuduğu için hazırlanan kart "Saat açıklanmadı" diyordu. Detay sayfasında
  tek başına duran saat emojisi veya "Saat:" etiketli satır artık başlangıç
  saatidir (`municipal_detail_time`); cümle içindeki saatler, aynı satırda
  birden çok saat ve çelişen etiketler saati bilinmez bırakır. Saat eklenince
  kayıt yeni revizyon alır: duyurusu çıkmamış kart yenilenir, yayımlanmış
  etkinlikte "güncellendi" gönderisi gerçek bir bilgi değişikliğidir.
- 9 Kasım 2026 (Isparta, 7 Kasım): kaynağa hiç ulaşılamaması o günün taze,
  hazırlanmış eczane listesini artık geri çekmez; tazelik 120 dakikadır
  (`docs/daily-pharmacy-story.md`).
- 30 Kasım 2026: Ege'de Son Söz'ün sokak hayvanları haberi ("yaşam
  koşullarının iyileştirilmesi") `category()` içinde "koşu" terimine takılıp
  `sport` kaydedildi; kart "SPOR", açıklama #spor #kosu ile hazırlandı. Haber
  kartı artık `editorial_category()` içinde gerçek bir spor sözcüğü (spor,
  turnuva, koşu — "koşul" hariç) arar, yoksa "Yerel Haberler" olur; #kosu da
  "koşul" ile eşleşmez. Genel `category()` ve saklanan kayıt değişmedi (bkz.
  9 Kasım notu); yalnız yayımlanmamış kartlar yeni etiketle yenilenir.
- 30 Kasım 2026 (Sahip isteği): İlçe Millî Eğitim Müdürlüğü'nün Instagram
  hesabı @seferihisarilcemilliegitim, müdürlüğün kendi sitesindeki üst ve alt
  bağlantıyla doğrulanıp `instagram-seferihisar-mem` olarak eklendi; RSS
  okuyucusu ayrı kaynak olarak sürer. Seferihisar Kaymakamlığı sitesinin sosyal
  medya alanı boştur, doğrulanabilir bir hesap yoktur; tahminî kullanıcı adı
  eklenmez. Hesabın API ile okunup okunmadığı kaynak sağlığında görünür.
- 1 Aralık 2026: İlçe MEM'in ilk iki Instagram kaydının başlığı "Müdürümüz
  Sn. …" içindeki noktada kesilip "… Müdürümüz Sn" olarak kaldı. Instagram
  açıklama başlığı artık `caption_title()` ile alınır: unvan/adres kısaltmaları
  (Sn., Dr., Prof., Doç., Av., Mah., Sok., No. …), tek büyük harf (T.C.),
  sayı içindeki nokta (24.11.2026, 14.30) ve küçük harfle süren sıra sayısı
  (2. dönem) cümleyi bitirmez. Satır sonu, "!" ve "?" her zaman bitirir.
- 1 Aralık 2026 (Sahip isteği): 240 karakteri aşan ilk cümle "… makamında
  ziy" gibi sözcük ortasında kesiliyordu. Artık son tam sözcükte kesilip "…"
  eklenir. Sınır 240 kaldı: kaynak fotoğraf kanıtı başlıkları da 240 ile
  sınırlı ve 160 karakteri aşan haber başlığı zaten yayına alınmaz
  (`editorial_headline_required`); "…" kesik açıklama kapısını da korur.
- 1 Aralık 2026 (Sahip kararı): "Anketleri ve tiyatroları gönderi olarak
  paylaşma." Tiyatro (Seferihisar'dakiler dahil; 22 Kasım kuralının yerine)
  `theatre_excluded`, anket/kamuoyu araştırması `survey_excluded` ile tutulur;
  kuyruktaki eski kartlar da bekletilir, haftalık/aylık takvim seçmez. Adında
  tiyatro geçen mekândaki konser/festival (Teos Antik Tiyatrosu, Ürkmez Tiyatro
  Salonu) sürer. Ayrıntı: [district-rule.md](district-rule.md).
- 2 Aralık 2026 (Sahip kararı): "Tiyatro içerikleri de gönderi olarak
  yayınlanmasın. Sadece story olarak yayınlansın." Seferihisar tiyatrosu
  `formats: ["story"]` ile story-only kart olur ve kesinti story'leri gibi
  akışsız gider (günde bir oyun için bir story); başka ilçe tiyatrosu 22 Kasım
  kuralıyla tutulur; seçkiler tiyatroyu seçmez (`theatre_story_only`).

## Görsel ve metin kararları

Onaylı logo, lacivert/turuncu/turkuaz şeritler ve okunabilir Türkçe tipografi
korunur. Kaynak adı/adresi yalnız açıklamada; otomatik AI üretim notu yoktur.
19 Ekim 2026 kullanıcı seçimi: S'nin üst kıvrımına yerleşen 3D salyangozlu
logo ana kimliktir. `brand_version: snail-s-v1` yeni haber/etkinlik/takvim
hazırlığının görsel onayına ve yeni hava tahmininin dosya kimliğine bağlanır.
Panel/favikon aynı onaylı PNG'yi kullanır. İşaretsiz eski iddialar ve bugüne
kadar yayımlanmış hava kartları `logo-legacy.png` ile korunur. Profil fotoğrafı,
reklam dosyası ve üretim dağıtımı ayrı ayrı doğrulanır; tek birinin değişmesi
her yerde tamamlandığı anlamına gelmez.
Yeni akış kartlarının içerik zemini krem, ilk başlık satırı lacivert ve devamı
koyu turkuazdır. Kısa tek satırlı başlıkta renk ayrımı sözcük sınırında yapılır.
Gövde ayrı alan ve renkte, açıklama notu onun hemen altındadır. Fontun negatif
sol taşıması (örneğin kalın y) gerçek yazı sınırına göre hizalanır; metni kenardan
keserek veya taşma denetimini gevşeterek çözülmez.
Hashtagler küçük harfli ve konuyla ilgili olur; keşfet/erişim garantisi verilmez.
19 Ekim kullanıcı kuralıyla “Detaylar açıklamada.” notu haber/etkinlik akışındaki
ilk kartın içerik metninin hemen altındadır; bu not için ayrı kart eklenmez.
Gerçek içerik slaytları kalır. Yeni `card_layout: editorial-cream-v1` bu düzeni
görsel özetine bağlar; eski `caption-note-v1` dahil dondurulmuş kartlar önceki
düzenlerini korur.

Gerçek haberin fotoğrafı yalnız kaynakla ve konuyla doğrulanırsa kullanılır.
İlk kapalı konu kümesi toplantı, trafik, su baskınıdır. Web fotoğrafı kendi
makalesine; Instagram fotoğrafı aynı hesabın aynı medya satırına bağlanır.
İkisi de gerçek olayın görselini uyduran üretime dönüşmez. Konu belirsizse bilgi
kartı. Etkinliklerde nesne/sahne görselleri ayrıca OCR ve yerel CLIP kontrolünden
geçer. Kaynak fotoğrafında tam çerçeve korunur; metadata temizlenince yan
dönecek dosya reddedilir. Model skoru olasılık, kimlik veya mekân kanıtı değildir.

Hava kartı minimal tasarım ve yalnız altta küçük yatay, özgün 3D salyangoz
sahnesi kullanır. Günlük yeni görsel üretimi yoktur. Bugünkü ve geçmişteki hava
kayıtları ayrı saklanır; Pages hava kartı mevcut güne aittir. Geçmiş hava kaydının
SQL'de kalması, eski günlük kartın aynı Pages adresinde tutulduğu anlamına gelmez.

## Önceki hatalardan öğrenilenler

| Gözlenen sorun | Korunan karar | Kontrol yeri |
|---|---|---|
| Toplantı haberinde trafik, selde kuru yol | Kategori fotoğrafı yeterli değil; kaynak bağı + konu kontrolü veya bilgi kartı | `source_photos`, `visual_match`, `visual_gate` |
| Kesintinin etkinlik/salon gibi sunulması | Hizmet duyurusu etkinlik değildir; açık süre ve uygun bilgi kartı | `timeliness`, `visual_subject` |
| Başlığın tekrarı, kaynak hesabının “biz” dili, emoji kutuları | Kaynak sesini tarafsızlaştırma, gerçek font karakteri ve tamamlanmış anlaşılır metin | `editorial_voice`, `quality`, `text_quality` |
| Seans geçmişken yeni paylaşım | Ham haber tarihi ve olay bitişi ayrı; yayın anında ortak kontrol | `timeliness`, `schedule` |
| Fotoğraf değişirken eski URL'nin erişilebilir kalması | İçerik/revizyon/dosya özetiyle sürümlü kart; canlı GET kontrolü | `visual_gate` |
| Yoga matının kırpılması | Gerçek gönderi/story yerleşimlerinde nesneyi koruyan kırpma kontrolü | `render`, `visual_match` |
| MGM yazım hatası veya uzun metnin kesilmesi | Ham tahmin saklı, sürümlü görüntü metni ve satır/font kontrolü | `weather_copy`, `weather_render` |
| Hava işinin erken bitmesi ve sonraki işin kaçması | Geçerli hazır kartla 08:00'a sınırlı bekleme; tek günlük iddia | `weather.run_weather` |
| Eski küçük örnekle yetinip yeni iddiaları kaçırma | Güncel bazın bütün donmuş SQL satırları ve değişiklikten etkilenen canlı JPEG'ler | Tarihli üretim karşılaştırması |
| README'de ilk sürüm sayılarının/kapalı kaynakların kalması | Kurulum varsayılanı, kod yeteneği ve tarihli canlı sonuç ayrılır | README ve bu rehber |
| “Ayrıntılar açıklamada” için gereksiz ikinci görsel | Not ilk kartta metnin altında; gerçek içerik dışındaki ek kart üretilmez. Yeni düzen sürümlü işaretle dondurulur. | `card_layout`, `render`, `visual_gate` |
| Yerel/bulut yeni JPEG özetinin farklı çıkması | Önce font/işletim sistemi farkını kontrol et; yeni Windows render'ını Linux çıktısıyla birebir aynı varsayma. Mevcut canlı dosyanın değişiklik öncesi/sonrası karşılaştırması ayrı kanıttır. | `render.font`, tarihli JPEG incelemesi |

Yeni bulguyu bu tabloya yalnız gözlem, neden ve doğrulanan kontrolle ekleyin.
Başarısız dış erişimi “tamir edildi” diye kaydetmeyin. Bilgi notu projenin
devamlılığını sağlar; modelin ağırlıklarının kalıcı eğitildiği anlamına gelmez.

## Kanıt ve çalışma yöntemi

1. Önce son tarihli raporu, temiz checkout'u, ana dalı ve tutarlı
   `automation-state` kopyasını inceleyin. Özel log/token kopyalamayın.
2. Eski bütün `posts` iddialarını (`published`, `publishing`, `uncertain`),
   `facebook_deliveries` ve `weather_stories` satırlarını bütün sütunlarıyla
   karşılaştırın. Eski altı/dört kaydın değişmemesi tek başına yeterli değildir.
3. Hazırlık: metin/kaynak/geçerlilik, görsel-konu, kaynak/dosya bağı ve canlı
   manifest/JPEG. Dağıtım: doğru ana dalın araştırma → persist → deploy sonucu.
   Teslim: aynı içeriğin parent kaydı, Meta container/media ID ve durum sonuçları.
   Platform ekranında doğrudan bakıldıysa bunu ayrıca belirtin.
4. Somut tekrarlanabilir yazılım hatasını en küçük kapsamda düzeltin; ilgili
   test ve CI, PR bağı, dağıtım ve eski veri kontrolünü tamamlayın. Dış erişim
   engeli için sonuçsuz manuel döngü kurmayın. Salt belge düzeltmesinde yayın
   ayarını veya çalışma kodunu değiştirmeyin.
5. Sonuç dosyası neyin tamamlandığını, hangi kanıtın bulunduğunu ve hangi
   doğrulamanın açık kaldığını kısa ve tarihli anlatsın. Aynı başarısız denemeyi
   farklı şekilde yeniden yapmak yerine önceki bulgudan yararlanın.

### 19 Ekim sabah doğrulaması

Ana çalışma sürümü PR #53, `f6f769f117ec3cfdf4b2a38f515410aebb9f66ea`.
08:42 tutarlı kopyada 25 Instagram iddiası, 23 Facebook teslimi ve dört hava günü
vardı. Bugünün hava kaydı `published`; iddia zamanı 08:00:00, başarılı iş sonuç
satırı 08:00:15.967. Bu, PR #50'nin erken bekleme yoluyla ilk doğal sabah kanıtıdır.
MGM Seferihisar tahmini 22°C en yüksek, düşük değer boş; açık geçerlilik
19 Ekim 06:00–20 Ekim 06:00, son kontrol 07:55. Doğrudan Instagram ekranı gözlemi
değildir. Günlük bağlantı işi IG/FB için `connected`, bitiş tarihi `not_checked`.

Son sağlık 33 `ok`, 17 `empty`, bir `failed`; hata @shgundem hedefindedir.
Güzelbahçe Kaymakamlığının doğrudan okuyucusu hâlâ bağlı değildir ve bu turda
yeniden denenmemiştir. Instagram fotoğraf hattında uygun dosya yoktur; canlı
fotoğraf alanı erişimi veya yeni fotoğraflı doğal teslim bu durumdan çıkarılamaz.
08:42'de son haber yayın kontrolü 08:27 saat penceresi dışındaydı; bugünün haber
sayacının sıfır olması kendi başına arıza değildir. Sonraki doğal yayın sonucu
ayrıca tarihli rapora alınır.

Kanıt çalışma alanında `outputs/continuation-2026-10-19/`, tutarlı kopya
`outputs/production-diagnostics/continuation-2026-10-19-0842.sqlite` altında.
Bu dosyalar depoda yoksa aynı mutlak/bağıl yolu varmış gibi sunmayın; yeni
çalışmanın kendi güvenli okuma kanıtını üretin. Önceki PR'lar: #39–41 zaman
geçerliliği, #45–47 görsel/editoryal kontrol, #48 etkinlik meta bilgisi,
#49 hava metni, #50 zamanlama, #51–52 web fotoğrafı, #53 Instagram fotoğrafı.

## Alt sistem ayrıntıları

[Resmî hizmet kaynakları](public-service-sources.md): 21 Ekim eklemesiyle 55
okuyucu (46 web/özel, 9 Instagram). Tarım, Orman ve İl Sağlık tamamlayıcı
kapsamdır; Eczacı Odası 403 nedeniyle etkinleştirilmedi. Kaynak tarihi ve
şablon alanları kesin okunmadan yeni içerik kabul edilmez.


[Benzer yaş ölçümü ve yerel seriler](cohort-local-series.md), 24–30 saat/7 gün
gruplarını, ham ölçümsüz kaba kayıtları, tamamlanmamış reklam ayrımını ve mevcut
üç haber gönderisi bütçesindeki cuma hafta sonu/salı ücretsiz etkinlik seçkilerini açıklar.

[İşletim denetimi ve yedek](production-resilience.md): ayrı sağlık işi, kontrollü
GitHub uyarıları, GET ile teslim gözlemi ve izole geri yükleme. Bu sürümün canlı
dağıtımı ve yeni API okuma sonuçları tarihli kanıtla ayrıca doğrulanır; eski
yayınlar veya önceki testler yeni özelliğin canlı kanıtı değildir.

[Yayın](automatic-publication.md), [işletim](operations.md),
[Facebook](facebook-publication.md), [etkinlik alanları](event-metadata-control.md),
[görsel kimlik](brand-cards.md), [görsel kapısı](content-visual-control.md),
[web fotoğrafı](source-news-photos.md), [Instagram fotoğrafı](instagram-source-photos.md),
[hava](daily-weather-story.md), [hava metni](weather-copy-control.md).
Eski tarihli kaynak araştırması belgelerini güncel sağlık tablosunun yerine kullanmayın.

22 Ekim 2026 tek kullanıcı isteği: [mandalina yan ürün projesi ve son tarihli yayın](owner-request-mandarin-reuse.md). Genel haber görsel kapıları açılmaz; kesin kaynak/piksel bağı, OCR, günlük bütçe ve tekrar koruması korunur. Hazır görsel gerçek Meta teslimi değildir.

26 Ekim 2026: [görsel kuyruğunu kurtarma ve kalıcı stok](visual-backlog-recovery.md).
İki başarısız üretim, aynı seans sahnesinin gereksiz tekrarı ve Bubilet CDN robots 404 nedeni ayrı ele alınır.
Canlı sonuç için tarihli dağıtım/SQL kanıtı gerekir; eski kurulum notları güncel Meta durumu sayılmaz.

27 Ekim son kontrol: native CI kapsamına test_visual_followup.py eklendi. EXIF 0 desteği tek başına konu onayı değildir; başlıklı örnek fotoğrafın model tarafından reddi korunur. Dokuz etkin stok sahne sürer. Başarısız kekik stok ve yan panel OCR denemesi bu depoya dağıtılmadı; Isparta kaynak incelemesi bağımsız depoda kalır.


### 28 Ekim: eski görsel arşivinin sınırlı onarımı

Önceki temizleme kuralıyla silinen, yayımlanmış kartlara bağlı görsel satırları yalnız bu deponun 26 Ekim durum yedeğinden geri alınır. Sabit yedek ve satır özeti, değişmemiş sahip yayın satırları ve gözlenen mevcut durum birlikte eşleşmelidir. Yeni bir yayın aynı anahtarı kullanıyorsa veya kayıt başka türlü değiştiyse onarım atlanır. Yeni yayın, kota artışı veya eski durum veritabanına dönüş yapılmaz. Mevcut budama koruması bu kayıtları korur. Instagram üzerinde eski içeriğin doğrudan gözlemiyle web arşivinin doğrulanması ayrı kanıtlardır.

Onarım mevcut 80 görsel/12 MiB sınırını yükseltmez. Yer gerekiyorsa yalnız süresi geçmiş veya yerini yeni sürüm almış taslaklara bağlı kullanılmayan önbellek satırları temizlenir. Aktif taslak/yayın görseli temizlenmez; yeterli yer yoksa onarım atlanır, normal durum yüklemesi kesilmez.

29 Ekim: budama bütçesi önce dondurulmuş yayın görsellerine ayrılır; yeni taslaklar yalnız kalan alana sığar. Eski zaman damgalı korunan satırların en sonda sayılıp toplam sınırı aşması iki regresyonla (adet/bayt) yeniden üretildi ve düzeltildi. Silinen taslaklar bütçeyi tüketmez; sınırlar artırılmadı.

## Ajans kaynakları (24 Aralık 2026)

Sahip'in sözleri: "İzin aldım dha dan sorun yok. Isparta ve Seferihisar için takip e al bunları", "Evet izin fotoğrafları da kullanmayı kapsıyor", "Diğerlerinden de izin aldım", "Tüm kaynaklardan fotoğraf iznimiz var".

- **DHA** (`dha`): mevcut `dha.com.tr/haberleri/seferihisar` okuyucusu aynen kalır; izin `access_permission` kaydında ve katalogda.
- **Sondakika.com** (`sondakika`): yalnız `https://www.sondakika.com/seferihisar/` okunur (Haberler.com ile aynı yayıncı grubu; ajans haberlerini ajans adıyla yayımlar). robots.txt okumaya izin verir.
- **MHA Haber Instagram** (`instagram-mhahaber`, Mahluklar Haber Ajansı): ulusal ve küresel gündem paylaşan hesap. Yalnız açıklamasında Seferihisar yerellik kanıtı olan gönderiler alınır; ilçe kuralı (yalnız Seferihisar) ayrıca uygulanır. `quiet_after_hours: 720`. Business Discovery ile okunabilirliği ilk bulut turunda görülecek.

**Fotoğraflar.** Yalnız her kaynağın kendi görsel sunucusu ve haber fotoğrafı yolu: `image.dha.com.tr/i/dha/…`, `foto.sondakika.com/(crop/…/)haber/…`, Instagram'da hesabın kendi tek görselli gönderisi. Kart açıklamasında "Fotoğraf: DHA", "Fotoğraf: Sondakika.com" veya "Fotoğraf: MHA Haber" satırı zorunludur (`PHOTO_CREDITS`); eklenemezse kart `photo_credit_missing` ile bekler. MHA'nın yazılı/logolu tasarım kartları `photo_check: photograph_only` ile yalnız metin denetimli fotoğraf kontrolünden geçebilir. Boyut, kimlik ve görsel inceleme adımları aynen geçerlidir; robots.txt aşılmaz; filigran/logo silinmez. Haberler.com'un mevcut fotoğraf kuralı bu değişiklikte değişmedi.

**Aynı haber tek gönderi.** Bir ajans haberi farklı başlıklarla birkaç siteden gelebilir. Bir kopyası yayımlandıysa diğerleri `duplicate_story` ile bekler (`same_story.same_report`): fotoğraf eşleştirmesindeki nadir kelime ölçütüne ek olarak bir metnin kelimelerinin en az %75'i ötekinde bulunmalıdır. 24 Aralık durumundaki 392 Seferihisar ve 930 Isparta haberinde bu eşikte farklı olay çifti çıkmadı (eşiği gevşetmek farklı olayları birleştiriyordu). Bu oran, yerel bir sitenin kendi cümleleriyle yazdığı haberi yakalamaz; onu aşağıdaki kural yakalar.

**Başka kaynağın kendi cümleleri (25 Aralık).** Kelime oranı, aynı olayı kendi cümleleriyle anlatan ikinci kaynağı göremez. `same_story.retold` her kelimeyi fabrikanın bütün haber geçmişinde ne kadar nadir geçtiğine göre tartar; isim, rakam ve yer adı ağır, gündelik kelime hafiftir. İki yol vardır: (1) iki metnin ağırlıklı benzerliği en az 0,50 ve aralarında en çok 48 saat; (2) kısa/kesik metinler için en çok 12 saat, ortak kelime ağırlığı en az %40 ve iki başlığın da öteki metinde karşılığı (en az %45, biri en az %60). Farklı kaynak şarttır. Şunlar ayrı kalır: bir günü kutlayan iki ayrı mesaj, farklı tarih veren iki uygulama, farklı büyüklükte iki deprem, bir etkinliğin duyurusu ile 48 saatten sonraki açılışı. 25 Aralık durumunda 72 saat içindeki bütün farklı kaynak çiftleri ölçüldü: Isparta'da 964 haberde 76, Seferihisar'da 405 haberde 43 yeni çift bulundu; başlıkların hepsi, şüpheli çiftlerin metinleri de okundu, iki ayrı olayı birleştiren çift görülmedi. 48 saat içinde farklı olayların en yakını 0,45'tir (korsan taşımacılıkta iki ayrı günün haberi); eşikle arası dardır. Kitap fuarının duyurusu ile açılışı 0,49'dur ve 55 saat arayla ayrı kalır. Bağ en çok bir ara kopya üzerinden ve en çok bir "kendi cümleleri" halkasıyla kurulur. Yayımlanmamış bir haber hiçbir kopyayı bekletmez.
## Tüm kaynaklarda fotoğraf izni (24 Aralık 2026)

Sahip'in sözleri: "Diğerlerinden de izin aldım", "Tüm kaynaklardan fotoğraf iznimiz var", "Tüm mevcut kaynaklar bugün ki ler dahil".

- `config/photo_permission.json` tek izin kaydıdır (Sahip, 2026-12-24) ve her kaynağın kredi adını tutar. Kayıtta adı olmayan bir kaynak kayıt adıyla anılır.
- Bir kaynağın fotoğrafı (kendi haberinden, kendi Instagram gönderisinden ya da aynı haberin başka kaynaktaki raporundan) kullanılan kartın açıklamasında "Fotoğraf: <kaynak>" satırı zorunludur (Haberler.com dahil); eklenemezse kart `photo_credit_missing` ile bekler. Satır kayıtlı fotoğraftan yazılır; yayıncı da aynı satırı basar.
- Fotoğraf yine yalnız o kaynağın kendi sayfasından ve incelenmiş görsel sunucusundan gelir. Yeni açılan: Ege Telgraf, Ege'de Son Söz ve İz Gazete'nin kendi `teimg.com` kiracıları.
- robots.txt ve 403 engelleri aşılmaz. Boyut (640 px), kimlik eşleşmesi, CLIP/OCR, ilçe ve aynı-haber kuralları değişmedi; filigran/logo silinmez; yapay zekâ sahneleri kapalı kalır.

## Kaynak onarımı (26 Aralık 2026)

Sahip'in isteği: "Evet kesin kalıcı kaynak hazırla Seferihisar için mutlaka! Varsa yeni kaynaklar araştır gerek instagram gerek farklı platformlarda". Kanıt: 26 Aralık 09:37 turunun durum kaydı (100 tur, 23–26 Aralık) ve aynı gün Türkiye bağlantısından okuyucu denemesi. Bulut sonucu ilk turda ayrıca görülmelidir.

- **Belediye haberleri** (`seferihisar-belediye`, `seferihisar-duyurular`): 11 Ekim'den beri tek kayıt oluşmamıştı. Seçici sayfadaki ilk `.inner` kutusunu (yalnız başlık) alıyordu; metin boş kalınca haber `insufficient_information` ile eleniyordu. Artık başlık ve galeri kutuları dışındaki gövde okunur. Kaynak sağlığı "ok" göründüğü için arıza fark edilmedi: **okunan > 0 iken aylarca kabul 0 ise metni kontrol edin.**
- **İlçe MEM** (`seferihisar-mem`): RSS yalnız başlık ve küçük resim verir. Haber sayfası okunur; tarih yalnız "Yayın :" etiketinden alınır, "Güncelleme :" kullanılmaz. Başlığında ilçe adı geçmeyen haberin de sayfası açılır (`follow_unnamed_entries`); yer, tarih ve metin kuralları sayfada aynen uygulanır.
- **İzmir Art** (`izmir-art`): site yenilendi, `eventsContent.json` 410 veriyor. Seferihisar ve Urla ilçe listeleri ile etkinlik sayfasının kendi verisi okunur; veri yalnız JSON olarak çözülür, çalıştırılmaz. Urla listesi yalnız Bademler Sanat Köyü istisnası içindir. Şablon değişirse sessiz boş sonuç değil, hata verir. Afiş `izmir.art/uploads/` klasöründen gelir. 26 Aralık'ta Seferihisar listesinde etkinlik yoktu.
- **"bölüm" ≠ "ölüm"**: hassas içerik filtresi "bölümü" içindeki "ölüm"e takılıyor, dere ıslahı ve barınak gibi haberleri insan incelemesine ayırıyordu. Yalnız "bölüm" ve "ölümsüz" hariç tutuldu; ölüm haberleri aynen bekler.
- **Yeni kaynaklar**: Oluşum Haber (Seferihisar merkezli gazete; site ve @olusumhaber) ve Gazete Yenigün'ün Seferihisar sayfası. Sahip'in 24 Aralık fotoğraf izni o günkü mevcut kaynakları kapsar; bu üç kaynak `photos_pending_permission` ile işaretlidir ve kendi fotoğrafları kullanılmaz. Haberleri, izni kayıtlı başka bir kaynağın aynı habere ait fotoğrafıyla çıkabilir. İzin gelirse: işareti kaldırın, `config/photo_permission.json` kredisini ve görsel sunucusunu (`IMAGE_ORIGINS`) ekleyin. @olusumhaber API ile okunabiliyor (ilk canlı tur).
- **Kapatılan ilçe dışı okuyucular** (Sahip, 14 Aralık: "Sadece Seferihisar"): Urla Belediyesi, Urla Kaymakamlığı, Urla Ada Haber, Urla Ot Bayramı, Barbaros Oyuk, Güzelbahçe Belediyesi, Menderes Belediyesi, Menderes Kaymakamlığı. Ayarları silinmedi.
- **Eklenmeyenler**: Son Mühür (çoğu soruşturma, İzmir geneli kesinti ve tekrar), Gerçek Seferihisar (robots.txt 503), Seferihisar Yeni Haber (sunucu giriş sayfası), Teos Marina ve Let's Go Sığacık (ticari tanıtım; reklam kuralı).
- **Hiç okunamayan okuyucular kapatıldı** (aynı gün, ikinci adım): Bubilet ve Bubilet Bademler (403), ESHOT (zaman aşımı; yerine @eshotgm), İzmir Tarım (robots.txt adı sayılmayan bütün okuyucuları yasaklıyor), @shisarbel (API okuyamıyor; belediyenin sitesi okunuyor). Ayarları silinmedi, nedenleri `disabled_reason` alanında.
- **Ara sıra okunamayanlar** (SeferihisarLife, SEHAYDER, Teos Kültür Sanat): bazı bulut adreslerine yanıt vermiyorlar. Artan bekleme bu kaynakları 8 tura kadar hiç denemeden bırakıyordu; `max_wait_runs: 1` ile en çok bir tur beklenir. Tur başına yine tek olağan istek yapılır, engel aşılmaz; bu yüzden başarısız turlar olmaya devam eder.
- **İlk canlı tur (3114, 26 Aralık 12:07)**: Belediye 12 haber okudu, 2'si kabul (11 Ekim'den beri ilk). İzmir Art 1 kayıt, kendi afişiyle hazır kart. İlçe MEM 10 kayıt. Oluşum Haber ve Gazete Yenigün **siteleri** bulut sunucusuna 403 verdi; aşılmaz. İki gazete resmî Instagram hesaplarından da izlenir (@olusumhaber, @gazeteyenigun.com.tr). Site okuyucuları açık bırakıldı, çünkü tek ölçüm var; 403 sürekli çıkarsa Bubilet gibi kapatın.
- **Fotoğraf izni (26 Aralık 2026)**: Sahip, "Oluşum Haber, Gazete Yenigün ve ESHOT'un fotoğraflarını kullanma iznin var mı?" sorusuna "Evet var" dedi. Yukarıdaki `photos_pending_permission` işaretleri kaldırıldı. Yalnız gazetenin kendi haber fotoğrafı (`images.olusumhaber.com/media/…`, `static.daktilo.com/sites/1475/uploads/…`) ve hesabın kendi tek görselli gönderisi kullanılır; "Fotoğraf: <kaynak>" satırı zorunludur. Oluşum Haber bazı fotoğrafların üzerine kendi manşetini basıyor; beş kaynakta da `photo_check: photograph_only` geçerlidir: üzerinde yazı olan görsel kullanılmaz, kart temiz fotoğraf bekler. İşaret, bundan sonra eklenecek izinsiz kaynaklar için kodda durur.

## Aynı haber iki kez ve siyasi içerik (26 Aralık 2026)

26 Aralık 18:40 ve 18:42'de SeferihisarLife'ın 517 konut haberi, sitesinden ve Instagram hesabından gelen iki ayrı kayıt olarak aynı fotoğrafla iki kez çıktı; ikisi de "Eğitim" etiketliydi. Sahip'e soruldu: "Aynı haberin ikinci kez paylaşılmasını durduran ve siyasi konuşmaları önce sana soran bir PR hazırlayayım mı?" Cevap: "Evet, hazırla".

- **Aynı fotoğraf:** Yayımlanmış bir haber kartındaki fotoğrafı (dosya özeti veya adresi) taşıyan başka haberin kartı `duplicate_story` ile durur (`publication_policy.same_photograph_claimed`). Taslaklar fotoğrafı paylaşabilir; ilki çıkınca öteki durur.
- **Aynı yayıncının sitesi ile Instagram'ı:** `same_story.SISTERS` çiftlerinde 12 saat içinde metnin ağırlıklı %55'i ve başlıklardan birinin %60'ı karşılanıyorsa tek haber sayılır. 26 Aralık durumundaki 41 çiftte beş yeni eşleşme çıktı: dördü aynı haber (biri 18 Aralık'ta da iki kez çıkmıştı), biri bir partinin bayram mesajı ile bayram haberi.
- **Siyasi içerik:** Cumhurbaşkanı, bakan, milletvekili, genel başkan veya parti geçen haber kendiliğinden yayımlanmaz (`political.py`, `political_review_required`). Kayıt silinmez, panelde `operations.political_review` listesinde başlığıyla görünür ve ofis Sahip'e sorar. Daha önce kendisi veya başka kaynaktaki kopyası paylaşılmış haber bir daha çıkamayacağı için bu listeye girmez (30 Aralık 2026). Onay `config/political-approvals.json` dosyasına haber adresi, Sahip'in sözü ve tarihle yazılır. Haber 48 saatte eskir. Belediye başkanının hizmet haberleri bu kurala girmez.
- **Etiket:** "Eğitim" etiketi için başlıkta eğitim konusu ya da metinde en az iki geçiş gerekir; kurum veya tören adındaki tek kelime yetmez. Kayıtlı kategori değişmez.
- **Geri gelen yoga dersi (27 Aralık):** Sahip'in istemediği haftalık Hatha Yoga dersi Biletinial'da "Canan Altan" adıyla 17 tarihle geri geldi ve kuyruğa 13 duyuru kartı düştü. Aynı mekân, günler ve ücret olduğu için aynı karara bağlandı; başka eğitmenlerin yoga dersleri kapatılmadı.

## Biletinial seans adresi (27 Aralık 2026)

27 Aralık'ta sırası gelen etkinlik kartı fotoğrafsız bekledi. Biletinial'ın `Event` kaydındaki `offers.url` artık `<etkinlik sayfası>/19066343` biçiminde; afiş okuyucusu bunu etkinlik sayfasıyla birebir karşılaştırdığı için afişi görmüyordu.

- **Eşleşme:** Yalnız Biletinial kaynaklarında, etkinliğin birebir sayfası + `/` + yalnız rakam aynı etkinliğin seansı sayılır (`source_photo_data.biletinial_session_offer`). Sorgu, parça, başka sunucu ve başka etkinlik yolu reddedilir. Ad, onaylı görsel sunucusu ve tek afiş şartı değişmedi.
- **Bekleme kaydı:** Eski okuyucunun Biletinial için yazdığı `no_image` beklemesi (6 saat) afişi düzeltmeden sonra da tutuyordu; bir kez yeniden okunur. Afişi gerçekten olmayan etkinlik `no_session_poster` ile yine 6 saat bekler.
- **Fotoğraf künyesi:** Afiş bağlanınca açıklamaya eklenen `Fotoğraf: Biletinial` satırı, biletli etkinlik kartını yayın anında `event_metadata_stale` ile durduruyordu. `quality.publication_copy_reason` artık haberlerdeki gibi yalnız bu satırı ayırıp karşılaştırır; başka her fark kartı yine durdurur, künye zorunluluğu sürer.
- **Açık kalan:** Biletinial seans satırının görünümü de değişti (`OCA 9 İzmir Cumartesi 2027 · 19:30 …`). `source_readers.shown_clock` eski satırı aradığı için şemadaki +3 saat kaymasını artık denetleyemiyor. 27 Aralık'ta BaşBaşa Band'in şema saati görünen saatle aynıydı (19:30).

## Dosya özeti şifre sayılmaz (28 Aralık 2026)

27 Aralık'ta 16:02-17:32 arasındaki dört araştırma "credential-like content" hatasıyla durdu; panel yenilenmedi, eczane hikâyesi hazırlanamadı. Paneldeki eczane görselinin SHA-256 özeti, içinde `eaa` geçtiğinde Meta anahtarı kalıbına uyuyordu. Görsel gün boyunca aynı kaldığı için o gün her çalışma düşer; oran görsel başına yaklaşık binde 3.

- `security.contains_secret` yalnız tek başına duran, küçük harfli, tam 64 karakterlik özeti kalıp aramasının dışında tutar. Daha kısa, daha uzun, büyük harfli veya başka harfe bitişik diziler eskisi gibi reddedilir.
- `token=`, `password:` gibi bir adla verilen değer ve ortamdaki gerçek anahtarla aynı olan değer, özet gibi görünse de reddedilir.

## Yayıncının kendi ihbar hattı (28 Aralık 2026)

Oluşum Haber, Instagram metinlerinin sonuna yedek hesabını, WhatsApp ihbar hattını ve web adresini ekliyor. İhbar hattı cep numarası olduğu için haberleri `personal_mobile_number` ile durdu; 26 ve 27 Aralık'ta iki yerel haber bu yüzden karta dönüşmedi.

- `text_quality.without_publisher_footer` yalnız `instagram-olusum-haber` kaynağında, yalnız metnin en sonundaki bu üç tam satırı ayırır. Satırlar karta ve açıklamaya da yazılmaz; saklanan kaynak metni değişmez.
- Haberin içindeki, başlığındaki veya imzadan sonraki başka her cep numarası ve diğer kaynakların bütün numaraları haberi eskisi gibi durdurur.

## Kayıt geçmişi her işte yeniden indirilmez (28 Aralık 2026)

`automation-state` dalı fabrikanın kayıt dosyasını her yazmada yeni bir kayıtla saklar. `state_git` bu dalı derinlik sınırı olmadan indirdiği için her iş bütün eski kopyaları alıyordu. 28 Aralık'ta Seferihisar'da 9.651 kayıt vardı: okuma 225-295 saniye sürdü, yazma işi 5 dakikalık sınıra takılıp iptal oldu. İptal olan araştırma yayın işini başlatmadığı için 08:30-09:30 yayın aralığı boş geçti. Isparta'da 7.362 kayıtla okuma 80-105 saniyeydi.

- `state_git.remote_head` artık yalnız son kaydı indirir (`--depth=1`); ölçümde 4,5 saniye. Uzaktaki geçmiş silinmez ve büyümeye devam eder.
- Eşzamanlı yazma koruması (`--force-with-lease`) ve kayıt denetimi değişmedi; `tests/test_state_download_size.py` ikisini gerçek bir Git deposuyla sınar.
