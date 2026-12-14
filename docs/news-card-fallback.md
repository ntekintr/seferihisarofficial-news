# Fotoğrafsız haber kartı yedeği — 13 Aralık 2026

13 Aralık sağlık taramasında yayın pencerelerinin çoğu `awaiting_content_visual`
ile boş geçiyordu (Instagram gönderisi: 7 Ara 5, 8 Ara 4, 9 Ara 2, 10 Ara 1,
11 Ara 4, 12 Ara 0). Kaynağında fotoğraf olmayan haberler süresi dolup düşüyordu;
26 Kasım'dan beri serbest yapay zekâ sahnesi kapalı (`ARTICLE_SCENES_ENABLED = False`).
Sahip 13 Aralık'ta kurallara uygun bir son çare istedi ("Tamam hazırlat").

## Sıra

1. Haberin kendi doğrulanmış fotoğrafı/afişi (değişmedi).
2. Gözden geçirilmiş konu listesindeki genel sahne (değişmedi).
3. **Yeni:** iki saat sonra hâlâ resim bağlanmamışsa, markalı, fotoğrafsız
   **haber kartı** (`visual_policy.news_card`).

Haber kartı yeni bir tasarım değildir: görsel bağlanmayan her taslak için zaten
çizilen `editorial-cream-v3` bilgi kartıdır (logo, lacivert başlık bandı, krem zemin,
kategori etiketi, başlık, kısa özet, "Detaylar açıklamada."). Kartta hiç resim alanı
yoktur; fotoğraf izlenimi veremez. Yapay zekâ sahnesi açılmadı.

## Koşullar

- Gönderi türü `news`; ya da kamu hizmeti duyurusu olan `announcement` /
  `cancellation` (kategori: kesinti, kamu duyurusu, ulaşım, sağlık, hava, belediye).
  Biletli/ticari etkinlik duyurusu kendi afişini bekler; böylece yazı kartı bir
  gösterinin reklamına dönüşmez. Hatırlatmalar ve takvimler resim beklemeye devam eder.
- Haber kartında özet tam cümleyle bitmeli (`.`, `!`, `?`, `…`). Kaynak akışından
  kelime ortasında kesilmiş özet (13 Aralık örneği: "…makamında ağırland") kartla
  çıkmaz, bekler; kartta metin tek öğe olduğundan kesik kelime kaliteyi düşürür.
- Karta hiçbir resim bağlı olmamalı. Bağlı ama denetimi tamamlanmamış resim kartla
  değiştirilmez (bekler).
- `visual_review` geçerli olmalı: kartın başlık/açıklama/slayt/revizyon özeti
  (`content`) ve Pages'e çıkan gerçek JPEG parmak izleri (`assets`) kayıtlı.
  Yayından önce `visual_gate.deployed` canlı manifest ve JPEG özetlerini yine GET
  ile karşılaştırır. Metin/yazı kontrolü (`publication_copy_reason`,
  `TextRenderError`) aynen çalışır.
- Taslağın kuyruğa girmesinden (`created_at`) bu yana en az `NEWS_CARD_AFTER`
  (2 saat) geçmiş olmalı.

## Neden iki saat

Araştırma 15 dakikada bir çalışır ve turda en fazla iki gerçek görsel dosyası
indirir; ağ hatasından sonra aynı görsel bir saat bekler. İki saat, dört veya daha
fazla fotoğraf arama turu ve bir ağ yeniden denemesi demektir. Güncel haber
penceresi 8 saat (`IMMEDIATE_FIRST_SEEN`), haber süresi 48 saattir; kart çıktığında
haber hâlâ günceldir. Daha kısa süre (ör. 30 dk) fotoğraf aramasına tek tur bırakır,
daha uzun süre (ör. 6 saat) gündüz haberini akşama iter.

## Gerçek fotoğraf önceliği

Her araştırma turu kart çizilmeden önce fotoğrafı yeniden arar; fotoğraf araması
için sıralama `content_image` ile yapılır, kart yayımlanabilir olsa bile resimsiz
taslak öndedir. Fotoğraf bağlanırsa içerik özeti değişir, yeni `visual_review`
resmi kapsar ve kart yerine fotoğraflı kapak gider. Yayımlanmış, işlemde veya
belirsiz kayıtlar değişmez.

## Kart düzeni (`editorial-cream-v4`)

İlk örneklerde fotoğrafsız kartın alt yarısı boş kalıyordu. Isparta'nın metin kartı
(PR #81) örnek alınarak yeni sürümde:

- etiket, başlık ve özet bloğu üst bant ile alt çizgi arasında dikeyde ortalanır;
  blok çizildikten sonra piksel olarak kaydırılır, satır kırılımı ve alan
  denetimleri değişmez;
- özet, tamamı sığıyorsa 40 px'e kadar büyür (40→30); uzun özet 30 px ve üç
  noktayla kalır. Etkinlik ve kesinti bilgileri (tarih, yer, ücret) 30 px kalır;
- etiket yazısının büyük harf yüksekliği hapın içinde ortalanır (İ noktası ve
  Ç/Ş çengeli ölçüye girmez);
- satırlar yazı tipinin üst çizgisine (`la`) göre dizilir; İ, Ü, Ç ile başlayan
  satır komşularından yukarıda durmaz.

Fotoğraflı kartlar v4'te v3 ile bayt bayt aynıdır. Yayımlanmış veya talep edilmiş
v3 ve önceki kartlar eski düzenlerini korur (`card_layout.centered_text`).

## Değişmeyenler

Kaynak/tarih/yerellik, ilçe kuralı (kesinti ve tiyatro yalnız Seferihisar, tiyatro
yalnız story, anket yok), hassas konu ve tekrar kontrolleri, 45 dakika aralığı,
talep (claim) kaydı ve belirsiz teslimi yeniden göndermeme kuralları aynen geçerlidir.
Kart reklam/tanıtım üretmez; metin kaynağın doğrulanmış metnidir.

Testler: `tests/test_news_card_fallback.py`, `tests/test_centered_text_card.py`.
