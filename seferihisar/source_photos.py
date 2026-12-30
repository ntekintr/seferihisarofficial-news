"""Conservative, article-bound news photos; never infer incident identity from CLIP."""
import io
import json
import os
import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import unquote,urljoin,urlsplit

import requests
from bs4 import BeautifulSoup
from PIL import Image

from .collect import Fetcher,MAX_PICTURE_BYTES,structured
from .domain import canonical,normalized,parse_date
from .illustrations import clean_image
from .illustration_retention import released_keys
from .image_safety import MAX_IMAGE_BYTES
from .security import public_url,contains_secret
from .source_photo_data import VERSION,EVENT_VERSION,key,validate_record,valid_bindings,MAX_CACHE_BYTES,MAX_CACHED_IMAGES,approved_image_url,IMAGE_ORIGINS,delivery_sources,reviewed_ticket_source,ticket_artwork_source,biletinial_session_offer,BILETINIAL,event_page_source,same_event_artwork,own_photo,ARTICLE_PHOTO,STORY_VERSION
from .visual_gate import fingerprint
from .visual_match import validate_news_photo,MatchRejected,MatchUnavailable
from .image_safety import IllustrationCheckUnavailable

# One run renews every draft's photograph; two reads left most drafts to a
# generated scene, and the same-story search needs its own reads.
MAX_READS=6
MAX_SOURCE_CHECKS=12
# Session posters on a ticket platform: stable files, read apart from news.
MAX_ARTWORK_READS=4
MAX_ARTWORK_CHECKS=6
MAX_STORY_REPORTS=3
MAX_ARTICLE_IMAGES=2
ARCHIVE=re.compile(r'\b(?:ar[şs]iv\w*|temsili\w*|illustration\w*|ill[uü]strasyon\w*|stok|stock|yapay zek[aâ]\w*|ai generated)\b')


# Image generators name their own files ('Gemini_Generated_Image_...', seen on
# seferihisarlife.com, 25 Dec 2026). A generated picture is no photograph of the
# story, whoever publishes it, so it is skipped like a logo.
CHROME=re.compile(r'logo|avatar|banner|reklam|placeholder|no-image'
                  r'|gemini[_-]generated[_-]image|chatgpt[_-]image|midjourney',re.I)
RASTER=re.compile(r'\.(?:jpe?g|png|webp)$',re.I)


PHOTO_PERMISSION=Path(__file__).resolve().parents[1]/'config/photo_permission.json'
PHOTO_PERMISSION_FIELDS=('granted_by','recorded_on','scope','condition','owner_statement','credits')


def photo_credits(path=None):
    """The owner's common photo permission (24 Dec 2026): a credit per source."""
    record=json.loads(Path(path or PHOTO_PERMISSION).read_text(encoding='utf8'))
    if (not isinstance(record,dict) or set(record)!=set(PHOTO_PERMISSION_FIELDS)
            or not all(isinstance(record[k],str) and record[k].strip() for k in PHOTO_PERMISSION_FIELDS[:-1])
            or not isinstance(record['credits'],dict)
            or not all(isinstance(k,str) and isinstance(v,str) and 2<=len(v.strip())<=80 and '\n' not in v
                       for k,v in record['credits'].items())):
        raise ValueError('Reviewed photo permission record required')
    return record['credits']


class NoArticleImage(ValueError):
    """The exact article was read and shows no picture of its own."""


class ArchivalImage(ValueError):
    """The publisher itself labels the article's picture as an archive one."""


def feed_pictures(xml,item,source):
    """The picture a feed entry declares for this exact article address.

    28 Dec 2026: Ege Telgraf (30 stories in 30 days) and Ege'de Son Söz (12)
    published nothing: their pages refused the cloud reader or did not bind, and
    nobody read the picture both feeds attach to every entry. Only the entry
    with the item's own address counts, and only on the reviewed photo host.
    """
    from xml.etree import ElementTree as ET
    from .collect import page_url
    if ARCHIVE.search(normalized(item['title']+' '+(item.get('description') or ''))):return []
    try:root=ET.fromstring(xml)
    except (ET.ParseError,ValueError,TypeError):return []
    entries=[]
    for entry in root.iter('item'):
        link=(entry.findtext('link') or '').strip()
        if link and canonical(page_url(urljoin(source['url'],link)))==canonical(item['url']):entries.append(entry)
    if len(entries)!=1:return []
    urls=[]
    for node in entries[0]:
        tag=node.tag.split('}')[-1]
        if tag=='enclosure' and not (node.get('type') or '').startswith('image/'):continue
        value=node.get('url') if tag in ('enclosure','content') else node.text if tag=='image' else None
        if (isinstance(value,str) and (value:=value.strip()) and value not in urls and not CHROME.search(urlsplit(value).path)
                and RASTER.search(urlsplit(value).path) and approved_image_url(item['source_id'],item['url'],value)):
            urls.append(value)
    return urls[:1]


def news_subject(item):
    if item.get('kind') != 'news':
        return None
    from .visual_topics import news_subjects
    return news_subjects(item)[0]



def photo_subject(item):
    if item.get('kind') == 'event':
        if item.get('status') not in ('scheduled','rescheduled'):
            return None
        from .visual_subject import subject
        return subject(item) or ('event_poster' if item.get('category')=='event' else None)
    from .visual_topics import unclassified_news
    from .source_photo_data import ARTICLE_PHOTO
    return news_subject(item) or (ARTICLE_PHOTO if unclassified_news(item) else None)


