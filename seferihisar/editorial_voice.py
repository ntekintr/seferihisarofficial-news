"""Keep institutional source copy from speaking on behalf of the news account.

Only reviewed possessive forms are converted. Unknown first-person statements
remain explicit source quotations; facts, names, numbers and commitments are
never inferred. Existing direct quotations are kept verbatim.
"""
from __future__ import annotations

import re


_FORMS = {
    'başkanımız': 'başkanı', 'başkanımızın': 'başkanının', 'başkanımıza': 'başkanına',
    'başkanımızla': 'başkanıyla', 'başkanımızı': 'başkanını',
    'cumhurbaşkanımız': 'cumhurbaşkanı', 'cumhurbaşkanımızın': 'cumhurbaşkanının',
    'belediyemiz': 'belediye', 'belediyemizin': 'belediyenin', 'belediyemizde': 'belediyede',
    'belediyemize': 'belediyeye', 'belediyemizden': 'belediyeden',
    'ilçemiz': 'ilçe', 'ilçemizin': 'ilçenin', 'ilçemizde': 'ilçede', 'ilçemize': 'ilçeye',
    'ilçemizi': 'ilçeyi', 'ilçemizden': 'ilçeden',
    'mahallelerimiz': 'mahalleler', 'mahallelerimizin': 'mahallelerin',
    'mahallelerimizde': 'mahallelerde', 'mahallelerimize': 'mahallelere',
    'vatandaşlarımız': 'vatandaşlar', 'vatandaşlarımızın': 'vatandaşların',
    'vatandaşlarımızdan': 'vatandaşlardan', 'vatandaşlarımıza': 'vatandaşlara',
    'muhtarımızla': 'muhtarıyla', 'muhtarlarımız': 'muhtarlar', 'muhtarlarımızla': 'muhtarlarla',
    'muhtarlarımızın': 'muhtarların',
    'çalışanlarımız': 'çalışanlar', 'çalışanlarımızın': 'çalışanların',
    'gençlerimiz': 'gençler', 'gençlerimizin': 'gençlerin',
    'çocuklarımız': 'çocuklar', 'çocuklarımızın': 'çocukların',
    'kurumumuz': 'kurum', 'kurumumuzun': 'kurumun', 'kurumumuzda': 'kurumda',
    'hastanemiz': 'hastane', 'hastanemizin': 'hastanenin', 'hastanemizde': 'hastanede',
    'ekibimiz': 'ekip', 'ekibimizin': 'ekibin',
    # 29 Dec 2026: every governorate, school and university page speaks this way.
    'valimiz': 'vali', 'valimizin': 'valinin', 'valimize': 'valiye', 'valimizi': 'valiyi', 'valimizle': 'valiyle',
    'kaymakamımız': 'kaymakam', 'kaymakamımızın': 'kaymakamın', 'kaymakamımıza': 'kaymakama',
    'kaymakamımızı': 'kaymakamı', 'kaymakamımızla': 'kaymakamla',
    'müdürümüz': 'müdürü', 'müdürümüzün': 'müdürünün', 'müdürümüze': 'müdürüne', 'müdürümüzü': 'müdürünü',
    'müdürlüğümüz': 'müdürlüğü', 'müdürlüğümüzün': 'müdürlüğünün', 'müdürlüğümüzde': 'müdürlüğünde',
    'müdürlüğümüzce': 'müdürlüğünce', 'müdürlüğümüze': 'müdürlüğüne',
    'üniversitemiz': 'üniversite', 'üniversitemizin': 'üniversitenin', 'üniversitemizde': 'üniversitede',
    'üniversitemize': 'üniversiteye', 'üniversitemizden': 'üniversiteden',
    'okulumuz': 'okul', 'okulumuzun': 'okulun', 'okulumuzda': 'okulda', 'okulumuza': 'okula',
}
# "Isparta Valimiz" names the office of that place: Isparta Valisi, not Isparta Vali.
_OFFICE = {'vali': 'valisi', 'valinin': 'valisinin', 'valiye': 'valisine', 'valiyi': 'valisini', 'valiyle': 'valisiyle',
           'kaymakam': 'kaymakamı', 'kaymakamın': 'kaymakamının', 'kaymakama': 'kaymakamına',
           'kaymakamı': 'kaymakamını', 'kaymakamla': 'kaymakamıyla',
           'ilçe': 'ilçesi', 'ilçenin': 'ilçesinin', 'ilçede': 'ilçesinde', 'ilçeye': 'ilçesine', 'ilçeyi': 'ilçesini',
           'ilçeden': 'ilçesinden'}
