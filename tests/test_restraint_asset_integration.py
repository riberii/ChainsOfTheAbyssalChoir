"""Integration tests for extracted HD/restraint art, 6 permanent devices vs removable bounds,
slow-start progression, Command -> Devices QTEs (incl. Pull Tails), Halo Overrides, and Skill Gamble."""
from __future__ import annotations

import random
import unittest
from types import SimpleNamespace
from unittest import mock

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from PIL import Image  # noqa: E402

import main  # noqa: E402
from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from entities.player import FallenAngel, Restraint  # noqa: E402
from systems import control as ctl  # noqa: E402
from systems.card_system import library_with_chances, roll_skill_gamble  # noqa: E402
from systems.combat_system import CombatSystem, Phase  # noqa: E402
from systems.qte_system import QTE, TypingQTE  # noqa: E402
from systems.restraint_trials import RuneSequenceTrial  # noqa: E402
from ui.assets import ASSET_ROOT, ART_RESTRAINT_ICONS, DEVICE_STATE_ICONS, SHEETS, AssetManager, restraint_icon_key  # noqa: E402
from ui.restraint_map import BINDING_TO_VISUAL, binding_visual_value  # noqa: E402
from ui.renderer import Character, CharacterKind, RestraintKind  # noqa: E402


EXPECTED_EXTRACTED_FILES = (
    "Art/restraints/manacles.png",
    "Art/restraints/obedience_collar.png",
    "Art/restraints/blindfold.png",
    "Art/restraints/iron_gag.png",
    "Art/restraints/spiked_sabatons.png",
    "Art/restraints/gothic_chains.png",
    "Art/restraints/padlock.png",
    "Art/restraints/cords.png",
    "Art/restraints/crown_of_thorns.png",
    "Art/restraints/collar_states_sheet_6x1.png",
    "Art/Characters/FallenAngel/pose_idle.png",
    "Art/Characters/FallenAngel/pose_side.png",
    "Art/Characters/FallenAngel/pose_calm.png",
    "Art/Characters/FallenAngel/pose_cast.png",
    "Art/Characters/FallenAngel/pose_turn.png",
    "Art/Characters/FallenAngel/pose_restrained.png",
    "Art/Characters/FallenAngel/pose_kneel.png",
    "Art/Characters/FallenAngel/pose_back.png",
    "Art/Characters/FallenAngel/pose_awakened.png",
    "Art/Characters/FallenAngel/fallen_angel_motion_sheet_4x1.png",
    "Art/Characters/FallenAngel/Feathers/wings_hd.png",
    "Art/Devices/OathboundCirclet/halo_crown_0.png",
    "Art/Devices/OathboundCirclet/halo_crown_cracked.png",
    "Art/Devices/SeraphicLattice/lattice_wheel_hd.png",
    "Art/Devices/CelestialTether/tether_whip.png",
    "Art/Devices/EquilibriumPlates/plate_disc_hd.png",
    "Art/Devices/CompressionBelt/belt_chain_hd.png",
    "Art/devices/circlet.png",
    "Art/devices/harness.png",
    "Art/devices/lattice.png",
    "Art/devices/disruptor_core.png",
    "Art/devices/plates.png",
    "Art/devices/belt.png",
    "Art/devices/tether.png",
    "Art/devices/wing_crest.png",
    "Art/wings/wings_spread.png",
    "Art/wings/wings_folded.png",
    "Art/wings/wings_barbed.png",
    "Art/wings/wings_energy.png",
    "Art/wings/halo_ring.png",
    "Art/wings/feather_stage_0.png",
    "Art/wings/feather_stage_3.png",
    "Art/icons/restraints/collar.png",
    "Art/icons/restraints/blindfold.png",
    "Art/icons/restraints/iron_gag.png",
    "Art/icons/restraints/sabatons.png",
    "Art/icons/restraints/chains.png",
    "Art/icons/restraints/wing_bar.png",
    "Art/icons/restraints/magic_bind.png",
    "Art/icons/devices/state_active.png",
    "Art/icons/devices/state_disabled.png",
    "Art/icons/devices/state_overload.png",
    "Art/icons/devices/state_warning.png",
    "Art/icons/devices/state_failure.png",
    "Art/fx/fx_arc_slash_hd.png",
    "Art/fx/fx_crystal_burst_hd.png",
    "Art/fx/fx_pillar_eruption_hd.png",
    "Art/fx/core_discharge.png",
    "Art/fx/rune_seal_active.png",
)

