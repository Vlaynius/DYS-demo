"""Tüm otomatik testleri çalıştırır ve tez için rapor üretir (Windows ve Linux).

    python scripts/run_tests.py

Çıktılar (reports/ klasörü):
  test_sonuclari_<zaman>.txt   ayrıntılı çıktı (her testin sonucu)
  test_ozeti_<zaman>.md        tezde kullanılabilecek özet tablo
  coverage_html_<zaman>/       satır satır kod kapsamı raporu
"""
import os
import platform
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
OMIT = "*/migrations/*,*/tests/*,*/tests.py"
SOURCES = "accounts,documents,audit,core,analytics"


def run(*args):
    result = subprocess.run(
        [sys.executable, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV
    )
    return result.returncode, (result.stdout + result.stderr).strip()


def main():
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    sys.path.insert(0, str(ROOT))
    import django

    django.setup()
    from django.conf import settings

    engine = settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1]
    info = {
        "Tarih": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
        "İşletim sistemi": platform.platform(),
        "İşlemci": platform.processor() or platform.machine(),
        "Python": platform.python_version(),
        "Django": django.get_version(),
        "Veritabanı": engine + (f" {sqlite3.sqlite_version}" if engine == "sqlite3" else ""),
    }

    sections = []
    code, out = run("manage.py", "check")
    sections.append(("Django sistem kontrolü", out))
    code, out = run("manage.py", "makemigrations", "--check", "--dry-run")
    sections.append(("Model / migration tutarlılık kontrolü", out + ("" if code == 0 else "\nUYARI: Modellerde migration'a yansımamış değişiklik var.")))

    started = time.perf_counter()
    test_code, test_out = run("-m", "coverage", "run", f"--source={SOURCES}", "manage.py", "test", "--verbosity", "2")
    elapsed = time.perf_counter() - started
    sections.append(("Birim ve entegrasyon testleri", test_out))

    _, cov_report = run("-m", "coverage", "report", f"--omit={OMIT}")
    sections.append(("Kod kapsamı (coverage)", cov_report))
    _, cov_total = run("-m", "coverage", "report", f"--omit={OMIT}", "--format=total")
    run("-m", "coverage", "html", f"--omit={OMIT}", "-d", str(reports / f"coverage_html_{stamp}"))

    ran = re.search(r"Ran (\d+) tests? in ([\d.]+)s", test_out)
    failed = re.search(r"FAILED \(([^)]*)\)", test_out)
    total = int(ran.group(1)) if ran else 0
    counts = {k: int(v) for k, v in re.findall(r"(failures|errors|skipped)=(\d+)", failed.group(1))} if failed else {}
    bad = counts.get("failures", 0) + counts.get("errors", 0)
    results = re.findall(r"^(test_\w+) \(([\w.]+)\)\s*\n?(.*?)\.\.\. (ok|FAIL|ERROR|skipped.*)$", test_out, re.M | re.S)

    txt = reports / f"test_sonuclari_{stamp}.txt"
    with txt.open("w", encoding="utf-8") as fh:
        fh.write("DYS otomatik test raporu\n")
        for key, value in info.items():
            fh.write(f"{key:<16}: {value}\n")
        for title, body in sections:
            fh.write("\n" + "-" * 70 + f"\n>> {title}\n" + "-" * 70 + "\n" + body + "\n")

    status = "BAŞARILI" if test_code == 0 else "BAŞARISIZ"
    md = reports / f"test_ozeti_{stamp}.md"
    lines = [
        "# DYS otomatik test özeti",
        "",
        "| Bilgi | Değer |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in info.items()],
        f"| Çalıştırılan test sayısı | {total} |",
        f"| Başarılı | {total - bad - counts.get('skipped', 0)} |",
        f"| Başarısız / hatalı | {counts.get('failures', 0)} / {counts.get('errors', 0)} |",
        f"| Test süresi | {ran.group(2) if ran else '?'} sn (kapsam ölçümüyle toplam {elapsed:.1f} sn) |",
        f"| Kod kapsamı | %{cov_total.strip() or '?'} |",
        f"| Genel sonuç | **{status}** |",
        "",
        "## Test bazında sonuçlar",
        "",
        "| Test | Açıklama | Sonuç |",
        "|---|---|---|",
    ]
    for name, cls, doc, result in results:
        description = " ".join(doc.split()).replace("|", "/")
        # cls: "paket.modul.SinifAdi.test_adi" (Python 3.11+) veya "paket.modul.SinifAdi"
        parts = cls.split(".")
        class_name = parts[-2] if parts[-1] == name else parts[-1]
        lines.append(f"| `{class_name}.{name}` | {description} | {result} |")
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(txt.read_text(encoding="utf-8"))
    print(f"\nGenel sonuç: {status} ({total} test, {bad} başarısız/hatalı)")
    print(f"Ayrıntılı rapor : {txt}")
    print(f"Özet (tez için) : {md}")
    print(f"Kapsam raporu   : {reports / f'coverage_html_{stamp}' / 'index.html'}")
    return test_code


if __name__ == "__main__":
    sys.exit(main())
