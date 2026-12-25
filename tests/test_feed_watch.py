"""25 Dec 2026: a silent page must raise its own alert, without the office computer."""
import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

from seferihisar import feed_watch
from seferihisar.domain import digest, parse_date
from seferihisar.feed_watch import MARKER, OWNER, daytime_hours, evaluate, notify

ROOT = Path(__file__).resolve().parents[1]
NOON = parse_date('2026-12-25T13:30:00+03:00')


def add(store, name, status='prepared', *, at, photo=True, **extra):
    post = {'id': digest(name), 'item_id': digest('item' + name), 'revision': 1, 'kind': 'news', 'category': 'news',
            'title': name, 'caption': 'Haber\n\nKaynak: kurum', 'formats': ['feed', 'story'],
            'due_at': at.isoformat(), 'created_at': at.isoformat(), **extra}
    if photo:
        post.update(source_photo_keys={'0': 'a' * 24}, visual_review={'images': {'0': 'b' * 64}})
    if status == 'published':
        post['published_at'] = at.isoformat()
    store.queue(post)
    store.db.execute('UPDATE posts SET status=? WHERE id=?', (status, post['id']))
    store.db.commit()


def problem(store, at=NOON):
    return evaluate(store.path, at)['problem']


def ago(hours, at=NOON):
    return at - timedelta(hours=hours)


def test_only_posting_hours_count_as_silence():
    evening, morning = parse_date('2026-12-24T21:30:00+03:00'), parse_date('2026-12-25T10:00:00+03:00')
    assert daytime_hours(evening, morning) == 1.5
    assert daytime_hours(parse_date('2026-12-24T23:00:00+03:00'), parse_date('2026-12-25T08:59:00+03:00')) == 0
    assert daytime_hours(parse_date('2026-12-21T09:00:00+03:00'), parse_date('2026-12-25T09:00:00+03:00')) == 52


def test_a_waiting_photo_card_on_a_silent_page_is_a_stop(store):
    add(store, 'out', 'published', at=ago(4.25))
    add(store, 'waiting', at=ago(3))
    assert problem(store) == 'feed_stuck'


def test_a_recent_post_or_a_card_that_has_just_come_due_is_not_a_stop(store):
    add(store, 'waiting', at=ago(1))
    add(store, 'out', 'published', at=ago(4.25))
    assert problem(store) is None          # its publication window is still open
    add(store, 'older', at=ago(3))
    assert problem(store) == 'feed_stuck'
    add(store, 'newest', 'published', at=ago(3.5))
    assert problem(store) is None


def test_a_story_does_not_end_the_silence_and_an_uncertain_delivery_is_not_a_post(store):
    add(store, 'out', 'published', at=ago(30))
    add(store, 'waiting', at=ago(3))
    add(store, 'story', 'published', at=ago(.5), publish_format='story')
    add(store, 'unknown', 'uncertain', at=ago(.5), published_at=ago(.5).isoformat())
    assert problem(store) == 'feed_stuck'


def test_quiet_without_a_photo_card_is_reported_only_after_a_whole_day(store):
    add(store, 'out', 'published', at=parse_date('2026-12-24T14:00:00+03:00'))
    add(store, 'bare', at=ago(20), photo=False)
    assert problem(store) is None           # 12.5 daytime hours
    assert problem(store, NOON + timedelta(minutes=30)) == 'feed_quiet_day'


def tried(store, hours, immediate, status='outside_window'):
    store.db.execute("INSERT INTO publication_checks(checked_at,mode,result) VALUES(?,'automatic',?)",
                     (ago(hours).isoformat(), json.dumps({'status': status, 'immediate': immediate})))
    store.db.commit()


def test_repeated_refusals_are_a_stop_although_newer_cards_replace_the_old_ones(store):
    # 25 Dec 2026, 16:59: ten silent hours, every waiting card younger than two.
    add(store, 'out', 'published', at=parse_date('2026-12-24T19:53:00+03:00'))
    add(store, 'young', at=ago(.5))
    tried(store, 5, 'visual_review_missing')
    tried(store, 1, 'visual_review_missing')
    assert problem(store) is None           # one recent wait for a deploy is normal
    tried(store, .5, 'visual_review_missing')
    assert problem(store) == 'feed_stuck'


def test_a_held_card_is_not_a_refusal(store):
    add(store, 'out', 'published', at=parse_date('2026-12-24T19:53:00+03:00'))
    for hours in (1.5, 1, .5):
        tried(store, hours, 'awaiting_content_visual', 'duplicate_story')
    assert problem(store) is None


