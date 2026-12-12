"""Windows Stage 6.5-B only. Never invoke the full Stage 0-6 regression."""
from run_master_full import run_gate

if __name__ == "__main__":
    raise SystemExit(run_gate(install_only=True))
