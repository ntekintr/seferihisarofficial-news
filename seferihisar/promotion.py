"""One firm's own promotion told as news (Sahip, 7 Dec 2026: "Reklam içerikleri olmasın").

A publisher's own advertorial label is checked where a reader can see one, but
local papers also print a firm's promotion as an ordinary story: a jeweller's
campaign, a builder's housing project, one cook's order line. No single word
shows it; "kampanya", "indirim", "müşteri" and "faaliyet gösteren" all occur in
real news. A story is held only when several signs meet:

- SELLER: one business is the subject (its owner or its customers are spoken
  of, it is introduced by its trade, or the headline is in its name);
- the selling itself: an OFFER (campaign, price, gift, order), a way to BUY
  (address, account, delivery, booking), its product RANGE and PRAISE in the
  paper's own voice. Two of the four, or one of them said over and over under a named seller, or
  a campaign announced in the firm's own headline;
- and no PUBLIC matter: an official body, police, an inspection, a court, an
  accident, a chamber or union, market prices, wages or demand make it news,
  whoever is named in it.

A held story stays on record with its reason and the next one goes out.
Standard library only: the state writer may import this module.
"""
from __future__ import annotations

import re

from .domain import normalized

REASON = 'firm_promotion'

# Every pattern reads `normalized` text: "ı" is "i" and punctuation is a space.
TRADE = (r'(?:kuyumcu(?:luk)?|inşaat|restoran|market|mağaza(?:si)?|butik|kafe|cafe|firin|pastane|kasap|gida'
         r'|baklavalari|turşuculuk|çanta|mobilya|kuaför|optik|emlak|cam pen|beko|arçelik|vestel|servisi|baliki?'
         r'|balikçilik|et|usta|giyim|lokanta(?:si)?|kebap|döner|pide|beauty)')
# NAMED: the firm itself speaks or is introduced. The rest only hint at a firm.
NAMED = tuple(map(re.compile, (
    r'\b(?:işletme|firma|mağaza|dükkan|restoran|marka)(?:nin)? (?:sahibi|sahipleri|kurucusu)\b|\byönettiği işletme\w*',
    r'\bişletmeci(?:si|liğini|lerinden)?\b',
    r'\bşubesini (?:aç|hizmete aç)\w*',
    r'\b(?:alaninda|sektöründe) (?:faaliyet gösteren|hizmet veren)\b')))
SELLER = tuple(map(re.compile, (
    r'\bhizmet (?:veren|sunan)\b', r'\bmarkasi(?:yla|ni|nin)?\b', r'\b(?:işletme|firma)\b',
    r'\bmüşteri(?:leri\w*|lere|sini)?\b')))
TRADE_HEADLINE = re.compile(r'\b' + TRADE + r' (?:dan|den|tan|ten|da|de|ta|te|nin|in|un|ün)\b')
# "X'den ... kampanya": the city's own name before the suffix is not a firm.
SALE_HEADLINE = re.compile(r'^(?!(?:isparta|seferihisar|izmir|türkiye) (?:dan|den|tan|ten)\b)(?:\w+ ){1,6}(?:dan|den|tan|ten) '
                           r'.*\b(?:kampanya|indirim|firsat|hediye)\w*')
OFFER = tuple(map(re.compile, (
    r'\bkampanya\w*', r'\bindirim\w*', r'\bfirsat (?:şöleni|sunuyor)\b|\bfirsatlar sunuyor\b|\bkaçirilmayacak\b',
    r'\b(?:özel|uygun|cazip) fiyat\w*', r'\bbedava\b', r'\bhediye(?:si|ler\w*)?\b',
    r'\b(?:sadece|yalnizca) \d[\d ]* tl\b|\btl den başl\w+', r'\bsipariş\w*')))
