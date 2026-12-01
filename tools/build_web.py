"""Stage and build a lean, mobile-ready WebAssembly (pygbag) bundle into ``build/web/``."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "build" / "web_src"
OUT_WEB = ROOT / "build" / "web"

RUNTIME_DIRS = ("core", "entities", "systems", "ui")
SKIP_ASSET_SUBDIRS = {"overhaul"}  # large source concept boards not needed at runtime


def stage_web_source() -> None:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True, exist_ok=True)

    main_src = (ROOT / "main.py").read_text(encoding="utf-8")
    (STAGE / "main.py").write_text(main_src, encoding="utf-8")

    for name in RUNTIME_DIRS:
        shutil.copytree(
            ROOT / name,
            STAGE / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )

    assets_dst = STAGE / "Assets"
    for r, dirs, files in os.walk(ROOT / "Assets"):
        rel = Path(r).relative_to(ROOT / "Assets")
        dirs[:] = [d for d in dirs if d not in SKIP_ASSET_SUBDIRS and d != "__pycache__"]
        (assets_dst / rel).mkdir(parents=True, exist_ok=True)
        for fn in files:
            if fn.endswith((".pyc", ".log", ".bak")):
                continue
            shutil.copy2(Path(r) / fn, assets_dst / rel / fn)


def patch_mobile_html(web_dir: Path) -> None:
    """Inject mobile viewport & touch-action CSS so phones/tablets don't scroll or zoom on taps."""
    idx = web_dir / "index.html"
    if not idx.is_file():
        return
    html = idx.read_text(encoding="utf-8", errors="ignore")
    mobile_meta = '<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover">'
    if "user-scalable=no" not in html:
        if "<head>" in html:
            html = html.replace("<head>", f"<head>\n{mobile_meta}", 1)
    touch_css = (
        "<style>"
        "html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden;touch-action:none;"
        "-webkit-user-select:none;user-select:none;overscroll-behavior:none;background:#08040e;}"
        "#canvas,canvas.emscripten{touch-action:none;max-width:100vw !important;max-height:100vh !important;"
        "width:min(100vw,calc(100vh * 16 / 9)) !important;height:min(100vh,calc(100vw * 9 / 16)) !important;"
        "object-fit:contain !important;}"
        "</style>"
    )
    if "touch-action:none" not in html and "</head>" in html:
        html = html.replace("</head>", f"{touch_css}\n</head>", 1)
    idx.write_text(html, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Chains of the Abyssal Choir for WebAssembly (pygbag)")
    ap.add_argument("--stage-only", action="store_true", help="Only stage build/web_src without running pygbag")
    args = ap.parse_args()

    stage_web_source()
    if args.stage_only:
        print(f"Staged web source at {STAGE}")
        return 0

    cmd = [
        sys.executable, "-m", "pygbag",
        "--build", "--disable-sound-format-error",
        "--app_name", "ChainsOfTheAbyssalChoir",
        str(STAGE),
    ]
    print("Running:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(ROOT))
    if res.returncode != 0:
        return res.returncode

    built = STAGE / "build" / "web"
    if built.is_dir():
        if OUT_WEB.exists():
            shutil.rmtree(OUT_WEB)
        shutil.copytree(built, OUT_WEB)
        patch_mobile_html(OUT_WEB)
        total_mb = sum(f.stat().st_size for f in OUT_WEB.rglob("*") if f.is_file()) / (1024 * 1024)
        print(f"Web build ready at {OUT_WEB} ({total_mb:.2f} MiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
