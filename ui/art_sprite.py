"""Illustrated character "standees" for the combat/title renderer (R2 art pass).

The eight classes are drawn from cut-out anime key art (``Assets/Art/models/<class>.png``, produced by
``tools/extract_art.py``). This module turns one of those images plus the live Restraint list into a ready-to-blit
surface, and reports the click/hover rectangles for each restraint so the existing "hover a restraint and press E to
struggle" interaction keeps working exactly as it did with the procedural sprites.

If a model image is missing, ``paint_art_sprite`` returns ``None`` and the caller falls back to the procedural painter.
No pygame state is touched at import time.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

import pygame

try:
    from core.cosmetics import get_skin
except Exception:  # noqa: BLE001 - optional cosmetics fallback
    get_skin = None

Color = tuple[int, int, int]

# display height (px at ch.scale == 0.52, the three-hero formation) and float height per class
ART_PROFILE: dict[str, tuple[float, float]] = {
    "warrior": (300.0, 0.0), "tank": (300.0, 0.0), "rogue": (300.0, 0.0), "witch": (306.0, 0.0),
    "vampire": (300.0, 0.0), "dragonkin": (300.0, 0.0),
    "fallen_angel": (330.0, 10.0),   # floats slightly: chained, but not grounded
    "kitsune": (246.0, 44.0),        # bust-up art: hovers on foxfire instead of standing
}
AURA: dict[str, Color] = {
    "warrior": (255, 150, 104), "tank": (124, 172, 255), "rogue": (118, 230, 168), "witch": (184, 124, 255),
    "fallen_angel": (214, 96, 255), "kitsune": (255, 172, 92), "vampire": (255, 72, 118), "dragonkin": (255, 124, 56),
}
THORN: Color = (22, 12, 30)
THORN_EDGE: Color = (130, 56, 170)
THORN_TIP: Color = (230, 92, 168)
RUNE: Color = (196, 128, 255)
RUNE_HI: Color = (240, 214, 255)
IRON_HI: Color = (206, 204, 228)

# (x0, y0, x1, y1) fractions of the standee box, per restraint kind (several rects allowed)
HIT_FRACTIONS: dict[str, list[tuple[float, float, float, float]]] = {
    "gothic_chains": [(0.12, 0.40, 0.88, 0.70)],
    "crown_of_thorns": [(0.22, 0.00, 0.78, 0.17)],
    "sacred_rune_bindings": [(0.00, 0.55, 0.30, 0.74), (0.70, 0.55, 1.00, 0.74), (0.05, 0.93, 0.95, 1.00)],
    "shadow_thorn_vines": [(0.18, 0.70, 0.82, 0.97)],
}


# Body anchors as fractions of the standee box (x, y), measured on the shipped key art. Only the Fallen Angel is ever
# restrained in play, so only she has a measured table; every other class falls back to GENERIC (head/torso estimates).
ANCHORS: dict[str, dict[str, Any]] = {
    "fallen_angel": {"mouth": (0.550, 0.201), "eyes": ((0.515, 0.152), (0.603, 0.176)),
                     "neck": (0.535, 0.246), "torso": (0.515, 0.340), "waist": (0.515, 0.440),
                     "halo": (0.525, 0.045),
                     "wrist_l": (0.215, 0.350), "wrist_r": (0.705, 0.405),
                     "feet": ((0.40, 0.885), (0.58, 0.895)),
                     "shoulder_l": (0.30, 0.275), "shoulder_r": (0.70, 0.285)},
}
GENERIC_ANCHORS: dict[str, Any] = {"mouth": (0.50, 0.215), "eyes": ((0.46, 0.18), (0.54, 0.18)),
                                   "neck": (0.50, 0.255), "torso": (0.50, 0.360), "waist": (0.50, 0.455),
                                   "halo": (0.50, 0.045),
                                   "wrist_l": (0.14, 0.45), "wrist_r": (0.86, 0.45),
                                   "feet": ((0.40, 0.94), (0.60, 0.94)),
                                   "shoulder_l": (0.30, 0.28), "shoulder_r": (0.70, 0.28)}


def anchors_for(key: str) -> dict[str, Any]:
    return ANCHORS.get(key, GENERIC_ANCHORS)


def hit_fractions(key: str, anc: Optional[dict[str, Any]] = None) -> dict[str, list[tuple[float, float, float, float]]]:
    """Hover rectangles (x0, y0, x1, y1 as fractions of the standee box) aligned to ``anc`` (or class default)."""
    a = anc if anc is not None else anchors_for(key)
    mx, my = a["mouth"]
    (e1x, e1y), (e2x, e2y) = a["eyes"]
    wl, wr = a["wrist_l"], a["wrist_r"]
    f1, f2 = a["feet"]
    nx, ny = a.get("neck", (0.50, 0.25))
    tx, ty = a.get("torso", (0.50, 0.34))
    wx, wy = a.get("waist", (0.50, 0.44))
    hx, hy = a.get("halo", (0.50, 0.045))
    sl = a.get("shoulder_l", (0.31, 0.24))
    sr = a.get("shoulder_r", (0.69, 0.24))
    fcx = (f1[0] + f2[0]) * 0.5
    fcy = (f1[1] + f2[1]) * 0.5 - 0.025
    hf: dict[str, list[tuple[float, float, float, float]]] = {
        "gothic_chains": [(0.19, 0.53, 0.81, 0.71)],
        "crown_of_thorns": [(max(0.0, hx - 0.17), max(0.0, hy - 0.025), min(1.0, hx + 0.17), min(1.0, hy + 0.095))],
        "sacred_rune_bindings": [(max(0.0, wl[0] - 0.085), max(0.0, wl[1] - 0.045), min(1.0, wl[0] + 0.085), min(1.0, wl[1] + 0.045)),
                                 (max(0.0, wr[0] - 0.085), max(0.0, wr[1] - 0.045), min(1.0, wr[0] + 0.085), min(1.0, wr[1] + 0.045))],
        "shadow_thorn_vines": [(max(0.0, sl[0] - 0.22), max(0.0, sl[1] - 0.10), min(1.0, sl[0] + 0.10), min(1.0, sl[1] + 0.16)),
                               (max(0.0, sr[0] - 0.10), max(0.0, sr[1] - 0.10), min(1.0, sr[0] + 0.22), min(1.0, sr[1] + 0.16))],
        "iron_gag": [(max(0.0, mx - 0.085), max(0.0, my - 0.020), min(1.0, mx + 0.085), min(1.0, my + 0.028))],
        "blindfold": [(max(0.0, min(e1x, e2x) - 0.06), max(0.0, min(e1y, e2y) - 0.024),
                       min(1.0, max(e1x, e2x) + 0.06), min(1.0, max(e1y, e2y) + 0.020))],
        "spiked_sabatons": [(max(0.0, fcx - 0.17), max(0.0, fcy - 0.085), min(1.0, fcx + 0.17), min(1.0, fcy + 0.085))],
        "obedience_collar": [(max(0.0, nx - 0.10), max(0.0, ny - 0.035), min(1.0, nx + 0.10), min(1.0, ny + 0.038))],
        "wing_bar": [(max(0.0, tx - 0.21), max(0.0, ty - 0.11), min(1.0, tx + 0.21), min(1.0, ty + 0.05))],
        "cords": [(max(0.0, wx - 0.16), max(0.0, wy - 0.045), min(1.0, wx + 0.16), min(1.0, wy + 0.045))],
        "magic_bind": [(max(0.0, tx - 0.15), max(0.0, ty - 0.07), min(1.0, tx + 0.15), min(1.0, ty + 0.07))],
        "spotlight_bind": [(0.12, 0.85, 0.88, 0.99)],
    }
    return hf


@dataclass
class ArtSprite:
    surf: Any
    hits: list[tuple[str, tuple[float, float, float, float]]]
    ox: float                 # feet-centre x inside ``surf``
    oy: float                 # feet y inside ``surf``
    lights: list[tuple[float, float, float, Color, int]] = field(default_factory=list)


def class_key(kind: Any) -> str:
    return str(getattr(kind, "value", kind)).lower()


def display_height(key: str, scale: float) -> float:
    base, _lift = ART_PROFILE.get(key, (300.0, 0.0))
    return max(60.0, base * (0.52 + (scale - 0.52) * 0.66) / 0.52)


def _scaled(assets: Any, rel_fx: str, size: tuple[int, int]) -> Optional[Any]:
    return assets.fx(rel_fx, (max(2, size[0]), max(2, size[1])))


_FADED: dict[tuple[int, tuple[int, int]], Any] = {}


_FX_SOFT: dict[tuple[int, tuple[int, int]], Any] = {}
_SKIN_FIG: dict[tuple[int, tuple[int, int], str], Any] = {}


def _skin_tinted_fig(fig: Any, sk: Any) -> Any:
    """Apply subtle palette tint + crystal specular highlight for a cosmetic skin (cached)."""
    if fig is None or sk is None or getattr(sk, "key", "default") == "default":
        return fig
    tint = tuple(getattr(sk, "sprite_tint", (255, 255, 255)))
    if tint == (255, 255, 255):
        return fig
    key = (id(fig), fig.get_size(), str(sk.key))
    cached = _SKIN_FIG.get(key)
    if cached is not None:
        return cached
    out = fig.copy()
    w, h = out.get_size()
    mult_surf = pygame.Surface((w, h), pygame.SRCALPHA)
    mult_surf.fill((*tint, 255))
    out.blit(mult_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    acc = getattr(sk, "shimmer_color", getattr(sk, "accent_color", (220, 220, 255)))
    rim = tuple(max(0, min(42, c // 7)) for c in acc)
    add_surf = pygame.Surface((w, h), pygame.SRCALPHA)
    add_surf.fill((*rim, 0))
    out.blit(add_surf, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
    if len(_SKIN_FIG) > 36:
        _SKIN_FIG.clear()
    _SKIN_FIG[key] = out
    return out


def _draw_angel_skin_motifs(layer: Any, ox: float, top: float, W: float, H: float,
                            anc: dict[str, Any], sk: Any, t: float) -> None:
    """Render floating skin-themed crystal diamonds & twin halo filigree around the Fallen Angel."""
    if not pygame.get_init():
        return
    hcol = getattr(sk, "halo_color", (212, 184, 255)) if sk is not None else (212, 184, 255)
    scol = getattr(sk, "shimmer_color", (220, 242, 255)) if sk is not None else (220, 242, 255)
    hx, hy = _pt(ox, top, W, H, anc.get("halo", (0.50, 0.045)))
    try:
        # Outer luminous filigree arcs behind crown
        rw, rh = max(16, int(W * 0.42)), max(8, int(H * 0.075))
        ring_rect = pygame.Rect(int(hx - rw // 2), int(hy - rh // 2), rw, rh)
        pygame.draw.ellipse(layer, (*hcol, 130), ring_rect, 1)
        # Orbiting crystal diamonds along left/right wingtips & waist
        for idx, (ax, ay, rad, spd) in enumerate((
            (-0.34, 0.22, 6, 1.8), (0.34, 0.24, 6, 1.6),
            (-0.28, 0.56, 5, 2.2), (0.29, 0.58, 5, 2.0),
            (0.0, 0.03, 5, 2.4),
        )):
            px = ox + W * ax + math.cos(t * spd + idx) * 4.0
            py = top + H * ay + math.sin(t * spd * 1.1 + idx) * 5.0
            d = rad
            pts = [(int(px), int(py - d)), (int(px + d * 0.7), int(py)),
                   (int(px), int(py + d)), (int(px - d * 0.7), int(py))]
            pygame.draw.polygon(layer, (*hcol, 165), pts)
            pygame.draw.polygon(layer, (*scol, 230), pts, 1)
    except Exception:  # noqa: BLE001
        pass


def _blit_glow_fx(layer: Any, im: Any, cx: float, cy: float, max_w: float, max_h: float) -> None:
    """Blit an FX sprite with radially feathered edges & additive blend so no crop rectangle ever shows."""
    if im is None:
        return
    mw, mh = im.get_size()
    if mw <= 0 or mh <= 0:
        return
    sc = min(max_w / mw, max_h / mh)
    nw, nh = max(4, int(mw * sc)), max(4, int(mh * sc))
    key = (id(im), (nw, nh))
    soft = _FX_SOFT.get(key)
    if soft is None:
        scaled = pygame.transform.smoothscale(im, (nw, nh)).convert_alpha()
        mask = pygame.Surface((nw, nh), pygame.SRCALPHA)
        for step in range(10, 0, -1):
            frac = step * 0.090
            fade = max(0.0, min(1.0, (0.90 - frac) / 0.65))
            a = int(255 * (fade ** 1.4))
            r = pygame.Rect(0, 0, max(2, int(nw * frac)), max(2, int(nh * frac)))
            r.center = (nw // 2, nh // 2)
            pygame.draw.ellipse(mask, (255, 255, 255, a), r)
        scaled.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        if len(_FX_SOFT) > 48:
            _FX_SOFT.clear()
        _FX_SOFT[key] = scaled
        soft = scaled
    layer.blit(soft, (int(cx - soft.get_width() / 2), int(cy - soft.get_height() / 2)))


def _faded_bottom(fig: Any, frac: float = 0.10) -> Any:
    """Copy of ``fig`` whose lowest ``frac`` dissolves to transparent, so a cut-out never ends in a hard line."""
    key = (id(fig), fig.get_size())
    hit = _FADED.get(key)
    if hit is not None:
        return hit
    w, h = fig.get_size()
    out = fig.copy()
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    mask.fill((255, 255, 255, 255))
    start = int(h * (1.0 - frac))
    for y in range(start, h):
        a = int(255 * (1.0 - (y - start) / max(1, h - start)) ** 1.3)
        pygame.draw.line(mask, (255, 255, 255, a), (0, y), (w, y))
    out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    if len(_FADED) > 40:
        _FADED.clear()
    _FADED[key] = out
    return out


def _aura(layer: Any, cx: float, cy: float, rx: float, ry: float, col: Color, alpha: int) -> None:
    """Soft layered ellipse glow (alpha-blended so it also works on a transparent layer)."""
    for i in range(7):
        f = 1.0 - i / 7.0
        a = int(alpha * (0.10 + 0.55 * (1 - f)) / 3.2)
        r = pygame.Rect(0, 0, int(rx * 2 * (0.55 + 0.45 * f)), int(ry * 2 * (0.55 + 0.45 * f)))
        r.center = (int(cx), int(cy))
        tmp = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.ellipse(tmp, (*col, max(0, min(255, a))), tmp.get_rect())
        layer.blit(tmp, r.topleft)


def _thorn_crown(layer: Any, box_w: float, ox: float, top: float, ratio: float, shake: float, t: float) -> None:
    cx, cy = ox + math.sin(t * 40) * shake * 2.0, top + box_w * 0.05
    rx, ry = box_w * 0.27, box_w * 0.07
    pts = []
    for i in range(40):
        a = i / 40 * math.tau
        pts.append((cx + math.cos(a) * rx, cy + math.sin(a) * ry))
    pygame.draw.lines(layer, THORN, True, pts, 5)
    pygame.draw.lines(layer, THORN_EDGE, True, pts, 2)
    spikes = 14 if ratio > 0.35 else 8
    for i in range(spikes):
        a = i / spikes * math.tau + 0.2
        px, py = cx + math.cos(a) * rx, cy + math.sin(a) * ry
        ln = (7 + 4 * math.sin(i * 2.3)) * (0.6 + 0.4 * ratio)
        tip = (px + math.cos(a) * ln, py + math.sin(a) * ln * 1.15 - 4)
        pygame.draw.polygon(layer, THORN_TIP, [(px - 2, py), (px + 2, py), tip])
    # a few crimson beads where the briars bite
    for i in range(3):
        a = 2.4 + i * 1.7
        pygame.draw.circle(layer, (255, 96, 120), (int(cx + math.cos(a) * rx), int(cy + math.sin(a) * ry)), 2)


def _rune_cuff(layer: Any, x: float, y: float, r: float, ratio: float, t: float, phase: float) -> None:
    glow = pygame.Surface((int(r * 5), int(r * 5)), pygame.SRCALPHA)
    for i in range(5):
        pygame.draw.circle(glow, (*RUNE, 16 + i * 6), glow.get_rect().center, int(r * (2.4 - i * 0.35)))
    layer.blit(glow, (int(x - glow.get_width() / 2), int(y - glow.get_height() / 2)))
    pygame.draw.circle(layer, (40, 20, 70), (int(x), int(y)), int(r))
    pygame.draw.circle(layer, RUNE, (int(x), int(y)), int(r), 2)
    pygame.draw.circle(layer, RUNE_HI, (int(x), int(y)), int(r * 0.62), 1)
    n = 6 if ratio > 0.4 else 4
    for i in range(n):
        a = phase + t * 0.9 + i / n * math.tau
        pygame.draw.line(layer, RUNE_HI, (x + math.cos(a) * r * 0.7, y + math.sin(a) * r * 0.7),
                         (x + math.cos(a) * r * 1.25, y + math.sin(a) * r * 1.25), 1)


def _floor_seal(layer: Any, cx: float, cy: float, rx: float, ratio: float, t: float) -> None:
    ry = rx * 0.17
    for k, w in ((1.0, 2), (0.78, 1)):
        r = pygame.Rect(0, 0, int(rx * 2 * k), int(ry * 2 * k))
        r.center = (int(cx), int(cy))
        pygame.draw.ellipse(layer, (*RUNE, 190), r, w)
    n = 8
    for i in range(n):
        a = t * 0.5 + i / n * math.tau
        x, y = cx + math.cos(a) * rx * 0.89, cy + math.sin(a) * ry * 0.89
        pygame.draw.circle(layer, RUNE_HI, (int(x), int(y)), 2 if ratio > 0.4 else 1)


def _vines(layer: Any, W: float, H: float, top: float, ox: float, ratio: float, shake: float, t: float) -> None:
    rng = random.Random(7)
    for v in range(2):
        side = -1 if v == 0 else 1
        phase = rng.random() * 6.0 + v
        pts = []
        steps = 26
        for i in range(steps + 1):
            f = i / steps
            y = top + H * (0.97 - 0.27 * f)
            x = ox + side * W * (0.16 - 0.05 * f) + math.sin(f * 11.0 + phase + t * 1.4) * W * 0.07 + math.sin(t * 45) * shake * 2.0
            pts.append((x, y))
        pygame.draw.lines(layer, THORN, False, pts, 7)
        pygame.draw.lines(layer, THORN_EDGE, False, pts, 2)
        for i in range(1, len(pts), 2):
            x, y = pts[i]
            d = -1 if i % 4 == 1 else 1
            pygame.draw.polygon(layer, THORN_TIP, [(x, y), (x + d * 9, y - 5), (x + d * 3, y + 2)])


def _chains(assets: Any, layer: Any, W: float, H: float, top: float, ox: float, ratio: float, shake: float, t: float) -> None:
    j = math.sin(t * 38) * shake * 3.0
    specs = [("chain_ring_red_b", 1.05, 0.40, 0.58), ("chain_silver_diagonal", 0.78, 0.42, 0.56), ("chain_silver_tangle", 0.62, 0.20, 0.80)]
    n = 3 if ratio > 0.6 else 2 if ratio > 0.3 else 1
    for name, wf, hf, yc in specs[:n]:
        size = (int(W * wf), int(H * hf))
        im = _scaled(assets, name, size)
        if im is None:
            # procedural fallback: a taut iron band
            r = pygame.Rect(0, 0, int(W * wf), int(H * 0.1))
            r.center = (int(ox), int(top + H * yc))
            pygame.draw.ellipse(layer, IRON_HI, r, 3)
            continue
        layer.blit(im, (int(ox - im.get_width() / 2 + j), int(top + H * yc - im.get_height() / 2)))


def _pt(ox: float, top: float, W: float, H: float, f: tuple[float, float]) -> tuple[float, float]:
    return ox + (f[0] - 0.5) * W, top + f[1] * H


def _gag(layer: Any, ox: float, top: float, W: float, H: float, a: dict[str, Any], ratio: float, shake: float, t: float) -> None:
    """Iron bit strapped across the mouth: dark leather band, riveted iron plate, straps running back to the ears."""
    mx, my = _pt(ox, top, W, H, a["mouth"])
    mx += math.sin(t * 38) * shake * 1.5
    half = W * 0.075
    _aura(layer, mx, my, W * 0.12, H * 0.04, IRON_HI, 80)
    for sgn in (-1, 1):
        a0, a1 = (mx + sgn * half, my), (mx + sgn * (half + W * 0.09), my - H * 0.014)
        pygame.draw.line(layer, THORN, a0, a1, 5)
        pygame.draw.line(layer, IRON_HI, a0, a1, 1)
    band = pygame.Rect(int(mx - half), int(my - H * 0.012), int(half * 2), max(6, int(H * 0.024)))
    pygame.draw.rect(layer, (24, 18, 34), band, border_radius=3)
    pygame.draw.rect(layer, IRON_HI, band, 1, border_radius=3)
    plate = pygame.Rect(0, 0, max(8, int(W * 0.052)), max(8, int(H * 0.030)))
    plate.center = (int(mx), int(my))
    pygame.draw.rect(layer, (150, 150, 178), plate, border_radius=2)
    pygame.draw.rect(layer, (236, 236, 250), plate, 1, border_radius=2)
    for dx in (-0.016, 0.016):
        pygame.draw.circle(layer, (60, 56, 80), (int(mx + dx * W), int(my)), max(1, int(W * 0.005)))
    if ratio < 0.35:   # a cracked plate when it is about to give
        pygame.draw.line(layer, (30, 20, 40), (plate.left + 2, plate.top + 1), (plate.right - 3, plate.bottom - 2), 1)


def _blindfold(layer: Any, ox: float, top: float, W: float, H: float, a: dict[str, Any], ratio: float, shake: float, t: float) -> None:
    """A band of woven shadow across both eyes, following the tilt of the head."""
    (x1, y1), (x2, y2) = (_pt(ox, top, W, H, e) for e in a["eyes"])
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    ext = W * 0.05
    px, py = -uy, ux
    th = H * 0.013
    jit = math.sin(t * 40) * shake * 1.5
    A = (x1 - ux * ext + jit, y1 - uy * ext)
    B = (x2 + ux * ext + jit, y2 + uy * ext)
    poly = [(A[0] + px * th, A[1] + py * th), (B[0] + px * th, B[1] + py * th),
            (B[0] - px * th, B[1] - py * th), (A[0] - px * th, A[1] - py * th)]
    _aura(layer, (A[0] + B[0]) / 2, (A[1] + B[1]) / 2, W * 0.16, H * 0.05, (150, 110, 214), 90)
    pygame.draw.polygon(layer, (20, 12, 32), poly)
    pygame.draw.polygon(layer, (150, 110, 214), poly, 2)
    mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
    flick = 0.6 + 0.4 * math.sin(t * 3.0)
    pygame.draw.line(layer, (int(150 + 90 * flick), int(110 + 80 * flick), 255), (mid[0] - ux * W * 0.05, mid[1] - uy * W * 0.05),
                     (mid[0] + ux * W * 0.05, mid[1] + uy * W * 0.05), 2)
    tie = (B[0] + ux * W * 0.02, B[1] + uy * W * 0.02)
    for sgn in (0.0, 1.0):
        pygame.draw.line(layer, (20, 12, 32), tie, (tie[0] + W * (0.035 + 0.02 * sgn), tie[1] + H * (0.05 + 0.03 * sgn) + math.sin(t * 2 + sgn) * 2), 3)


def _sabatons(layer: Any, ox: float, top: float, W: float, H: float, a: dict[str, Any], ratio: float, shake: float, t: float) -> None:
    """Solid steel ankle bands with short red-tipped barbs along the outer edge."""
    for fx, fy in a["feet"]:
        x, y = _pt(ox, top, W, H, (fx, fy))
        x += math.sin(t * 36) * shake * 1.5
        _aura(layer, x, y, W * 0.12, H * 0.04, (214, 120, 96), 70)
        band = pygame.Rect(0, 0, max(16, int(W * 0.14)), max(9, int(H * 0.036)))
        band.center = (int(x), int(y))
        pygame.draw.ellipse(layer, (86, 78, 108), band)
        pygame.draw.ellipse(layer, (22, 16, 30), band, 3)
        pygame.draw.ellipse(layer, IRON_HI, band.inflate(-6, -4), 1)
        spikes = 5 if ratio > 0.4 else 3
        for i in range(spikes):
            f = (i + 0.5) / spikes
            sx = band.left + band.width * f
            sy = band.centery - band.height * 0.5 * math.sin(f * math.pi) + 1
            tip = (sx + (f - 0.5) * 8, sy - H * 0.020)
            pygame.draw.polygon(layer, (230, 110, 96), [(sx - 2, sy + 1), (sx + 2, sy + 1), tip])


def _wing_thorns(layer: Any, ox: float, top: float, W: float, H: float, a: dict[str, Any], ratio: float, shake: float, t: float) -> None:
    """Barbed vines sprouting from the shoulder blades where wings would be."""
    for side, key in ((-1, "shoulder_l"), (1, "shoulder_r")):
        sx, sy = _pt(ox, top, W, H, a[key])
        for v in range(2):
            pts = []
            steps = 22
            for i in range(steps + 1):
                f = i / steps
                x = sx + side * W * (0.03 + 0.30 * f) + math.sin(f * 9.0 + v * 2.0 + t * 1.4) * W * 0.012 + math.sin(t * 45) * shake * 2.0
                y = sy + v * H * 0.05 - H * 0.20 * math.sin(f * math.pi * 0.62) + math.sin(f * 7.0 + t * 1.1 + side) * H * 0.010
                pts.append((x, y))
            pygame.draw.lines(layer, THORN, False, pts, 6)
            pygame.draw.lines(layer, THORN_EDGE, False, pts, 2)
            for i in range(2, len(pts), 3):
                x, y = pts[i]
                d = -1 if (i // 3) % 2 else 1
                pygame.draw.polygon(layer, THORN_TIP, [(x, y), (x + side * 8, y + d * 7), (x + side * 2, y + d * 1)])


def _art_piece(assets: Any, folder: str, name: str, size: tuple[int, int]) -> Optional[Any]:
    if assets is None or not hasattr(assets, "image"):
        return None
    return assets.image(f"Art/{folder}/{name}.png", (max(4, int(size[0])), max(4, int(size[1]))))


def _blit_fit(layer: Any, im: Any, cx: float, cy: float, max_w: float, max_h: float,
              shake: float = 0.0, t: float = 0.0) -> None:
    if im is None:
        return
    iw, ih = im.get_size()
    if iw <= 0 or ih <= 0:
        return
    k = min(max_w / iw, max_h / ih)
    nw, nh = max(4, int(iw * k)), max(4, int(ih * k))
    if (nw, nh) != (iw, ih):
        im = pygame.transform.smoothscale(im, (nw, nh))
    jx = math.sin(t * 42.0) * shake * 2.5 if shake > 0.02 else 0.0
    layer.blit(im, (int(cx - nw / 2 + jx), int(cy - nh / 2)))


def _collar_art(assets: Any, core_charge: int, ratio: float, shake: float) -> Optional[Any]:
    if assets is not None and hasattr(assets, "sheet_frames"):
        frames = assets.sheet_frames("collar_states")
        if frames:
            if ratio < 0.32:
                idx = 4
            elif core_charge >= 70 or shake > 0.35:
                idx = 3
            elif core_charge >= 40:
                idx = 2
            elif ratio < 0.70:
                idx = 1
            else:
                idx = 0
            return frames[min(idx, len(frames) - 1)]
    return _art_piece(assets, "restraints", "obedience_collar", (72, 48))


def _paint_angel_back_devices(assets: Any, layer: Any, ox: float, feet_y: float, W: float, H: float,
                              a: dict[str, Any], live_kinds: set[str], dev_ctx: dict[str, Any], t: float) -> None:
    """Layer non-explicit wing, halo, plate and Disruptor Core art behind the Fallen Angel figure."""
    top = feet_y - H
    v51 = dev_ctx.get("v51") or {}
    devs = v51.get("devices") or {}
    core_charge = int(dev_ctx.get("core_charge", 0))
    feather_stage = int(dev_ctx.get("feather_stage", 0))
    tail_mass = int(dev_ctx.get("tail_mass", 1))
    awakened = bool(dev_ctx.get("awakened", False))
    stab = int(v51.get("halo_stability", 100))

ANGEL_HD_ANCHORS: dict[str, dict[str, Any]] = {
    # Standing crystal-wave stance (pose_calm.png 431x700)
    "pose_calm": {
        "mouth": (0.520, 0.118), "eyes": ((0.485, 0.095), (0.555, 0.095)),
        "neck": (0.505, 0.150), "torso": (0.535, 0.245), "waist": (0.550, 0.340),
        "halo": (0.495, 0.032),
        "wrist_l": (0.275, 0.565), "wrist_r": (0.585, 0.145),
        "feet": ((0.460, 0.925), (0.560, 0.925)),
        "shoulder_l": (0.370, 0.195), "shoulder_r": (0.640, 0.195),
    },
    # Upright clasped-hands stance with white-violet wings (pose_idle.png 423x700)
    "pose_idle": {
        "mouth": (0.535, 0.138), "eyes": ((0.500, 0.114), (0.570, 0.114)),
        "neck": (0.520, 0.172), "torso": (0.565, 0.265), "waist": (0.575, 0.345),
        "halo": (0.530, 0.042),
        "wrist_l": (0.515, 0.355), "wrist_r": (0.625, 0.370),
        "feet": ((0.490, 0.935), (0.590, 0.935)),
        "shoulder_l": (0.400, 0.205), "shoulder_r": (0.670, 0.205),
    },
    # Wide winged battle/restrained stance (pose_restrained.png 467x700)
    "pose_restrained": {
        "mouth": (0.515, 0.172), "eyes": ((0.482, 0.146), (0.552, 0.146)),
        "neck": (0.510, 0.202), "torso": (0.545, 0.295), "waist": (0.555, 0.385),
        "halo": (0.505, 0.055),
        "wrist_l": (0.305, 0.305), "wrist_r": (0.785, 0.450),
        "feet": ((0.305, 0.935), (0.735, 0.930)),
        "shoulder_l": (0.390, 0.235), "shoulder_r": (0.675, 0.235),
    },
}


def _select_angel_pose(assets: Any, dev_ctx: dict[str, Any], live_kinds: set[str]) -> tuple[Optional[Any], str]:
    """Select an upright or kneeling HD Fallen Angel pose (avoids outstretched T-pose)."""
    if assets is None or not hasattr(assets, "image"):
        return None, ""
    v51 = dev_ctx.get("v51") or {}
    core_charge = int(dev_ctx.get("core_charge", 0))
    tail_mass = int(dev_ctx.get("tail_mass", 1))
    tail_form = str(dev_ctx.get("tail_form", "NORMAL") or "NORMAL")
    pinned = tail_mass >= 32 or tail_form in ("SPIKED", "CRYSTALLINE")
    if pinned or len(live_kinds) >= 3:
        pose_name = "pose_restrained"
    elif core_charge >= 40 or v51.get("override") or bool(dev_ctx.get("awakened", False)):
        pose_name = "pose_idle"
    else:
        pose_name = "pose_calm"
    im = assets.image(f"Art/Characters/FallenAngel/{pose_name}.png")
    if im is None and pose_name != "pose_idle":
        pose_name = "pose_idle"
        im = assets.image(f"Art/Characters/FallenAngel/{pose_name}.png")
    return im, pose_name


def _paint_angel_back_devices(assets: Any, layer: Any, ox: float, feet_y: float, W: float, H: float,
                              a: dict[str, Any], live_kinds: set[str], dev_ctx: dict[str, Any], t: float) -> None:
    """Layer non-explicit wing, halo, plate, lattice, tether and Disruptor Core art behind the Fallen Angel figure."""
    top = feet_y - H
    v51 = dev_ctx.get("v51") or {}
    devs = v51.get("devices") or {}
    core_charge = int(dev_ctx.get("core_charge", 0))
    feather_stage = int(dev_ctx.get("feather_stage", 0))
    tail_mass = int(dev_ctx.get("tail_mass", 1))
    awakened = bool(dev_ctx.get("awakened", False))
    stab = int(v51.get("halo_stability", 100))
    interf = int(v51.get("core_interference", 0))
    tether_tens = max(v51.get("tether_tension") or [0.0])

    # Device 6: Equilibrium Plates & Celestial Tether beneath feet (always equipped)
    disc_im = _art_piece(assets, "Devices/EquilibriumPlates", "plate_disc_hd", (int(W * 0.94), int(W * 0.34)))
    if disc_im is not None:
        _blit_fit(layer, disc_im, ox, feet_y - H * 0.02, W * 0.92, H * 0.14)
    if "spotlight_bind" in live_kinds or abs(float(v51.get("plate_balance", 0.0))) >= 15.0 or (devs.get("plates") or {}).get("active"):
        plates_im = _art_piece(assets, "devices", "plates", (int(W * 0.92), int(W * 0.42)))
        _blit_fit(layer, plates_im, ox, feet_y - H * 0.02, W * 0.92, H * 0.22)
    if tether_tens > 0.5 or (devs.get("tether") or {}).get("active"):
        teth = _art_piece(assets, "Devices/CelestialTether", "tether_whip", (int(W * 0.72), int(H * 0.46)))
        _blit_fit(layer, teth, ox - W * 0.34, feet_y - H * 0.24, W * 0.68, H * 0.44)

    if "spotlight_bind" in live_kinds:
        pillar = _art_piece(assets, "fx", "halo_pillar", (int(W * 1.1), int(H * 0.98)))
        _blit_fit(layer, pillar, ox, top + H * 0.50, W * 1.10, H * 0.96)

    # Device 2: Halo-Tails & Wings behind shoulder blades (pose_idle/pose_restrained already have built-in wings)
    sh_y = top + H * ((a["shoulder_l"][1] + a["shoulder_r"][1]) * 0.5)
    tail_form = str(dev_ctx.get("tail_form", "NORMAL") or "NORMAL")
    has_builtin_wings = bool(dev_ctx.get("builtin_wings"))
    if tail_form == "CRYSTALLINE":
        if not has_builtin_wings:
            wing_im = _art_piece(assets, "wings", "wings_spread", (int(W * 1.25), int(H * 0.44)))
            _blit_fit(layer, wing_im, ox, sh_y + H * 0.04, W * 1.22, H * 0.40)
        _blit_glow_fx(layer, _art_piece(assets, "wings", "wings_energy", (int(W * 1.25), int(H * 0.44))),
                      ox, sh_y + H * 0.04, W * 1.22, H * 0.40)
        crys_im = _art_piece(assets, "fx", "fx_crystal_cluster_hd", (int(W * 0.72), int(H * 0.36)))
        _blit_glow_fx(layer, crys_im, ox, top + H * 0.55, W * 0.72, H * 0.34)
        burst_im = _art_piece(assets, "fx", "fx_crystal_burst_hd", (int(W * 0.85), int(H * 0.30)))
        _blit_glow_fx(layer, burst_im, ox, top + H * 0.46, W * 0.82, H * 0.28)
    elif not has_builtin_wings:
        if tail_form == "SPIKED" or "shadow_thorn_vines" in live_kinds or "wing_bar" in live_kinds:
            wing_im = _art_piece(assets, "wings", "wings_barbed", (int(W * 1.25), int(H * 0.42)))
        elif awakened or core_charge >= 70:
            wing_im = _art_piece(assets, "wings", "wings_spread", (int(W * 1.25), int(H * 0.42)))
            _blit_glow_fx(layer, _art_piece(assets, "wings", "wings_energy", (int(W * 1.25), int(H * 0.42))),
                          ox, sh_y + H * 0.04, W * 1.22, H * 0.40)
        elif feather_stage >= 3 or tail_mass >= 8:
            wing_im = _art_piece(assets, "wings", "wings_spread", (int(W * 1.25), int(H * 0.42)))
        else:
            wing_im = (_art_piece(assets, "Characters/FallenAngel/Feathers", "wings_hd", (int(W * 1.24), int(H * 0.44)))
                       or _art_piece(assets, "wings", "wings_folded", (int(W * 1.22), int(H * 0.40))))
        _blit_fit(layer, wing_im, ox, sh_y + H * 0.04, W * 1.22, H * 0.40)

    # Feather growth accents when V5.1 feather stage > 0 or tails grown; crimson aura if shredding (F4+)
    if feather_stage >= 4:
        _aura(layer, ox, sh_y + H * 0.05, W * 0.55, H * 0.24, (230, 60, 120), 120)
    f_idx = min(3, max(feather_stage - 1, (int(math.log2(max(1, tail_mass))) - 1) if tail_mass > 1 else -1))
    if f_idx >= 0:
        f_im = _art_piece(assets, "wings", f"feather_stage_{f_idx}", (int(W * 0.36), int(H * 0.22)))
        _blit_fit(layer, f_im, ox - W * 0.36, sh_y + H * 0.10, W * 0.34, H * 0.22)

    # Device 3: Oathbound Circlet / Halo crown (cracks when stability < 75% or override active)
    hx, hy = _pt(ox, top, W, H, a.get("halo", (0.50, 0.045)))
    bob = math.sin(t * 2.2) * 2.0
    crown_key = "halo_crown_cracked" if (v51.get("override") or stab < 75) else "halo_crown_0"
    halo_crown = _art_piece(assets, "Devices/OathboundCirclet", crown_key, (int(W * 0.46), int(H * 0.16)))
    if halo_crown is not None:
        _blit_fit(layer, halo_crown, hx, hy + bob, W * 0.44, H * 0.14)
    elif stab > 0:
        halo_im = _art_piece(assets, "wings", "halo_ring", (int(W * 0.56), int(H * 0.14)))
        _blit_fit(layer, halo_im, hx, hy + bob, W * 0.54, H * 0.13)

    # Device 5: Seraphic Containment Lattice orb when interference > 0 or Magic Bind/Lattice active
    if interf > 0 or "magic_bind" in live_kinds or (devs.get("lattice") or {}).get("active"):
        if interf >= 40:
            _aura(layer, ox - W * 0.30, top + H * 0.42, W * 0.20, H * 0.14, (255, 80, 140), 115)
        lat_im = _art_piece(assets, "Devices/SeraphicLattice", "lattice_wheel_hd", (int(W * 0.42), int(W * 0.42)))
        _blit_fit(layer, lat_im, ox - W * 0.30, top + H * 0.42, W * 0.38, H * 0.22)

    # Device 1: Orbiting Disruptor Core cylinder (glows stronger at >=40%, erupts at >=100%..500%)
    if core_charge >= 100:
        _aura(layer, ox, top + H * 0.38, W * 0.42, H * 0.28, (255, 76, 132), 140)
        erupt = _art_piece(assets, "fx", "fx_pillar_eruption_hd", (int(W * 0.60), int(H * 0.55)))
        _blit_glow_fx(layer, erupt, ox, top + H * 0.46, W * 0.55, H * 0.48)
    elif core_charge >= 40:
        _aura(layer, ox + W * 0.29, top + H * 0.56, W * 0.11, H * 0.11, (96, 214, 230), 65 + min(150, int(core_charge)))
    core_im = _art_piece(assets, "devices", "disruptor_core", (int(W * 0.20), int(H * 0.20)))
    _blit_fit(layer, core_im, ox + W * 0.29, top + H * 0.56 + math.sin(t * 2.8) * 3.0, W * 0.19, H * 0.19)


def _draw_restraint_tethers(layer: Any, ox: float, top: float, feet_y: float, W: float, H: float,
                            anc: dict[str, Any], live_kinds: set[str], dev_ctx: dict[str, Any],
                            live_restraints: Sequence[Any], t: float) -> None:
    """Draw luminous arcane tether links & stress sparks connecting active Angel restraints."""
    if not pygame.get_init() or not live_kinds:
        return
    defiance = int(dev_ctx.get("defiance", 0) or 0)
    tightness = int(dev_ctx.get("tightness", 0) or 0)
    unbreakable = defiance >= 100
    pulse = 0.55 + 0.45 * math.sin(t * (5.2 if unbreakable else 3.0))
    link_col = ((255, 224, 130) if unbreakable else
                (148, 228, 255) if defiance >= 60 else
                (235, 92, 138) if tightness >= 2 else (178, 122, 245))
    try:
        # Ether tether arcs from wrists down to floor containment seal
        if "sacred_rune_bindings" in live_kinds:
            wxl, wyl = _pt(ox, top, W, H, anc["wrist_l"])
            wxr, wyr = _pt(ox, top, W, H, anc["wrist_r"])
            for wx, wy, fx in ((wxl, wyl, ox - W * 0.24), (wxr, wyr, ox + W * 0.24)):
                midx = (wx + fx) * 0.5 + math.sin(t * 2.4 + wx) * 4.0
                midy = (wy + feet_y - 4) * 0.5 + 10.0
                pts = [(int(wx), int(wy)), (int(midx), int(midy)), (int(fx), int(feet_y - 4))]
                pygame.draw.lines(layer, (*link_col, int(110 + 75 * pulse)), False, pts, 2)
                pygame.draw.circle(layer, (*link_col, int(180 * pulse)), (int(midx), int(midy)), 3)
        # Collar resonance thread down to chest/waist core anchor
        if "obedience_collar" in live_kinds:
            nx, ny = _pt(ox, top, W, H, anc.get("neck", (0.505, 0.150)))
            wx, wy = _pt(ox, top, W, H, anc.get("waist", (0.55, 0.34)))
            pygame.draw.line(layer, (*link_col, int(125 + 65 * pulse)), (int(nx), int(ny)), (int(wx), int(wy)), 1)
        # Fracturing sparkles on any strained / damaged restraint
        for r in live_restraints:
            ratio = float(getattr(r, "ratio", 1.0))
            shake = float(getattr(r, "shake", 0.0))
            if ratio < 0.72 or shake > 0.05 or unbreakable:
                kv = getattr(r.kind, "value", str(r.kind))
                pt_pos = None
                if kv == "sacred_rune_bindings":
                    pt_pos = _pt(ox, top, W, H, anc["wrist_l"])
                elif kv == "obedience_collar":
                    pt_pos = _pt(ox, top, W, H, anc.get("neck", (0.505, 0.150)))
                elif kv == "iron_gag":
                    pt_pos = _pt(ox, top, W, H, anc["mouth"])
                elif kv == "blindfold":
                    pt_pos = _pt(ox, top, W, H, anc["eyes"][0])
                elif kv == "spiked_sabatons":
                    pt_pos = _pt(ox, top, W, H, anc["feet"][0])
                if pt_pos is not None:
                    sx = pt_pos[0] + math.sin(t * 7.5 + len(kv)) * 8.0
                    sy = pt_pos[1] - 4.0 + math.cos(t * 6.0) * 5.0
                    d = 5 if (unbreakable or shake > 0.05) else 4
                    pts = [(int(sx), int(sy - d)), (int(sx + d * 0.7), int(sy)),
                           (int(sx), int(sy + d)), (int(sx - d * 0.7), int(sy))]
                    pygame.draw.polygon(layer, (255, 240, 175, 220) if unbreakable else (*link_col, 210), pts)
    except Exception:  # noqa: BLE001
        pass


def paint_art_sprite(assets: Any, kind: Any, scale: float, restraints: Sequence[Any], t: float,
                     phase: float = 0.0, blood: int = 0, heat: int = 0,
                     device_state: Optional[dict[str, Any]] = None,
                     skin_key: str = "default",
                     force_pose: Optional[str] = None) -> Optional[ArtSprite]:
    """Compose the standee. ``restraints`` are renderer ``Restraint`` objects (kind.value, ratio, shake, broken)."""
    key = class_key(kind)
    dev_ctx = device_state or {}
    live = [r for r in restraints if not getattr(r, "broken", False)]
    live_kinds = {getattr(r.kind, "value", str(r.kind)) for r in live}
    pose_name = ""
    if key == "fallen_angel":
        if force_pose and assets is not None and hasattr(assets, "image"):
            forced = assets.image(f"Art/Characters/FallenAngel/{force_pose}.png")
            if forced is not None:
                model, pose_name = forced, force_pose
            else:
                model, pose_name = _select_angel_pose(assets, dev_ctx, live_kinds)
        else:
            model, pose_name = _select_angel_pose(assets, dev_ctx, live_kinds)
        if model is None:
            model = assets.model(key) if assets is not None else None
    else:
        model = assets.model(key) if assets is not None else None
    if model is None:
        return None
    base_h, lift = ART_PROFILE.get(key, (300.0, 0.0))
    H = display_height(key, scale)
    mw, mh = model.get_size()
    W = min(H * 0.85, H * mw / mh) if key == "fallen_angel" else (H * mw / mh)
    if key == "fallen_angel" and pose_name:
        fig = assets.image(f"Art/Characters/FallenAngel/{pose_name}.png", (max(8, int(W)), max(8, int(H))))
    else:
        fig = assets.image(f"Art/models/{key}.png", (max(8, int(W)), max(8, int(H))))
    if fig is None:
        return None
    pad_x, pad_top, pad_bot = int(W * 0.34), 30, 18
    LWp, LHp = int(W + pad_x * 2), int(H + pad_top + pad_bot)
    layer = pygame.Surface((LWp, LHp), pygame.SRCALPHA)
    ox = LWp / 2.0
    feet_y = pad_top + H          # figure box bottom
    lift_px = lift * (H / base_h)
    aura = AURA.get(key, (200, 160, 255))
    sk = get_skin(skin_key) if get_skin is not None else None
    if sk is not None and skin_key and skin_key != "default":
        aura = tuple(int((aura[i] * 0.25 + sk.accent_color[i] * 0.75)) for i in range(3))  # type: ignore[assignment]
        fig = _skin_tinted_fig(fig, sk)
    elif sk is not None and key == "fallen_angel":
        aura = sk.halo_color
    anc = ANGEL_HD_ANCHORS.get(pose_name, anchors_for(key)) if key == "fallen_angel" and pose_name else anchors_for(key)
    core_charge = int(dev_ctx.get("core_charge", 0))
    # glow behind the figure (stronger when the heroine is strained)
    strain = 0.0 if not live else 1.0 - min(r.ratio for r in live)
    acol = (255, 70, 110) if strain > 0.55 else aura
    _aura(layer, ox, feet_y - H * 0.50, W * 0.62, H * 0.52, acol, 125 + int(70 * strain))
    _aura(layer, ox, feet_y - 4, W * 0.55, W * 0.10, aura, 155)       # floor pool
    if key == "fallen_angel":
        dev_ctx = dict(dev_ctx, builtin_wings=pose_name in ("pose_idle", "pose_restrained"))
        _paint_angel_back_devices(assets, layer, ox, feet_y, W, H, anc, live_kinds, dev_ctx, t)
        _draw_angel_skin_motifs(layer, ox, feet_y - H, W, H, anc, sk, t)
    layer.blit(_faded_bottom(fig, 0.16 if key == 'kitsune' else 0.07), (int(ox - W / 2), int(feet_y - H)))
    # --- restraints & active equipment overlays -----------------------------------------------------------
    top = feet_y - H
    v51_devs = (dev_ctx.get("v51") or {}).get("devices") or {}
    if key == "fallen_angel":
        cal_vals = (dev_ctx.get("v51") or {}).get("calibration") or [0, 0, 0]
        uncal = sum(1 for x in cal_vals if x >= 3) < 3
        if uncal or (v51_devs.get("harness") or {}).get("active"):
            tx, ty = _pt(ox, top, W, H, anc.get("torso", (0.50, 0.32)))
            _blit_fit(layer, _art_piece(assets, "devices", "harness", (int(W * 0.34), int(H * 0.20))),
                      tx, ty + H * 0.02, W * 0.34, H * 0.20)
        if uncal or (v51_devs.get("belt") or {}).get("active"):
            wx, wy = _pt(ox, top, W, H, anc.get("waist", (0.50, 0.42)))
            _blit_fit(layer, _art_piece(assets, "devices", "belt", (int(W * 0.34), int(H * 0.12))),
                      wx, wy, W * 0.34, H * 0.12)
    for r in live:
        kv = getattr(r.kind, "value", str(r.kind))
        ratio = float(getattr(r, "ratio", 1.0))
        shake = float(getattr(r, "shake", 0.0))
        if kv == "gothic_chains":
            _chains(assets, layer, W, H, top, ox, ratio, shake, t)
            gchain = _art_piece(assets, "restraints", "gothic_chains", (int(W * 0.65), int(H * 0.18)))
            _blit_fit(layer, gchain, ox, top + H * 0.62, W * 0.62, H * 0.17, shake, t)
        elif kv == "crown_of_thorns":
            crown_im = _art_piece(assets, "restraints", "crown_of_thorns", (int(W * 0.34), int(H * 0.12)))
            if crown_im is not None:
                hx, hy = _pt(ox, top, W, H, anc.get("halo", (0.50, 0.05)))
                _blit_fit(layer, crown_im, hx, hy + H * 0.035, W * 0.34, H * 0.12, shake, t)
            else:
                _thorn_crown(layer, W, ox, top, ratio, shake, t)
        elif kv == "sacred_rune_bindings":
            wxl, wyl = _pt(ox, top, W, H, anc["wrist_l"])
            _rune_cuff(layer, wxl, wyl, W * 0.055, ratio, t, 0.0)
            wxr, wyr = _pt(ox, top, W, H, anc["wrist_r"])
            _rune_cuff(layer, wxr, wyr, W * 0.055, ratio, t, 1.7)
            cuff_im = _art_piece(assets, "restraints", "manacles", (int(W * 0.28), int(H * 0.10)))
            if cuff_im is not None:
                cw, ch_im = cuff_im.get_size()
                if cw > ch_im * 1.35:
                    left_cuff = cuff_im.subsurface(pygame.Rect(0, 0, cw // 2, ch_im))
                    right_cuff = cuff_im.subsurface(pygame.Rect(cw - cw // 2, 0, cw // 2, ch_im))
                    _blit_fit(layer, left_cuff, wxl, wyl, W * 0.13, H * 0.065, shake, t)
                    _blit_fit(layer, right_cuff, wxr, wyr, W * 0.13, H * 0.065, shake, t)
                else:
                    _blit_fit(layer, cuff_im, wxl, wyl, W * 0.14, H * 0.065, shake, t)
                    _blit_fit(layer, cuff_im, wxr, wyr, W * 0.14, H * 0.065, shake, t)
            _floor_seal(layer, ox, feet_y - 3, W * 0.5, ratio, t)
        elif kv == "shadow_thorn_vines":
            _wing_thorns(layer, ox, top, W, H, anc, ratio, shake, t)
        elif kv == "iron_gag":
            gag_im = _art_piece(assets, "restraints", "iron_gag", (int(W * 0.14), int(H * 0.055)))
            if gag_im is not None:
                mx, my = _pt(ox, top, W, H, anc["mouth"])
                _blit_fit(layer, gag_im, mx, my, W * 0.13, H * 0.05, shake, t)
            else:
                _gag(layer, ox, top, W, H, anc, ratio, shake, t)
        elif kv == "blindfold":
            bf_im = _art_piece(assets, "restraints", "blindfold", (int(W * 0.18), int(H * 0.06)))
            if bf_im is not None:
                (e1x, e1y), (e2x, e2y) = (_pt(ox, top, W, H, e) for e in anc["eyes"])
                _blit_fit(layer, bf_im, (e1x + e2x) * 0.5, (e1y + e2y) * 0.5, W * 0.17, H * 0.055, shake, t)
            else:
                _blindfold(layer, ox, top, W, H, anc, ratio, shake, t)
        elif kv == "spiked_sabatons":
            sab_im = _art_piece(assets, "restraints", "spiked_sabatons", (int(W * 0.34), int(H * 0.22)))
            if sab_im is not None:
                f1, f2 = (_pt(ox, top, W, H, f) for f in anc["feet"])
                sw_im, sh_im = sab_im.get_size()
                if abs(f1[0] - f2[0]) > W * 0.20 and sw_im >= 16:
                    left_boot = sab_im.subsurface(pygame.Rect(0, 0, sw_im // 2, sh_im))
                    right_boot = sab_im.subsurface(pygame.Rect(sw_im - sw_im // 2, 0, sw_im // 2, sh_im))
                    _blit_fit(layer, left_boot, f1[0], f1[1] - H * 0.06, W * 0.17, H * 0.18, shake, t)
                    _blit_fit(layer, right_boot, f2[0], f2[1] - H * 0.06, W * 0.17, H * 0.18, shake, t)
                else:
                    _blit_fit(layer, sab_im, (f1[0] + f2[0]) * 0.5, (f1[1] + f2[1]) * 0.5 - H * 0.05, W * 0.28, H * 0.19, shake, t)
            else:
                _sabatons(layer, ox, top, W, H, anc, ratio, shake, t)
        elif kv == "obedience_collar":
            nx, ny = _pt(ox, top, W, H, anc.get("neck", (0.505, 0.150)))
            if core_charge >= 70:
                _aura(layer, nx, ny, W * 0.09, H * 0.035, (186, 110, 255), 140)
            col_im = _collar_art(assets, core_charge, ratio, shake)
            _blit_fit(layer, col_im, nx, ny, W * 0.15, H * 0.055, shake, t)
        elif kv == "cords":
            wx, wy = _pt(ox, top, W, H, anc.get("waist", (0.515, 0.440)))
            cord_im = _art_piece(assets, "restraints", "cords", (int(W * 0.32), int(H * 0.09)))
            _blit_fit(layer, cord_im, wx, wy, W * 0.32, H * 0.09, shake, t)
        elif kv == "wing_bar":
            crest = _art_piece(assets, "devices", "wing_crest", (int(W * 0.42), int(H * 0.18)))
            tx, ty = _pt(ox, top, W, H, anc.get("torso", (0.515, 0.310)))
            _blit_fit(layer, crest, tx, ty - H * 0.03, W * 0.42, H * 0.16, shake, t)
        elif kv == "magic_bind":
            seal = _art_piece(assets, "fx", "rune_seal_active", (int(W * 0.32), int(H * 0.14)))
            tx, ty = _pt(ox, top, W, H, anc.get("torso", (0.515, 0.340)))
            _blit_fit(layer, seal, tx, ty, W * 0.30, H * 0.14, shake, t)
        elif kv == "spotlight_bind":
            _floor_seal(layer, ox, feet_y - 3, W * 0.56, ratio, t)
    if key == "fallen_angel" and live:
        _draw_restraint_tethers(layer, ox, top, feet_y, W, H, anc, live_kinds, dev_ctx, live, t)
    # hits: offsets from the feet point, in px (aligned to active pose anchors `anc`)
    hits: list[tuple[str, tuple[float, float, float, float]]] = []
    for kv, rects in hit_fractions(key, anc).items():
        for (x0, y0, x1, y1) in rects:
            hits.append((kv, ((x0 - 0.5) * W, y0 * H - H - lift_px, (x1 - x0) * W, (y1 - y0) * H)))
    lights = [(0.0, -H * 0.55 - lift_px, H * 0.55, aura, 2)]
    sp = ArtSprite(layer, hits, ox, feet_y, lights)
    sp.lift = lift_px  # type: ignore[attr-defined]
    return sp
