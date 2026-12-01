"""Extract HD Fallen Angel character sprites, wings, halos, devices, VFX and dungeon
backgrounds from the two newly uploaded dark-fantasy concept sheets into organized
transparent RGBA PNGs and 1280x720 JPGs under ``Assets/Art/``.

Registers every asset in ``Assets/Art/ART_SOURCES.json`` for provenance compliance.
"""
from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ART_DIR = ROOT / "Assets" / "Art"
ART_SOURCES = ART_DIR / "ART_SOURCES.json"

DEFAULT_UPLOAD_DIR = Path(
    r"C:/Users/Owner/.gemini/antigravity/brain/318d93f5-8703-4ad0-a336-2949897af9b4/.user_uploaded"
)
SRC_U1 = "media_1796118530624_5b219b8f.jpg"
SRC_U2 = "media_1796118537341_827e8374.jpg"


def _trim_rgba(im: Image.Image, alpha_thresh: int = 12, pad: int = 2) -> Image.Image:
    arr = np.array(im)
    ys, xs = np.where(arr[:, :, 3] > alpha_thresh)
    if len(xs) == 0 or len(ys) == 0:
        return im
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(im.width, int(xs.max()) + 1 + pad)
    y1 = min(im.height, int(ys.max()) + 1 + pad)
    return im.crop((x0, y0, x1, y1))


