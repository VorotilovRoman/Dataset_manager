"""Infrastructure verification from PyCharm Terminal: python -m app.cli self-test."""
import argparse
import json
import sys
from dataclasses import asdict

from app.core.config import get_settings
from app.services.storage_diagnostics import run_storage_self_test
from app.storage.factory import make_storage_backend


def main() -> int:
    parser = argparse.ArgumentParser(description="Image Dataset Manager infrastructure utilities")
    parser.add_argument("command", choices=["status", "self-test"])
    args = parser.parse_args()

    storage = make_storage_backend(get_settings())
    try:
        storage.initialize()
        result = asdict(storage.status()) if args.command == "status" else run_storage_self_test(storage)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"Storage operation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        storage.close()


if __name__ == "__main__":
    raise SystemExit(main())
