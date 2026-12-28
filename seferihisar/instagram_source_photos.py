"""Optional GET-only single photos, isolated from captions and publication.

Signed CDN URLs and raw Graph responses stay in memory. Only bounded, stripped
JPEGs plus permalink-bound public evidence leave this credentialed job.
"""
import argparse
import json
import os
import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import requests

from .collect import safe_url
from .domain import now, parse_date, canonical
from .image_safety import MAX_IMAGE_BYTES, validate_jpeg
from .instagram_sources import consume, read_account, caption_items, SourceReadError
from .publisher_template import without_template
from .security import assert_no_secrets
from .source_photo_data import INSTAGRAM_VERSION, validate_evidence
from .source_photos import ARCHIVE, cleaned_photo, photo_subject, normalized
from .timeliness import publication_reason
from .visual_gate import fingerprint

MAX_PHOTOS=6
MAX_INDEX_BYTES=64_000
# An album's cover is often the paper's lettered design; its own photographs
# follow. Research tries them in the published order and keeps the first clean one.
MAX_SLIDES=4
STATUSES=('available','no_single_photo','api_unavailable','download_rejected')


def cdn_url(value):
    if not isinstance(value,str) or len(value)>4096:raise ValueError('Invalid media destination')
    parts=urlsplit(value)
    host=parts.hostname or ''
    allowed=(re.fullmatch(r'scontent(?:-[a-z0-9-]+)?\.cdninstagram\.com',host)
             or re.fullmatch(r'(?:scontent|instagram)(?:[.-][a-z0-9-]+)*\.fbcdn\.net',host))
    if (not allowed or parts.fragment or parts.username or parts.password or parts.port not in (None,443)
            or parts.scheme!='https' or not re.search(r'\.(?:jpe?g|png|webp)$',parts.path,re.I)
            or any(any(word in name.casefold() for word in ('token','auth','password','secret','credential'))
                   for name,_ in parse_qsl(parts.query))):
        raise ValueError('Unapproved media destination')
    return safe_url(value,{host})


def fetch(value,client):
    # This session has no Graph headers, cookies or bearer credential. No retry,
    # redirects, videos, arbitrary external hosts or original metadata export.
    url=cdn_url(value)
    with client.get(url,timeout=(8,15),stream=True,allow_redirects=False) as response:
        if (response.status_code!=200 or response.headers.get('Content-Type','').split(';')[0].lower()
                not in ('image/jpeg','image/png','image/webp')):
            raise ValueError('Media unavailable')
        raw=bytearray()
        for chunk in response.iter_content(65536):
            raw.extend(chunk)
            if len(raw)>2_000_000:raise ValueError('Oversized media')
    return bytes(raw)


def download(value,client,source=None):
    """(cleaned photograph, cropped?): a reviewed paper's template bands are cut off first."""
    raw,cropped=fetch(value,client),False
    if source and source.get('photo_template'):raw,cropped=without_template(raw)
    image=cleaned_photo(raw);validate_jpeg(image)
    return image,cropped


def photo_rows(row):
    """This post's own pictures: one photograph, an album's slides or a video's cover.

    28 Dec 2026, owner: "Biz o içeriğe ait görselleri mutlaka almalıyız". Nearly
    every source post shows a picture, yet albums and videos had none here. Every
    permitted account's album and the still cover its owner chose for a video now
    count; research reads those for printed text before one may reach a card.
    The video itself is never downloaded.
    """
    if row.get('media_type')=='IMAGE':
        slides=[row]
    elif row.get('media_type')=='VIDEO' and row.get('thumbnail_url'):
        slides=[{**row,'media_url':row['thumbnail_url']}]
    elif row.get('media_type')=='CAROUSEL_ALBUM':
        children=row.get('children') or {}
        slides=[s for s in children.get('data',[]) if isinstance(s,dict) and s.get('media_type')=='IMAGE'][:MAX_SLIDES]
    else:
        slides=[]
    if any(not isinstance(s.get('id'),str) or not re.fullmatch(r'\d{8,32}',s['id']) for s in slides):
        raise ValueError('Invalid media identity')
    return slides


