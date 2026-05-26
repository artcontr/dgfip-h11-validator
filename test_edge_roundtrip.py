"""
Round-trip sur les 10 XML edge générés :
  parse → rebuild → valide XSD. Confirme que le générateur peut reproduire
  ses propres outputs (stabilité du canonical).
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_roundtrip import test_one

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"


def main() -> int:
    files = sorted(OUT.glob("edge_*.xml"))
    if not files:
        print("No edge XML found — run edge_cases.py first.")
        return 1
    all_ok = True
    for f in files:
        ok = test_one(f)
        all_ok = all_ok and ok
    print("\n" + ("[ALL ROUND-TRIP PASS]" if all_ok else "[SOME FAILED]"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