def identity_dates(item):
    return {k:item.get(k) for k in (('start','end') if item.get('kind')=='event' else ('published_at',))}


def candidate_urls(html,final_url,item,source,*,feed_html=None):
    """Bounded candidates from one exact article/session, never related stories."""
    session_parent = (reviewed_ticket_source(source)
                      and re.fullmatch(re.escape(final_url.rstrip('/')) + r'/seans/\d+', item['url']))
    if canonical(final_url)!=canonical(item['url']) and not session_parent:raise ValueError('Article redirected')
    if event_page_source(source):
        return event_page_urls(html,final_url,item,source)
    if ticket_artwork_source(source):
        from .source_readers import ticket_items
        rows = ticket_items(html,final_url,source)
    else:
        rows = structured(html,final_url,source)
    if source.get('photo_identity_reader') == 'rss-html-v1' and source.get('kind') == 'rss':
        from .collect import feed_items
        if feed_html is None:
            raise ValueError('Current source feed required for article image')
        from xml.etree.ElementTree import ParseError
        try:
            rows = feed_items(feed_html,source['url'],source)
        except ParseError:
            raise ValueError('Source feed invalid') from None
    matches=[row for row in rows if row['kind']==item.get('kind')
             and not row.get('parser_holds') and not row.get('date_conflict')
             and canonical(row['url'])==canonical(item['url'])
             and normalized(row['title'])==normalized(item['title'])
             and all(parse_date(row.get(k))==parse_date(v) and parse_date(v) is not None
                     for k,v in identity_dates(item).items())
             and (item.get('kind')!='event' or all(row.get(k)==item.get(k)
                  for k in ('location','status','time_known')))]
    if len(matches)!=1:raise ValueError('Article identity mismatch')
    soup=BeautifulSoup(html,'html.parser')
    canonical_node=soup.select_one('link[rel="canonical"][href]')
    # 24 Dec 2026: DHA prints "file:///yerel-haberler/..." as its canonical.
    # A canonical that is no public web address names no other page; the
    # identity above (address, headline, date) still binds this article.
    if (canonical_node and urlsplit(urljoin(final_url,canonical_node['href'])).scheme=='https'
            and canonical(urljoin(final_url,canonical_node['href']))!=canonical(final_url if session_parent else item['url'])):
        raise ValueError('Article canonical mismatch')
    if ticket_artwork_source(source):
        from .collect import objects
        candidates,named=[],False
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                for obj in objects(json.loads(script.get_text())):
                    offers=obj.get('offers')
                    if (not isinstance(obj.get('@type'),str) or not obj['@type'].endswith('Event')
                            or not isinstance(offers,dict)
                            or (canonical(offers.get('url',''))!=canonical(item['url'])
                                and not biletinial_session_offer(item['source_id'],item['url'],offers.get('url')))
                            or normalized(str(obj.get('name','')))!=normalized(item['title'])):
                        continue
                    image=obj.get('image')
                    image=image[0] if isinstance(image,list) and len(image)==1 else image
                    image=image.get('url') if isinstance(image,dict) else image
                    named=named or isinstance(image,str)
                    if isinstance(image,str) and approved_image_url(item['source_id'],item['url'],image):
                        candidates.append(image)
            except (ValueError,TypeError,KeyError):
                continue
        # A show whose sessions name no poster at all may get a scene; a poster
        # on a host nobody reviewed is still the show's own, so the card waits.
        if not named:raise NoArticleImage('No session artwork')
        if len(set(candidates))!=1:raise ValueError('No exact session artwork')
        return [candidates[0]]
    # 26 Dec 2026, Gazete Yenigün: the article's picture sits in a link to its own
    # gallery, which reads like a link to another story. The page declares the
    # same file as its OpenGraph picture, so only that declaration is used.
    article=None if source.get('photo_from_opengraph') is True else soup.select_one(source.get('photo_article_selector') or source.get('article_selector','article .entry-content, article .article-content, article, .news-detail, .haber-detay'))
    if not article:
        # A video or gallery layout has no reviewed body. The identity above is
        # already exact, so the page's own OpenGraph picture is this article's.
        declared=soup.select_one('meta[property="og:image"][content]')
        if not declared:raise NoArticleImage('No article photograph')
        url=urljoin(final_url,declared['content'])
        if not approved_image_url(item['source_id'],item['url'],url) or CHROME.search(urlsplit(url).path):
            raise ValueError('No article image scope')
        return [url]
    # WordPress featured photos often sit beside entry-content inside article.
    article=article.find_parent('article') or article
    heading=soup.select_one(source['title_selector']) if source.get('title_selector') else article.find('h1')
    if heading and normalized(heading.get_text(' ',strip=True))!=normalized(item['title']):
        raise ValueError('Visible article headline mismatch')
    image_alt=soup.select_one('meta[property="og:image:alt"][content]')
    if image_alt and ARCHIVE.search(normalized(image_alt['content'])):
        raise ArchivalImage('Archival article photograph')
    images={};foreign=False
    # The reviewed body can be a sibling of the hero wrapper. Bind its direct
    # paragraphs to the exact body already parsed for this article; do not
    # expand to sidebars, comments or a second infinite-scroll article.
    body = soup.select_one(source['body_selector']) if source.get('body_selector') else None
    inline = ([node for node in soup.select(source['photo_inline_selector'])
               if any(parent is body for parent in node.parents)]
              if body is not None and source.get('photo_inline_selector') else [])
    inline_nodes = {id(node) for node in inline}
    inline_images = []
    nodes = list({id(node):node for node in article.select('img') + inline}.values())
    for node in nodes:
        if node.find_parent(['aside','nav','footer','header']):continue
        label=normalized(' '.join(str(node.get(k,'')) for k in ('alt','title')))
        figure=node.find_parent('figure')
        if figure and (caption:=figure.find('figcaption')):label+=' '+normalized(caption.get_text(' ',strip=True))
        raw_urls = [node.get('data-src'), node.get('src')]
        # Reviewed lazy-loading publishers omit src entirely. A valid bounded
        # srcset supplies candidates; OpenGraph must still choose an exact one.
        for field in ('srcset', 'data-srcset'):
            value = node.get(field, '')
            if isinstance(value, str) and len(value) <= 8192:
                raw_urls += [m[1] for part in value.split(',')[:12]
                             if (m:=re.fullmatch(r'\s*(\S+)\s+(\d{2,4})w\s*', part)) and int(m[2])<=4096]
        for raw in raw_urls:
            if not isinstance(raw,str):continue
            url=urljoin(final_url,raw)
            if ARCHIVE.search(label) or CHROME.search(urlsplit(url).path):
                continue
            link=node.find_parent('a',href=True)
            if link:
                href=urljoin(final_url,link['href'])
                if canonical(href) not in (canonical(url),canonical(item['url'])):continue
            if not approved_image_url(item['source_id'], item['url'], url):
                # A picture on a host nobody reviewed is still the article's own.
                foreign=foreign or bool(urlsplit(url).scheme in ('http','https') and RASTER.search(urlsplit(url).path))
                continue
            images[url]=label
            if id(node) in inline_nodes and url not in inline_images:
                inline_images.append(url)
    # Natural, directly embedded source photographs are evaluated before an
    # editorial collage. Each actual file is still read and format-checked.
    if inline_images:
        return inline_images[:MAX_ARTICLE_IMAGES]
    primary=soup.select_one('meta[property="og:image"][content]')
    if primary:
        url=urljoin(final_url,primary['content'])
        if url in images:return [url]
        # A WordPress featured img can be a resized derivative of the exact
        # OpenGraph file. Match the same host/path, never filename alone.
        # Publishers may percent-encode the OpenGraph copy of the same address.
        base=lambda value:re.sub(r'-\d{2,5}x\d{2,5}(?=\.(?:jpe?g|png|webp)$)','',canonical(unquote(value)),flags=re.I)
        variants=[image for image in images if base(image)==base(url)]
        if (approved_image_url(item['source_id'], item['url'], url)
                and len(variants)==1):return [variants[0]]
    if not images and foreign:raise ValueError('Article photograph on an unreviewed host')
    if not images:raise NoArticleImage('No article photograph')
    # Several pictures of this one article and no OpenGraph choice: the first
    # in page order are tried, each still format-checked as an actual file.
    return list(images)[:MAX_ARTICLE_IMAGES]