def _remove_bg_floodfill(
    rgb_im: Image.Image,
    tol: int = 20,
    glow_mode: bool = False,
) -> Image.Image:
    """Remove dark exterior background via border-seeded BFS while preserving dark interior armor."""
    rgb = np.array(rgb_im.convert("RGB"), dtype=np.float32)
    h, w, _ = rgb.shape

    if glow_mode:
        border = np.vstack([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        bg_glow = np.percentile(border, 50, axis=0)
        bg_lvl = float(max(bg_glow.max(), 14.0))
        maxc = rgb.max(axis=2)
        minc = rgb.min(axis=2)
        chroma = maxc - minc
        lum = np.maximum(maxc - bg_lvl, chroma - 6.0)
        alpha = np.clip(lum / 68.0, 0.0, 1.0) * 255.0
        alpha = np.where((maxc <= bg_lvl + 3.0) & (chroma <= 12.0), 0.0, alpha)
        rgba = np.dstack([rgb, np.clip(alpha, 0.0, 255.0)]).astype(np.uint8)
        return _trim_rgba(Image.fromarray(rgba, mode="RGBA"), alpha_thresh=14, pad=2)

    # Sample border median color for accurate exterior tolerance
    border = np.vstack([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.percentile(border, 25, axis=0)
    dist_bg = np.linalg.norm(rgb - bg[None, None, :], axis=2)

    # Exterior seed mask: close to border dark color OR very dark low-chroma background
    chroma = rgb.max(axis=2) - rgb.min(axis=2)
    candidate_bg = (dist_bg <= tol) & (chroma <= tol)

    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if candidate_bg[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if candidate_bg[h - 1, x] and not visited[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(1, h - 1):
        if candidate_bg[y, 0] and not visited[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if candidate_bg[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and candidate_bg[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    # Also punch interior dark void pockets inside wing/arm loops only when extremely close to pure bg
    interior_void = (dist_bg <= max(6.0, tol * 0.45)) & (chroma <= 8.0)
    bg_mask = visited | interior_void

    # Anti-aliased soft edge around background boundary
    dist_px = cv2.distanceTransform((~bg_mask).astype(np.uint8), cv2.DIST_L2, 3)
    alpha = np.where(bg_mask, 0.0, 255.0)
    edge = (~bg_mask) & (dist_px < 1.8)
    edge_lum = np.clip((dist_bg - tol * 0.45) / max(1.0, tol * 1.1), 0.15, 1.0)
    alpha = np.where(edge, np.minimum(255.0, (dist_px / 1.8) * 255.0 * edge_lum + 45.0), alpha)

    # Despill dark fringe slightly on semi-transparent perimeter
    a_norm = np.clip(alpha / 255.0, 0.0, 1.0)[..., None]
    safe_a = np.maximum(a_norm, 0.12)
    unpre = (rgb - (1.0 - a_norm) * bg[None, None, :]) / safe_a
    out_rgb = np.where((a_norm > 0.02) & (a_norm < 0.96), np.clip(unpre, 0.0, 255.0), rgb)

    rgba = np.dstack([out_rgb, np.clip(alpha, 0.0, 255.0)]).astype(np.uint8)
    # Remove isolated 1-4px exterior specks
    fg = (rgba[:, :, 3] > 28).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(fg)
    if n > 1:
        keep = np.ones((h, w), dtype=bool)
        for lbl in range(1, n):
            if stats[lbl, cv2.CC_STAT_AREA] < 10:
                keep[labels == lbl] = False
        rgba[~keep, 3] = 0

    return _trim_rgba(Image.fromarray(rgba, mode="RGBA"), alpha_thresh=14, pad=2)


def _save_png(records: list[dict], rel: str, im: Image.Image, board: str, box: Iterable[int], kind: str) -> None:
    dest = ART_DIR / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest)
    records.append({
        "file": rel,
        "source_board": board,
        "box": list(box),
        "kind": kind,
        "size": list(im.size),
    })


def _save_bg(records: list[dict], src_im: Image.Image, box: tuple[int, int, int, int], rel: str, board: str) -> None:
    crop = src_im.crop(box).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
    dest = ART_DIR / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    crop.save(dest, quality=93)
    records.append({
        "file": rel,
        "source_board": board,
        "box": list(box),
        "kind": "bg",
        "size": [1280, 720],
    })


def _build_sheet(paths: list[Path], out: Path) -> None:
    cols = 6
    cell = 156
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cell, max(cell, rows * cell)), (22, 18, 30, 255))
    d = ImageDraw.Draw(sheet)
    for ry in range(0, sheet.height, 16):
        for rx in range(0, sheet.width, 16):
            if ((rx // 16) + (ry // 16)) % 2 == 0:
                d.rectangle([rx, ry, rx + 15, ry + 15], fill=(40, 36, 54, 255))
    for i, p in enumerate(paths):
        r, c = divmod(i, cols)
        x0, y0 = c * cell, r * cell
        im = Image.open(p).convert("RGBA")
        th = im.copy()
        th.thumbnail((cell - 16, cell - 28), Image.Resampling.LANCZOS)
        sheet.alpha_composite(th, (x0 + (cell - th.width) // 2, y0 + 6 + (cell - 28 - th.height) // 2))
        d.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(88, 72, 120, 255))
        d.text((x0 + 4, y0 + cell - 16), p.name[:23], fill=(236, 224, 200, 255))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)


def _update_sources(new_records: list[dict]) -> None:
    existing = json.loads(ART_SOURCES.read_text(encoding="utf-8")) if ART_SOURCES.is_file() else []
    by_file = {e["file"]: e for e in existing}
    for rec in new_records:
        by_file[rec["file"]] = rec
    ordered = [by_file[k] for k in sorted(by_file)]
    ART_SOURCES.write_text(json.dumps(ordered, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--upload-dir", type=Path, default=DEFAULT_UPLOAD_DIR)
    ap.add_argument("--contact-sheet", type=Path, default=None)
    args = ap.parse_args()

    u1 = Image.open(args.upload_dir / SRC_U1).convert("RGB")
    u2 = Image.open(args.upload_dir / SRC_U2).convert("RGB")
    records: list[dict] = []

    # 1. Uploaded Sheet 1 (pure black bg) -> HD Character Poses, Wings, Halos, Lattice
    u1_crops = {
        "Characters/FallenAngel/pose_idle.png": ((2, 6, 232, 304), 16, False, "hero_pose"),
        "Characters/FallenAngel/pose_side.png": ((236, 8, 384, 304), 16, False, "hero_pose"),
        "Characters/FallenAngel/pose_calm.png": ((388, 10, 566, 304), 16, False, "hero_pose"),
        "Characters/FallenAngel/pose_cast.png": ((576, 8, 816, 304), 16, False, "hero_pose"),
        "Characters/FallenAngel/pose_turn.png": ((822, 10, 996, 304), 16, False, "hero_pose"),
        "Characters/FallenAngel/pose_restrained.png": ((2, 468, 220, 658), 16, False, "hero_pose"),
        "Characters/FallenAngel/pose_kneel.png": ((224, 466, 378, 652), 16, False, "hero_pose"),
        "Characters/FallenAngel/pose_back.png": ((380, 462, 600, 654), 16, False, "hero_pose"),
        "Characters/FallenAngel/pose_awakened.png": ((602, 462, 930, 666), 16, False, "hero_pose"),
        "Characters/FallenAngel/Feathers/wings_hd.png": ((4, 310, 240, 468), 16, False, "wing"),
        "Devices/OathboundCirclet/halo_crown_0.png": ((256, 316, 360, 396), 16, False, "device"),
        "Devices/OathboundCirclet/halo_crown_1.png": ((256, 398, 362, 468), 16, False, "device"),
        "Devices/OathboundCirclet/halo_crown_cracked.png": ((366, 316, 462, 408), 16, False, "device"),
        "Devices/SeraphicLattice/lattice_ring_0.png": ((468, 316, 594, 444), 16, True, "device"),
        "Devices/SeraphicLattice/lattice_ring_1.png": ((592, 314, 694, 446), 16, True, "device"),
        "fx/fx_arc_slash_hd.png": ((694, 316, 816, 424), 16, True, "fx"),
    }
    for rel, (box, tol, glow, kind) in u1_crops.items():
        rgba = _remove_bg_floodfill(u1.crop(box), tol=tol, glow_mode=glow)
        _save_png(records, rel, rgba, SRC_U1, box, kind)

    # Also pack a 4x1 sprite sheet for Fallen Angel motion states (idle / guard / cast / awakened)
    cw, ch = 192, 240
    motion_sheet = Image.new("RGBA", (cw * 4, ch), (0, 0, 0, 0))
    pose_paths = [
        ART_DIR / "Characters/FallenAngel/pose_idle.png",
        ART_DIR / "Characters/FallenAngel/pose_calm.png",
        ART_DIR / "Characters/FallenAngel/pose_cast.png",
        ART_DIR / "Characters/FallenAngel/pose_awakened.png",
    ]
    for idx, ppath in enumerate(pose_paths):
        pim = Image.open(ppath).convert("RGBA")
        pim.thumbnail((cw - 8, ch - 8), Image.Resampling.LANCZOS)
        dx = idx * cw + (cw - pim.width) // 2
        dy = ch - pim.height - 4
        motion_sheet.alpha_composite(pim, (dx, dy))
    motion_rel = "Characters/FallenAngel/fallen_angel_motion_sheet_4x1.png"
    (ART_DIR / motion_rel).parent.mkdir(parents=True, exist_ok=True)
    motion_sheet.save(ART_DIR / motion_rel)
    records.append({
        "file": motion_rel,
        "source_board": SRC_U1,
        "box": [2, 6, 996, 666],
        "kind": "hero_sheet_4x1",
        "size": list(motion_sheet.size),
    })

    # 2. Uploaded Sheet 2 (dark indigo-slate bg) -> Combat Poses, Harness/Tether, VFX, 4 HD Backgrounds
    u2_crops = {
        "Characters/FallenAngel/pose_combat_idle.png": ((2, 4, 212, 260), 26, False, "hero_pose"),
        "Characters/FallenAngel/pose_combat_stride.png": ((210, 6, 354, 260), 26, False, "hero_pose"),
        "Characters/FallenAngel/pose_combat_cast.png": ((354, 6, 560, 260), 26, False, "hero_pose"),
        "Characters/FallenAngel/pose_combat_guard.png": ((556, 8, 702, 260), 26, False, "hero_pose"),
        "Characters/FallenAngel/pose_combat_unleash.png": ((694, 0, 1020, 268), 26, False, "hero_pose"),
        "Devices/SeraphicLattice/lattice_wheel_hd.png": ((436, 266, 540, 380), 26, False, "device"),
        "Devices/AethericHarness/arc_frame_0.png": ((394, 386, 478, 428), 24, False, "device"),
        "Devices/AethericHarness/arc_frame_1.png": ((484, 386, 568, 428), 24, False, "device"),
        "Devices/CelestialTether/tether_whip.png": ((736, 268, 868, 434), 24, True, "device"),
        "Devices/CelestialTether/tether_chain_hd.png": ((864, 268, 998, 424), 24, False, "device"),
        "Devices/EquilibriumPlates/plate_disc_hd.png": ((276, 602, 366, 668), 22, True, "device"),
        "Devices/CompressionBelt/belt_chain_hd.png": ((132, 604, 214, 668), 24, False, "device"),
        "fx/fx_crystal_burst_hd.png": ((698, 428, 796, 588), 22, True, "fx"),
        "fx/fx_pillar_eruption_hd.png": ((886, 424, 998, 596), 22, True, "fx"),
        "fx/fx_crystal_cluster_hd.png": ((568, 598, 644, 672), 22, False, "fx"),
        "fx/fx_butterfly_aura_hd.png": ((646, 596, 728, 666), 22, True, "fx"),
        "fx/fx_vortex_ring_hd.png": ((728, 602, 874, 674), 22, True, "fx"),
    }
    for rel, (box, tol, glow, kind) in u2_crops.items():
        rgba = _remove_bg_floodfill(u2.crop(box), tol=tol, glow_mode=glow)
        _save_png(records, rel, rgba, SRC_U2, box, kind)

    bgs = {
        "backgrounds/hd_cathedral_sanctum.jpg": (14, 434, 210, 574),
        "backgrounds/hd_moonlit_bridge.jpg": (218, 434, 374, 574),
        "backgrounds/hd_floating_citadel.jpg": (382, 434, 534, 574),
        "backgrounds/hd_stained_chapel.jpg": (542, 434, 682, 574),
    }
    for rel, box in bgs.items():
        _save_bg(records, u2, box, rel, SRC_U2)

    _update_sources(records)
    print(f"Extracted {len(records)} HD assets into {ART_DIR}")

    if args.contact_sheet:
        pngs = [ART_DIR / r["file"] for r in records if r["file"].endswith(".png")]
        _build_sheet(pngs, args.contact_sheet)
        print(f"Saved HD contact sheet to {args.contact_sheet}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
