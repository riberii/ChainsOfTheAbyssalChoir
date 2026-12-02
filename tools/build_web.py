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
    """Inject fullscreen-ready 16:9 viewport, touch CSS, and Chrome Fullscreen button."""
    idx = web_dir / "index.html"
    if not idx.is_file():
        return
    html = idx.read_text(encoding="utf-8", errors="ignore")
    mobile_meta = '<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover">'
    if "user-scalable=no" not in html and "<head>" in html:
        html = html.replace("<head>", f"<head>\n{mobile_meta}", 1)
    touch_css = (
        "<style>"
        "html,body{margin:0 !important;padding:0 !important;width:100% !important;height:100% !important;"
        "overflow:hidden !important;touch-action:none;-webkit-user-select:none;user-select:none;"
        "overscroll-behavior:none;background:#08040e !important;}"
        "#canvas,canvas.emscripten{position:fixed !important;inset:0 !important;margin:auto !important;"
        "touch-action:none;max-width:100vw !important;max-height:100vh !important;"
        "width:min(100vw,calc(100vh * 16 / 9)) !important;height:min(100vh,calc(100vw * 9 / 16)) !important;"
        "object-fit:contain !important;display:block !important;}"
        "#fs-btn{position:fixed;right:12px;bottom:12px;z-index:9999;background:rgba(18,12,32,0.82);"
        "color:#e8dcf8;border:1px solid #9e7ad8;border-radius:6px;padding:6px 11px;font:12px sans-serif;"
        "cursor:pointer;opacity:0.75;transition:opacity 0.2s;}"
        "#fs-btn:hover{opacity:1.0;}"
        "</style>"
    )
    if "touch-action:none" not in html and "</head>" in html:
        html = html.replace("</head>", f"{touch_css}\n</head>", 1)
    fs_script = (
        '<button id="fs-btn" type="button" title="Toggle Fullscreen">&#x26F6; Fullscreen</button>'
        "<script>"
        "(function(){var b=document.getElementById('fs-btn');"
        "if(!b)return;"
        "function sync(){b.style.display=document.fullscreenElement?'none':'block';}"
        "b.addEventListener('click',function(e){e.stopPropagation();"
        "var el=document.documentElement;if(el.requestFullscreen){el.requestFullscreen().catch(function(){});}});"
        "document.addEventListener('fullscreenchange',sync);sync();})();"
        "</script>"
    )
    if 'id="fs-btn"' not in html and "</body>" in html:
        html = html.replace("</body>", f"{fs_script}\n</body>", 1)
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