_OFFICE_PLACE = re.compile(r'\b(?:izmir|seferihisar|urla|menderes|ilçe)\s+$', re.I)
_TERM = re.compile(r'\b(?:' + '|'.join(sorted(_FORMS, key=len, reverse=True)) + r')\b', re.I)
# 29 Dec 2026: "öğrencilerimizin" or "sağlık çalışanlarımıza" is the same
# institutional "our" on any plural noun. After a clause start or a reviewed
# adjective the possessive is dropped ("öğrencilerin"); in a reviewed compound it
# becomes the compound's own ending ("sağlık çalışanlarına"). Any other
# neighbour is left alone, so an uncertain sentence stays the source's voice.
_PLURAL = re.compile(r'\b(\w{2,}[lL][aeAE][rR])(?:[ıiIİ]m[ıi]z|[Iİ]M[Iİ]Z)([ıiIİ]n|[IİI]N|[aeAE]|[ıiIİ]|[dD][aeAE][nN]?|[lL][aeAE])?\b')
_BARE_AFTER = frozenset(('ve', 'ile', 'tüm', 'bütün', 'genç', 'minik', 'küçük', 'yeni', 'bazı', 'diğer', 'bu', 'sayıda',
                         'değerli', 'sevgili', 'kıymetli', 'başarılı', 'engelli', 'emekli', 'gönüllü', 'usta', 'yaşlı'))
_COMPOUND_AFTER = frozenset(('sağlık', 'hasta', 'belediye', 'ilçe', 'okul', 'köy', 'mahalle', 'hastane', 'kurum', 'emniyet',
                             'jandarma', 'eğitim', 'spor', 'basın', 'şehit', 'üniversite', 'kulüp', 'itfaiye', 'zabıta',
                             'temizlik', 'saha', 'polis'))
_CASES = {'': 'ı', 'ın': 'ının', 'a': 'ına', 'ı': 'ını', 'da': 'ında', 'dan': 'ından', 'la': 'ıyla'}


def _lower(value):
    return value.replace('İ', 'i').replace('I', 'ı').lower()


def _plural(match):
    before = match.string[:match.start()]
    noun, case = match[1], match[2] or ''
    neighbour = re.search(r'(\w+)\s+$', before)
    if not before.strip() or re.search(r'[.,;:!?()/–—-]\s*$', before) or (neighbour and _lower(neighbour[1]) in _BARE_AFTER):
        return noun + case
    if not neighbour or _lower(neighbour[1]) not in _COMPOUND_AFTER:
        return match.group()
    back = _lower(noun)[-2] == 'a'
    ending = _CASES[_lower(case).replace('i', 'ı').replace('e', 'a')]
    ending = ending if back else ending.replace('ı', 'i').replace('a', 'e')
    return noun + (ending.replace('i', 'İ').replace('ı', 'I').upper() if noun.isupper() else ending)


# 29 Dec 2026: a stored excerpt often ends inside a quotation. The speaker's own
# "we" then looked like the account's voice and held the story, so a quotation
# that runs into the excerpt's closing mark is still a quotation.
_QUOTE = re.compile(r'“[^”\n]*(?:”|…\Z)|"[^"\n]*(?:"|…\Z)|«[^»\n]*(?:»|…\Z)')
_FIRST_PERSON = re.compile(
    r'\b(?:biz|bizim|bize|bizden|bizler|ben|benim|bana|benden)\b|'
    r'\b\w*(?:yoruz|acağız|eceğiz|dığımız|diğimiz|duğumuz|düğümüz)\b|'
    r'\b\w*(?:ımız|imiz|umuz|ümüz)(?:ın|in|un|ün|a|e|ı|i|u|ü|da|de|dan|den|la|le)?\b|'
    r'\b(?:düzenledik|gerçekleştirdik|buluştuk|katıldık|açtık|yaptık|sunduk|karşıladık|başlattık)\b', re.I)
