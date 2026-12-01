"""Extract clean transparent RGBA sprites from ChainsOfTheAbyssalChoir_Restraint_Visual_Assets.

Only non-explicit, fully-clothed restraint, device, wing, icon and VFX boards are
referenced. All outputs are saved under ``Assets/Art/`` and registered in
``Assets/Art/ART_SOURCES.json`` so ``tools/asset_provenance_audit.py --check``
stays accurate.

Usage:
    python tools/extract_restraint_assets.py
    python tools/extract_restraint_assets.py --contact-sheet path/to/sheet.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable, Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ASSETS_SRC = ROOT / "ChainsOfTheAbyssalChoir_Restraint_Visual_Assets"
ART_DIR = ROOT / "Assets" / "Art"
ART_SOURCES = ART_DIR / "ART_SOURCES.json"

SRC_SHEET_RESTRAINTS = ASSETS_SRC / "35b5929d-799b-4768-a586-f68df9a64ae8.png"
SRC_SHEET_DEVICES = (
    ASSETS_SRC
    / "AI_Generated_Sprites_All_Combined_V5_2"
    / "AI_Generated_Sprites_V5_1"
    / "Concept_Atlases"
    / "a_clean_high_detail_concept_art_asset_sheet_on_a.png"
)
SRC_SHEET_WINGS = (
    ASSETS_SRC
    / "AI_Generated_Sprites_All_Combined_V5_2"
    / "AI_Generated_Sprites_V5_1"
    / "Concept_Atlases"
    / "Angel_Wings_Halo_Feathers_VFX_Atlas_V5_1.png"
)
SRC_SHEET_UI = ASSETS_SRC / "1431de37-0a1f-4ded-9b95-5a05a4134c05.png"
SRC_SHEET_VFX = ASSETS_SRC / "b9210133-d706-465e-a5f9-1547e0264001.png"


def _trim_rgba(im: Image.Image, alpha_thresh: int = 10, pad: int = 2) -> Image.Image:
    """Trim transparent margins around an RGBA image while preserving a small pad."""
    arr = np.array(im)
    ys, xs = np.where(arr[:, :, 3] > alpha_thresh)
    if len(xs) == 0 or len(ys) == 0:
        return im
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(im.width, int(xs.max()) + 1 + pad)
    y1 = min(im.height, int(ys.max()) + 1 + pad)
    return im.crop((x0, y0, x1, y1))


def _remove_dark_bg(
    rgb_im: Image.Image,
    bg_cut: int = 18,
    edge_hi: int = 38,
    glow_mode: bool = False,
) -> Image.Image:
    """Convert a black/midnight-blue concept cutout into clean RGBA transparency.

    Uses connected dark-void flood-fill plus soft luminescence/chroma feathering
    so dark solid metal or leather plates stay opaque while interior cutouts and
    exterior halos gain smooth anti-aliased alpha without dark fringes.
    """
    rgb = np.array(rgb_im.convert("RGB"), dtype=np.float32)
    h, w, _ = rgb.shape
    maxc = rgb.max(axis=2)
    minc = rgb.min(axis=2)
    chroma = maxc - minc

    if glow_mode:
        # Pure luminous VFX / glowing wings: soft additive-friendly alpha on luminance
        lum = np.maximum(maxc, chroma * 1.15)
        alpha = np.clip((lum - 10.0) / 72.0, 0.0, 1.0) * 255.0
        alpha = np.where(maxc <= 10.0, 0.0, alpha)
    else:
        # Identify clear void pixels (very dark, low-chroma background/holes)
        void_seed = (maxc <= bg_cut) | ((maxc <= bg_cut + 7) & (chroma <= 10))
        solid = (maxc >= edge_hi) | ((maxc >= 26) & (chroma >= 14))

        # Keep enclosed dark metal interiors opaque unless connected to void seeds
        dist_void = cv2.distanceTransform((~void_seed).astype(np.uint8), cv2.DIST_L2, 3)
        alpha = np.where(void_seed, 0.0, 255.0)
        # Transition band near void boundaries: ramp softly by distance & brightness
        band = (~void_seed) & (~solid) & (dist_void <= 2.4)
        lum_frac = np.clip((maxc - bg_cut) / float(max(1, edge_hi - bg_cut)), 0.0, 1.0)
        glow_frac = np.clip((chroma - 6.0) / 18.0, 0.0, 1.0)
        band_alpha = np.maximum(lum_frac, glow_frac * 0.85) * 255.0
        alpha = np.where(band, band_alpha, alpha)
        # Smooth tiny speckles in open void
        alpha = np.where((maxc <= bg_cut + 3) & (chroma <= 8), 0.0, alpha)

    # Un-premultiply dark background tint ([2, 5, 12]) on semi-transparent edges
    a_norm = np.clip(alpha / 255.0, 0.0, 1.0)[..., None]
    bg_rgb = np.array([2.0, 5.0, 12.0], dtype=np.float32)
    safe_a = np.maximum(a_norm, 0.08)
    unpre = (rgb - (1.0 - a_norm) * bg_rgb) / safe_a
    out_rgb = np.where((a_norm > 0.01) & (a_norm < 0.96), np.clip(unpre, 0.0, 255.0), rgb)

    rgba = np.dstack([out_rgb, np.clip(alpha, 0.0, 255.0)]).astype(np.uint8)
    # Remove tiny isolated dust specks
    mask = (rgba[:, :, 3] > 24).astype(np.uint8)
    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n_labels > 1:
        keep = np.ones((h, w), dtype=bool)
        for lbl in range(1, n_labels):
            if stats[lbl, cv2.CC_STAT_AREA] < 12:
                keep[labels == lbl] = False
        rgba[~keep, 3] = 0

    return Image.fromarray(rgba, mode="RGBA")


def _crop_rgba_sheet(im: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    """Crop from a pre-masked RGBA sheet and clean faint alpha dust."""
    crop = im.crop(box).convert("RGBA")
    arr = np.array(crop)
    arr[arr[:, :, 3] <= 12, 3] = 0
    return _trim_rgba(Image.fromarray(arr, mode="RGBA"), alpha_thresh=14, pad=2)


def _crop_dark_sheet(
    im: Image.Image,
    box: tuple[int, int, int, int],
    *,
    bg_cut: int = 18,
    edge_hi: int = 38,
    glow_mode: bool = False,
) -> Image.Image:
    crop = im.crop(box)
    rgba = _remove_dark_bg(crop, bg_cut=bg_cut, edge_hi=edge_hi, glow_mode=glow_mode)
    return _trim_rgba(rgba, alpha_thresh=16, pad=2)


def _extract_feather_stages(devices_im: Image.Image, out_dir: Path) -> list[dict]:
    """Extract the 4 slanted feather stage clusters cleanly using diagonal bands."""
    x0, y0, x1, y1 = 776, 474, 1246, 734
    sub = devices_im.crop((x0, y0, x1, y1)).convert("RGB")
    rgba_all = np.array(_remove_dark_bg(sub, bg_cut=18, edge_hi=36, glow_mode=False))
    h, w, _ = rgba_all.shape
    yy, xx = np.mgrid[0:h, 0:w]
    # Looking at grid_clean_devices.png: 4 right-leaning feather clusters sit at slanted X lines:
    # boundary x(y) = b - 0.30 * y across (776..1246, 474..734)
    # Local x anchors at y=0 (image y=474):
    # Stage 0 (single/pair small): x + 0.30*y < 142
    # Stage 1 (pair):              142 <= x + 0.30*y < 236
    # Stage 2 (crested plume):     236 <= x + 0.30*y < 362
    # Stage 3 (full wing plume):   362 <= x + 0.30*y < 515
    u = xx + 0.30 * yy
    # Exclude stray bottom-right feather next to stage 3 (x>430, y>140)
    bands = [
        (0.0, 142.0),
        (142.0, 236.0),
        (236.0, 362.0),
        (362.0, 505.0),
    ]
    entries = []
    for idx, (lo, hi) in enumerate(bands):
        part = rgba_all.copy()
        keep = (u >= lo) & (u < hi)
        if idx == 3:
            keep &= ~((xx > 425) & (yy > 125))
        part[~keep, 3] = 0
        im_out = _trim_rgba(Image.fromarray(part, mode="RGBA"), alpha_thresh=16, pad=2)
        rel = f"wings/feather_stage_{idx}.png"
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        im_out.save(dest)
        entries.append({
            "file": rel,
            "source_board": SRC_SHEET_DEVICES.name,
            "box": [x0, y0, x1, y1],
            "kind": "wing_feather_stage",
            "size": list(im_out.size),
            "note": f"feather density stage {idx} separated by slanted band mask",
        })
    return entries


def _extract_collar_sheet(restraint_im: Image.Image, out_dir: Path) -> dict:
    """Build a 6x1 192x176 sprite sheet for Obedience Collar states (idle->shattered)."""
    frame_boxes = [
        (46, 860, 190, 1015),   # 0: idle
        (248, 860, 392, 1015),  # 1: tight
        (442, 855, 582, 1015),  # 2: active charge
        (612, 845, 770, 1018),  # 3: overload
        (804, 845, 962, 1018),  # 4: cracking
        (984, 862, 1084, 1018), # 5: shattered
    ]
    cw, ch = 192, 176
    sheet = Image.new("RGBA", (cw * len(frame_boxes), ch), (0, 0, 0, 0))
    for i, box in enumerate(frame_boxes):
        raw = restraint_im.crop(box).convert("RGBA")
        arr = np.array(raw)
        if i == 5:
            # Guard top-right corner against neighbouring framed icon border
            x_lim = max(0, 1072 - box[0])
            y_lim = max(0, 888 - box[1])
            arr[:y_lim, x_lim:, 3] = 0
        arr[arr[:, :, 3] <= 12, 3] = 0
        trimmed = _trim_rgba(Image.fromarray(arr, mode="RGBA"), alpha_thresh=14, pad=2)
        if trimmed.width > cw - 4 or trimmed.height > ch - 4:
            trimmed.thumbnail((cw - 4, ch - 4), Image.Resampling.LANCZOS)
        dx = i * cw + (cw - trimmed.width) // 2
        dy = (ch - trimmed.height) // 2
        sheet.alpha_composite(trimmed, (dx, dy))

    rel = "restraints/collar_states_sheet_6x1.png"
    dest = out_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest)
    return {
        "file": rel,
        "source_board": SRC_SHEET_RESTRAINTS.name,
        "box": [46, 845, 1084, 1018],
        "kind": "restraint_sheet_6x1",
        "size": list(sheet.size),
        "note": "6 collar states (idle, tight, active, overload, cracking, shattered) arrows removed",
    }


def _save_and_record(
    records: list[dict],
    out_dir: Path,
    rel: str,
    im: Image.Image,
    board: str,
    box: Iterable[int],
    kind: str,
    note: str = "",
) -> None:
    dest = out_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest)
    entry = {
        "file": rel,
        "source_board": board,
        "box": list(box),
        "kind": kind,
        "size": list(im.size),
    }
    if note:
        entry["note"] = note
    records.append(entry)


def _update_art_sources(new_records: list[dict]) -> None:
    existing = json.loads(ART_SOURCES.read_text(encoding="utf-8")) if ART_SOURCES.is_file() else []
    by_file = {e["file"]: e for e in existing}
    for rec in new_records:
        by_file[rec["file"]] = rec
    ordered = [by_file[k] for k in sorted(by_file)]
    ART_SOURCES.write_text(json.dumps(ordered, indent=1) + "\n", encoding="utf-8")


def _build_contact_sheet(paths: list[Path], out_path: Path) -> None:
    """Render all extracted transparent PNGs over a checkerboard to verify clean edges."""
    cols = 6
    cell = 156
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cell, rows * cell), (22, 18, 30, 255))
    draw = ImageDraw.Draw(sheet)
    # Checkerboard tiles
    for ry in range(0, sheet.height, 16):
        for rx in range(0, sheet.width, 16):
            if ((rx // 16) + (ry // 16)) % 2 == 0:
                draw.rectangle([rx, ry, rx + 15, ry + 15], fill=(38, 34, 52, 255))
    for idx, p in enumerate(paths):
        r, c = divmod(idx, cols)
        x0, y0 = c * cell, r * cell
        im = Image.open(p).convert("RGBA")
        thumb = im.copy()
        thumb.thumbnail((cell - 16, cell - 30), Image.Resampling.LANCZOS)
        sheet.alpha_composite(thumb, (x0 + (cell - thumb.width) // 2, y0 + 6 + (cell - 30 - thumb.height) // 2))
        draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(80, 68, 110, 255))
        draw.text((x0 + 4, y0 + cell - 16), p.name[:24], fill=(235, 225, 200, 255))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contact-sheet", type=Path, default=None, help="Optional PNG path for checkerboard preview")
    args = parser.parse_args()

    im_res = Image.open(SRC_SHEET_RESTRAINTS).convert("RGBA")
    im_dev = Image.open(SRC_SHEET_DEVICES).convert("RGB")
    im_wing = Image.open(SRC_SHEET_WINGS).convert("RGB")
    im_ui = Image.open(SRC_SHEET_UI).convert("RGB")
    im_vfx = Image.open(SRC_SHEET_VFX).convert("RGB")

    records: list[dict] = []

    # 1. Pre-masked RGBA restraints & icons from 35b5929d
    restraint_crops = {
        "restraints/manacles.png": (6, 22, 492, 260),
        "restraints/obedience_collar.png": (508, 6, 836, 304),
        "restraints/blindfold.png": (840, 44, 1185, 306),
        "restraints/iron_gag.png": (1176, 16, 1518, 258),
        "restraints/spiked_sabatons.png": (8, 254, 428, 638),
        "restraints/gothic_chains.png": (678, 282, 1104, 462),
        "restraints/padlock.png": (1106, 296, 1282, 602),
        "restraints/cords.png": (1282, 548, 1512, 644),
        "icons/restraints/collar.png": (1080, 650, 1206, 772),
        "icons/restraints/blindfold.png": (1220, 650, 1348, 772),
        "icons/restraints/iron_gag.png": (1364, 650, 1490, 772),
        "icons/restraints/sabatons.png": (1080, 768, 1206, 894),
        "icons/restraints/batons.png": (1220, 768, 1348, 890),
        "icons/restraints/chains.png": (1364, 768, 1490, 894),
    }
    for rel, box in restraint_crops.items():
        _save_and_record(
            records, ART_DIR, rel, _crop_rgba_sheet(im_res, box),
            SRC_SHEET_RESTRAINTS.name, box, "restraint" if rel.startswith("restraints/") else "restraint_icon"
        )
    records.append(_extract_collar_sheet(im_res, ART_DIR))

    # 2. High-detail mechanical/arcane devices (clean dark-bg concept sheet)
    device_crops = {
        "devices/circlet.png": (2, 8, 424, 456),
        "devices/harness.png": (422, 6, 822, 464),
        "devices/lattice.png": (818, 10, 1236, 476),
        "devices/disruptor_core.png": (1238, 14, 1534, 488),
        "devices/plates.png": (2, 460, 472, 688),
        "devices/belt.png": (472, 470, 774, 738),
        "devices/tether.png": (4, 690, 496, 1014),
        "devices/wing_crest.png": (792, 736, 1054, 1012),
    }
    for rel, box in device_crops.items():
        _save_and_record(
            records, ART_DIR, rel, _crop_dark_sheet(im_dev, box, bg_cut=18, edge_hi=38),
            SRC_SHEET_DEVICES.name, box, "device"
        )
    records.extend(_extract_feather_stages(im_dev, ART_DIR))

    _save_and_record(
        records, ART_DIR, "fx/vortex_purple.png",
        _crop_dark_sheet(im_dev, (1092, 742, 1358, 1004), glow_mode=True),
        SRC_SHEET_DEVICES.name, (1092, 742, 1358, 1004), "fx"
    )
    _save_and_record(
        records, ART_DIR, "fx/halo_pillar.png",
        _crop_dark_sheet(im_dev, (1382, 760, 1534, 1014), glow_mode=True),
        SRC_SHEET_DEVICES.name, (1382, 760, 1534, 1014), "fx"
    )

    # 3. Wings, Halos, Crown of Thorns (Angel_Wings_Halo_Feathers_VFX_Atlas_V5_1)
    wing_crops = {
        "wings/wings_spread.png": ((4, 4, 416, 206), False),
        "wings/wings_folded.png": ((810, 8, 1022, 214), False),
        "wings/wings_barbed.png": ((756, 682, 1104, 798), False),
        "wings/wings_energy.png": ((1128, 684, 1524, 798), True),
        "wings/halo_ring.png": ((1216, 4, 1478, 128), True),
        "restraints/crown_of_thorns.png": ((1082, 188, 1218, 282), False),
    }
    for rel, (box, glow) in wing_crops.items():
        _save_and_record(
            records, ART_DIR, rel, _crop_dark_sheet(im_wing, box, bg_cut=16, edge_hi=34, glow_mode=glow),
            SRC_SHEET_WINGS.name, box, "wing" if rel.startswith("wings/") else "restraint"
        )

    # 4. Equipment & Device State badges (1431de37, header & label text excluded)
    ui_crops = {
        "icons/restraints/wings.png": ((702, 212, 822, 306), False),
        "icons/restraints/wing_bar.png": ((552, 210, 694, 306), False),
        "icons/restraints/magic_bind.png": ((550, 42, 638, 132), False),
        "icons/devices/state_active.png": ((1052, 350, 1148, 434), True),
        "icons/devices/state_disabled.png": ((1150, 350, 1240, 434), True),
        "icons/devices/state_overload.png": ((1242, 350, 1332, 434), True),
        "icons/devices/state_warning.png": ((1334, 350, 1422, 434), True),
        "icons/devices/state_failure.png": ((1424, 350, 1512, 434), True),
    }
    for rel, (box, glow) in ui_crops.items():
        _save_and_record(
            records, ART_DIR, rel, _crop_dark_sheet(im_ui, box, bg_cut=18, edge_hi=36, glow_mode=glow),
            SRC_SHEET_UI.name, box, "ui_icon"
        )

    # 5. Combat VFX cues (b9210133, strictly below section titles)
    vfx_crops = {
        "fx/core_discharge.png": (802, 608, 868, 722),
        "fx/rune_seal_active.png": (1116, 608, 1200, 668),
        "fx/rune_seal_fail.png": (1320, 608, 1384, 668),
        "fx/tether_warning.png": (604, 766, 640, 816),
    }
    for rel, box in vfx_crops.items():
        _save_and_record(
            records, ART_DIR, rel, _crop_dark_sheet(im_vfx, box, glow_mode=True),
            SRC_SHEET_VFX.name, box, "fx"
        )

    _update_art_sources(records)
    print(f"Extracted {len(records)} assets into {ART_DIR}")

    if args.contact_sheet:
        out_paths = [ART_DIR / r["file"] for r in records]
        _build_contact_sheet(out_paths, args.contact_sheet)
        print(f"Saved contact sheet to {args.contact_sheet}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
