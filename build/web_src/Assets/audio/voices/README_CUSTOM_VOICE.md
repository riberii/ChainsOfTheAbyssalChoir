# Custom Fallen Angel Voice Clips (`Assets/audio/voices/`)

The game includes built-in procedural vocal reaction SFX (`angel_hurt`, `angel_bind`, `angel_shock`, `angel_struggle`) synthesized offline in `systems/audio_system.py`.

If you want to drop in **real recorded / CC0 anime or fantasy voice clips** from the internet, place **16-bit PCM WAV files** right in this folder and the engine will automatically load and override the synthesized voices at startup!

## Accepted Filenames (drop up to 3 variations each)
- `angel_hurt.wav`, `angel_hurt_1.wav`, `angel_hurt_2.wav` — Played when enemies damage the Fallen Angel.
- `angel_bind.wav`, `angel_bind_1.wav`, `angel_bind_2.wav` — Played when a restraint / remote bind locks onto her.
- `angel_shock.wav`, `angel_shock_1.wav`, `angel_shock_2.wav` — Played when the Obedience Collar / Remote Shock / Core surges.
- `angel_struggle.wav`, `angel_struggle_1.wav`, `angel_struggle_2.wav` — Played when she shatters a restraint or breaks free.

## Recommended Clip Length, Source & Editing Settings
- **Where to download free / CC0 voice packs**:
  - **Freesound.org** (`license:Creative Commons 0`): search `"female hurt gasp"`, `"female effort grunt"`, `"female gasp"`, or `"magic cast voice"`.
  - **OpenGameArt.org** (`CC0` / `CC-BY`): search `"female voice pack"`, `"RPG voice"`, `"effort grunts"`.
  - **Kenney.nl** or **Itch.io** free CC0 anime/RPG voice SFX packs.
- **Recommended clip duration**:
  - **Hurt / Shock / Bind**: **0.25s – 0.65s** (punchy reaction so combat never feels delayed).
  - **Struggle / Break Free**: **0.45s – 1.10s** (triumphant exhale/cry).
- **How to crop & export cleanly (e.g. Audacity or `ffmpeg`)**:
  - Trim silence at start/end so the reaction starts immediately (< 20 ms lead-in) and fades out over the final 30 ms to prevent clicks.
  - Export as **WAV (Microsoft) signed 16-bit PCM**, `44100 Hz`, mono or stereo:
    - Example `ffmpeg` one-liner to crop `0.05s` to `0.55s` into `angel_hurt.wav`:
      `ffmpeg -y -i raw_clip.mp3 -ss 0.05 -t 0.50 -ar 44100 -sample_fmt s16 angel_hurt.wav`
