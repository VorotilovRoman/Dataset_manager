"""Configure a disposable test environment before importing the ASGI app."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("API_TOKEN", "test-token-change-me-123")
