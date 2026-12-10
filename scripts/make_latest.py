"""Sürüm manifesti (latest.json) üretir. Uygulamalar bunu okuyarak güncellenir.
Kullanım: python scripts/make_latest.py <asset klasörü> <çıktı>"""
import hashlib
import json
import pathlib
import sys
import time

root = pathlib.Path(__file__).resolve().parents[1]
ver = (root / "VERSION").read_text().strip()
a, b, c = (int(x) for x in ver.split("."))
assets = pathlib.Path(sys.argv[1])
base = f"https://github.com/lViRTuSl/YeniKapi/releases/download/v{ver}/"
notes_file = root / "CHANGELOG.md"


def info(name):
    p = assets / name
    if not p.exists():
        sys.exit(f"eksik dosya: {p}")
    return {"url": base + name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "size": p.stat().st_size}


def notes():
    if not notes_file.exists():
        return ""
    out, on = [], False
    for line in notes_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            if on:
                break
            on = line[3:].strip().lstrip("v").startswith(ver)
            continue
        if on:
            out.append(line)
    return "\n".join(out).strip()


apk = info(f"YeniKapi-{ver}.apk")
setup = info(f"YeniKapi-Setup-{ver}.exe")
portable = info(f"YeniKapi-Windows-{ver}-portable.zip")
doc = {
    "version": ver, "date": time.strftime("%Y-%m-%d"), "notes": notes(),
    "android": {"versionCode": a * 10000 + b * 100 + c, "apk": apk["url"], "sha256": apk["sha256"], "size": apk["size"]},
    "windows": {"setup": setup["url"], "sha256": setup["sha256"], "size": setup["size"],
                "portable": portable["url"], "portable_sha256": portable["sha256"]},
}
pathlib.Path(sys.argv[2]).write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(doc, ensure_ascii=False, indent=2))