EXPECTED_HD_BACKGROUNDS = (
    "Art/backgrounds/hd_cathedral_sanctum.jpg",
    "Art/backgrounds/hd_moonlit_bridge.jpg",
    "Art/backgrounds/hd_floating_citadel.jpg",
    "Art/backgrounds/hd_stained_chapel.jpg",
)


class ExtractedAssetTests(unittest.TestCase):
    def test_all_extracted_rgba_sprites_and_hd_bgs_exist(self) -> None:
        for rel in EXPECTED_EXTRACTED_FILES:
            path = ASSET_ROOT / rel
            self.assertTrue(path.is_file(), f"missing extracted asset {rel}")
            with Image.open(path) as im:
                self.assertEqual(im.mode, "RGBA", rel)
                lo, hi = im.getchannel("A").getextrema()
                self.assertEqual(lo, 0, f"{rel} should have transparent background pixels")
                self.assertGreater(hi, 180, f"{rel} has unexpectedly low peak opacity")
        for rel in EXPECTED_HD_BACKGROUNDS:
            path = ASSET_ROOT / rel
            self.assertTrue(path.is_file(), f"missing HD background {rel}")
            with Image.open(path) as im:
                self.assertEqual(im.size, (1280, 720), rel)

    def test_asset_maps_and_sheet_paths_resolve(self) -> None:
        am = AssetManager()
        for key, rel in ART_RESTRAINT_ICONS.items():
            self.assertTrue(am.exists(rel), key)
        for key, rel in DEVICE_STATE_ICONS.items():
            self.assertTrue(am.exists(rel), key)
        self.assertEqual(restraint_icon_key("Obedience Collar"), "collar")
        self.assertEqual(restraint_icon_key("Disruptor Core"), "core")
        self.assertEqual(restraint_icon_key("Wing Bar"), "wing_bar")
        self.assertIn("collar_states", SHEETS)
        self.assertIn("angel_motion", SHEETS)


