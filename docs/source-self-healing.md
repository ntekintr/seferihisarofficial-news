# Kaynak kendini onarma ve okuyucu kararları — 13 Aralık 2026

Kaynak: 13 Aralık sağlık taraması, `automation-state/platform.sqlite` içindeki son
100 araştırma turu (10 Ara 11:23 – 13 Ara 09:36) ve aynı gün Türkiye bağlantısından
yapılan tek GET kontrolleri.

## Artan bekleme (`source_backoff.py`)

- Yalnız ağ hataları (`source_timeout`, `source_connection_failed`,
  `source_dns_failed`) sayılır. 403, robots reddi ve ayrıştırma hatası hemen yanıt
  verdiği için kendi koduyla kalır.
- Art arda 3 başarısız denemeden sonra okuyucu 2 tur, sonra 4 tur, en çok 8 tur
  (gözlenen 30–45 dakikalık tur aralığıyla yaklaşık 4–6 saat) bekletilir. İlk
  başarılı okuma sayacı sıfırlar.
- Bekletilen tur çalışma kaydına `source_deferred` olarak yazılır; `source_health`
  son gerçek kontrolü korur. Bu kaynağın kayıtları o turda güncel sayılmaz (eski
  davranışla aynı).
- Zaman bütçesi: toplama 9 dakikayı geçtiyse son turda hata vermiş okuyucular o
  turda atlanır; sağlıklı okuyucular okunmaya devam eder. 100 turda toplama 318–453
  saniye sürdü; iş sınırı 20 dakikadır.
- Yeni durum tablosu yok; geçmiş yalnız sınırlı `runs` tablosundan okunur. Modül
  standart kütüphane kullanır.

Engel aşılmaz: başka adres, vekil sunucu, başlık veya istemci denenmez. Tur içi
tekrar aynı bulut adresinden gittiği için bulut engelini çözmez.

## Panel uyarısı (`unreadable_sources`)

Saklanan turlar en az 2 gün geriye gidiyor ve bu sürenin her turunda okuyucu hata
(veya bekletme) kaydettiyse `data.json` içinde `unreadable_sources` satırı oluşur;
sistem durumu sayfası "Uzun süredir okunamayan kaynaklar" tablosunu gösterir.
Satır bilinen bulut engelini (`cloud_blocked`), onaylanmış bilinen sorunu
(`quiet_acknowledged`) ve tamamlayıcı okuyucuları (`alternative_sources`) belirtir.

## Okuyucu kararları

| Kaynak | Gözlem | Karar |
|---|---|---|
| teosfest | 99/100 `source_parse_failed`. `teosfest.com/tr/feed/` ve `/feed/` 114 baytlık HTML döndürüyor, sayfa JavaScript ile `/lander` adresine gidiyor; site haritasında yalnız `/lander` var. Alan adı park edilmiş. | Okuyucu kapatıldı (`enabled: false`, `disabled_reason`), katalogda `retired`. Park alan adı okunmaz. Festivalin yeni resmî adresi doğrulanınca yeniden bağlanabilir. |
| eshot | 100/100 zaman aşımı. Aynı sayfa Türkiye bağlantısından 0,2 sn'de 200. | **Bulut IP engeli.** `cloud_blocked` notu, artan bekleme. Engel aşılmaz. |
| izmir-tarim | 100/100 zaman aşımı. Aynı sayfa Türkiye bağlantısından 1 sn'de 200; robots izin veriyor. | **Bulut IP engeli.** `cloud_blocked` notu, artan bekleme. |
| seferihisar-life, urla-ada-haber, barbaros-oyuk, teos-kultur-sanat, sehayder | Beşi de son 100 turun **aynı 46 turunda** birlikte düştü (diğer turlarda hatasız); Türkiye bağlantısından hepsi hızlı 200. urla-ada-haber'in mevcut tur içi tekrarı da sonucu değiştirmedi. | **Kısmi bulut IP engeli** (bazı GitHub koşucu adresleri yanıtsız). Okuyucularda kod hatası yok. `cloud_blocked` notu, artan bekleme. |
| instagram-seferihisar-belediye | 99/100 `instagram_source_unavailable`. Belediyenin sitesi hâlâ `instagram.com/shisarbel` adresini gösteriyor. Business Discovery hedef hesabı okuyamıyor (hesap türü/erişim). | Yeni izin veya anahtar istenmez. `alternative_sources`: `seferihisar-belediye` (web haberleri) ve `seferihisar-duyurular`; ikisi de 100 turda hatasız. Bilinen sorun olarak `quiet_acknowledged`. |
| menderes-belediye | 12/100 `source_parse_failed`, dağınık. | Değişiklik yok: geçici; okuyucunun mevcut tek tekrar hakkı var. |
| bubilet, bubilet-bademler, biletino | 403. | Dokunulmadı. Engel aşılmaz. |

Resmî RSS/site haritasına otomatik geçiş: bozuk kaynakların hepsinde alternatif
adresler aynı (engelli ya da park edilmiş) sunucuda olduğu için bu PR'da ayrı bir
"yedek adres" mekanizması eklenmedi; işe yarayacak bir hedef yok. Belediye
Instagram'ı için tamamlayıcı web okuyucuları zaten çalışıyor.

Testler: `tests/test_source_backoff.py`, `site/app.test.mjs`.
