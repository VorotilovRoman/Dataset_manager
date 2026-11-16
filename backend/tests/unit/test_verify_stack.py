"""Frontend HTTP identity checks: no false PASS for an unrelated site."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from verify_stack import VerificationError, assert_frontend_html  # noqa: E402


@pytest.fixture
def project_html():
    return (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_correct_frontend_markup_is_accepted(project_html):
    assert_frontend_html(200, project_html)


@pytest.mark.parametrize("status,html", [
    (200, '<html><div id="root"></div></html>'),
    (200, '<html><title>Another project</title><div id="root"></div><script src="/src/main.tsx"></script></html>'),
    (200, '<html><title>Image Dataset Manager</title><div id="root"></div></html>'),
    (404, '<html><title>Image Dataset Manager</title><div id="root"></div><script src="/src/main.tsx"></script></html>'),
])
def test_wrong_frontend_is_rejected(status, html):
    with pytest.raises(VerificationError, match="Port 5173"):
        assert_frontend_html(status, html)


def test_frontend_verify_requests_html_instead_of_json(monkeypatch, project_html):
    """Regression: Vite can return 404 for its index when Accept=application/json."""
    import json
    import verify_stack

    class FakeResponse:
        def __init__(self, status, content):
            self.status = status
            self._content = content.encode('utf-8')

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return self._content

    requested_headers = []

    def vite_aware_urlopen(req, timeout=10):
        url = req.full_url
        accept = req.get_header('Accept')
        requested_headers.append((url, accept))
        if url == 'http://127.0.0.1:5173/':
            # Replicate Vite's HTML fallback content negotiation.
            if accept != 'text/html':
                return FakeResponse(404, 'Not Found')
            return FakeResponse(200, project_html)
        if url.endswith('/health/live'):
            return FakeResponse(200, json.dumps({'status': 'alive'}))
        if url.endswith('/health/ready'):
            return FakeResponse(200, json.dumps({'status': 'ready'}))
        if url.endswith('/storage/status'):
            if not req.get_header('Authorization'):
                from urllib.error import HTTPError
                raise HTTPError(url, 401, 'Unauthorized', {}, None)
            return FakeResponse(200, json.dumps({
                'mode': 'sql', 'provider': 'sqlite', 'state': 'ready', 'schema_version': 1,
            }))
        if url.endswith('/storage/self-test'):
            return FakeResponse(200, json.dumps({
                'ok': True, 'metadata_valid': True, 'binary_valid': True,
                'sha256': 'a' * 64,
                'checks': ['metadata_write_read', 'binary_write_read', 'sha256_equality', 'cleanup'],
            }))
        raise AssertionError(f'Unexpected HTTP request: {url}')

    monkeypatch.setattr(verify_stack, 'urlopen', vite_aware_urlopen)
    result = verify_stack.verify(
        'http://127.0.0.1:8000', 'http://127.0.0.1:5173',
        {'API_TOKEN': 'test-token-value-with-minimum-length',
         'STORAGE_MODE': 'sql', 'DATABASE_URL': 'sqlite:///./data/idm.sqlite3'},
    )
    assert result['frontend_http'] == 'passed'
    assert ('http://127.0.0.1:5173/', 'text/html') in requested_headers
    assert all(accept == 'application/json' for url, accept in requested_headers
               if url.startswith('http://127.0.0.1:8000/'))
