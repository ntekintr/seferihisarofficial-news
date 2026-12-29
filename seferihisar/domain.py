from __future__ import annotations

import hashlib
import re
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Istanbul")
PLACES = ("seferihisar", "sığacık", "sigacik", "ürkmez", "urkmez", "doğanbey", "doganbey", "akarca", "ulamış", "ulamis", "orhanlı", "orhanli")
NEARBY_PLACES = ("güzelbahçe", "guzelbahce", "urla", "yelki", "özdere", "ozdere")
NEARBY_TOPICS = ("konser", "festival", "şenlik", "senlik", "tiyatro", "sinema", "sergi", "etkinlik", "atölye", "dans", "söyleşi", "kitap tanıtım", "turnuva", "koşu", "ulaşım", "ulasim", "eshot", "yol çalış", "yol calis", "yol kap", "kesinti", "fırtına", "firtina", "sağanak", "saganak", "sel uyar", "deprem", "yangın", "yangin", "tahliye", "kamu duyuru", "sağlık uyar", "saglik uyar", "hastane aç", "hastane kap", "acil sağlık hizmet", "acil saglik hizmet", "aile sağlığı merkez", "aile sagligi merkez")
CATEGORIES = {
    "news": "Yerel Haberler", "municipality": "Belediye", "concert": "Konserler",
    "festival": "Festivaller", "theatre": "Tiyatro", "cinema": "Sinema",
    "culture": "Kültür & Sanat", "event": "Etkinlikler", "family": "Aile & Çocuk",
    "sport": "Spor", "market": "Pazar & Fuar", "food": "Gastronomi",
    "tourism": "Turizm", "transport": "Ulaşım", "outage": "Kesintiler",
    "weather": "Hava Durumu", "education": "Eğitim", "health": "Sağlık",
    "public": "Kamu Duyuruları",
}
TERMS = {
    "concert": ("konser", "canlı müzik"), "festival": ("festival",),
    "theatre": ("tiyatro",), "cinema": ("sinema", "film göster"),
    "family": ("çocuk", "aile"), "sport": ("turnuva", "spor", "koşu"),
    "market": ("pazar", "fuar", "kermes"), "food": ("gastronomi", "mandalina", "zeytin"),
    "culture": ("sergi", "sanat", "atölye", "söyleşi", "dans", "kitap tanıtım"), "transport": ("eshot", "trafik", "yol çalış", "yol yenilen", "yol yenile", "yol bakım"),
    "outage": ("kesinti", "elektrik", "su kes"), "weather": ("meteoroloji", "fırtına", "yağış"),
    "education": ("kurs", "seminer", "eğitim"), "health": ("sağlık",),
    "tourism": ("turizm", "gezi"), "municipality": ("belediye",),
    "public": ("kaymakam", "afad"), "event": ("etkinlik", "şenlik"),
}
# 26 Dec 2026: "ölüm" also matched inside "bölümü" (a stream section, 24 shelter
# sections), so ordinary municipal news waited for a human. Only "bölüm" and
# "ölümsüz" (immortal) are left out; every word about a death still matches.
SENSITIVE = re.compile(r"cinayet|(?<!b)ölüm(?!süz)|(?<!b)öldü|vefat|intihar|yaral[ıa]|suç|tutuk|gözaltı|tecavüz|istismar|yolsuz|rüşvet|dolandır|iddia(?!lı)|siyasi|seçim|partisi|mahkeme|şüpheli|itham|skandal|istifa(?!de)|kaçak|hırsız|ifşa|saldırı|göçmen|yakalan|uyuşturucu"
                       # 24 Nov 2026, local press feeds: alliance tours, audit
                       # findings, threats, lawsuits and objections are political
                       # or legal stories for a human, not automatic local news.
                       r"|ittifak|sayıştay|tehdi[dt]|\bdava|itiraz|protesto|muhalefet|\b(?:chp|akp|mhp)\b|\b(?:ak|iyi|dem) parti", re.I)

# 29 Dec 2026 review of both cities' real pages: words that carry a sensitive
# word without its meaning. "Hücre ölümü" is laboratory prose, "kuruyemiş seçimi"
# a choice at a shop, and "siyasi parti temsilcileri" a ceremony's guest list that
# had held all seven stories of Seferihisar's district governorate. Only these
# phrases, only in the text; a headline is always read whole.
HARMLESS = re.compile(
    r"\bhücre\s+ölüm\w*"
    r"|\b(?:ürün|meslek|alan|bölüm|tercih|kuruyemiş|g[ıi]da|malzeme|hediye|renk|tohum|fidan|kitap|okul|üniversite|kura"
    r"|k[ıi]yafet|doğru|yanl[ıi]ş)\s+seçim\w*|\bseçim\s+(?:işlem|yöntem|kriter|kuras)\w*", re.I)
# A play's plot or a singer's biography is fiction or history, not local news:
# "Suç ve Ceza" and "Romeo & Juliet" waited for a human as crime stories.
SHOW_CATEGORIES = ("theatre", "concert", "cinema")
TICKET_SELLERS = ("biletinial.com", "www.bubilet.com.tr", "etkinlik.io", "biletino.com", "www.biletix.com")


# One line of every official ceremony's guest list. It is dropped only from the
# text, and only where the text shows a ceremony's own guests or rites.
GUEST_LIST = re.compile(r"siyasi\s+part(?:i|iler)(?:nin|in)?\s+(?:[\w’'-]+\s+){0,3}?(?:temsilci|yönetici|başkan|mensup|üye)(?:ler|lar)\w*", re.I)
CEREMONY = re.compile(r"kaymakam|garnizon|daire\s+(?:amir|müdür)|muhtar|çelenk|şehit\s+aile", re.I)


def without_guest_list(text: str) -> str:
    return GUEST_LIST.sub(" ", text) if CEREMONY.search(text) else text


def ticketed_show(item: dict) -> bool:
    return (item.get("kind") == "event" and item.get("category") in SHOW_CATEGORIES
            and urlsplit(str(item.get("url") or "")).hostname in TICKET_SELLERS)


def sensitive(item: dict) -> bool:
    if ticketed_show(item):
        return False
    return bool(SENSITIVE.search(str(item.get("title") or "") + " " + HARMLESS.sub(" ", without_guest_list(str(item.get("description") or "")))))


def now() -> datetime:
    return datetime.now(TZ)


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.replace(tzinfo=TZ) if dt.tzinfo is None else dt.astimezone(TZ)
    except (ValueError, TypeError, AttributeError):
        return None


def canonical(url: str) -> str:
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith("utm_") and k not in ("fbclid", "gclid")]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", urlencode(sorted(query)), ""))


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def normalized(value: str) -> str:
    return re.sub(r"\W+", " ", value.casefold().replace("\u0307", "").replace("ı", "i")).strip()


def local(text: str) -> bool:
    value = normalized(text)
    def mentions(places):
        return any(re.search(r"\b" + re.escape(normalized(place)) + r"\b", value) for place in places)
    return mentions(PLACES) or (mentions(NEARBY_PLACES) and any(normalized(word) in value for word in NEARBY_TOPICS))


def category(text: str) -> str:
    text = text.casefold()
    return next((key for key, words in TERMS.items() if any(w in text for w in words)), "news")