class DeviceVsBoundAndSlowStartTests(unittest.TestCase):
    def test_solo_angel_starts_slow_without_10_bounds(self) -> None:
        st = GameState(seed=7)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        st.stage = 1
        st.spawn_encounter()
        CombatSystem(st)
        angel = st.players[0]
        # Only slow opening hold (CUFFS -> MANACLES, COLLAR) without Turn-1 Curse Cascade flooding bounds
        self.assertEqual(len(angel.binds), 2)
        self.assertEqual(len(angel.restraints), 1)
        # All 6 permanent devices remain equipped by default, separate from removable bounds
        self.assertEqual(len(angel.permanent_devices_view()), 6)
        self.assertEqual(len(main._active_restraint_details(angel)), 2)

    def test_devices_stay_permanent_and_separated_from_removable_bounds(self) -> None:
        angel = FallenAngel("Seraphiel")
        angel.apply_bind(ctl.Binding.COLLAR)
        angel.apply_bind(ctl.Binding.WING_BAR)
        angel.dev.charge = 45
        angel.dev.tail_mass = 4

        bound_names = dict(main._active_restraint_details(angel))
        self.assertIn("Obedience Collar", bound_names)
        self.assertIn("Wing Bar", bound_names)
        self.assertNotIn("Disruptor Core", bound_names)
        self.assertNotIn("Halo-Tails x4", bound_names)

        devs = main._active_device_details(angel)
        self.assertEqual(len(devs), 6)
        keys = [d["key"] for d in devs]
        self.assertEqual(keys, ["core", "tails", "circlet", "harness", "lattice", "plates"])
        self.assertIn("Obedience Collar", main._restraints(angel))
        self.assertNotIn("Core 45%", main._restraints(angel))

    def test_dormant_angel_with_only_curse_restraints_preserves_count(self) -> None:
        angel = FallenAngel("Seraphiel")
        for r in Restraint:
            angel.restraints.add(r)
        self.assertEqual(len(main._active_restraint_details(angel)), len(Restraint))

    def test_sidebar_and_journal_render_all_six_devices_and_bounds(self) -> None:
        angel = FallenAngel("Seraphiel")
        angel.restraints.add(Restraint.MANACLES)
        angel.apply_bind(ctl.Binding.COLLAR)
        angel.dev.charge = 55
        angel.v51.feather_stage = 2
        state = SimpleNamespace(players=[angel], log=[SimpleNamespace(text="Collar fastened.", color=(96, 214, 230))])

        class FakeRect:
            def __init__(self, x, y, w, h):
                self.x, self.y, self.w, self.h = int(x), int(y), int(w), int(h)
                self.width, self.height = self.w, self.h
                self.right, self.bottom = self.x + self.w, self.y + self.h
                self.centerx, self.centery = self.x + self.w // 2, self.y + self.h // 2
                self.topleft = (self.x, self.y)
                self.size = (self.w, self.h)

        class FakeFont:
            def size(self, text):
                return (len(str(text)) * 6, 12)

        class FakeSurface:
            def blit(self, *_a, **_k):
                return None

            def fill(self, *_a, **_k):
                return None

        painter = main.Painter.__new__(main.Painter)
        painter.f = {name: FakeFont() for name in ("huge", "big", "mid", "small", "tiny")}
        painter.renderer = SimpleNamespace(time=0.0)
        captured: list[str] = []

        def capture(_surf, _font, text, *_args, **_kwargs):
            captured.append(str(text))
            return None

        with mock.patch.object(main.pygame, "Surface", lambda *_a, **_k: FakeSurface(), create=True), \
             mock.patch.object(main.pygame, "Rect", FakeRect), \
             mock.patch.object(main.pygame, "draw", SimpleNamespace(rect=lambda *_a, **_k: None, circle=lambda *_a, **_k: None, arc=lambda *_a, **_k: None, line=lambda *_a, **_k: None), create=True), \
             mock.patch.object(main, "panel", lambda *_a, **_k: None), \
             mock.patch.object(main, "draw_text", capture):
            painter.run_sidebar(FakeSurface(), state)
            painter.journal_overlay(FakeSurface(), state, focus="devices")

        joined = " ".join(captured)
        self.assertIn("Obedience Collar", joined)
        self.assertIn("DEVICES (6 PERM)", joined)
        self.assertIn("Core: 55% HUM", joined)
        self.assertIn("Plume 2/5 · Skill", joined)
        self.assertIn("Circlet", joined)
        self.assertIn("Harness", joined)
        self.assertIn("Lattice", joined)
        self.assertIn("Plates", joined)
        self.assertIn("Oathbound Circlet", joined)
        self.assertIn("Seraphic Lattice", joined)

    def test_binding_visual_map_and_sync_visual_restraints(self) -> None:
        for bname, kv in BINDING_TO_VISUAL.items():
            self.assertEqual(binding_visual_value(bname), kv)
            RestraintKind(kv)

        app = main.GameApp.__new__(main.GameApp)
        app._visual_restraint_map = {}
        st = GameState(seed=17)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        st.spawn_encounter()
        angel = st.players[0]
        angel.apply_bind(ctl.Binding.COLLAR)
        angel.dev.charge = 72
        angel.v51.feather_stage = 3
        app.state = st
        app.chars = [Character(CharacterKind.FALLEN_ANGEL, angel.name, 260, 500)]
        app._sync_visual_restraints()

        ch = app.chars[0]
        self.assertEqual(ch.core_charge, 72)
        self.assertEqual(ch.feather_stage, 3)
        collar_vis = ch.restraint(RestraintKind.OBEDIENCE_COLLAR)
        self.assertIsNotNone(collar_vis)
        self.assertTrue(collar_vis.party_bound)
        self.assertEqual(collar_vis.display_name, "Obedience Collar")
        self.assertIs(app._visual_restraint_map[(ch.uid, RestraintKind.OBEDIENCE_COLLAR)], ctl.Binding.COLLAR)