# The reviewed templates' own upload folders (checked 14 Nov 2026).
EVENT_PAGE_IMAGES={
    'municipal_calendar':r'/assets/img/sayfalar/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?\.(?:jpe?g|png|webp)',
    'izmir_art':r'(?:(?:/imgServ|/\d{2,4}/\d{2,4})/img/uploads/image-[0-9a-f]{40}|/uploads/[0-9a-f-]{36})\.(?:jpe?g|png|webp)',
}


def event_page_urls(html,final_url,item,source):
    """The exact event page's own poster (municipal calendar, İzmir Art).

    The visible event title must equal the item's. The page's main picture and
    OpenGraph picture are the only candidates, and only from the template's own
    upload folder on the page's host. Anything else (the site's default share
    logo) is not the event's picture, so a page without one may get a scene.
    """
    soup=BeautifulSoup(html,'html.parser')
    if source['kind']=='municipal_calendar':
        heading=soup.select_one('.col-md-9 > .inner .right-title')
        main=soup.select_one('#MainContent_img[src]')
    else:
        heading=soup.find('h1');main=None
    if heading is None or normalized(heading.get_text(' ',strip=True))!=normalized(item['title']):
        raise ValueError('Article identity mismatch')
    declared=soup.select_one('meta[property="og:image"][content]')
    raw=[node.get(field) for node,field in ((declared,'content'),(main,'src')) if node is not None]
    urls=[]
    for value in raw:
        if not isinstance(value,str) or not value.strip():continue
        value=value.strip()
        if source['kind']=='izmir_art':
            # The share picture wraps the poster's own address (26 Dec 2026):
            # izmir.art/paylasim-gorseli/<host>/<path>. Read the poster itself.
            value=re.sub(r'^https://izmir\.art/paylasim-gorseli/(?=(?:www\.)?izmir\.art/)','https://',value)
        parts=urlsplit(urljoin(final_url,value))
        # The municipality's OpenGraph copy writes "//assets"; same file.
        url=parts._replace(path=re.sub(r'/{2,}','/',parts.path)).geturl()
        parts=urlsplit(url)
        if (parts.scheme=='https' and (parts.hostname==urlsplit(item['url']).hostname or source['kind']=='izmir_art')
                and not parts.query and not parts.fragment
                and re.fullmatch(EVENT_PAGE_IMAGES[source['kind']],parts.path)
                and approved_image_url(item['source_id'],item['url'],url) and url not in urls):
            urls.append(url)
    if not urls:raise NoArticleImage('No event poster')
    return urls[:MAX_ARTICLE_IMAGES]


