"""Optional browser localStorage persistence bridge for Emscripten / pygbag web builds.

On desktop platforms every call is a harmless no-op. In a browser (``sys.platform == "emscripten"``),
small JSON state (Ascension profile, settings, leaderboard) is mirrored to ``window.localStorage``
so progress survives page refreshes on desktop and mobile browsers.
"""
from __future__ import annotations

import sys
from pathlib import Path

IS_WEB = sys.platform == "emscripten"


def _local_storage():
    if not IS_WEB:
        return None
    try:
        import platform  # pygbag exposes browser window via platform.window
        return getattr(platform.window, "localStorage", None)
    except Exception:  # noqa: BLE001
        return None


def sync_from_browser(path: Path, key: str) -> None:
    """If running in browser and localStorage has ``key``, hydrate ``path`` before loading."""
    ls = _local_storage()
    if ls is None:
        return
    try:
        val = ls.getItem(f"cotac_{key}")
        if val:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(val), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def sync_to_browser(path: Path, key: str) -> None:
    """If running in browser, persist ``path`` contents into ``window.localStorage``."""
    ls = _local_storage()
    if ls is None or not path.exists():
        return
    try:
        ls.setItem(f"cotac_{key}", path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
