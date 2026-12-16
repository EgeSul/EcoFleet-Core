"""API sözleşme anlık görüntüsünü (docs/api_surface.json) günceller.

Kullanım (yalnızca API yüzeyi kasıtlı olarak değiştiğinde):
    python scripts/update_contract.py
"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))

from core.contract import api_surface  # noqa: E402


def main() -> int:
    surface = api_surface()
    target = os.path.join(ROOT, "docs", "api_surface.json")
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(surface, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"Sözleşme güncellendi: {len(surface)} yol")
    return 0


if __name__ == "__main__":
    sys.exit(main())
