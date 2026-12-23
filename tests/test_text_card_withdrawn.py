"""The photo-free news card (PR #135) is withdrawn; old state markers still load."""
from seferihisar.card_layout import CENTERED_TEXT_RETIRED, SUPPORTED, VERSION, editorial, filled_hero, prepare
from seferihisar.visual_policy import image_reason, summary


def test_post_without_picture_waits_for_a_content_visual():
    post = {'id': 'a'*24, 'kind': 'news', 'category': 'news', 'status': 'prepared',
            'created_at': '2026-12-01T08:00:00+03:00',
            'slides': [{'body': 'Tam bir özet cümlesi.'}],
            'visual_review': {'assets': {'feed': ['x']}, 'images': {}}}
    assert image_reason(post) == 'awaiting_content_visual'


def test_policy_summary_no_longer_offers_a_text_card():
    data = summary(type('S', (), {'posts': lambda self: []})())
    assert data['content_image_required'] is True
    assert data['information_card_publishable'] is False


def test_retired_v4_marker_stays_valid_but_is_never_assigned():
    assert CENTERED_TEXT_RETIRED in SUPPORTED
    old = {'status': 'published', 'card_layout': CENTERED_TEXT_RETIRED}
    assert editorial(old) and filled_hero(old)
    draft = {'status': 'prepared', 'card_layout': CENTERED_TEXT_RETIRED}
    prepare(draft)
    assert draft['card_layout'] == VERSION