BUY = tuple(map(re.compile, (
    r'\binstagram com \w+|\bsosyal medya hesab\w*|\bbin(?: \d+)? takipçi\w*', r'\bwhatsapp\b',
    r'\b0? ?5\d\d ?\d{3} ?\d\d ?\d\d\b|\bnumarali telefon\w*', r'\brezervasyon\w*', r'\bteslimat\w*',
    r'\bmağaza(?:larina|sina|larinda|sinda)\b', r'\bno \d+(?: \d+)* adresinde\b|\badresinde (?:hizmet|müşteri)\w*',
    r'\bmenüsü\w*|\bmenüler\w*', r'\bmüşterilerini (?:ağirliyor|bekliyor)\b')))
PRAISE = tuple(map(re.compile, (
    r'\blezzet\w*', r'\b(?:yeni|sevilen|vazgeçilmez) adres\w*', r'\bayricalik\w*', r'\bkonforlu\b',
    r'\bgöz (?:dolduran|kamaştiran)\b', r'\bdikkat çek\w+', r'\böne çik\w+', r'\btitizlikle\b', r'\bmodern\b',
    r'\bkalite(?:li|yi|siyle|)\b', r'\bzengin \w+', r'\bavantajli\b', r'\bvazgeçilmez\w*', r'\bbeğeni\w*')))
RANGE = tuple(map(re.compile, (
    # What the shop put on its shelf this season (28 Dec 2026: a florist's range told as New Year news).
    r'\bürün (?:yelpaze|çeşit|gam|seçenek)\w*', r'\b(?:konsept|koleksiyon)\w*', r'\b(?:yeni|farkli|özel) (?:bir )?tasarim\w*',
    r'\b(?:müşteri\w* )?(?:alternatif|seçenek)\w* sun\w*', r'\byoğun ilgi\b|\bilgi gör\w+')))
PUBLIC = re.compile(
    r'\b(?:belediye(?:si|sinin|nin|ye)?|valilik|valiliği|valisi?|kaymakam\w*|bakanliğ\w*|bakani?|milletvekili'
    r'|müdürlüğ\w*|cumhurbaşkan\w*|resmi gazete|toki|üniversite\w*|ceza(?:si|lar\w*)?)\b'
    r'|\b(?:polis|emniyet|jandarma|zabita|savci|mahkeme|gözalti|tutukla|dolandir|hirsiz|denetim|denetle|mühürle'
    r'|yaral|yangin|izdiham|kavga|tahliye|yikim|vefat|hayatini kaybe)\w*'
    r'|\b(?:odasi|dernek|derneği|sendika|kooperatif|birliği|borsasi|federasyon|konfederasyon|vakfi)\w*'
    r'|\b(?:zam|zamm\w+|enflasyon|asgari ücret|istihdam|iş ilani|talep art\w+|fiyat artiş\w*|fiyatlar\w* (?:art|yüksel|düş|cep)\w*|esnaf\w*|üretici\w*|çiftçi\w*)\b'
    r'|\b(?:hayir|bağiş|yardim kampanyasi|kan bağişi|lösev|kizilay)\w*')


def signs(item: dict) -> dict:
    title = normalized(item.get('title') or '')
    text = title + ' ' + normalized(item.get('description') or '')

    def count(patterns):
        return sum(bool(pattern.search(text)) for pattern in patterns)

    sale = bool(SALE_HEADLINE.search(title))
    named = count(NAMED) + bool(TRADE_HEADLINE.search(title)) + sale
    return {'named': named, 'seller': named + count(SELLER), 'offer': count(OFFER), 'buy': count(BUY),
            'range': count(RANGE), 'praise': count(PRAISE), 'sale_headline': sale, 'public': bool(PUBLIC.search(text))}


def selling(found: dict) -> bool:
    ways = [found[key] for key in ('offer', 'buy', 'range', 'praise')]
    if not found['seller']:
        return False
    total = found['seller'] + sum(ways)
    several = sum(map(bool, ways)) >= 2 and total >= 4
    insistent = found['named'] and found['seller'] >= 2 and max(ways) >= 2
    campaign = found['sale_headline'] and found['offer'] >= 2
    return bool(several or insistent or campaign)


def reason(item: dict | None) -> str | None:
    if not item or item.get('kind') != 'news':
        return None
    found = signs(item)
    return REASON if selling(found) and not found['public'] else None