def read_photo_account(source,token,owner,version,graph):
    """One read with slides and covers; an account that refuses those fields is read plainly once."""
    try:return read_account(source,token,owner,version,graph,photos=True,albums=True)
    except SourceReadError as exc:
        if exc.code not in ('instagram_read_failed','instagram_source_unavailable'):raise
    return read_account(source,token,owner,version,graph,photos=True)


def publishable(item):
    """A held story spends none of the few reads: 32 shelter appeals in 30 days did."""
    from .district import reason as district_reason
    from .quality import news_editorial_reason
    return news_editorial_reason(item) is None and district_reason(item) is None


def build(path,sources,at,*,graph=None,images=None):
    items,_=consume(path,sources,at)
    # Captions of a source without a recorded photo permission stay readable.
    selected={s['id']:s for s in sources if not s.get('photos_pending_permission')}
    # No second call to accounts whose caption read failed. No attempt to
    # download a video. The subject is the one web articles use: a story
    # outside the reviewed topics still has its own photo.
    candidates=[i for i in items if i['source_id'] in selected and photo_subject(i) and i.get('kind')=='news' and publication_reason(i,at) is None
                and not ARCHIVE.search(normalized(i['description'])) and publishable(i)]
    candidates.sort(key=lambda i:(i['published_at'],i['url']),reverse=True)
    checks=[];photos=[];accounts={};blobs={}
    own_graph,own_images=graph is None,images is None
    graph=graph or requests.Session();images=images or requests.Session()
    if own_graph:graph.trust_env=False
    if own_images:images.trust_env=False
    try:
        for item in candidates[:MAX_PHOTOS]:
            sid=item['source_id'];status='no_single_photo'
            try:
                if sid not in accounts:
                    try:
                        accounts[sid]=read_photo_account(selected[sid],os.getenv('IG_SOURCE_ACCESS_TOKEN',''),
                            os.getenv('IG_SOURCE_USER_ID',''),os.getenv('META_GRAPH_VERSION','v25.0'),graph)
                    except SourceReadError:accounts[sid]=None
                account=accounts[sid]
                if account is None:status='api_unavailable'
                else:
                    # Reparse this response and require the exact caption item
                    # already passed to research, rather than trusting URL alone.
                    fresh=caption_items(account,selected[sid],at)
                    rows=account.get('media',{}).get('data',[])
                    matching=[r for r in rows if isinstance(r,dict) and isinstance(r.get('permalink'),str)
                              and canonical(r['permalink'])==canonical(item['url'])]
                    slides=photo_rows(matching[0]) if item in fresh and len(matching)==1 else []
                    covers=[]
                    for row in slides:
                        try:image,cropped=download(row.get('media_url'),images,selected[sid])
                        except (requests.RequestException,ValueError,TypeError,OSError):
                            status='download_rejected' if status!='available' else status
                            continue  # The album's next photograph may still be usable.
                        evidence={'version':INSTAGRAM_VERSION,'source_id':sid,'source_url':item['url'],
                                  'media_id':row['id'],'title':item['title'],'published_at':item['published_at'],
                                  'checked_at':at.isoformat(),'subject':photo_subject(item),'sha256':fingerprint(image)}
                        validate_evidence(evidence)
                        # Do not label identical pixels as two different events.
                        if evidence['sha256'] in blobs:
                            status='download_rejected' if status!='available' else status
                            continue
                        blobs[evidence['sha256']]=image;status='available'
                        # A straight crop can cut heads near the top edge, so an
                        # album's untouched photographs are tried before its cover.
                        (covers if cropped else photos).append(evidence)
                    photos+=covers
            except SourceReadError:status='api_unavailable'
            except (requests.RequestException,ValueError,TypeError,KeyError,OSError,AttributeError):
                status='download_rejected'
            checks.append({'source_id':sid,'status':status})
        # Use the caption manifest generation as an exact artifact-run binding.
        generated=json.loads(path.read_text(encoding='utf8'))['generated_at'] if items else at.isoformat()
        result={'schema_version':1,'generated_at':generated,'photos':photos,'checks':checks}
        assert_no_secrets(result)
        return result,blobs
    finally:
        if own_graph:graph.close()
        if own_images:images.close()


