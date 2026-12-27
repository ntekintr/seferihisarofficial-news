"""27 Dec 2026: a picture's own SHA-256 read like a Meta token.

Four Seferihisar research runs in a row (16:02-17:32) stopped with
"credential-like content". The duty-pharmacy story's file digest is part of
the public panel, stays the same all day, and any digest with `eaa` near its
start matched the token rule: about 3 pictures in 1,000.
"""
import json

import pytest

from seferihisar.security import assert_no_secrets, contains_secret, validate_public

DIGEST = '0eaa' + '1b2c3d4e5f' * 6
META = 'EAA' + 'Gm0PZBx7Kq' * 6


@pytest.mark.parametrize('digest', [DIGEST, 'eaa' + 'a1' * 30 + 'b', '12345678901eaa' + '0f' * 25])
def test_a_file_digest_on_the_panel_is_no_credential(digest, tmp_path):
    assert len(digest) == 64
    record = {'pharmacy_story': {'status': 'prepared', 'assets': ['media/a/story-1.jpg'],
                                 'sha256': {'media/a/story-1.jpg': digest}}}
    assert_no_secrets(record)
    (tmp_path / 'data.json').write_text(json.dumps(record), encoding='utf-8')
    validate_public(tmp_path)


@pytest.mark.parametrize('text', [
    META, META.lower(), 'https://example.org/?x=' + META, 'x%3D' + META,
    # Only a complete, separate, lower-case 64-character digest is spared.
    DIGEST[:-1], DIGEST + '0', DIGEST.upper(), 'z' + DIGEST, DIGEST[:-1] + 'g',
    # A digest never hides a credential beside it.
    DIGEST + ' ' + META, META + '-' + DIGEST,
    # A named secret stays one, whatever it looks like.
    'access_token=' + DIGEST, 'password: ' + DIGEST, 'api_key%3D' + DIGEST, 'secret="' + DIGEST,
    'ghp_' + 'a1' * 12, '-----BEGIN PRIVATE KEY-----'])
def test_credentials_are_still_refused(text):
    assert contains_secret(text) and contains_secret({'caption': text})
    with pytest.raises(ValueError, match='credential-like'):
        assert_no_secrets({'caption': text})


def test_a_digest_equal_to_a_configured_secret_is_refused(monkeypatch):
    monkeypatch.setenv('INSTAGRAM_ACCESS_TOKEN', DIGEST)
    assert contains_secret({'sha256': DIGEST})