# "Günümüz" means "the present day" in ordinary news prose, not the source
# speaking for itself (held in Isparta's cloud: "geçmişten günümüze", 15 Nov 2026).
_IDIOM = re.compile(r'\bgünümüz(?:ün|e|de|den)?\b', re.I)
# "12. sırada", "21. Göller Bölgesi Fuarı": a Turkish ordinal, not a sentence end.
_ORDINAL = re.compile(r'(?<![\w.,])\d{1,4}\.$')


# 30 Dec 2026: one Isparta story in five carried its page's capital sub-heading in
# the middle of the prose ("… dikkat çekti. DEZAVANTAJLI GRUPLARA … BİRİNCİSİ SDÜ,
# dezavantajlı gruplara …"). A run of at least four capital words that starts
# after a finished sentence and is followed by ordinary prose is a sub-heading.
_CAPITAL = r"(?:(?=[^\W\d_])[^\W\d_a-zçğıöşüâîû]+|\d+(?:[.,]\d+)*)(?:['’\-][^\W_a-zçğıöşüâîû]+)*"
_SUBHEADING = re.compile(r'(?<=[.!?…”"])(\s+)(' + _CAPITAL + r'(?:[,:]?\s+' + _CAPITAL + r')+)([,:]?\s+)(?=(\S+))')
# Capital words that may instead be the first word of the next sentence.
_ACRONYMS = frozenset(('SDÜ', 'ISUBÜ', 'TÜİK', 'YÖK', 'TÜBİTAK', 'AFAD', 'TBMM', 'DSİ', 'TCDD', 'ASELSAN', 'TOKİ', 'KOSGEB',
                       'MHP', 'CHP', 'AKP', 'İZSU', 'ESHOT', 'İŞKUR', 'SGK', 'MEB', 'TKDK', 'BAKA', 'ISO', 'TSE', 'PTT',
                       'UMKE', 'KYK', 'TFF', 'TESK', 'IESOB', 'ITSO', 'AEDAŞ', 'IYAŞ', 'GDZ', 'STK', 'AVM', 'AB', 'ABD'))

# "… VURGUSU HİZMET-İŞ Sendikası": the capital word before these is a name.
_TITLE_WORD = re.compile(r'(?:sendika|başkan|müdür|rektör|dekan|dernek|derneğ|vakf|vakıf|genel|yönetim|üye|temsilci|şube|'
                         r'kooperatif|birliğ|oda|spor|grup|grub|holding|firma|şirket|a\.ş|ltd|marka|ekib|ailesi|bey|hanım)', re.I)

# A short last word is a heading's own only when it is an ordinary word; any
# other one may be a firm or a club ("İLGİLENDİ XYZ Tarım Müdürü").
_SHORT_ENDINGS = frozenset(('TL', 'İLGİ', 'VAR', 'YOK', 'MİRAS', 'SORUN', 'FAZLA', 'ÇEŞİT', 'ARTIŞ', 'DEVAM', 'YENİ', 'BUGÜN', 'YARIN'))


def without_subheadings(text):
    """Drop a page's capital sub-heading from running prose; unsure cases stay."""
    quotes = [(m.start(), m.end()) for m in _QUOTE.finditer(text)]

    def drop(match):
        words = match[2].split()
        if (any(begin <= match.start(2) < end for begin, end in quotes)
                or not match[4][0].isalpha() or not re.search(r'[a-zçğıöşüâîû]', match[4])):
            return match.group()
        kept = []
        last = re.split(r"['’]", words[-1])[0]
        if last in _ACRONYMS or last.isdigit():
            kept = [words.pop()]
            if words[-1].strip(',').isdigit():
                return match.group()  # "23, 24 ve 25 Ekim": one date list.
        elif match[4][0].islower() or match[3].strip() or '-' in last or _TITLE_WORD.match(match[4]) \
                or (len(last) <= 5 and last not in _SHORT_ENDINGS and not re.search(r'[DT][IİUÜ]$', last)):
            # The next sentence begins inside the run, at an unknown word.
            return match.group()
        if len([w for w in words if any(c.isalpha() for c in w)]) < 3 or len(words) < 4:
            return match.group()
        return ' ' + ''.join(word + match[3] for word in kept)
    return _SUBHEADING.sub(drop, text)


