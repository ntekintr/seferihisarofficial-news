"""Public-safe source-photo evidence. Standard library only for state writes."""
import json
import re
from datetime import datetime
from urllib.parse import urlsplit

from .domain import digest
from .image_safety import validate_jpeg,MAX_CACHE_BYTES,MAX_CACHED_IMAGES

VERSION='source-photo-v1'
INSTAGRAM_VERSION='source-photo-instagram-v1'
EVENT_VERSION='source-photo-event-v1'
FIELDS={'version','source_id','source_url','image_url','title','published_at','checked_at','subject','sha256'}
INSTAGRAM_FIELDS=(FIELDS-{'image_url'})|{'media_id'}
EVENT_FIELDS=(FIELDS-{'published_at'})|{'start','end'}
# Another source's photograph of this same story. The record stays bound to the
# story that shows it and names the page and publisher the picture came from.
STORY_VERSION='source-photo-story-v1'
STORY_FIELDS=FIELDS|{'photo_source_id','photo_source_name','photo_url'}
# Current news outside the reviewed topics: the publisher's own photo of this
# exact article, checked as a photograph rather than against a topic label.
ARTICLE_PHOTO='article_photo'
SUBJECTS=(ARTICLE_PHOTO,'meeting','flood','traffic','citrus_harvest','roadworks','hiking','glass_litter','football','landscape','parking','bus','electrical','water_utility','weather_sky','land_planning','education','health_workspace','public_service','food','market','concert','theatre','cinema','festival','culture','animal_care','citrus_processing','public_park')
EVENT_SUBJECTS=('theatre','concert','cinema','festival','culture','family','sport','market','food','education','yoga','tile_art','workshop','event_poster','electrical','water_utility')

IMAGE_ORIGINS = {
    # 12 Nov 2026: Bubilet added `format=auto` to its transform options.
    'bubilet': ('www.bubilet.com.tr', 'cdn.bubilet.com.tr', r'/cdn-cgi/image/width=\d{2,4},quality=\d{2,3}(?:,format=auto)?/files/Etkinlik/[A-Za-z0-9_.-]+\.(?:jpe?g|png|webp)'),
    'bubilet-bademler': ('www.bubilet.com.tr', 'cdn.bubilet.com.tr', r'/cdn-cgi/image/width=\d{2,4},quality=\d{2,3}(?:,format=auto)?/files/Etkinlik/[A-Za-z0-9_.-]+\.(?:jpe?g|png|webp)'),
    # Reviewed 12 Nov 2026: article heroes live on the publisher's own photo host,
    # whose robots.txt allows every path.
    'haberler': ('www.haberler.com', 'foto.haberler.com', r'/haber/\d{4}/\d{2}/\d{2}/[a-z0-9_-]+\.(?:jpe?g|png|webp)'),
}
# 24 Dec 2026, owner: "Evet izin fotoğrafları da kullanmayı kapsıyor" (DHA) and
# "Tüm kaynaklardan fotoğraf iznimiz var". Each publisher's own image host and
# article-photo path only (checked on live pages that day); a card using one of
# these photographs must print its credit line (PHOTO_CREDITS) or it waits.
IMAGE_ORIGINS.update({
    'dha': ('www.dha.com.tr', 'image.dha.com.tr', r'/i/dha/\d{1,3}/\d{1,4}x\d{1,4}/[a-f0-9]{24}\.(?:jpe?g|png|webp)'),
    'sondakika': ('www.sondakika.com', 'foto.sondakika.com',
                  r'/(?:crop/\d{2,4}x\d{1,4}/(?:webp/)?)?haber/20\d{2}/\d{2}/\d{2}/[a-z0-9-]+-\d{7,}(?:(?:_\d+)?_sd|_o)\.jpg'),
})
# 24 Dec 2026, owner: "Tüm mevcut kaynaklar bugün ki ler dahil". These local
# papers' article photographs live on their own tenant of one news platform's
# image host (robots.txt allows every path); each source opens only its own.
IMAGE_ORIGINS.update({
    sid: (page, host, r'/(?:crop/\d{2,4}x\d{2,4}/)?' + tenant + r'/uploads/[A-Za-z0-9_./-]+\.(?:jpe?g|png|webp)')
    for sid, page, host, tenant in (
        ('ege-telgraf', 'www.egetelgraf.com', 'egetelgrafcom.teimg.com', 'egetelgraf-com'),
        ('egede-son-soz', 'www.egedesonsoz.com', 'egedesonsozcom.teimg.com', 'egedesonsoz-com'),
        ('iz-gazete', 'www.izgazete.net', 'izgazetenet.teimg.com', 'izgazete-net'))
})
# Their page hosts serve only interface files (Sondakika.com's video-play icons
# sit inside the article); news photographs come from the image host.
IMAGE_HOST_ONLY = frozenset(('dha', 'sondakika', 'olusum-haber'))
# 26 Dec 2026: İzmir Art's renewed site keeps uploads on its bare domain.
IMAGE_ORIGINS['izmir-art'] = ('www.izmir.art', 'izmir.art', r'/uploads/[0-9a-f-]{36}\.(?:jpe?g|png|webp)')
# 26 Dec 2026, owner: "Evet var" (permission for these papers' photographs). Only
# each paper's own article photograph: not the "_t" thumbnails of other stories,
# nor Oluşum Haber's placeholder on its page host.
IMAGE_ORIGINS['olusum-haber'] = ('www.olusumhaber.com', 'images.olusumhaber.com',
                                 r'/(?:media/20\d{2}/\d{2}/[a-z0-9-]+_[0-9a-f]{13}|haberler/20\d{2}/\d{2}/[a-z0-9-]+-\d+)\.(?:jpe?g|png|webp)')
