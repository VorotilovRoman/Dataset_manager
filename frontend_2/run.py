"""Alternative entrypoint for PyCharm: run this file with the project root as cwd."""
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from frontend_2.app.main import main
    raise SystemExit(main())
