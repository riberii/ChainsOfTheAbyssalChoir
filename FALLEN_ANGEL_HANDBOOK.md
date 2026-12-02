# Fallen Angel Class Handbook (`Seraphiel`)

> **Class Archetype:** High-risk Bound-Reactor Duelist / Challenge Class  
> **Base Stats (Lv.1):** `HP 100` · `MP 40` · `STA 100` · `ATK 14` · `DEF 4` · `SPD 6` · `Lucidity 100`

---

## 1. Starting Loadout & Opening Rules

- **Starting Satchel (Angel Party):**
  - `2× Health Potion` (Restore 40% max HP)
  - `1× Mana Potion` (+45 MP, +30 STA)
  - `1× Bolt Cutters` (*Angel-only*, breaks 1 removable restraint)
  - `1× Lucid Draught` (*Angel-only*, +50 Lucidity)
  - `2× Command Disruptor` (*Angel-only*, **stabilizes Oathbound Halo to `100%` and clears active override**)
- **Choir's Hold (Solo Round 1):** When fighting solo, the Choir seizes her in `Penitent Manacles` and `Obedience Collar` for Round 1 before releasing her on Round 2. (Stages 1–2 solo enemies have lighter HP/ATK and reduced Remote AI frequency to give her a fighting chance.)
- **Unified Combat Menu:** Root menu is **`Attack`** / **`Skill`** (4-card rotating hand with **`Reshuffle`**) / **`Item`**.

---

## 2. All 7 Permanent Devices (Never Removed — Must Be Managed!)

All 7 devices stay permanently active on the Fallen Angel. Hover any device in the top-left `DEVICES` panel for live status, or manage them via **`Skill` (`GEAR` cards)**.

| # | Device | Start | Danger & Escalation | Visual Cue | Counterplay (`Skill` / `Item`) |
|---|---|---|---|---|---|
| 1 | **Disruptor Core** | `35%` | Climbs each turn (`100%` stays **CRITICAL** if unstabilized and surges toward `500%`, dealing massive HP/LUC overload blasts). `>= 40%` blocks passive MP regen. | Orbiting cylinder glows cyan (`>=40%`) and erupts in a crimson pillar (`>=100%`). | **`Vent Core`** (`-Core%`), **`Throttle Core`** (halves gain + `+STA`), **`Fix Circlet`** |
| 2 | **Halo-Tails** | `1x` | Escalates `1x -> 999x -> SPIKED -> CRYSTALLINE`. Drains STA every turn; `SPIKED` adds Bleed; `CRYSTALLINE` shatters for HP/STA/LUC damage + debuffs (`EXPOSED`, `SUPPRESSED`, `CHILL`, `BURN`). | Wings shift from folded -> spread -> barbed -> glowing crystal cluster & burst FX. | **`Pull Tails`** (Timing QTE halves mass on hit; doubles on miss) |
| 3 | **Oathbound Circlet (Halo)** | **`0%`** | Starts at **`0%`**! Below `30%`, drains `-2 LUC/turn` and gives enemies up to **55% chance/turn** to hijack controls (`invert` menu direction, `suppress`, `interrupt`, `surge`, etc.). | Cracked halo crown (`halo_crown_cracked`) until stabilized `>= 75%` (`halo_crown_0`). | **`Command Disruptor`** item (instant `100%` + clears override) or **`Fix Circlet`** (Rune QTE, `+20%`) |
| 4 | **Aetheric Harness & Compression Belt** | `0/3` | While uncalibrated (`0/3`), constricts recovery (`-3 STA/turn` from turn 2+). Calibrating `>= 2/3` modules flips this into `+3 STA/turn` steadiness. | Torso harness and waist belt render directly over her chest/waist until `3/3` calibrated. | **`Tune Belt`** (Calibration QTE) |
| 5 | **Seraphic Containment Lattice** | `0%` | Above `40%` interference, arcs static heat into your Core (`+6%` to `+10% Core/turn`) and drains `-2` to `-5 MP/turn` with **`LATTICE ARCING!`** alert. | Spinning lattice orb behind her left shoulder; glows crimson when `>= 40%`. | **`Attune Cage`** (QTE `-25%` interference) |
| 6 | **Equilibrium Plates & Celestial Tether** | `BAL 0` | High plate tilt (`|BAL| >= 25`) or tether tension (`>= 40%`) trips footing (`-4 STA/turn`); extreme tilt/tension (`>= 40` / `>= 60%`) inflicts **`EXPOSED`**. | Glowing floor disc, tilted plates, and tether whip under/behind her feet. | **`Shed Plumes`** (re-centers plates & slackens tether) or **`Step`** |
| 7 | **Abyssal Plumage (Wing Shroud)** | `F0/5` | Grows `+1/turn`. `F3/5` drags `-2 STA`; `F4/5` tears (`-2 HP, -4 STA`); **`F5/5` (`WINGS SHREDDED!`)** violently shreds for `-6 HP`, `-6 STA`, `-8 LUC` and drops back to `F3/5`. | Growing wing feather stages + crimson wing-shred aura at `F4/5+`. | **`Shed Plumes`** (Timing QTE `-2` stages + stabilizes for 2 turns) |

---

## 3. Removable Restraints & Enemy Remote Control (`[REMOTE AI]`)

- **How to Remove:** Hover the restraint directly on the Fallen Angel standee and press **`[E]`** to trigger its Restraint Trial QTE, use **`Break Free`** in `Skill`, or use **`Bolt Cutters`** from `Item`.
- **6 Removable Restraints:**
  1. **Penitent Manacles**: `Attack` requires a Typing QTE (botched word wastes the attack).
  2. **Iron Gag**: `Item` usage requires a Mash QTE (failure loses the item and hurts her).
  3. **Sensory Deprivation (Blindfold)**: Hides enemy attack intents (`??? SENSES DEPRIVED`).
  4. **Spiked Sabatons**: `25%` recoil damage on physical strikes.
  5. **Barbed Wings**: Bleed damage + `-3 STA/turn`.
  6. **Abyssal Anchor**: Locks `Aerial Dash` and drains `-4 STA/turn`.
- **Obedience Collar (`Party/Enemy Bind`):** Shocks defiance (`-HP`, `-LUC`, never lethal) and prevents Bloodlust frenzy by dragging Lucidity back to heel (`+SHOCK`).
- **Enemy Remote Control (`[REMOTE AI]`):** Enemies actively target Fallen Angel's devices—clamping missing restraints if she breaks free, triggering **Remote Collar Shocks**, hijacking her **Oathbound Circlet**, pulsing **Halo-Tails**, and overclocking her **Disruptor Core** (`Stage 3+`).

---

## 4. Essential Survival Loop (Stages 1–2 & Beyond)

1. **Drink `Command Disruptor` early** (you start with **2**) if an Override hits or you want `100%` Halo stability immediately; buy refills in the Shop (*Angel-only*, `120g`).
2. **Use `Reshuffle` freely** in the `Skill` menu (`Free`, swaps all 4 cards) to dig for `GEAR` maintenance cards (`Shed Plumes`, `Pull Tails`, `Vent Core`, `Tune Belt`, `Attune Cage`) or `ATK`/`DEF` cards (`Chains Taut`, `Halo Burst`, `Binding Verdict`, `Lucid Hymn`).
3. **Never let `Feather Stage` hit `F5/5`**, **`Lattice` stay `>= 40%`**, or **`Core` sit unstabilized at `100%`**—all three compound exponentially if ignored.
4. **Hover restraints on her sprite + press `[E]`** to clear `Penitent Manacles` or `Sensory Deprivation` without spending an item.