def consume_photos(path,sources,at):
    """Revalidate the run artifact independently; failure keeps captions usable."""
    if path is None:return {},{'status':'not_supplied','available':0,'checks':[]}
    try:
        items,_=consume(path,sources,at)
        caption=json.loads(path.read_text(encoding='utf8'))
        index=path.parent/'photos.json'
        if path.parent.is_symlink() or index.is_symlink() or index.stat().st_size>MAX_INDEX_BYTES:
            raise ValueError('Invalid photo artifact')
        data=json.loads(index.read_text(encoding='utf8'));assert_no_secrets(data)
        if (not isinstance(data,dict) or set(data)!={'schema_version','generated_at','photos','checks'}
                or data['schema_version']!=1 or data['generated_at']!=caption['generated_at']
                or not isinstance(data['photos'],list) or len(data['photos'])>MAX_PHOTOS*MAX_SLIDES
                or not isinstance(data['checks'],list) or len(data['checks'])>MAX_PHOTOS):
            raise ValueError('Invalid photo artifact')
        allowed={s['id'] for s in sources if s.get('kind')=='instagram_api' and s.get('enabled') and s.get('trusted') and s.get('access')=='api'}
        for row in data['checks']:
            if (not isinstance(row,dict) or set(row)!={'source_id','status'} or row['source_id'] not in allowed
                    or row['status'] not in STATUSES):raise ValueError('Invalid photo diagnostics')
        if sum(row['status']=='available' for row in data['checks'])!=len({p['source_url'] for p in data['photos']}):
            raise ValueError('Conflicting photo diagnostics')
        found={};hashes=set()
        for value in data['photos']:
            validate_evidence(value)
            if value['version']!=INSTAGRAM_VERSION:raise ValueError('Invalid photo origin')
            matching=[i for i in items if i['url']==value['source_url'] and i['source_id']==value['source_id']]
            if len(matching)!=1:raise ValueError('Unknown photo item')
            item=matching[0];checked=parse_date(value['checked_at'])
            if (item['kind']!='news' or publication_reason(item,at) is not None
                    or photo_subject(item)!=value['subject'] or ARCHIVE.search(normalized(item['description']))
                    or item['title']!=value['title'] or item['published_at']!=value['published_at']
                    or not at-timedelta(hours=1)<=checked<=at+timedelta(minutes=5)
                    or len(found.get(value['source_url'],()))>=MAX_SLIDES or value['sha256'] in hashes):
                raise ValueError('Stale or mismatched photo')
            directory=path.parent/'photos';image_path=directory/(value['sha256'].replace(':','')+'.jpg')
            if directory.is_symlink() or image_path.is_symlink() or image_path.stat().st_size>MAX_IMAGE_BYTES:
                raise ValueError('Invalid photo file')
            image=image_path.read_bytes();validate_jpeg(image)
            if fingerprint(image)!=value['sha256']:raise ValueError('Photo changed')
            found.setdefault(value['source_url'],[]).append((value,image));hashes.add(value['sha256'])
        return found,{'status':'checked','available':len(found),'checks':data['checks']}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {},{'status':'unavailable','available':0,'checks':[]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--sources',type=Path,default=Path('config/sources.json'))
    parser.add_argument('--manifest',type=Path,default=Path('work/instagram-sources/public.json'))
    args=parser.parse_args()
    try:
        data,blobs=build(args.manifest,json.loads(args.sources.read_text(encoding='utf8')),now())
        folder=args.manifest.parent/'photos';folder.mkdir(parents=True,exist_ok=True)
        for sha,image in blobs.items():(folder/(sha.replace(':','')+'.jpg')).write_bytes(image)
        (args.manifest.parent/'photos.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
        print(json.dumps({'available':len(data['photos']),'checks':data['checks']}))
    except (OSError,ValueError,TypeError,KeyError):
        raise SystemExit('Optional Instagram photos unavailable; captions remain usable.') from None


if __name__=='__main__':main()