def test_the_night_never_opens_an_alert(store):
    add(store, 'out', 'published', at=parse_date('2026-12-24T21:00:00+03:00'))
    add(store, 'waiting', at=parse_date('2026-12-24T21:00:00+03:00'))
    assert problem(store, parse_date('2026-12-25T08:59:00+03:00')) is None
    assert problem(store, parse_date('2026-12-25T11:59:00+03:00')) is None
    assert problem(store, parse_date('2026-12-25T12:00:00+03:00')) == 'feed_stuck'


def test_the_watch_reads_the_state_and_never_changes_it(store):
    add(store, 'waiting', at=ago(3))
    before = store.path.read_bytes()
    assert problem(store) == 'feed_stuck'   # no delivery on record at all
    assert store.path.read_bytes() == before


def result(problem_code, last=ago(5), silent=5.0):
    return {'problem': problem_code, 'last': last, 'silent_hours': silent, 'due': 2, 'photo': 1,
            'attempt': (ago(.5), ['empty', 'outside_window'])}


def issue(body, **extra):
    return {'number': 7, 'body': body, 'user': {'login': 'github-actions[bot]'}, 'state': 'open', **extra}


def test_one_alert_per_stop_repeated_daily_and_closed_by_the_next_post():
    api = Mock()
    api.call.return_value = []
    assert notify(api, result('feed_stuck'), NOON) == 'opened'
    data = api.call.call_args.kwargs['json']
    assert data['assignees'] == [OWNER] and MARKER in data['body'] and 'Hazır haber var' in data['body']
    assert '`empty`' in data['body'] and 'fotoğraflı: 1' in data['body']

    def later(outcome, at):
        api.reset_mock()
        api.call.return_value = [issue(data['body'])]
        return notify(api, outcome, at)

    assert later(result('feed_stuck', silent=9.0), NOON + timedelta(hours=4)) == 'unchanged'
    assert api.call.call_count == 1
    # Still silent: neither an emptier queue nor a weaker reason closes or repeats it.
    assert later(result(None, silent=9.0), NOON + timedelta(hours=4)) == 'unchanged'
    assert later(result('feed_quiet_day', silent=13.0), NOON + timedelta(hours=8)) == 'unchanged'
    assert later(result('feed_stuck'), parse_date('2026-12-26T03:00:00+03:00')) == 'unchanged'
    assert later(result('feed_stuck'), parse_date('2026-12-26T09:05:00+03:00')) == 'repeated'
    assert later(result(None, last=NOON, silent=.5), NOON + timedelta(minutes=30)) == 'resolved'
    assert [c.args for c in api.call.call_args_list][1:] == [('POST', 'issues/7/comments'), ('PATCH', 'issues/7')]
    assert api.call.call_args.kwargs['json'] == {'state': 'closed'}


def test_other_issues_are_never_touched_and_free_text_never_enters_one():
    api = Mock()
    api.call.return_value = [issue(MARKER, user={'login': 'someone'}), issue(MARKER, pull_request={}), issue('general alert')]
    assert notify(api, result(None), NOON) == 'healthy'
    assert notify(api, result(None, silent=1.0), NOON) == 'healthy'
    assert api.call.call_count == 2
    with pytest.raises(ValueError):
        notify(api, result('PRIVATE_PROVIDER_TEXT'), NOON)


def test_attempt_keeps_fixed_codes_only(store):
    store.db.execute("INSERT INTO publication_checks(checked_at,mode,result) VALUES(?,'automatic',?)",
                     (NOON.isoformat(), json.dumps({'status': 'visual_review_missing', 'immediate': 'Token=x y'})))
    store.db.commit()
    assert evaluate(store.path, NOON)['attempt'] == (NOON, ['visual_review_missing'])


def test_an_unreadable_state_fails_the_job_and_sends_nothing(monkeypatch, capsys):
    def broken(target):
        raise OSError('no state')
    monkeypatch.setattr(feed_watch, 'fetch_state', broken)
    monkeypatch.setattr(feed_watch, 'notify', Mock(side_effect=AssertionError))
    with pytest.raises(SystemExit):
        feed_watch.main()
    assert json.loads(capsys.readouterr().out)['error'] == 'OSError'


def test_the_workflow_runs_it_after_every_research_run_even_if_the_first_check_fails():
    flow = yaml.safe_load((ROOT / '.github/workflows/operations-watch.yml').read_text(encoding='utf-8'))
    step = next(s for s in flow['jobs']['watch']['steps'] if s.get('run') == 'python -m seferihisar.feed_watch')
    assert step['if'] == '${{ !cancelled() }}' and set(step['env']) == {'GITHUB_TOKEN'}
    research = 'Research and prepare Seferihisar content'
    assert research in flow[True]['workflow_run']['workflows']
    assert f"github.event.workflow_run.name == '{research}'" in flow['jobs']['watch']['if']
    assert flow['permissions'] == {'contents': 'read', 'actions': 'read', 'issues': 'write'}
