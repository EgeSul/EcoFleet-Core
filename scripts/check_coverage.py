"""Kapsam kapısı: genel eşik ve güvenlik modülleri için daha yüksek eşik.

Kullanım (önce: pytest --cov --cov-report=json:coverage.json):
    python scripts/check_coverage.py coverage.json

Çıkış kodu: 0 eşikler sağlandı, 1 sağlanmadı.
"""
import json
import sys

OVERALL_MIN = 85.0
SECURITY_MIN = 90.0
SECURITY_MODULES = (
    "core/permissions.py",
    "core/security.py",
    "core/scope.py",
    "core/crypto.py",
    "core/deps.py",
    "core/throttle.py",
    "core/settings.py",
)


def main(argv) -> int:
    report_path = argv[1] if len(argv) > 1 else "coverage.json"
    with open(report_path, encoding="utf-8") as handle:
        report = json.load(handle)
    files = {name.replace("\\", "/"): data["summary"]["percent_covered"] for name, data in report["files"].items()}
    overall = report["totals"]["percent_covered"]
    failures = []
    if overall < OVERALL_MIN:
        failures.append(f"genel kapsam {overall:.1f}% < {OVERALL_MIN}%")
    for module in SECURITY_MODULES:
        matches = [pct for name, pct in files.items() if name.endswith(module)]
        if not matches:
            failures.append(f"{module} raporda yok")
        elif matches[0] < SECURITY_MIN:
            failures.append(f"{module} kapsamı {matches[0]:.1f}% < {SECURITY_MIN}%")
    print(f"Genel kapsam: {overall:.1f}% (eşik {OVERALL_MIN}%)")
    for module in SECURITY_MODULES:
        matches = [pct for name, pct in files.items() if name.endswith(module)]
        if matches:
            print(f"  {module}: {matches[0]:.1f}% (eşik {SECURITY_MIN}%)")
    if failures:
        print("KAPI BAŞARISIZ: " + "; ".join(failures))
        return 1
    print("Kapsam kapısı geçti.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
