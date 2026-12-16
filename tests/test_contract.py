"""Sözleşme testleri: API yüzeyi kasıtlı olmadan değişmez; arayüz yalnızca var olan uçları çağırır."""
import json
import os
import re
import glob

from core.contract import api_surface, path_matches
from tests.support import ROOT_DIR  # noqa: F401 (önce: yol ayarını yapar)


def _snapshot():
    with open(os.path.join(ROOT_DIR, "docs", "api_surface.json"), encoding="utf-8") as handle:
        return json.load(handle)


def test_api_surface_matches_the_committed_snapshot():
    current = api_surface()
    expected = _snapshot()
    added = sorted(set(current) - set(expected))
    removed = sorted(set(expected) - set(current))
    changed = sorted(p for p in set(current) & set(expected) if current[p] != expected[p])
    assert not (added or removed or changed), (
        f"API yüzeyi değişti. eklenen={added} kaldırılan={removed} değişen={changed}. "
        "Kasıtlıysa: python scripts/update_contract.py"
    )


def _ui_api_paths():
    paths = set()
    for source in glob.glob(os.path.join(ROOT_DIR, "EcoFleet.UI", "src", "**", "*.*"), recursive=True):
        if not source.endswith((".vue", ".js")):
            continue
        text = open(source, encoding="utf-8").read()
        for match in re.finditer(r"apiFetch\(\s*[`'\"]([^`'\"]+)[`'\"]", text):
            raw = re.sub(r"\$\{[^}]*\}", "{id}", match.group(1))
            paths.add(raw.split("?", 1)[0])
    return sorted(paths)


def test_every_endpoint_the_ui_calls_exists_in_the_api():
    api_paths = list(api_surface().keys())
    ui_paths = _ui_api_paths()
    assert ui_paths, "Arayüzde apiFetch çağrısı bulunamadı; tarama bozulmuş olabilir"
    missing = [path for path in ui_paths if not path_matches(path, api_paths)]
    assert missing == [], f"Arayüz var olmayan uçları çağırıyor: {missing}"
