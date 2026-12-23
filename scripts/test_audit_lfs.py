from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from audit_git_history import scan_chunk
from audit_lfs import verify


class PayloadAudit(TestCase):
    def test_binary_utf16_and_chunk_boundary(self):
        token = "ghp_" + "a" * 36
        self.assertIn("GitHub access token", scan_chunk(token.encode("utf-16-le")))
        with TemporaryDirectory() as root:
            path = Path(root) / "fixture"
            data = bytes(1024 * 1024 - 2) + token.encode()
            path.write_bytes(data)
            self.assertEqual(verify(path, sha256(data).hexdigest()), {"GitHub access token"})
            path.write_bytes(bytes(100))
            self.assertEqual(verify(path, sha256(data).hexdigest()), {"SHA256 mismatch"})