IMAGE_ORIGINS['gazete-yenigun'] = ('www.gazeteyenigun.com.tr', 'static.daktilo.com',
                                   r'/sites/1475/uploads/20\d{2}/\d{2}/\d{2}/(?:large/)?[a-z0-9-]+\.(?:jpe?g|png|webp)')
PHOTO_CREDITS = {'dha': 'DHA', 'sondakika': 'Sondakika.com', 'instagram-mhahaber': 'MHA Haber'}
# Biletinial names each session's poster on its own image host (13 Nov 2026 check).
BILETINIAL = ('biletinial', 'biletinial-bademler', 'biletinial-sahne', 'biletinial-cagan-irmak')
IMAGE_ORIGINS.update({sid: ('biletinial.com', 'b6s54eznn8xq.merlincdn.net',
                            r'/Uploads/Films/[A-Za-z0-9_.-]+\.(?:jpe?g|png|webp)') for sid in BILETINIAL})


def approved_image_url(source_id, source_url, image_url):
    from .security import public_url
    if not public_url(image_url) or len(image_url) > 2048:
        return False
    page, image = urlsplit(source_url), urlsplit(image_url)
    if image.hostname == page.hostname and source_id not in IMAGE_HOST_ONLY:
        return True
    origin = IMAGE_ORIGINS.get(source_id)
    return bool(origin and page.hostname == origin[0] and image.hostname == origin[1]
                and not image.query and not image.fragment
                and not any(part in ('.', '..') for part in image.path.split('/'))
                and re.fullmatch(origin[2], image.path, re.I))


def key(item_id,revision,evidence):
    # Each new source check is a separate binding. Never refresh the timestamp
    # of evidence already frozen by another publication of the same article.
    return digest(evidence.get('version',VERSION)+item_id+str(revision)+json.dumps(evidence,sort_keys=True,ensure_ascii=False))