class DevicesCommandAndSkillGambleTests(unittest.TestCase):
    def test_command_devices_includes_pull_tails_and_qte_reductions(self) -> None:
        st = GameState(seed=19)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL), PlayerConfig("W", PlayerClass.WARRIOR)], "Normal", endless=False)
        st.spawn_encounter()
        angel = st.players[0]
        c = CombatSystem(st)
        for _ in range(500):
            if c.phase is Phase.MENU and c.active is angel:
                break
            if c.phase in (Phase.MENU, Phase.TARGET):
                c.handle_key("return")
            elif c.phase is Phase.QTE:
                c.update(60.0)
            else:
                c.update(0.5)
        self.assertIs(c.active, angel)
        # Command merged into Skill cards; legacy _open_devices still opens the 6-device QTE submenu directly
        self.assertNotIn("Command", [m.label for m in c.menu])
        c._open_devices()
        self.assertEqual(c.menu_mode, "devices")
        labels = [m.label for m in c.menu]
        self.assertIn("Pull Tails", labels)
        self.assertIn("Vent Disruptor Core", labels)
        self.assertIn("Stabilize Circlet", labels)
        self.assertIn("Attune Lattice & Harness", labels)
        self.assertIn("Shed Feathers & Balance", labels)
        self.assertIn("Calibrate Belt", labels)

        # Activating Stabilize Circlet enters a multi-step RuneSequenceTrial QTE (no single-click win!)
        angel.v51.halo_stability = 60
        angel.v51.override_active = "invert"
        circ = next(m for m in c.menu if m.payload == "circlet")
        c._activate(circ)
        self.assertEqual(c.phase, Phase.QTE)
        self.assertIsInstance(c.qte, RuneSequenceTrial)
        c._execute(True)
        self.assertGreater(angel.v51.halo_stability, 60)
        self.assertIsNone(angel.v51.override_active)

    def test_halo_override_invert_reverses_menu_direction(self) -> None:
        st = GameState(seed=23)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL), PlayerConfig("W", PlayerClass.WARRIOR)], "Normal", endless=False)
        st.spawn_encounter()
        angel = st.players[0]
        c = CombatSystem(st)
        for _ in range(400):
            if c.phase is Phase.MENU and c.active is angel:
                break
            c.handle_key("return") if c.phase in (Phase.MENU, Phase.TARGET) else c.update(60.0 if c.phase is Phase.QTE else 0.5)
        angel.v51.override_active = "invert"
        start_idx = c.menu_idx
        c.handle_key("down")
        # With invert active, "down" moves upward (-1 modulo len(menu))
        self.assertEqual(c.menu_idx, (start_idx - 1) % len(c.menu))

    def test_skill_menu_is_5_to_7_gamble_with_library_chances(self) -> None:
        lib = library_with_chances("WARRIOR", stage=2)
        self.assertGreater(len(lib), 5)
        self.assertAlmostEqual(sum(r["chance_pct"] for r in lib), 100.0, places=3)
        rolled = roll_skill_gamble(random.Random(1), "WARRIOR", count=3)
        self.assertEqual(len(rolled), 3)

        st = GameState(seed=31)
        st.new_run([PlayerConfig("H", PlayerClass.WARRIOR)], "Normal", endless=False)
        st.spawn_encounter()
        c = CombatSystem(st)
        c._open_skills()
        self.assertEqual(c.menu_mode, "skill")
        combat_rows = [m for m in c.menu if m.kind not in ("skill_reroll", "back")]
        self.assertEqual(len(combat_rows), 4, f"expected 4 skill+card choices, got {len(combat_rows)}")
        self.assertNotIn("Library & Odds", [m.label for m in c.menu])
        self.assertIn("Reshuffle", [m.label for m in c.menu])
        self.assertEqual(c.menu[-1].label, "Back")
        first_labels = {m.label for m in combat_rows}
        c._activate(next(m for m in c.menu if m.kind == "skill_reroll"))
        next_labels = {m.label for m in c.menu if m.kind not in ("skill_reroll", "back")}
        self.assertEqual(len(next_labels), 4)
        self.assertNotEqual(first_labels, next_labels, "Reshuffle must swap the dealt Skill cards")

    def test_tails_999x_spiked_crystalline_and_core_500_overload(self) -> None:
        st = GameState(seed=41)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        st.spawn_encounter()
        angel = st.players[0]
        c = CombatSystem(st)
        # Escalate stacks -> 999x -> SPIKED -> CRYSTALLINE
        angel.dev.turns = 1
        for _ in range(7):
            angel.dev.grow_tail_escalation()
        self.assertEqual(angel.dev.tail_stacks, 999)
        self.assertEqual(angel.dev.tail_form, "NORMAL")
        angel.dev.grow_tail_escalation()
        self.assertEqual(angel.dev.tail_form, "SPIKED")
        angel.dev.grow_tail_escalation()
        self.assertEqual(angel.dev.tail_form, "CRYSTALLINE")
        # Turn start with Crystalline inflicts heavy non-lethal damage + debuffs
        angel.hp = angel.max_hp
        angel.lucidity = 80.0
        angel.dev.pulled = False
        angel.dev.turns = 5
        angel.dev.tail_form = "SPIKED"  # next turn mutates to CRYSTALLINE
        angel.on_turn_start(c)
        self.assertEqual(angel.dev.tail_form, "CRYSTALLINE")
        self.assertLess(angel.hp, angel.max_hp)
        self.assertGreaterEqual(angel.hp, 1)
        self.assertTrue(angel.statuses)
        # Pull reduces CRYSTALLINE -> SPIKED -> NORMAL and halves stacks
        angel.use("pull", None, True, c)
        self.assertEqual(angel.dev.tail_form, "SPIKED")
        angel.use("pull", None, True, c)
        self.assertEqual(angel.dev.tail_form, "NORMAL")
        self.assertLess(angel.dev.tail_stacks, 999)

        # Unstabilized Core latches at 100% then doubles 100 -> 200 -> 400 -> 500
        angel.dev.reset()
        angel.lucidity = 95.0
        angel.dev.charge = 85
        angel.dev.stabilized = False
        angel.core_add(c, 15)
        self.assertEqual(angel.dev.charge, 100)
        angel.lucidity = 95.0
        angel.on_turn_start(c)
        self.assertEqual(angel.dev.charge, 200)
        angel.lucidity = 95.0
        angel.on_turn_start(c)
        self.assertEqual(angel.dev.charge, 400)
        angel.lucidity = 95.0
        angel.on_turn_start(c)
        self.assertEqual(angel.dev.charge, 500)
        self.assertGreaterEqual(angel.hp, 1)

    def test_no_t_pose_and_enemy_remote_control_angel_only_and_voices(self) -> None:
        from ui.art_sprite import _select_angel_pose
        from systems.audio_system import AudioSystem
        am = AssetManager()
        for ctx in ({}, {"core_charge": 75}, {"tail_mass": 32}, {"tail_form": "CRYSTALLINE"}):
            _, pose = _select_angel_pose(am, ctx, set())
            self.assertNotEqual(pose, "pose_cast")
            self.assertIn(pose, ("pose_calm", "pose_idle", "pose_restrained"))
        for vkey in ("angel_hurt", "angel_bind", "angel_shock", "angel_struggle"):
            self.assertIn(vkey, AudioSystem.SFX_NAMES)

        # Enemy Remote Control activates ONLY when Angel is present
        st_w = GameState(seed=51)
        st_w.new_run([PlayerConfig("Garrick", PlayerClass.WARRIOR)], "Normal", endless=False)
        st_w.spawn_encounter()
        cw = CombatSystem(st_w)
        cw._enemy_remote_control(st_w.enemies[0])
        self.assertEqual(cw._last_remote_ctrl, "")

        st_a = GameState(seed=52)
        st_a.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        st_a.spawn_encounter()
        ca = CombatSystem(st_a)
        ca.round_no = 2
        st_a.players[0].end_hold()
        st_a.players[0].restraints = {Restraint.ANCHOR}
        ca._enemy_remote_control(st_a.enemies[0])
        self.assertTrue(bool(ca._last_remote_ctrl))

    def test_oathbound_halo_starts_at_zero_and_command_disruptor_stabilizes(self) -> None:
        from systems.inventory_system import ITEMS, Shop, apply_item
        import random

        st_w = GameState(seed=61)
        st_w.new_run([PlayerConfig("Garrick", PlayerClass.WARRIOR)], "Normal", endless=False)
        self.assertEqual(st_w.inventory.count("disruptor"), 0)
        shop_w = Shop(random.Random(1), st_w.players)
        self.assertNotIn("disruptor", {it.key for it, _ in shop_w.stock})

        st = GameState(seed=62)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        angel = st.players[0]
        self.assertEqual(angel.v51.halo_stability, 0)
        self.assertEqual(st.inventory.count("disruptor"), 2)
        shop_a = Shop(random.Random(1), st.players)
        self.assertIn("disruptor", {it.key for it, _ in shop_a.stock})

        st.spawn_encounter()
        c = CombatSystem(st)
        angel.v51.override_active = "invert"
        angel.v51.override_turns = 2
        self.assertTrue(apply_item(st.inventory, ITEMS["disruptor"], angel, angel, True, c))
        self.assertEqual(st.inventory.count("disruptor"), 1)
        self.assertEqual(angel.v51.halo_stability, 100)
        self.assertIsNone(angel.v51.override_active)
        # Cannot waste when already at 100% and no override active
        self.assertFalse(apply_item(st.inventory, ITEMS["disruptor"], angel, angel, True, c))

    def test_solo_angel_early_stages_1_and_2_have_winnable_enemy_tuning(self) -> None:
        st_solo = GameState(seed=71)
        st_solo.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        st_solo.spawn_encounter()
        hp_s1 = sum(e.max_hp for e in st_solo.enemies)

        st_war = GameState(seed=71)
        st_war.new_run([PlayerConfig("Garrick", PlayerClass.WARRIOR)], "Normal", endless=False)
        st_war.spawn_encounter()
        hp_w1 = sum(e.max_hp for e in st_war.enemies)
        self.assertLess(hp_s1, hp_w1, "Solo Angel Stage 1 enemies should be lighter than baseline")

        st_solo.spawn_encounter()  # Stage 2
        hp_s2 = sum(e.max_hp for e in st_solo.enemies)
        st_war.spawn_encounter()
        hp_w2 = sum(e.max_hp for e in st_war.enemies)
        self.assertLess(hp_s2, hp_w2, "Solo Angel Stage 2 enemies should be lighter than baseline")

    def test_all_seven_angel_devices_trigger_warnings_and_penalties_when_ignored(self) -> None:
        st = GameState(seed=81)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        st.stage = 4
        st.spawn_encounter()  # Stage 5: full device penalty check
        angel = st.players[0]
        c = CombatSystem(st)
        angel.hp, angel.mana, angel.stamina, angel.lucidity = 100, 40, 100, 100.0
        angel._bound_turns = 2
        angel.v51.feather_stage = 5
        angel.v51.core_interference = 50
        angel.v51.plate_balance = 35.0
        angel.on_turn_start(c)
        events_txt = " ".join(e.text for e in c.drain())
        self.assertIn("WINGS SHREDDED", events_txt)
        self.assertIn("LATTICE ARCING", events_txt)
        self.assertLess(angel.hp, 100)
        self.assertLess(angel.mana, 40)
        self.assertLess(angel.stamina, 100)
        self.assertEqual(angel.v51.feather_stage, 3)

    def test_angel_skins_vfx_bursts_and_new_sfx_registry(self) -> None:
        from core.cosmetics import get_skin, get_skins_for_class
        from ui.art_sprite import paint_art_sprite
        from ui.vfx import VFX
        from systems.audio_system import AudioSystem

        skins = get_skins_for_class("ANGEL")
        keys = [s.key for s in skins]
        self.assertIn("glacial", keys)
        self.assertGreaterEqual(len(keys), 5)
        self.assertNotEqual(get_skin("dawnlight").sprite_tint, get_skin("crimson").sprite_tint)

        import pygame
        surf_cache: dict[tuple[str, tuple[int, int] | None], pygame.Surface] = {}

        class _MemAssets:
            def _surf(self, sz: tuple[int, int]) -> pygame.Surface:
                s = pygame.Surface(sz, pygame.SRCALPHA)
                s.fill((220, 220, 235, 255))
                return s

            def model(self, _k: str):
                return self._surf((48, 80))

            def image(self, rel: str, size=None):
                sz = size if size is not None else (48, 80)
                return surf_cache.setdefault((rel, sz), self._surf(sz))

            def fx(self, *_a, **_k):
                return None

            def device(self, *_a, **_k):
                return None

            def device_state_icon(self, *_a, **_k):
                return None

            def restraint(self, *_a, **_k):
                return None

            def wing(self, *_a, **_k):
                return None

        am = _MemAssets()
        s_def = paint_art_sprite(am, "fallen_angel", 0.35, [], 0.5, skin_key="default")
        s_gold = paint_art_sprite(am, "fallen_angel", 0.35, [], 0.5, skin_key="dawnlight", force_pose="pose_idle")
        self.assertIsNotNone(s_def)
        self.assertIsNotNone(s_gold)

        vfx = VFX({"big": object(), "mid": object()})
        vfx.angel_skin_color = get_skin("glacial").halo_color
        for theme in ("bind", "free", "halo", "disruptor", "shred", "lattice", "overload", "crystal"):
            vfx.spawn_angel_burst((300.0, 420.0), theme)
        self.assertTrue(any(getattr(p, "shape", "square") in ("diamond", "feather") for p in vfx.particles))

        for sfx_key in ("angel_halo", "angel_crystal", "angel_disruptor", "wing_shred",
                        "restraint_surge", "defiance_ready"):
            self.assertIn(sfx_key, AudioSystem.SFX_NAMES)

    def test_restraint_defiance_writhe_and_shatter_surge_payoff(self) -> None:
        from entities.base_entity import Status

        st = GameState(seed=91)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        st.spawn_encounter()
        c = CombatSystem(st)
        angel = st.players[0]
        foe = c.enemies_alive()[0]
        angel.restraints = {Restraint.MANACLES, Restraint.IRON_GAG}
        angel.tightness = 2
        angel.stamina = 100
        angel.mana = 20
        angel.hp = angel.max_hp

        # Writhe builds Defiance + loosens a link (+1 break_momentum) + restores STA/MP
        angel.use("writhe", None, True, c)
        self.assertGreater(angel.defiance, 0)
        self.assertEqual(angel.break_momentum, 1)

        # At 100 Defiance, passing Break guarantees shatter even if RNG would fail, and fires Holy Shatter Surge
        angel.defiance = angel.DEFIANCE_MAX
        c.rng.random = lambda: 0.99  # worst possible RNG roll
        foe_hp_before = foe.hp
        angel.stamina = 60
        angel.mana = 15
        c.trial_result = {"id": "t1", "title": "Test", "tier": 1, "tier_name": "Mild", "quality": "clean", "slips": 0, "reason": ""}
        angel.use("break", None, True, c)
        self.assertEqual(len(angel.restraints), 1, "100 Defiance must guarantee shatter on trial pass")
        self.assertEqual(angel.defiance, 0)
        self.assertLess(foe.hp, foe_hp_before, "Shatter Surge must deal Holy damage to foe")
        self.assertGreater(angel.mana, 15, "Shatter Surge must restore MP")
        self.assertTrue(angel.has(Status.EMPOWERED))


