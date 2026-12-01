# İçerik kuralı: kesinti yalnız Seferihisar; tiyatro ve anket yok

22 Kasım 2026 sahip kararı: planlı elektrik kesintilerinden yalnız Seferihisar'a
ait olanlar paylaşılır. Urla, Güzelbahçe, Menderes/Özdere ve başka ilçe ya da
illerin kesintileri paylaşılmaz.

1 Aralık 2026 sahip kararı: "Anketleri ve tiyatroları gönderi olarak paylaşma."
Tiyatrolar (Seferihisar'da sahnelenenler dahil) ve anketler hiç paylaşılmaz. Bu,
22 Kasım'daki "tiyatro yalnız Seferihisar'daysa" kuralının yerini alır.
Etkinlik story'si yalnız akış kartının ardından gittiğinden akış kartı olmayan
içeriğin story'si de olmaz.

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

## Tiyatro (`theatre_excluded`)

- Tiyatro kategorisindeki her kayıt, Biletinial'ın `/tiyatro/` bölümündeki her
  sahne gösterisi (çocuk oyunu, interaktif oyun, stand-up) ve metninde
  tiyatro/müzikal/çocuk oyunu/sahne oyunu geçen etkinlikler tutulur.
- Adında "tiyatro" geçen bir mekân oyun değildir: Teos Antik Tiyatrosu'ndaki
  konser, Ürkmez Tiyatro Salonu'ndaki festival, açık hava/amfi tiyatrodaki
  etkinlik ve kategorisi yalnız mekân adından "tiyatro" olmuş ören yeri gezisi
  yayına devam eder.

## Anket (`survey_excluded`)

- Başlığında veya metninde anket/ankete katılım, kamuoyu araştırması ya da
  memnuniyet araştırması geçen her haber ve etkinlik tutulur.

## Kuyruk

Her çalışmada `schedule.prepare` hazır ve tutulmuş kartları yeniden değerlendirir.
Kural öncesinde kuyruğa girmiş kartlar `blocked_source` olur ve sebep kodu
`withheld` tablosuna yazılır; sonraki çalışmalar onları serbest bırakmaz.
`post_reason` aynı denetimi yayın anında, Facebook aynası `current_post` içinde
tekrarlar. Haftalık/aylık takvim ve hafta sonu seçkileri bu kayıtları hiç
seçmez. Durum dosyasına elle yazılmaz. Eski `theatre_outside_district` ve
`theatre_location_unconfirmed` kodları geçmiş çalışma kayıtlarında geçerli
durum olarak kalır.