def validate_evidence(value):
    from .security import assert_no_secrets,public_url
    if not isinstance(value,dict):raise ValueError('Invalid source photo evidence')
    instagram=value.get('version')==INSTAGRAM_VERSION
    event=value.get('version')==EVENT_VERSION
    story=value.get('version')==STORY_VERSION
    if (set(value)!=(EVENT_FIELDS if event else INSTAGRAM_FIELDS if instagram else STORY_FIELDS if story else FIELDS)
            or value['version'] not in (VERSION,INSTAGRAM_VERSION,EVENT_VERSION,STORY_VERSION)
            or value['subject'] not in (EVENT_SUBJECTS if event else SUBJECTS)):
        raise ValueError('Invalid source photo evidence')
    assert_no_secrets(value)
    if (not public_url(value['source_url']) or len(value['source_url'])>2048
            or not isinstance(value['source_id'],str) or not re.fullmatch(r'[a-z0-9-]{1,80}',value['source_id'])
            # A show can have a one-word name ("Perde", "Kadın"); a headline cannot.
            or not isinstance(value['title'],str) or not (2 if event else 8)<=len(value['title'])<=240
            or not all(isinstance(value[k],str) and datetime.fromisoformat(value[k]).tzinfo is not None
                       for k in (('checked_at','start','end') if event else ('checked_at','published_at')))
            or not isinstance(value['sha256'],str) or not re.fullmatch(r'(?:[a-f0-9]{2}:){31}[a-f0-9]{2}',value['sha256'])):
        raise ValueError('Invalid source photo evidence')
    if story and (not public_url(value['photo_url']) or len(value['photo_url'])>2048
                  or not isinstance(value['photo_source_id'],str) or not re.fullmatch(r'[a-z0-9-]{1,80}',value['photo_source_id'])
                  or not isinstance(value['photo_source_name'],str) or not 2<=len(value['photo_source_name'])<=120):
        raise ValueError('Invalid same-story photograph identity')
    if event and datetime.fromisoformat(value['end']) < datetime.fromisoformat(value['start']):
        raise ValueError('Invalid event photograph interval')
    if instagram:
        parts=urlsplit(value['source_url'])
        if (parts.hostname!='www.instagram.com' or parts.query or parts.fragment
                or not re.fullmatch(r'/(?:p|reel)/[a-zA-Z0-9_-]{5,40}/',parts.path)
                or not isinstance(value['media_id'],str) or not re.fullmatch(r'\d{8,32}',value['media_id'])):
            raise ValueError('Invalid Instagram photograph identity')
    elif (not public_url(value['image_url']) or len(value['image_url'])>2048
          or not approved_image_url(*((value['photo_source_id'],value['photo_url']) if story
                                      else (value['source_id'],value['source_url'])),value['image_url'])):
        raise ValueError('Invalid article photograph identity')
    return value


def validate_use(photo_id,item_id,revision,payload):
    """The evidence alone: all that stays of a published photograph's record."""
    value=validate_evidence(json.loads(payload))
    if (type(revision) is not int or not 1<=revision<=1000000
            or any(not isinstance(v,str) or not re.fullmatch(r'[a-f0-9]{24}',v) for v in (photo_id,item_id))):
        raise ValueError('Invalid source photo record')
    if key(item_id,revision,value)!=photo_id:
        raise ValueError('Source photo fingerprint mismatch')
    return value


def validate_record(photo_id,item_id,revision,payload,image):
    value=validate_use(photo_id,item_id,revision,payload)
    validate_jpeg(image)
    import hashlib
    if hashlib.sha256(image).digest().hex(':')!=value['sha256']:
        raise ValueError('Source photo fingerprint mismatch')
    return value


def valid_bindings(value):
    return (isinstance(value,dict) and len(value)<=1 and all(
        index=='0' and isinstance(photo,str) and re.fullmatch(r'[a-f0-9]{24}',photo)
        for index,photo in value.items()))


def reviewed_ticket_source(source):
    return (source.get('id') in ('bubilet','bubilet-bademler','bubilet-isparta')
            and urlsplit(source.get('url','')).hostname == 'www.bubilet.com.tr'
            and (source.get('kind') == 'ticketing' or source.get('reader') == 'ticketing'))


def ticket_artwork_source(source):
    """A ticket platform whose session records name their own poster."""
    return reviewed_ticket_source(source) or (
        source.get('id') in BILETINIAL and source.get('kind') == 'ticketing'
        and urlsplit(source.get('url','')).hostname == 'biletinial.com')


def biletinial_session_offer(source_id,item_url,offer_url):
    """A session's ticket address: the show's own page plus only a session number.

    27 Dec 2026: Biletinial's Event records name `<show page>/19066343`, no
    longer the show page itself. A query, fragment, other host, other show or
    deeper path still names something else.
    """
    if (source_id not in BILETINIAL or not isinstance(item_url,str) or not isinstance(offer_url,str)
            or any(mark in url for url in (item_url,offer_url) for mark in '?#')):
        return False
    page,offer=urlsplit(item_url),urlsplit(offer_url)
    return (page.scheme==offer.scheme=='https' and page.netloc==offer.netloc=='biletinial.com'
            and bool(page.path.strip('/'))
            and re.fullmatch(re.escape(page.path.rstrip('/'))+r'/[0-9]{1,12}',offer.path) is not None)


