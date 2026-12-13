# Kuyruk hijyeni, haber yer kuralı ve kurulum tekrarı — 13 Aralık 2026

Kaynak: 13 Aralık sağlık taraması ve `automation-state/platform.sqlite` (13 Ara 09:36).

## Süresi geçen kartlar kod yoluyla `expired` olur

`schedule.prepare` süresi geçen kartı `publication_reason` ile buluyordu; bu fonksiyon
ilk bulduğu sebebi döndürdüğü için editoryal veya sahip kuralıyla tutulan kart hiçbir
zaman "süresi doldu" sebebine ulaşmıyordu. 13 Aralık'ta 14–15 Ekim'den kalma dört
kart hâlâ `blocked_source` idi. `timeliness.deadline_passed` yalnız saate bakar:
48 saatten eski haber, `valid_until` geçmiş hizmet duyurusu, bitmiş etkinlik. Bunlardan
biri doğruysa hazır ya da tutulmuş kart `expired` olur. Yayımlanmış, işlemde ve belirsiz
kayıtlara dokunulmaz; SQL ile elle silme yapılmaz.

**"Planlı elektrik kesintisi" kayıtları bayat değil.** Kuyruktaki 7 kayıt (4 üst kart +
3 story) 14 ve 15 Aralık'taki kesintileri duyurur. Kesinti yalnız story'dir; story bugün
ve yarınki kesinti için çıkar, üst kart kesinti bitene kadar `prepared` kalır ve sonra
`expired_event` ile düşer (31 Ekim kuralı). Bu davranış değiştirilmedi.

## Haber için yer kuralı (`news_outside_district`)

13 Aralık'ta Habertürk'ün "Tekirdağ'da Roman çocuk ve gençlere yönelik gölge
mentörlük programı" haberi kuyruğa girdi: haberdeki bir kişinin soyadı Özdere
(Menderes'te bir yer) olduğu için `domain.local` yakın çevre kuralını geçti.

Yeni kural yalnız haberlere uygulanır: metinde Seferihisar kanıtı (ilçe kuralındaki
mahalle listesi veya `domain.PLACES`, ör. Akarca) yoksa ve başka bir il (Tekirdağ,
İstanbul, Manisa…) geçiyorsa haber tutulur. Seferihisar geçen haber ile Urla,
Güzelbahçe gibi yakın İzmir haberleri eski kuralla devam eder. Cadde/sokak adları
("Adnan Menderes Cad.") il sayılmaz. MGM hava uyarıları ve AFAD kayıtları birden çok
il saydığı için kapsam dışıdır. Kesinti, tiyatro ve anket kuralları ve kodları
değişmedi; yeni kontrol onlardan sonra çalışır.

Kuyruktaki kart bir sonraki turda `blocked_source` olur, sebep `withheld` tablosuna
yazılır. Gerçek veride (13 Ara) yeni kural Tekirdağ haberinin yanında Ekim–Aralık
arasından 4 kaydı daha tutardı: Techstars İstanbul/Urla girişim etkinliği, İzmir girişimcilik
yarışı, Marmarisli sporcu, MICHELIN Türkiye seçkisi (4 Aralık'ta yayımlanmıştı).
Hiçbiri Seferihisar haberi değildir.

## Kurulum adımlarında tek tekrar

12 Aralık 10:17Z araştırma turu "Install local illustration lettering check" adımında
apt çıkış kodu 100 ile düştü (run 48962292756); sonraki tur başarılıydı. Araştırma
işinde `apt-get` 30 saniye sonra, `pip install -e .` adımları (araştırma, Instagram
kaynakları, geri bildirim ve yayın işi) 20 saniye sonra bir kez daha denenir. Bu adımlar
yalnız paket kurar; durum geri yükleme, talep (claim) kaydı ve Meta isteğinden
öncedir. Yayın komutu iş akışında tekrarlanmaz; belirsiz teslim asla yeniden
gönderilmez. CI'daki iki tesseract kurulumu da (13 Aralık'ta `visual-runtime` aynı
çıkış kodu 100 ile düştü) 30 saniye sonra bir kez daha denenir. Durum okuma (`state_git restore`) kendi 3/10/30 sn tekrarını zaten yapar.

Testler: `tests/test_queue_hygiene.py`.
