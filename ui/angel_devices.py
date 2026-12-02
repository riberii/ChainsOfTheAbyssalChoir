"""Visual strip for the Fallen Angel's Disruptor Core ring and Halo-Tails fan (read-only; the rules live in systems/devices.py).

Drawn as a DEVICES block in the combat sidebar.  Core: a ring that fills with charge, pulsing and shifting cyan -> amber -> red
as it hums and seizes.  Tails: a fan of curved strands, one more strand for every doubling of mass, thicker and redder as
they get heavier.  Pure pygame.draw calls, so it also works under the dev emulation.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Optional

import pygame

CYAN = (96, 214, 230)
AMBER = (240, 168, 70)
RED = (226, 70, 84)
DIM = (74, 66, 98)
BONE = (232, 222, 206)


def _core_colour(charge: int) -> tuple[int, int, int]:
    return RED if charge >= 70 else AMBER if charge >= 40 else CYAN


def draw_core_ring(surf: Any, centre: tuple[int, int], radius: int, charge: int, t: float, throttled: bool = False) -> None:
    pulse = 0.0 if charge < 40 else (1.0 + math.sin(t * (7.0 if charge >= 70 else 3.5))) * (1.6 if charge >= 70 else 0.8)
    r = int(radius + pulse)
    col = _core_colour(charge)
    pygame.draw.circle(surf, (20, 16, 32), centre, r)
    pygame.draw.circle(surf, DIM, centre, r, 2)
    frac = max(0.0, min(1.0, charge / 100.0))
    if frac > 0:
        box = pygame.Rect(centre[0] - r, centre[1] - r, r * 2, r * 2)
        pygame.draw.arc(surf, col, box, -math.pi / 2, -math.pi / 2 + frac * math.tau, 3)
    pygame.draw.circle(surf, col, centre, max(2, r // 3))
    if throttled:                                   # a clamp across the ring
        pygame.draw.line(surf, BONE, (centre[0] - r, centre[1]), (centre[0] + r, centre[1]), 1)


def draw_tail_fan(surf: Any, base: tuple[int, int], mass: int, t: float) -> None:
    mass = max(1, int(mass))
    strands = 1 + int(math.log2(mass))                       # 1 (mass 1) .. 6 (mass 32)
    heavy = min(1.0, math.log2(mass) / 5.0)
    col = (int(220 + 6 * heavy), int(190 - 120 * heavy), int(120 - 36 * heavy))
    width = 1 + int(heavy * 3)
    length = 16 + 4 * strands
    for i in range(strands):
        spread = (i - (strands - 1) / 2.0) * 0.34
        sway = math.sin(t * (1.2 + 0.2 * i) + i) * (0.10 if mass < 16 else 0.03)     # heavy tails barely move
        pts = []
        for k in range(7):
            f = k / 6.0
            ang = -math.pi / 2 + spread * (0.4 + f) + sway * f
            pts.append((int(base[0] + math.cos(ang) * length * f + f * f * 6), int(base[1] + math.sin(ang) * length * f * 0.7 + f * f * 4)))
        for a, b in zip(pts, pts[1:]):
            pygame.draw.line(surf, col, a, b, width)


def _state_icon_key(charge: int, v51: Optional[dict] = None) -> str:
    if v51 and v51.get("override"):
        return "overload"
    if charge >= 70 or (v51 and int(v51.get("core_interference", 0)) >= 40):
        return "overload"
    if charge >= 40 or (v51 and int(v51.get("halo_stability", 100)) < 75):
        return "warning"
    if charge > 0 or (v51 and any(d.get("active") for d in v51.get("devices", {}).values())):
        return "active"
    return "disabled"


def draw_device_panel(surf: Any, rect: Any, view: Optional[dict], font: Any, t: float,
                      text_fn: Callable[..., Any], *, assets: Any = None,
                      v51: Optional[dict] = None,
                      devices_list: Optional[list[dict[str, Any]]] = None,
                      out_hits: Optional[list[tuple[dict[str, Any], Any]]] = None) -> None:
    """``view`` is ``FallenAngel.dev.view()``; ``devices_list`` is ``FallenAngel.permanent_devices_view()``.
    Draws real device logos, Core/Tails/Circlet/Harness/Lattice/Plates status, and appends hover rects."""
    if not view:
        return
    charge = int(view.get("charge", 0))
    mass = int(view.get("tail_mass", 1))
    stacks = int(view.get("tail_stacks", mass) or mass)
    tail_form = str(view.get("tail_form", "NORMAL") or "NORMAL")
    by_key = {str(d.get("key", "")): d for d in (devices_list or ())}
    try:
        core_icon = assets.device("disruptor_core", (20, 26)) if assets is not None else None
        badge = assets.device_state_icon(_state_icon_key(charge, v51), 14) if assets is not None else None
        # Row 1: Disruptor Core (Device 1 of 6)
        core_row = pygame.Rect(rect.x + 2, rect.y + 1, rect.width - 4, 27)
        if core_icon is not None:
            surf.blit(core_icon, (rect.x + 2, rect.y + 2))
            draw_core_ring(surf, (rect.x + 26, rect.y + 15), 8, charge, t, bool(view.get("throttled")))
            tx = rect.x + 39
        else:
            draw_core_ring(surf, (rect.x + 16, rect.y + 15), 10, charge, t, bool(view.get("throttled")))
            tx = rect.x + 34
        stage = "CRITICAL" if charge == 100 and not view.get("stabilized") else (view.get("stage", "") or "DORMANT")
        stage_short = {"DORMANT": "OK", "HUMMING": "HUM", "SEIZING": "HIGH", "CRITICAL": "CRIT", "OVERLOAD": "OVLD"}.get(stage, stage[:4])
        core_col = _core_colour(charge)
        text_fn(surf, font, f"Core: {charge}% {stage_short}"[:16], (tx, rect.y + 2), core_col, "topleft")
        if badge is not None:
            surf.blit(badge, (rect.right - 16, rect.y + 2))
        if view.get("throttled"):
            text_fn(surf, font, "Throttled (1/2 gain)", (tx, rect.y + 15), BONE, "topleft")
        elif charge >= 100 and not view.get("stabilized"):
            text_fn(surf, font, "Unstable ->500% next", (tx, rect.y + 15), RED, "topleft")
        else:
            text_fn(surf, font, "Vent via Skill Card", (tx, rect.y + 15), DIM if charge < 40 else BONE, "topleft")
        if out_hits is not None and "core" in by_key:
            out_hits.append((by_key["core"], core_row))

        # Row 2: Halo-Tails (Device 2 of 6)
        tail_row = pygame.Rect(rect.x + 2, rect.y + 30, rect.width - 4, 29)
        col = RED if (mass >= 16 or tail_form in ("SPIKED", "CRYSTALLINE")) else AMBER
        draw_tail_fan(surf, (rect.x + 18, rect.y + 56), mass, t)
        feather = int(v51.get("feather_stage", 0)) if v51 else 0
        raw_lbl = str(view.get("tail_label", "") or "LIGHT").title()
        tail_short = {"Light": "Light", "Weighted": "Heavy", "Heavy": "Heavy", "Crushing": "Crush",
                      "Pinned": "Pin", "Spiked": "Spiked", "Crystalline": "Crystal"}.get(raw_lbl, raw_lbl[:7])
        tail_txt = f"Tails: {stacks}x {tail_short}"
        max_chars = max(16, (rect.width - 46) // 6)
        if len(tail_txt) > max_chars:
            tail_txt = tail_txt[:max_chars - 1] + "."
        text_fn(surf, font, tail_txt, (rect.x + 42, rect.y + 31), col, "topleft")
        if tail_form == "CRYSTALLINE":
            drag_line = f"-{view['drag']} STA + Bleed/Debuff"
        elif tail_form == "SPIKED":
            drag_line = f"-{view['drag']} STA + Bleed"
        else:
            drag_line = f"-{view['drag']} STA · Skill" if view.get("drag") else f"Plume {feather}/5 · Skill"
        text_fn(surf, font, drag_line[:24], (rect.x + 42, rect.y + 44), BONE if view.get("drag") else DIM, "topleft")
        if out_hits is not None and "tails" in by_key:
            out_hits.append((by_key["tails"], tail_row))

        # Row 3: 2x2 Custom Styled Logo Pills for Devices 3..6 (Circlet, Harness, Lattice, Plates)
        others = [d for d in (devices_list or ()) if d.get("key") not in ("core", "tails")][:4]
        dev_accents = {
            "circlet": (178, 122, 255),
            "harness": (96, 214, 230),
            "lattice": (124, 172, 255),
            "plates": (240, 168, 70),
        }
        if others:
            col_w = max(86, (rect.width - 4) // 2)
            base_y = rect.y + 62
            for idx, item in enumerate(others):
                r_idx, c_idx = divmod(idx, 2)
                bx = rect.x + 2 + c_idx * col_w
                by = base_y + r_idx * 17
                box = pygame.Rect(bx, by, col_w - 3, 15)
                dkey = str(item.get("key", ""))
                st = str(item.get("state", "active"))
                st_col = RED if st == "overload" else (AMBER if st == "warning" else CYAN)
                rim = RED if st == "overload" else dev_accents.get(dkey, (92, 70, 132))
                pygame.draw.rect(surf, (24, 16, 40), box, border_radius=4)
                pygame.draw.rect(surf, rim, box, 1, border_radius=4)
                ic = None
                if assets is not None and hasattr(assets, "restraint_icon"):
                    ic = assets.restraint_icon(str(item.get("icon", dkey or "core")), 12)
                if ic is None and assets is not None:
                    ic = assets.device_state_icon(st, 11)
                if ic is not None:
                    surf.blit(ic, (bx + 2, by + 2))
                    ox = 16
                else:
                    pygame.draw.circle(surf, rim, (bx + 7, by + 7), 3)
                    ox = 13
                short = str(item.get("short", "Dev"))
                parts = str(item.get("reading", "")).split()
                rd = parts[1] if len(parts) > 1 and parts[0].isalpha() else (parts[0] if parts else "")
                lbl = f"{short} {rd}"[:13]
                text_fn(surf, font, lbl, (bx + ox, by + 1), st_col, "topleft")
                if out_hits is not None:
                    out_hits.append((item, box))
    except Exception:  # noqa: BLE001 - decoration must never break a frame
        pass