def event_page_source(source):
    """An event source whose exact event page shows that event's own poster.

    14 Nov 2026: the 26th Mandalina Şenliği went out with a generated food
    table although the municipality's event page carried the official poster;
    İzmir Art pages likewise name each show's poster. Neither source had a
    poster reader, so their events went straight to a scene.
    """
    host = urlsplit(source.get('url', '')).hostname
    return ((source.get('id') == 'seferihisar-calendar' and source.get('kind') == 'municipal_calendar'
             and host == 'seferihisar.bel.tr')
            or (source.get('id') == 'izmir-art' and source.get('kind') == 'izmir_art' and host == 'www.izmir.art'))


def delivery_sources(sources):
    # A reviewed CDN with HTTP 404/410 robots has no published robot rules.
    # Existing disallow rules, 403/429/5xx, redirects, TLS and MIME checks stay
    # closed. This opt-in does not apply to any other publisher/CDN.
    # Biletinial's poster host (owner decision, 12 Nov 2026) is an object store:
    # it serves every poster publicly and answers 403 for the robots.txt it lacks.
    # DHA's image host answers robots.txt with a redirect to a missing file
    # (24 Dec 2026): it publishes no rules, as DHA's own site does not.
    return [{'enabled':True,'url':'https://'+origin[1]+'/',
             'allow_missing_robots': (origin[1]=='cdn.bubilet.com.tr' and reviewed_ticket_source(sources[sid]))
                                     or (origin[1]=='image.dha.com.tr' and sid=='dha')
                                     # 26 Dec 2026: both answer 404 for robots.txt.
                                     or (origin[1]=='images.olusumhaber.com' and sid=='olusum-haber')
                                     or (origin[1]=='static.daktilo.com' and sid=='gazete-yenigun'),
             'robots_absent_as_403': origin[1]=='b6s54eznn8xq.merlincdn.net' and sid in BILETINIAL}
            for sid,origin in IMAGE_ORIGINS.items() if sid in sources
            and urlsplit(sources[sid]['url']).hostname==origin[0]]


def same_event_artwork(evidence,item):
    # A provider's date-free poster can belong to several exact sessions of
    # the same show. Each new session still needs source binding AND OCR.
    from .domain import normalized
    if (evidence.get('version')!=EVENT_VERSION or item.get('kind')!='event'
            or evidence.get('source_id')!=item.get('source_id')
            or item.get('source_id') not in ('bubilet','bubilet-bademler','bubilet-isparta','izmir-art',*BILETINIAL)
            or evidence.get('subject')!=photo_subject_for_reuse(item)
            or normalized(evidence.get('title',''))!=normalized(item.get('title',''))):
        return False
    a,b=urlsplit(evidence.get('source_url','')),urlsplit(item.get('url',''))
    if item['source_id']=='izmir-art':
        # Every session is the show's one page with its own ?seans= id.
        session=lambda query:re.fullmatch(r'seans=(?:[a-f0-9]{24}|\d{1,12})',query)
        return (a.hostname==b.hostname=='www.izmir.art' and a.path==b.path
                and bool(session(a.query)) and bool(session(b.query)))
    if item['source_id'] in BILETINIAL:
        # Every session of one show lives on that show's single page.
        return a.hostname==b.hostname=='biletinial.com' and not a.query and not b.query and a.path==b.path
    pattern=r'/[^/]+/etkinlik/[a-z0-9-]+/seans/\d+'
    return (a.hostname==b.hostname=='www.bubilet.com.tr' and not a.query and not b.query
            and re.fullmatch(pattern,a.path) and re.fullmatch(pattern,b.path)
            and a.path.rsplit('/seans/',1)[0]==b.path.rsplit('/seans/',1)[0])


def own_photo(evidence,item):
    # Another story's card borrowed this file; it stays the publisher's own.
    return evidence.get('version')==STORY_VERSION and evidence.get('photo_url')==item.get('url')


def photo_subject_for_reuse(item):
    from .source_photos import photo_subject
    return photo_subject(item)
