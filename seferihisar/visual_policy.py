"""A relevant picture is preferred; a source or category alone is not proof.

Owner decision, 13 Dec 2026 ("Tamam hazırlat"): a news or notice card that
still has no verified picture after `NEWS_CARD_AFTER` may go out as the
branded, photo-free typographic news card. It never shows a picture, so it
cannot pass for a photograph; generated article scenes stay disabled. A real
picture bound later still wins, because every research run looks for one
before the card is rendered and the photo search ranks such drafts first.
"""
import re
from datetime import timedelta

VERSION = 'relevant-visual-first-v3'
# Research runs every 15 minutes and spends at most two picture downloads a
# round; a failed download waits one hour. Two hours give four or more rounds
# and one network retry, and stay well inside the 8-hour "current news"
# window, so the story is still news when the card goes out.
NEWS_CARD_AFTER = timedelta(hours=2)
# A single article or public notice. Reminders repeat an announcement and
# calendars have their own reviewed cover, so they keep waiting for a picture.
NEWS_CARD_KINDS = ('news', 'announcement', 'cancellation')
# An announcement/cancellation card only for a public-service notice: a ticketed
# or commercial event keeps waiting for its own poster, so a text card can never
# turn into a plain advertisement for a show.
NOTICE_CATEGORIES = ('outage', 'public', 'transport', 'health', 'weather', 'municipality')
# The text is the whole card, so its summary must not stop mid-word.
COMPLETE_SUMMARY = re.compile(r'[.!?…]["”’)]?\s*$')


def summary(store):
    from .visual_gate import valid_review
    counts = {'source_photo':0, 'topic_visual':0, 'information_card':0}
    for post in store.posts():
        if post['status']!='prepared' or post.get('publish_format'):
            continue
        images = post.get('visual_review',{}).get('images',{}) if valid_review(post) else {}
        # Count the visible cover, not a photograph on a later calendar slide.
        kind = ('source_photo' if '0' in images and post.get('source_photo_keys',{}).get('0') else
                'topic_visual' if '0' in images and post.get('illustration_keys',{}).get('0') else
                'information_card')
        counts[kind] += 1
    return {'version':VERSION,
            'preference':['verified_source_image','reviewed_topic_scene','typographic_news_card_after_wait'],
            'pending_covers':counts, 'unrelated_filler_allowed':False,
            'content_image_required':False, 'information_card_publishable':True,
            'news_card_after_minutes':int(NEWS_CARD_AFTER.total_seconds() // 60),
            'news_card_kinds':list(NEWS_CARD_KINDS), 'notice_categories':list(NOTICE_CATEGORIES),
            'complete_summary_required':True, 'generated_article_scene':False,
            'scope':'Source image first, supported generic scene second, then a photo-free branded news card after the wait'}


def retired_scene(post, items):
    """A prepared cover still bound to a free-form article scene, now disabled.

    Only an unclassified news story (no reviewed subject) could receive such a
    scene, so its illustration binding proves it. The next research render
    drops the binding; until then the card must not go out with that picture.
    """
    from .illustrations import ARTICLE_SCENES_ENABLED
    if ARTICLE_SCENES_ENABLED or post.get('status') in ('published', 'publishing', 'uncertain'):
        return False
    item = (items or {}).get(post.get('item_id'))
    if not item or not post.get('illustration_keys', {}).get('0'):
        return False
    from .visual_subject import subject
    from .visual_topics import unclassified_news
    return subject(item) is None and unclassified_news(item)


def content_image(post):
    """The cover shows a bound picture whose reviewed pixels are recorded."""
    proof = post.get('visual_review', {})
    bound = post.get('source_photo_keys', {}).get('0') or post.get('illustration_keys', {}).get('0')
    return bool(bound and isinstance(proof, dict) and proof.get('images', {}).get('0'))


def news_card(post, at=None):
    """A photo-free news card whose own content and pixels were reviewed.

    No picture may be bound at all: a bound picture whose proof is missing is
    still being checked and must not be swapped for a card. The review must
    match the current content (title, caption, slides, revision) and record
    the card's JPEG fingerprints, so quality control is not skipped.
    """
    from .domain import now, parse_date
    from .visual_gate import valid_review
    if post.get('kind') not in NEWS_CARD_KINDS or post.get('publish_format'):
        return False
    if post['kind'] != 'news' and post.get('category') not in NOTICE_CATEGORIES:
        return False
    slides = post.get('slides') or [{}]
    if post['kind'] == 'news' and not COMPLETE_SUMMARY.search(str(slides[0].get('body', ''))):
        return False
    if post.get('source_photo_keys', {}).get('0') or post.get('illustration_keys', {}).get('0'):
        return False
    if not valid_review(post):
        return False
    proof = post['visual_review']
    if proof.get('images') or not proof.get('assets'):
        return False
    created = parse_date(post.get('created_at'))
    return bool(created and (at or now()) - created >= NEWS_CARD_AFTER)


def image_reason(post, items=None, at=None):
    if post.get('status') in ('published', 'publishing', 'uncertain'):
        return None
    if items is not None and retired_scene(post, items):
        return 'article_scene_retired'
    if not content_image(post) and not news_card(post, at):
        return 'awaiting_content_visual'
    return None
