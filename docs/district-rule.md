# İçerik kuralı: kesinti ve tiyatro yalnız Seferihisar; tiyatro yalnız story; anket yok

22 Kasım 2026 sahip kararı: planlı elektrik kesintilerinden yalnız Seferihisar'a
ait olanlar paylaşılır. Urla, Güzelbahçe, Menderes/Özdere ve başka ilçe ya da
illerin kesintileri paylaşılmaz. Tiyatro yalnız Seferihisar'da sahneleniyorsa
paylaşılır; başka ilçe tiyatroları paylaşılmaz.

1 Aralık 2026 sahip kararı: "Anketleri ve tiyatroları gönderi olarak paylaşma."
Anketler hiç paylaşılmaz.

2 Aralık 2026 sahip kararı: "Tiyatro içerikleri de gönderi olarak
yayınlanmasın. Sadece story olarak yayınlansın." Seferihisar tiyatrosu yalnız
story olarak gider; akış gönderisi olmaz, haftalık/aylık takvim ve hafta sonu
seçkilerine girmez. 1–2 Aralık arasındaki "hiç tiyatro yok" kuralının
(`theatre_excluded`) yerini alır.

Konser, festival, yol ve hava gibi diğer yakın çevre içerikleri eski
`domain.local` kuralıyla devam eder.

Kural `seferihisar/district.py` içindedir ve yalnız standart kütüphaneyi kullanır.

## Elektrik kesintisi

- GDZ kaydında ilçe alanı belirleyicidir: konum `Seferihisar · ...` ile başlamıyorsa
  kayıt `outage_outside_district` ile tutulur. Mahalle adı ilçe kanıtı değildir
  (GDZ'de Güzelbahçe'nin de bir Payamlı mahallesi vardır).
- Serbest metinli kesinti duyurusunda (Instagram, haber) başka ilçe adı geçen
  satırlar çıkarılır, Seferihisar satırları kalır. Başlık ya da tek bir satır
  Seferihisar ile başka ilçeyi birlikte anıyorsa metin güvenle bölünemez:
  `outage_mixed_districts`. Hiç Seferihisar satırı yoksa: `outage_outside_district`.
- Seferihisar kanıtı: Seferihisar, Sığacık, Ürkmez, Doğanbey, Teos, Gödence,
  Ulamış, Bengiler, Kavakdere, Orhanlı, Mersin Alanı, Çolak İbrahim Bey. Başka
  yerlerde de bulunan mahalle adları (Atatürk, Cumhuriyet, Tepecik, Turgut,
  Düzce, Payamlı, Beyler…) tek başına kanıt sayılmaz. "Adnan Menderes Cad." gibi
  cadde/sokak adları ilçe sayılmaz.

## Tiyatro

- Tiyatro sayılan: tiyatro kategorisindeki her kayıt, Biletinial'ın `/tiyatro/`
  bölümündeki her sahne gösterisi (çocuk oyunu, interaktif oyun, stand-up) ve
  metninde tiyatro/müzikal/çocuk oyunu/sahne oyunu geçen etkinlikler.
- Adında "tiyatro" geçen bir mekân oyun değildir: Teos Antik Tiyatrosu'ndaki
  konser, Ürkmez Tiyatro Salonu'ndaki festival, açık hava/amfi tiyatrodaki
  etkinlik ve kategorisi yalnız mekân adından "tiyatro" olmuş ören yeri gezisi
  normal içerik olarak (akış + story) devam eder.
- Yer: etkinlikte mekân belirleyicidir, oyunun tanıtım metnindeki ilçe adı
  değil. Başka ilçe/il: `theatre_outside_district`; yeri belirsiz:
  `theatre_location_unconfirmed`. Haberde Seferihisar başlığı belirleyicidir.
- Seferihisar tiyatrosunun duyuru, 3 gün kala ve aynı gün kartları
  `formats: ["story"]` ile kuyruğa girer (`publication_policy.story_only`).
  Elektrik kesintisi story'leri gibi akış gönderisi olmadan, 08:30–21:00
  arasında `publish_outage_story` ile yayınlanır ve Facebook story'sine aynalanır.
  Duyuru story'si akış duyurusu gibi saatini (15:00) bekler; bir oyun için günde
  en çok bir duyuru/hatırlatma story'si çıkar.
- Akış gönderisine (kart veya seçki) giremeyen tiyatro `feed_reason` içinde
  `theatre_story_only` ile tutulur.

## 25 Aralık 2026: firma tanıtımı haber kartı olmaz (`firm_promotion`)

Sahip 7 Aralık'ta "Reklam içerikleri olmasın" dedi. Yerel siteler firma
tanıtımını normal haber gibi verebiliyor. `seferihisar/promotion.py`
bir haberi yalnız birkaç işaret bir araya gelince tutar:

- **Satıcı:** haberin öznesi tek bir işletmedir (sahibi konuşur, "… alanında
  faaliyet gösteren …" diye tanıtılır, başlık onun adıyladır, müşterilerinden söz edilir).
- **Satış:** teklif (kampanya, indirim, özel fiyat, hediye, sipariş), satın alma yolu
  (hesap, telefon, teslimat, rezervasyon, mağazaya davet) ve ürünü övme. Üçünden
  ikisi; ya da adı belli satıcıda birinin üst üste tekrarı; ya da firmanın kendi
  adıyla duyurduğu kampanya.
- **Kamu konusu yok:** resmî kurum, polis, denetim, mahkeme, kaza, oda/dernek, esnaf
  sorunu, piyasa fiyatı, talep, istihdam veya yardım geçen metin haber sayılır.

Tek kelime ("kampanya", "müşteri", "faaliyet gösteren") hiçbir haberi tutmaz. Tutulan
kart `blocked_source` olur, sebep `withheld` tablosuna yazılır, kayıt silinmez ve sıradaki
haber yayınlanır. 25 Aralık durumundaki 405 Seferihisar haberinin
hiçbiri bu kurala takılmaz; kural Isparta'daki 26 tanıtım üzerinde ölçüldü.

**Bilinen sınırlar.** Metninde "esnaf" veya bir kurum adı geçen tanıtım tutulmaz. Yalnız
şube açılışını duyuran, fiyat veya övgü içermeyen haber tutulmaz. "Turşu Suyuna Talep
Arttı" haberi tek firmayı anlatsa da talep haberi olduğu için tutulmaz.

## Anket (`survey_excluded`)

- Başlığında veya metninde anket/ankete katılım, kamuoyu araştırması ya da
  memnuniyet araştırması geçen her haber ve etkinlik tutulur.

## Kuyruk

Her çalışmada `schedule.prepare` hazır ve tutulmuş kartları yeniden değerlendirir.
Kural dışı kartlar `blocked_source` olur ve sebep kodu `withheld` tablosuna
yazılır; sonraki çalışmalar onları serbest bırakmaz. 2 Aralık öncesinde akış
kartı olarak kuyruğa girmiş Seferihisar tiyatro kartı bir çalışma boyunca
`theatre_story_only` ile bekler, aynı çalışmada story-only karta dönüştürülür ve
sonraki denetimde yeniden hazır olur. `post_reason` aynı denetimi yayın anında,
Facebook aynası `current_post` içinde tekrarlar. Durum dosyasına elle yazılmaz.
`theatre_excluded` kodu 1–2 Aralık çalışma kayıtlarında geçerli durum olarak kalır.