class AngelInquisitionTests(unittest.TestCase):
    def test_question_bank_variety_and_shuffling(self) -> None:
        from systems.angel_inquisition import QUESTION_BANK, InquisitionTrial

        self.assertGreaterEqual(len(QUESTION_BANK), 24)
        cats = {q.category for q in QUESTION_BANK}
        self.assertEqual(cats, {"SOCIOLOGICAL PARADOX", "MORAL DILEMMA", "PSYCHOLOGICAL LESSON"})
        keys = [q.key for q in QUESTION_BANK]
        self.assertEqual(len(keys), len(set(keys)), "Duplicate question keys found")
        for q in QUESTION_BANK:
            self.assertEqual(len(q.choices), 4)
            self.assertTrue(0 <= q.correct_idx < 4)
            self.assertGreater(len(q.prompt), 40)

        # Across seeds, shuffled correct_idx must vary (not stuck at 0)
        q0 = QUESTION_BANK[0]
        positions = {InquisitionTrial(q0, rng=random.Random(s)).correct_idx for s in range(1, 30)}
        self.assertGreater(len(positions), 1)

        # Keyboard cursor + enter selects the highlighted choice
        tr = InquisitionTrial(q0, limit=30.0, rng=random.Random(5))
        target = tr.correct_idx
        for _ in range(target):
            tr.handle_key("down")
        tr.handle_key("return")
        self.assertTrue(tr.done)
        self.assertTrue(tr.success)

    def test_combat_inquisition_pass_fail_and_skill_card(self) -> None:
        from systems.angel_inquisition import InquisitionTrial

        st = GameState(seed=107)
        st.new_run([PlayerConfig("Seraphiel", PlayerClass.ANGEL)], "Normal", endless=False)
        st.spawn_encounter()
        c = CombatSystem(st)
        angel = st.players[0]

        # Advance cleanly to Fallen Angel's first MENU turn
        for _ in range(200):
            if c.phase is Phase.MENU and c.active is angel:
                break
            if c.phase is Phase.QTE:
                c.update(60.0)
            else:
                c.update(0.5)
        self.assertIs(c.active, angel)
        self.assertEqual(c.phase, Phase.MENU)

        # Angel Skill pool exposes Choir Trial card
        atk_pool, non_atk_pool = c._build_skill_pools(angel)
        all_cards = [ge for _k, ge in (atk_pool + non_atk_pool)]
        self.assertTrue(any(getattr(ge, "kind", "") == "inquisition" and ge.label == "Choir Trial" for ge in all_cards))

        # Trigger automatic curse inquisition (free_action=True) -> PASS shatters 1 restraint & returns to MENU
        angel.restraints = {Restraint.MANACLES, Restraint.IRON_GAG}
        angel.lucidity = 70.0
        angel.stamina = 40
        angel.defiance = 10
        started = c.start_curse_inquisition(angel, free_action=True, limit=30.0)
        self.assertTrue(started)
        self.assertEqual(c.phase, Phase.QTE)
        self.assertIsInstance(c.qte, InquisitionTrial)
        c.qte.choose(c.qte.correct_idx)
        c.update(0.05)
        self.assertEqual(c.phase, Phase.MENU)
        self.assertEqual(len(angel.restraints), 1)
        self.assertGreater(angel.lucidity, 70.0)
        self.assertGreater(angel.stamina, 40)
        self.assertGreater(angel.defiance, 10)

        # Trigger Skill-card inquisition (free_action=False) -> FAIL damages LUC, spikes Core, raises Tightness
        angel.dev.charge = 20
        angel.tightness = 1
        luc_before = angel.lucidity
        started2 = c.start_curse_inquisition(angel, free_action=False, limit=30.0)
        self.assertTrue(started2)
        wrong = (c.qte.correct_idx + 1) % 4
        c.qte.choose(wrong)
        c.update(0.05)
        self.assertEqual(c.phase, Phase.RESOLVE)
        self.assertLess(angel.lucidity, luc_before)
        self.assertEqual(angel.dev.charge, 32)
        self.assertEqual(angel.tightness, 2)


if __name__ == "__main__":
    unittest.main()