# "… cephelerle tamamlanmalıdır" as a bare headline states somebody's demand as
# the account's own; with a quotation or a named speaker it is already theirs.
_DEMAND = re.compile(r'm[ae]l[ıi](?:d[ıi]r)?\W*$')


def demand(title):
    value = _lower(title)
    last = re.findall(r'\w+', value)[-1:] or ['']
    return bool(_DEMAND.search(value)) and len(last[0]) > 7 and last[0] not in ('hurmalı', 'elmalı') \
        and not re.search(r'[:“”"«»]', title)


def _outside_quotes(text, transform):
    parts, start = [], 0
    for match in _QUOTE.finditer(text):
        parts.extend((transform(text[start:match.start()]), match.group()))
        start = match.end()
    parts.append(transform(text[start:]))
    return ''.join(parts)


def source_voice(text):
    return bool(_FIRST_PERSON.search(_IDIOM.sub('', _QUOTE.sub('', text))))


def neutral_terms(text):
    def replace(match):
        original = match.group()
        key = original.replace('İ','i').replace('I','ı').lower()
        value = _FORMS.get(key)
        if value is None:  # Python's Unicode IGNORECASE also matches dotless variants.
            value = next(v for k,v in _FORMS.items() if re.fullmatch(k,original,re.I))
        if key.startswith('başkanımız') and not re.search(r'\b(?:ilçe|belediye|il|dernek|oda|vakıf|parti|sendika|federasyon)\s+$',match.string[:match.start()],re.I):
            value={'başkanımız':'başkan','başkanımızın':'başkanın','başkanımıza':'başkana',
                   'başkanımızla':'başkanla','başkanımızı':'başkanı'}.get(key,value)
        if key.startswith(('valimiz','kaymakamımız','ilçemiz')) and _OFFICE_PLACE.search(match.string[:match.start()]):
            value=_OFFICE[value]
        if key=='muhtarımızla' and not re.search(r'\bmahalle\s+$',match.string[:match.start()],re.I):
            value='muhtarla'
        if original.isupper():
            return value.replace('i','İ').replace('ı','I').upper()
        # Turkish capital: "İlçemizde" had opened card texts as "Ilçede".
        return value[0].translate(str.maketrans('iı','İI')).upper()+value[1:] if original[0].isupper() else value
    def transform(value):
        value = _TERM.sub(replace,value)
        value = _PLURAL.sub(_plural,value)
        # An honorific is not part of the person's identity or role.
        return re.sub(r'(\b(?:başkanı|başkan|cumhurbaşkanı|valisi|vali|kaymakamı|kaymakam|müdürü)\s+)Sayın\s+',r'\1',value,flags=re.I)
    return _outside_quotes(text,transform)


def neutral_title(title):
    value = neutral_terms(title)
    if demand(value) and not source_voice(value):
        return 'Kaynak başlığı: “'+title+'”'
    # Do not turn an unrecognized first-person claim into a new factual claim.
    return 'Kaynak duyurusu: “'+title+'”' if source_voice(value) else value


def neutral_body(text):
    text = without_subheadings(text)
    quotes = [(m.start(),m.end()) for m in _QUOTE.finditer(text)]
    sentences, start = [], 0
    for boundary in re.finditer(r'(?<=[.!?])\s+',text):
        if any(begin <= boundary.start() < end for begin,end in quotes) or _ORDINAL.search(text[start:boundary.start()]):
            continue
        sentences.append(text[start:boundary.start()])
        start = boundary.end()
    sentences.append(text[start:])
    result = []
    for original in sentences:
        if not re.search(r'\w',original):
            continue
        # Remove only the reviewed, non-factual campaign closing. Other unknown
        # claims stay attributed quotations rather than being silently lost.
        outside = _QUOTE.sub('',original).casefold()
        closing = re.sub(r'^[^\w]+|[^\w]+$','',outside).replace('’',"'")
        if closing == "seferihisar'ımızın tüm mahalleleri için omuz omuza çalışmaya, sorunların takipçisi olmaya devam edeceğiz":
            continue
        value = neutral_terms(original)
        if source_voice(value):
            value = 'Kaynak açıklamasında “'+original+'” denildi.'
        result.append(value)
    return ' '.join(result)
