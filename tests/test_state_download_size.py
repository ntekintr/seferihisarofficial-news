"""28 Dec 2026: every job downloaded all 9,651 old copies of the state file.

Restore took up to 295 s and persist met its five-minute limit, so research
runs were cancelled and the 08:30 publication window passed without a run.
"""
import sqlite3
import subprocess
from contextlib import closing

import pytest

from seferihisar import state_git

REF = f'refs/heads/{state_git.BRANCH}'


def run(folder, *args):
    return subprocess.run(['git', *args], cwd=folder, check=True, capture_output=True).stdout.decode().strip()


def write(path, value):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS notes (value TEXT)')
        db.execute('INSERT INTO notes VALUES (?)', (value,))


def values(path):
    with closing(sqlite3.connect(path)) as db:
        return [row[0] for row in db.execute('SELECT value FROM notes ORDER BY rowid')]


@pytest.fixture
def job(tmp_path, monkeypatch):
    """A new runner with an empty checkout, against one real Git remote."""
    from seferihisar import historical_visuals
    monkeypatch.setattr(state_git, 'validate_state', lambda path: None)
    monkeypatch.setattr(historical_visuals, 'recover', lambda path, git: 0)
    monkeypatch.setattr(state_git, 'RETRY_DELAYS', ())
    for name in ('STATE_WRITE_TOKEN', 'GIT_DIR', 'GIT_WORK_TREE'):
        monkeypatch.delenv(name, raising=False)
    remote = tmp_path / 'remote.git'
    remote.mkdir()
    run(remote, 'init', '--bare', '-q')

    def start(name):
        folder = tmp_path / name
        folder.mkdir()
        run(folder, 'init', '-q')
        run(folder, 'remote', 'add', 'origin', remote.as_uri())
        monkeypatch.chdir(folder)
        return folder

    start.remote = remote
    return start


def test_a_job_downloads_only_the_latest_state_and_the_remote_keeps_its_history(job, tmp_path):
    state = tmp_path / 'first.sqlite'
    job('writer')
    for number in range(4):
        write(state, str(number))
        state_git.persist(state)
    assert run(job.remote, 'rev-list', '--count', REF) == '4'

    reader = job('reader')
    copy = reader / 'state.sqlite'
    state_git.restore(copy)
    assert values(copy) == ['0', '1', '2', '3']
    assert run(reader, 'rev-list', '--count', 'FETCH_HEAD') == '1'

    # The separate persist job starts from an empty checkout as well.
    keeper = job('keeper')
    write(copy, 'new')
    state_git.persist(copy)
    assert run(keeper, 'rev-list', '--count', 'FETCH_HEAD') == '1'
    write(copy, 'newer')
    state_git.persist(copy)  # A second checkpoint in the same job.
    assert run(job.remote, 'rev-list', '--count', REF) == '6'
    last = job('last') / 'state.sqlite'
    state_git.restore(last)
    assert values(last) == ['0', '1', '2', '3', 'new', 'newer']


def test_a_concurrent_writer_is_still_never_overwritten(job, tmp_path, monkeypatch):
    state = tmp_path / 'first.sqlite'
    write(state, 'base')
    job('writer')
    state_git.persist(state)

    job('other')
    old_head = state_git.remote_head()
    write(state, 'theirs')
    state_git.persist(state)
    winner = run(job.remote, 'rev-parse', REF)

    monkeypatch.setattr(state_git, 'remote_head', lambda: old_head)
    write(state, 'ours')
    with pytest.raises(subprocess.CalledProcessError):
        state_git.persist(state)
    assert run(job.remote, 'rev-parse', REF) == winner