def candidate(html,final_url,item,source):
    """Compatibility accessor; all identity checks precede image selection."""
    return candidate_urls(html,final_url,item,source)[0]


# A camera original is 12-50 megapixels; only a JPEG can be opened already reduced.
PIXELS={'JPEG':60_000_000,'PNG':16_000_000,'WEBP':16_000_000}
WORKING_PIXELS=4_000_000


def reduced(raw):
    """A large original as an upright 1600-pixel copy; the card uses 768 pixels."""
    with Image.open(io.BytesIO(raw)) as image:
        if image.width*image.height<=WORKING_PIXELS:return raw
        image.draft('RGB',(1600,1600))
        pixels=image.convert('RGB');pixels.thumbnail((1600,1600),Image.Resampling.LANCZOS)
        target=io.BytesIO();pixels.save(target,format='JPEG',quality=93)
    return target.getvalue()


def cleaned_photo(raw, *, poster=False):
    if len(raw)>MAX_PICTURE_BYTES:raise ValueError('Oversized source photo')
    try:
        with Image.open(io.BytesIO(raw)) as image:
            # 28 Dec 2026: Seferihisar Gündem's own photographs are 607x360; the
            # former 640 floor refused every one of them.
            if (image.width*image.height>PIXELS.get(image.format,0)
                    or not ((image.width>=480 and image.height>=300 and max(image.size)>=600 and 0.5<=image.width/image.height<=2.6)
                            or (poster and image.width>=480 and image.height>=640 and .5<=image.width/image.height<1.4))
                    or getattr(image,'n_frames',1)!=1 or image.getexif().get(274,1) not in (0,1)):
                # EXIF 0 is undefined/no transform; decoded pixels stay upright.
                # Actual rotation/mirroring values 2..8 remain rejected.
                # Cleaning strips EXIF. Do not silently turn an orientation-
                # dependent photograph sideways or change its displayed frame.
                raise ValueError('Unsupported source photo dimensions')
    except Image.DecompressionBombError:
        raise ValueError('Oversized source photo') from None
    return clean_image(reduced(raw))


def binding_reason(store,post,items,at):
    bindings=post.get('source_photo_keys',{})
    if not bindings:return None
    if not valid_bindings(bindings):return 'visual_review_stale'
    item=items.get(post.get('item_id'),{})
    for index,photo in bindings.items():
        rows=store.rows('SELECT * FROM source_photos WHERE id=?',(photo,))
        if not rows:return 'visual_review_stale'
        row=rows[0]
        try:value=validate_record(row['id'],row['item_id'],row['revision'],row['payload'],row['image'])
        except (ValueError,TypeError):return 'visual_review_stale'
        event=value['version']==EVENT_VERSION
        if ((item.get('kind')=='event')!=event or (not event and post.get('kind')!='news')
                or row['item_id']!=item.get('id') or row['revision']!=item.get('revision')
                or value['source_id']!=item.get('source_id') or value['source_url']!=item.get('url') or value['title']!=item.get('title')
                or any(value.get(k)!=v for k,v in identity_dates(item).items()) or value['subject']!=photo_subject(item)
                or post.get('visual_review',{}).get('images',{}).get(index)!=value['sha256']):
            return 'visual_review_stale'
        if not at-timedelta(hours=1)<=parse_date(value['checked_at'])<=at+timedelta(minutes=5):
            return 'visual_review_stale'
    return None


