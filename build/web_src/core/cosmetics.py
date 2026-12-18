"""Cosmetics & Skin System: visual attire variations and palette themes for all 8 hero classes."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Optional


@dataclass(frozen=True)
class SkinDef:
    key: str
    name: str
    title: str
    desc: str
    accent_color: tuple[int, int, int]
    trim_color: tuple[int, int, int]
    sprite_tint: tuple[int, int, int] = (255, 255, 255)
    halo_color: tuple[int, int, int] = (210, 175, 255)
    shimmer_color: tuple[int, int, int] = (225, 240, 255)


COMMON_SKINS: Final[list[SkinDef]] = [
    SkinDef("default", "Crystal Seraph", "Iridescent Crystal Wave",
            "Porcelain crystal-wave attire with silver-violet feathers.",
            (208, 176, 255), (124, 108, 168),
            sprite_tint=(255, 255, 255), halo_color=(212, 184, 255), shimmer_color=(220, 242, 255)),
    SkinDef("abyssal", "Abyssal Eclipse", "Choir of the Void",
            "Deep amethyst-indigo vestments veined with void runes.",
            (172, 92, 248), (64, 34, 102),
            sprite_tint=(198, 178, 242), halo_color=(188, 98, 255), shimmer_color=(210, 150, 255)),
    SkinDef("dawnlight", "Gilded Aureole", "Memory of Emberfall",
            "Radiant champagne-gold lattice over ivory seraph silk.",
            (250, 214, 118), (182, 138, 52),
            sprite_tint=(255, 238, 206), halo_color=(255, 224, 130), shimmer_color=(255, 245, 198)),
    SkinDef("crimson", "Blood Moon Rite", "Vow of the Crimson Martyr",
            "Moonlit rose-steel armor with garnet crystal shards.",
            (242, 72, 104), (104, 24, 44),
            sprite_tint=(250, 198, 212), halo_color=(255, 92, 128), shimmer_color=(255, 176, 196)),
    SkinDef("glacial", "Glacial Vesper", "Frozen Mirror Covenant",
            "Frost-glass prisms glowing with arctic sapphire light.",
            (126, 226, 255), (58, 128, 178),
            sprite_tint=(214, 238, 255), halo_color=(140, 236, 255), shimmer_color=(215, 250, 255)),
]


def get_skins_for_class(pclass_name: str) -> list[SkinDef]:
    return list(COMMON_SKINS)


def get_skin(skin_key: Optional[str]) -> SkinDef:
    if not skin_key:
        return COMMON_SKINS[0]
    for s in COMMON_SKINS:
        if s.key == skin_key:
            return s
    return COMMON_SKINS[0]
