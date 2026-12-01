# Chains of the Abyssal Choir — Restraint Visual Asset Pack

This package collects the newly generated restraint-focused concept sheet and separated category panels.

## Contents
- `01_Master_Sheets/` — complete reference sheet.
- `02_Restraint_Design_Panels/` — Penitent Manacles, blindfolds, gags, Spiked Sabatons, chains/collars, belts/cages, arm/leg restraint concepts.
- `03_Devices_And_Accessories/` — harness/strap concepts, special devices, mechanical add-ons.
- `04_UI_VFX_Animation/` — UI indicators, VFX, animation-state references, integration preview, color variants, detail closeups.

## Integration warning
These are **visual concept/reference panels**, not ready-to-drop sprite sheets. The panels contain multiple objects, labels, and backgrounds. An integrating AI or artist must:
1. Redraw or extract each individual item as a separate asset.
2. Remove backgrounds and export transparent PNGs.
3. Create consistent frame sizes, pivots, padding, and naming.
4. Produce separate idle / active / locked / damaged / released states where applicable.
5. Connect each asset to the existing game's restraint IDs, renderer, animations, UI, audio, and gameplay state.
6. Verify the result in the actual Pygame build.

Do not treat a concept shown here as an implemented game mechanic. Keep all character designs fully clothed, adult, non-sexual, and non-explicit during integration.

## Naming note
`Spiked Sabatons` are armored boots. Do not confuse them with `Spiked Batons`, which are separate weapon props if the game contains them.