class SourcePhotos:
    def __init__(self,store,at,directory,sources,*,demo=False,fetcher=None,instagram_photos=None,instagram_checks=None):
        self.store,self.at,self.directory=store,at,directory
        # Source-owned photos don't require a generation service credential.
        # An explicit false also keeps this path closed if generation is enabled.
        self.enabled=not demo and os.getenv('SOURCE_PHOTOS_ENABLED', os.getenv('ILLUSTRATIONS_ENABLED', 'false'))=='true'
        self.sources={s['id']:s for s in sources if s.get('enabled') and s.get('trusted') and not s.get('photos_pending_permission')
                      and (((s.get('kind') in ('html','rss') or ticket_artwork_source(s) or event_page_source(s))
                            and s.get('access')=='robots')
                           or (s.get('kind')=='instagram_api' and s.get('access')=='api'))}
        self.instagram_photos=instagram_photos or {}
        self.fetcher=fetcher
        self.stats={'enabled':self.enabled,'downloaded':0,'reused':0,'rejected':0,'unavailable':0,'deferred':0,
                    'rejection_stages':{},'source_checks':0,'cooldown':0,'cache_full':0,'released':0,'from_feed':0}
        if instagram_checks is not None:self.stats['instagram']=instagram_checks
        self.reads=0
        self.results={}
        self.feeds={}
        self.items={}
        self.story_checked=set()
        # News whose own article may still show a picture this run did not bind.
        self.unsettled=set()
        # Ticket posters have their own small budget: news photographs re-read
        # every run used all six reads, and no show got its poster (13 Nov).
        self.artwork_reads=0
        self.artwork_checks=0

    def room(self,artwork,*,image=False):
        if artwork:
            return (self.artwork_reads<MAX_ARTWORK_READS if image else
                    self.artwork_reads<MAX_ARTWORK_READS and self.artwork_checks<MAX_ARTWORK_CHECKS)
        return self.reads<MAX_READS

    def spend(self,artwork):
        if artwork:self.artwork_reads+=1
        else:self.reads+=1

    def awaits_original(self,post,items):
        """Owner's rule, 12 Nov: a generated cover only when the article shows no picture."""
        item=items.get(post.get('item_id'))
        return bool(self.enabled and post['status']=='prepared' and item
                    and item['id'] in self.unsettled and not post.get('source_photo_keys'))

    def failure(self,stage,*,unavailable=False):
        # Enumerated pipeline stages, never exception/provider text or URLs.
        if stage not in ('source_read','source_binding','image_read','image_format',
                         'event_text','visual_subject','cache_binding'):
            raise ValueError('Unknown source photograph check stage')
        self.stats['unavailable' if unavailable else 'rejected']+=1
        reasons=self.stats['rejection_stages']
        reasons[stage]=reasons.get(stage,0)+1

    def materialize(self,row):
        validate_record(row['id'],row['item_id'],row['revision'],row['payload'],row['image'])
        self.directory.mkdir(parents=True,exist_ok=True)
        path=self.directory/(row['id']+'.jpg');path.write_bytes(row['image'])
        return path

    def frozen(self):
        return {key for p in self.store.posts() if p['status'] in ('publishing','published','uncertain')
                for key in p.get('source_photo_keys',{}).values()}

    def used(self):
        # An expired or superseded card was never sent and never will be.
        return {key for p in self.store.posts() if p['status'] not in ('expired','superseded')
                for key in p.get('source_photo_keys',{}).values()}

    def full(self):
        """No room for one more photograph, so reading its page is pointless.

        15-25 Dec 2026: 80 photographs of old cards filled the cache. Every run
        read six articles' pictures and dropped them all as "deferred".
        """
        used=self.used()
        held=[row['bytes'] for row in self.store.rows('SELECT id,length(image) AS bytes FROM source_photos') if row['id'] in used]
        if len(held)<MAX_CACHED_IMAGES and sum(held)+MAX_IMAGE_BYTES<=MAX_CACHE_BYTES:return False
        self.stats['cache_full']+=1
        return True

    def earlier(self,item):
        """Every photograph bound to another item, also those whose bytes have left."""
        return self.store.rows('SELECT id,item_id,payload FROM source_photos WHERE item_id!=? '
                               'UNION SELECT id,item_id,payload FROM source_photo_uses WHERE item_id!=?',(item['id'],item['id']))

    def release(self):
        """A published photograph's bytes leave 24 h after its last delivery.

        The same retention as a published scene (illustration_retention.py). The
        evidence stays, so the picture still never appears on a second card.
        """
        released=released_keys(self.store.db,self.at,'source_photo_keys')
        with self.store.db:
            for row in self.store.rows('SELECT id,item_id,revision,payload FROM source_photos'):
                if row['id'] in released:
                    self.store.db.execute('INSERT OR IGNORE INTO source_photo_uses VALUES(?,?,?,?)',tuple(row.values()))
                    self.store.db.execute('DELETE FROM source_photos WHERE id=?',(row['id'],))
                    self.stats['released']+=1

    def prune(self,allowed_ids):
        from .source_photo_retry import prune
        prune(self.store,allowed_ids)
        self.release()
        frozen=self.frozen()
        with self.store.db:
            for row in self.store.rows('SELECT id,item_id FROM source_photos'):
                if row['item_id'] not in allowed_ids and row['id'] not in frozen:
                    self.store.db.execute('DELETE FROM source_photos WHERE id=?',(row['id'],))

    def image(self,item):
        return self.article_image(item) or self.story_image(item)

    def feed_urls(self,item,source,reason=None):
        """The feed's own picture of this article, when its page gave none.

        Never for a page the publisher removed, or a picture it calls archival.
        """
        response=getattr(reason,'response',None)
        if (item.get('kind')!='news' or source.get('kind')!='rss' or isinstance(reason,ArchivalImage)
                or getattr(response,'status_code',None) in (404,410)):return []
        if source['id'] not in self.feeds:
            try:
                text,final=self.fetcher.get(source['url'])
                self.feeds[source['id']]=text if canonical(final)==canonical(source['url']) else ''
            except (requests.RequestException,ValueError,TypeError,OSError):self.feeds[source['id']]=''
        text=self.feeds[source['id']]
        return feed_pictures(text,item,source) if isinstance(text,str) and text else []

    def news_urls(self,item,source):
        try:return self.page_urls(item,source)
        except (requests.RequestException,ValueError,TypeError,KeyError,OSError) as exc:
            if urls:=self.feed_urls(item,source,exc):return urls
            raise

    def page_urls(self,item,source):
        html,final=self.fetcher.get(item['url'])
        feed_html=None
        if source.get('photo_identity_reader')=='rss-html-v1' and source.get('kind')=='rss':
            feed_html,feed_url=self.fetcher.get(source['url'])
            if canonical(feed_url)!=canonical(source['url']):
                raise ValueError('Source feed redirected')
        return candidate_urls(html,final,item,source,feed_html=feed_html)

    def story_image(self,item):
        """A real photograph from another source's report of this same story."""
        if item['id'] in self.story_checked:return self.results.get(item['id'])
        self.story_checked.add(item['id'])
        if item.get('kind')!='news' or contains_secret(item) or not (expected:=photo_subject(item)):return None
        from .same_story import reports
        from .source_photo_retry import active
        from .district import reason as district_reason
        # 24 Dec 2026, "Sadece Seferihisar": a report the district rule holds
        # (another district's story, a survey, an outside power cut) is stored
        # but never published, so it never lends its photograph either.
        found=[other for other in reports(item,self.items.values()) if district_reason(other) is None]
        for donor in found[:MAX_STORY_REPORTS]:
            source=self.sources.get(donor['source_id'])
            if (not source or source['kind'] not in ('html','rss') or contains_secret(donor)
                    or not public_url(donor['url']) or urlsplit(donor['url']).hostname!=urlsplit(source['url']).hostname
                    or active(self.store,donor,self.at)):
                continue
            if self.reads>=MAX_READS or self.stats['source_checks']>=MAX_SOURCE_CHECKS:
                self.stats['deferred']+=1;return None
            if self.full():return None
            self.stats['source_checks']+=1
            try:
                if self.fetcher is None:
                    self.fetcher=Fetcher(list(self.sources.values())+delivery_sources(self.sources))
                urls=self.news_urls(donor,source)
            except (requests.RequestException,ValueError,TypeError,KeyError,OSError):
                self.failure('source_binding');continue
            for url in urls:
                if self.reads>=MAX_READS:
                    self.stats['deferred']+=1;return None
                self.reads+=1
                try:
                    raw,final_image=self.fetcher.image(url)
                    if final_image!=url:raise ValueError('Image redirected')
                    image=cleaned_photo(raw)
                    validate_news_photo(image,ARTICLE_PHOTO)
                    evidence={'version':STORY_VERSION,'source_id':item['source_id'],'source_url':item['url'],
                              'image_url':url,'title':item['title'],**identity_dates(item),
                              'checked_at':self.at.isoformat(),'subject':expected,'sha256':fingerprint(image),
                              'photo_source_id':donor['source_id'],'photo_source_name':donor['source_name'],
                              'photo_url':donor['url']}
                    if result:=self.save(item,evidence,image,shared={other['id'] for other in found}):
                        return result
                except (MatchUnavailable,IllustrationCheckUnavailable):
                    self.failure('visual_subject',unavailable=True);return None
                except (requests.RequestException,ValueError,TypeError,KeyError,OSError):
                    self.failure('visual_subject')
        return None

    def credit(self,post):
        """The publisher to name when this card's photograph came from another source,
        or the credit a source's photo permission requires (24 Dec 2026)."""
        for photo in post.get('source_photo_keys',{}).values():
            for row in self.store.rows('SELECT payload FROM source_photos WHERE id=?',(photo,)):
                payload=json.loads(row['payload'])
                return self.required_credit(post) or payload.get('photo_source_name')
        return None

    def required_credit(self,post):
        """The credit line a permitted photograph may never appear without."""
        from .source_photo_data import PHOTO_CREDITS
        for photo in post.get('source_photo_keys',{}).values():
            for row in self.store.rows('SELECT payload FROM source_photos WHERE id=?',(photo,)):
                payload=json.loads(row['payload'])
                origin=payload.get('photo_source_id') or payload.get('source_id')
                if origin in PHOTO_CREDITS:
                    return PHOTO_CREDITS[origin]
                # 24 Dec 2026, owner: "Tüm kaynaklardan fotoğraf iznimiz var".
                # Every source's photograph carries that source's credit; one
                # missing from the record is credited under its registry name.
                credits=photo_credits()
                if origin in credits:
                    return credits[origin]
                source=self.sources.get(origin) or {}
                if isinstance(source.get('name'),str) and source['name'].strip():
                    return source['name']
        return None

    def article_image(self,item):
        if item['id'] in self.results:return self.results[item['id']]
        self.results[item['id']]=None
        source=self.sources.get(item['source_id']);expected=photo_subject(item)
        if (not source or not expected or contains_secret(item) or not public_url(item['url'])
                or urlsplit(item['url']).hostname!=urlsplit(source['url']).hostname):return None
        if source['kind']=='instagram_api':
            if item.get('kind')!='news':return None
            result=self.instagram_photos.get(item['url'])
            if not result:return None
            if self.reads>=MAX_READS:self.stats['deferred']+=1;return None
            if self.full():return None
            self.reads+=1
            # A lettered cover beside clean slides, or a video's title frame, must
            # not pass on its subject alone: these are read for printed text too.
            strict=source.get('photo_check')=='photograph_only' or len(result)>1 or '/reel/' in item['url']
            for evidence,image in result:
                # An album's slides in the published order: the first clean one is used.
                try:
                    # Artifact provenance is revalidated by the consumer; check it
                    # again against the actual durable item revision before binding.
                    if (evidence['source_id']!=item['source_id'] or evidence['title']!=item['title']
                            or evidence['published_at']!=item['published_at'] or evidence['subject']!=expected):
                        raise ValueError('Instagram photo changed')
                    if strict:
                        # 24 Dec 2026, MHA Haber: a national account posts its own
                        # lettered design cards. Only the photograph check, which
                        # reads the whole file for printed text first, may pass one.
                        validate_news_photo(image,ARTICLE_PHOTO)
                    else:
                        try:
                            validate_news_photo(image,expected)
                        except MatchRejected:
                            validate_news_photo(image,ARTICLE_PHOTO)
                    return self.save(item,evidence,image)
                except MatchUnavailable:
                    self.stats['unavailable']+=1;break  # A missing checker cannot rank the next slide.
                except (ValueError,TypeError,KeyError,OSError):self.stats['rejected']+=1
            return None
        rows=self.store.rows('SELECT * FROM source_photos WHERE item_id=? AND revision=?',(item['id'],item['revision']))
        for row in rows:
            value=validate_record(row['id'],row['item_id'],row['revision'],row['payload'],row['image'])
            if (row['id'] not in self.frozen() and value['title']==item['title'] and value['source_url']==item['url']
                    and value['source_id']==item['source_id'] and all(value.get(k)==v for k,v in identity_dates(item).items())
                    and value['subject']==expected
                    and self.at-timedelta(minutes=45)<=parse_date(value['checked_at'])<=self.at+timedelta(minutes=5)):
                self.stats['reused']+=1
                self.results[item['id']]=(row['id'],self.materialize(row))
                return self.results[item['id']]
        from .source_photo_retry import active,remember,stage as waiting_stage,NO_PICTURE
        # A news article's own picture and a ticket session's own poster are the
        # original image: the checks below rank them and no longer refuse one.
        # An event page's own poster counts the same (14 Nov: Mandalina Şenliği).
        artwork=item.get('kind')=='event' and (ticket_artwork_source(source) or event_page_source(source))
        own=item.get('kind')=='news' or artwork
        # A lettered cover stays lettered: reading it again in every run took the
        # image slots of other stories (30 Dec 2026), so it waits like any failure.
        strict=item.get('kind')=='news' and source.get('photo_check')=='photograph_only'
        obsolete = (('image_read',) if reviewed_ticket_source(source) else ()) + (('visual_subject','event_text') if own and not strict else ())
        # A Biletinial 'no_image' was written by the reader that missed numbered
        # session addresses: read once more, then the normal wait applies again.
        biletinial=artwork and source['id'] in BILETINIAL
        if biletinial:obsolete+=('no_image',)
        if own:self.unsettled.add(item['id'])
        if active(self.store,item,self.at,obsolete=obsolete):
            if waiting_stage(self.store,item) in NO_PICTURE:self.unsettled.discard(item['id'])
            self.stats['cooldown']+=1;return None
        if not self.room(artwork) or (self.stats['source_checks']>=MAX_SOURCE_CHECKS and not artwork):
            self.stats['deferred']+=1;return None
        if self.full():return None
        # Missing images consume bounded page checks, not binary-image slots.
        self.stats['source_checks']+=1
        if artwork:self.artwork_checks+=1
        stage='source_read';from_feed=False
        try:
            if self.fetcher is None:
                cdns = delivery_sources(self.sources)
                self.fetcher=Fetcher(list(self.sources.values()) + cdns)
            page_url = re.sub(r'/seans/\d+$','',item['url']) if reviewed_ticket_source(source) else item['url']
            html,final=self.fetcher.get(page_url)
            stage='source_binding'
            feed_html = None
            if source.get('photo_identity_reader') == 'rss-html-v1' and source.get('kind') == 'rss':
                feed_html,feed_url = self.fetcher.get(source['url'])
                if canonical(feed_url) != canonical(source['url']):
                    raise ValueError('Source feed redirected')
            urls=candidate_urls(html,final,item,source,feed_html=feed_html)
        except NoArticleImage as exc:
            if not (urls:=self.feed_urls(item,source,exc)):
                # Only now may a scene be generated for this story.
                self.unsettled.discard(item['id'])
                self.failure(stage);remember(self.store,item,self.at,'no_session_poster' if biletinial else 'no_image');return None
            from_feed=True
        except (requests.RequestException,ValueError,TypeError,KeyError,OSError) as exc:
            urls=self.feed_urls(item,source,exc) if self.fetcher is not None else []
            if not urls:
                self.failure(stage);remember(self.store,item,self.at,stage);return None
            from_feed=True
        self.stats['from_feed']+=from_feed
        last_failure=None
        held=[]
        for url in urls:
            # Every attempted image, including network/quality failures,
            # consumes one of this run's image slots.
            if not self.room(artwork,image=True):
                self.stats['deferred']+=1;last_failure=None;break
            self.spend(artwork)
            stage='image_read'
            try:
                raw,final_image=self.fetcher.image(url)
                if final_image!=url:raise ValueError('Image redirected')
                stage='image_format'
                image=cleaned_photo(raw,poster=item.get('kind')=='event')
                if item.get('kind')=='event':
                    try:
                        stage='event_text'
                        from .event_image_text import validate as validate_event_text
                        with Image.open(io.BytesIO(image)) as pixels:portrait=pixels.width<pixels.height
                        promotional = validate_event_text(image,item,poster=portrait)
                        stage='visual_subject'
                        from .visual_match import validate_event_photo
                        if not promotional:
                            validate_event_photo(image,expected)
                    except (ValueError,IllustrationCheckUnavailable):
                        if not artwork:raise
                        held.append((url,image));continue
                else:
                    # The publisher's headline band under the photograph is cut
                    # away; the picture itself is never redrawn.
                    from .headline_band import without_band
                    image=without_band(image)
                    if from_feed or strict:
                        # A picture whose page was not read must prove itself too.
                        # 26 Dec 2026, Oluşum Haber prints its own headline across
                        # some pictures. Such a banner is not held back as "the
                        # article's own picture": the card waits for a clean one.
                        stage='visual_subject'
                        validate_news_photo(image,ARTICLE_PHOTO)
                        stage='cache_binding'
                        return self.bind(item,url,image,expected)
                    try:
                        try:
                            validate_news_photo(image,expected)
                        except MatchRejected:
                            from .visual_match import validate_headline_photo
                            validate_headline_photo(image,expected,item['title'])
                    except (ValueError,IllustrationCheckUnavailable):
                        # The check ranks this article's pictures; it refuses none.
                        held.append((url,image));continue
                stage='cache_binding'
                return self.bind(item,url,image,expected)
            except (MatchUnavailable,IllustrationCheckUnavailable):
                # A missing checker cannot improve on another photograph.
                self.failure(stage,unavailable=True);last_failure='checker_unavailable';break
            except (requests.RequestException,ValueError,TypeError,KeyError,OSError):
                self.failure(stage)
                last_failure='poster_delivery_v2' if stage=='image_read' and reviewed_ticket_source(source) else stage
        # No picture passed the model check. The publisher's own picture of this
        # exact article is used all the same (owner's rule, 12 Nov): a headline
        # banner or a portrait is the story's real image, a scene is not.
        for url,image in held:
            try:
                return self.bind(item,url,image,expected)
            except (ValueError,TypeError,KeyError,OSError):
                self.failure('cache_binding');last_failure='cache_binding'
        if last_failure:remember(self.store,item,self.at,last_failure)
        return None

    def bind(self,item,url,image,expected):
        sha=fingerprint(image)
        for previous in self.earlier(item):
            old=json.loads(previous['payload'])
            if ((old.get('image_url')==url or old['sha256']==sha) and not same_event_artwork(old,item)
                    and not own_photo(old,item)):
                raise ValueError('Photograph reused by another article')
        evidence={'version':EVENT_VERSION if item.get('kind')=='event' else VERSION,'source_id':item['source_id'],'source_url':item['url'],
                  'image_url':url,'title':item['title'],**identity_dates(item),
                  'checked_at':self.at.isoformat(),'subject':expected,'sha256':sha}
        return self.save(item,evidence,image)

    def save(self,item,evidence,image,*,shared=()):
        photo=key(item['id'],item['revision'],evidence)
        payload=json.dumps(evidence,ensure_ascii=False)
        validate_record(photo,item['id'],item['revision'],payload,image)
        frozen=self.frozen()
        for previous in self.earlier(item):
            old=json.loads(previous['payload'])
            if ((old['sha256']==evidence['sha256'] or (evidence.get('media_id') and old.get('media_id')==evidence['media_id']))
                    and not same_event_artwork(old,item) and not own_photo(old,item)
                    # One picture never appears on two published cards.
                    and not (previous['item_id'] in shared and previous['id'] not in frozen)):
                raise ValueError('Photograph reused by another item')
        with self.store.db:
            # Only unreferenced draft cache rows may be evicted. Frozen
            # pixels and evidence survive every later research/export.
            used=self.used()
            for row in self.store.rows('SELECT id FROM source_photos'):
                if row['id'] not in used and row['id']!=photo:self.store.db.execute('DELETE FROM source_photos WHERE id=?',(row['id'],))
            size,count=self.store.db.execute('SELECT COALESCE(SUM(length(image)),0),COUNT(*) FROM source_photos WHERE id!=?',(photo,)).fetchone()
            if size+len(image)>MAX_CACHE_BYTES or count>=MAX_CACHED_IMAGES:
                self.stats['cache_full']+=1;return None
            if photo not in frozen:
                self.store.db.execute('INSERT OR REPLACE INTO source_photos VALUES(?,?,?,?,?)',
                                      (photo,item['id'],item['revision'],payload,image))
        row=self.store.rows('SELECT * FROM source_photos WHERE id=?',(photo,))[0]
        from .source_photo_retry import clear
        clear(self.store,item)
        self.stats['downloaded']+=1
        self.results[item['id']]=(photo,self.materialize(row))
        return self.results[item['id']]

    def for_post(self,post,items):
        assignments={}
        if post.get('source_photo_keys') and (post['status']!='prepared' or not self.enabled):
            for index,photo in post['source_photo_keys'].items():
                rows=self.store.rows('SELECT * FROM source_photos WHERE id=?',(photo,))
                if rows:assignments[int(index)]=self.materialize(rows[0])
            return assignments
        if not self.enabled or post['status']!='prepared' or not post.get('item_id'):return assignments
        bindings={}
        self.items=items
        item=items.get(post.get('item_id'))
        if item and item['revision']==post.get('revision') and (result:=self.image(item)):
            photo,path=result
            bindings['0']=photo;assignments[0]=path
        # Add the field only to photo-bearing drafts, preserving legacy hashes.
        if bindings or 'source_photo_keys' in post:post['source_photo_keys']=bindings
        return assignments
