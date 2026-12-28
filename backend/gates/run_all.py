"""Run every gate in order: phases 0 to 5, then R1. Stop on first failure (the regression rule:
completing phase N never excuses breaking phase N-1)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def all_gates() -> list[Path]:
    return [*sorted(ROOT.glob("backend/gates/phase_*.py")), ROOT / "backend/gates/r1.py"]


if __name__ == "__main__":
    gates = all_gates()
    for gate in gates:
        print(f"\n>>> {gate.name}", flush=True)
        if subprocess.run([sys.executable, str(gate)], cwd=ROOT).returncode != 0:
            sys.exit(1)
    print(f"\nAll {len(gates)} gate(s) green.")
