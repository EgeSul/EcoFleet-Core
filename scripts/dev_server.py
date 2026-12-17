"""Yerel API sunucusu: ortamı yükler, şemayı günceller, yerel yönetici hesabını hazırlar ve uvicorn'u başlatır.

Ön koşul: yerel PostgreSQL çalışıyor olmalı (bkz. docker-compose.dev.yml).
Kullanım: python scripts/dev_server.py     (adres: http://127.0.0.1:8000, API belgesi geliştirmede açıktır)
"""
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_env  # noqa: E402


def _run(script: str, env: dict) -> None:
    result = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", script)], env=env, cwd=ROOT)
    if result.returncode != 0:
        raise SystemExit(f"{script} başarısız (çıkış kodu {result.returncode}). PostgreSQL çalışıyor mu?")


def main() -> None:
    values = dev_env.ensure()
    for key, value in values.items():
        os.environ.setdefault(key, value)  # sunucu süreci de (main içe aktarılırken) aynı ortamı görür
    env = dict(os.environ)
    _run("migrate.py", env)
    _run("seed_e2e.py", env)
    os.chdir(ROOT)
    sys.path.insert(0, ROOT)
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False, env_file=None)


if __name__ == "__main__":
    main()
