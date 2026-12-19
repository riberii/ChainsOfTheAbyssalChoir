"""
abyssal_choir/systems/audio_system.py
=====================================

Fully procedural audio for ABYSSAL CHOIR.  Every sound effect and every
background-music loop is synthesised at runtime with ``numpy`` and played
through ``pygame.mixer`` -- no external audio files are required.

Public API
----------
    from abyssal_choir.systems.audio_system import (
        AudioSystem, get_audio_system, play_sfx, play_bgm, stop_bgm,
    )

    audio = get_audio_system()          # lazily creates the singleton
    audio.play_sfx("slash")             # or the module level play_sfx("slash")
    audio.play_bgm(1)                   # or the module level play_bgm(1)

Sound effects (``play_sfx``):
    "slash"           white-noise sweep for blade attacks
    "magic_bolt"      FM sine rise for spell casting
    "chain_clank"     inharmonic metallic ring for metal restraints
    "thorn_snap"      friction scratch + wood crack for thorn vines
    "struggle_burst"  bass thump + glass-shatter synth for breaking bondage

Level BGM (``play_bgm(level)``):
    1  dark A-minor ambient pad (drones, detuned pads, glints, cave wind)
    2  gothic cathedral organ + formant choir (D minor, cathedral reverb, bells)
    3  high-tempo (160 BPM) arpeggiator boss battle (E minor, drums, bass, lead)

Safety:
    * If numpy / pygame are missing, or no audio device can be opened, the
      system silently disables itself: every method keeps working and simply
      returns ``False``.  The game never crashes because of audio.
    * BGM loops are rendered on a background thread so the game loop never
      stalls; loops are rendered once and cached.
    * All loops are built from circular (wrap-around) mixing and circular FFT
      reverb, so they repeat seamlessly.
"""

from __future__ import annotations

import array
import logging
import math
from pathlib import Path
import random
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Sequence

try:
    import numpy as np
except Exception:  # numpy missing -> audio disabled gracefully
    np = None

try:
    import pygame
except Exception:  # pygame missing -> audio disabled gracefully
    pygame = None

__all__ = [
    "AudioSystem",
    "AudioManager",
    "get_audio_system",
    "init_audio",
    "play_sfx",
    "play_bgm",
    "stop_bgm",
    "set_sfx_volume",
    "set_bgm_volume",
    "toggle_mute",
    "shutdown_audio",
]

LOGGER = logging.getLogger("abyssal_choir.audio")

TWO_PI = 2.0 * math.pi


# ======================================================================
# Low level DSP helpers
# ======================================================================

def _midi_to_hz(midi: float) -> float:
    """Convert a MIDI note number to a frequency in Hz."""
    return 440.0 * (2.0 ** ((float(midi) - 69.0) / 12.0))


def _num_samples(seconds: float, sr: int) -> int:
    """Number of samples for a duration (always at least one)."""
    return max(1, int(round(seconds * sr)))


def _time_axis(n: int, sr: int):
    """Time vector in seconds for ``n`` samples."""
    return np.arange(n, dtype=np.float64) / float(sr)


def _normalize(x, peak: float = 0.9):
    """Scale an array so its absolute peak equals ``peak``."""
    if x.size == 0:
        return x
    m = float(np.max(np.abs(x)))
    if m > 1e-12:
        return x * (peak / m)
    return x


def _pan_gains(pan: float):
    """Equal-power pan law.  pan in [-1 (left), +1 (right)]."""
    pan = min(1.0, max(-1.0, float(pan)))
    angle = (pan + 1.0) * math.pi / 4.0
    return math.cos(angle), math.sin(angle)


def _mix_into(buf, start: int, seg, pan: float = 0.0, gain: float = 1.0, wrap: bool = False) -> None:
    """
    Add a mono segment into a stereo float buffer (n, 2) at ``start``.

    wrap=True  : the segment wraps around the end of the buffer (seamless loops)
    wrap=False : the segment is clipped at the buffer edges
    """
    n = buf.shape[0]
    length = seg.shape[0]
    start = int(start)
    if n == 0 or length == 0:
        return
    left_gain, right_gain = _pan_gains(pan)
    left_gain *= gain
    right_gain *= gain

    if wrap:
        start %= n
        if length > n:
            seg = seg[:n]
            length = n
    else:
        if start >= n or start + length <= 0:
            return
        if start < 0:
            seg = seg[-start:]
            length = seg.shape[0]
            start = 0
        if start + length > n:
            length = n - start
            seg = seg[:length]

    first = min(length, n - start)
    buf[start:start + first, 0] += seg[:first] * left_gain
    buf[start:start + first, 1] += seg[:first] * right_gain
    rest = length - first
    if rest > 0:
        buf[:rest, 0] += seg[first:first + rest] * left_gain
        buf[:rest, 1] += seg[first:first + rest] * right_gain


def _fft_filter(x, sr: int, low: Optional[float] = None, high: Optional[float] = None):
    """Smooth zero-phase band filter (12 dB/oct style) applied in the FFT domain."""
    n = x.shape[0]
    spectrum = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    mask = np.ones_like(freqs)
    if high is not None:
        mask = mask / (1.0 + (freqs / float(high)) ** 4)
    if low is not None:
        mask = mask / (1.0 + (float(low) / np.maximum(freqs, 1e-9)) ** 4)
    return np.fft.irfft(spectrum * mask, n)


def _adsr(n: int, sr: int, attack: float, decay: float, sustain: float, release: float):
    """Linear ADSR envelope; the release is applied at the very end of the buffer."""
    env = np.full(n, float(sustain))
    na = min(n, max(1, int(attack * sr)))
    env[:na] = np.linspace(0.0, 1.0, na, endpoint=False)
    nd = int(decay * sr)
    end_d = min(n, na + nd)
    if end_d > na:
        env[na:end_d] = np.linspace(1.0, sustain, end_d - na, endpoint=False)
    nr = min(n, int(release * sr))
    if nr > 0:
        env[n - nr:] *= np.linspace(1.0, 0.0, nr)
    return env


def _stack(phase, amps: Sequence[float], f_max: float, sr: int):
    """
    Additive harmonic stack.  ``phase`` is the fundamental's phase (radians),
    ``amps[k]`` is the amplitude of harmonic k+1.  Uses the Chebyshev
    recurrence sin((h+1)p) = 2 cos(p) sin(hp) - sin((h-1)p), so only two
    transcendental calls are needed no matter how many harmonics are summed.
    Harmonics above 0.45 * sample-rate (based on ``f_max``) are skipped.
    """
    out = np.zeros_like(phase)
    if len(amps) == 0:
        return out
    s_prev = np.zeros_like(phase)
    s_cur = np.sin(phase)
    c2 = 2.0 * np.cos(phase)
    harmonic = 1
    for a in amps:
        if harmonic * f_max >= sr * 0.45:
            break
        if a != 0.0:
            out += a * s_cur
        s_next = c2 * s_cur - s_prev
        s_prev = s_cur
        s_cur = s_next
        harmonic += 1
    return out


def _inharmonic(freq: float, dur: float, sr: int, ratios: Sequence[float], amps: Sequence[float],
                decays: Sequence[float], rng=None, attack: float = 0.0008):
    """Bank of exponentially decaying sine partials (bells, metal, wood)."""
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    out = np.zeros(n)
    for ratio, amp, decay in zip(ratios, amps, decays):
        f = freq * ratio
        if f >= sr * 0.45:
            continue
        phi = rng.uniform(0.0, TWO_PI) if rng is not None else 0.0
        out += amp * np.sin(TWO_PI * f * t + phi) * np.exp(-t / decay)
    if attack > 0.0:
        na = min(n, max(1, int(attack * sr)))
        out[:na] *= np.linspace(0.0, 1.0, na)
    return out


def _swept_noise(duration: float, sr: int, rng, f_start: float, f_end: float,
                 width_oct: float = 1.0, frame: int = 512):
    """
    White noise run through a band-pass whose centre frequency sweeps
    exponentially from ``f_start`` to ``f_end`` (STFT overlap-add, Hann/50 %).
    """
    n = _num_samples(duration, sr)
    hop = frame // 2
    padded = n + 2 * frame
    noise = rng.uniform(-1.0, 1.0, padded)
    window = 0.5 - 0.5 * np.cos(TWO_PI * np.arange(frame) / frame)
    freqs = np.fft.rfftfreq(frame, 1.0 / sr)
    log_f = np.log2(np.maximum(freqs, 1.0))
    out = np.zeros(padded)
    frames = (padded - frame) // hop + 1
    ratio = f_end / f_start
    for i in range(frames):
        pos = i * hop
        progress = min(1.0, max(0.0, (pos + frame / 2.0 - frame) / float(n)))
        centre = f_start * (ratio ** progress)
        mask = np.exp(-0.5 * ((log_f - math.log2(centre)) / width_oct) ** 2)
        spectrum = np.fft.rfft(noise[pos:pos + frame] * window) * mask
        out[pos:pos + frame] += np.fft.irfft(spectrum, frame)
    return _normalize(out[frame:frame + n], 1.0)


def _fade_edges(buf, sr: int, fade_in: float = 0.001, fade_out: float = 0.012):
    """Short fades on a stereo buffer to avoid clicks at the start / end."""
    n = buf.shape[0]
    fi = min(n, max(1, int(fade_in * sr)))
    fo = min(n, max(1, int(fade_out * sr)))
    buf[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    buf[n - fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    return buf


def _circular_reverb(buf, sr: int, rng, decay_s: float, wet: float,
                     lowpass_hz: float = 5500.0, highpass_hz: float = 120.0,
                     predelay_s: float = 0.02):
    """
    Stereo noise-burst reverb using *circular* FFT convolution, so the reverb
    tail wraps around the loop point and the loop stays seamless.
    """
    n = buf.shape[0]
    pre = int(predelay_s * sr)
    ir_len = int(min(n - pre - 1, sr * decay_s * 1.25))
    if ir_len < 16:
        return buf.copy()
    t = np.arange(ir_len) / float(sr)
    envelope = np.exp(-6.9078 * t / decay_s)  # -60 dB at decay_s seconds
    out = np.empty_like(buf)
    for ch in range(buf.shape[1]):
        noise = rng.standard_normal(ir_len) * envelope
        noise = _fft_filter(noise, sr, highpass_hz, lowpass_hz)
        noise = noise / (math.sqrt(float(np.sum(noise * noise))) + 1e-12)
        ir = np.zeros(n)
        ir[pre:pre + ir_len] = noise
        dry = buf[:, ch]
        wet_sig = np.fft.irfft(np.fft.rfft(dry) * np.fft.rfft(ir), n)
        out[:, ch] = dry * (1.0 - wet) + wet_sig * wet * 1.3
    return out


def _finalize_music(buf, target_rms: float):
    """Remove DC, level to a target RMS and gently soft-clip (memoryless -> loop safe)."""
    buf = buf - np.mean(buf, axis=0, keepdims=True)
    rms = float(np.sqrt(np.mean(buf * buf)))
    if rms > 1e-9:
        buf = buf * (target_rms / rms)
    return np.tanh(buf * 1.25) * 0.92


def _pack_samples(stereo, channels: int, fmt: int):
    """Convert a float stereo array (n, 2) to the raw sample format the mixer expects."""
    if channels == 1:
        data = stereo.mean(axis=1, keepdims=True)
    elif channels == 2:
        data = stereo
    else:
        data = np.stack([stereo[:, i % 2] for i in range(channels)], axis=1)
    data = np.clip(data, -1.0, 1.0)
    if fmt == 16:
        out = (data * 32767.0 + 32768.0).astype(np.uint16)
    elif fmt == -8:
        out = (data * 127.0).astype(np.int8)
    elif fmt == 8:
        out = (data * 127.0 + 128.0).astype(np.uint8)
    elif fmt in (32, -32):
        out = data.astype(np.float32)
    else:  # -16 (signed 16-bit) and anything unknown
        out = (data * 32767.0).astype(np.int16)
    return np.ascontiguousarray(out)


# ======================================================================
# Sound effect synthesis
# ======================================================================

def _synth_slash(sr: int, rng):
    """Blade attack: a bright white-noise sweep with a darker body, panned left -> right."""
    dur = 0.34
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    jitter = rng.uniform(0.9, 1.12)
    hiss = _swept_noise(dur, sr, rng, 1800.0 * jitter, 11000.0, width_oct=1.15)
    body = _swept_noise(dur, sr, rng, 350.0 * jitter, 2400.0, width_oct=1.0)
    hiss_env = (1.0 - np.exp(-t / 0.004)) * np.exp(-t / 0.075)
    body_env = (1.0 - np.exp(-t / 0.010)) * np.exp(-t / 0.110)
    mono = hiss * hiss_env + 0.45 * body * body_env
    theta = np.linspace(0.25, 1.30, n)
    out = np.stack([mono * np.cos(theta), mono * np.sin(theta)], axis=1)
    out = _normalize(out, 0.9)
    return _fade_edges(out, sr)


def _synth_magic_bolt(sr: int, rng):
    """Spell cast: exponentially rising FM sine with shimmer, tremolo and echoes."""
    total = 1.1
    body_dur = 0.75
    n = _num_samples(total, sr)
    t = _time_axis(n, sr)
    prog = np.clip(t / body_dur, 0.0, 1.0)
    f_lo = 260.0 * rng.uniform(0.95, 1.06)
    f_hi = 1500.0
    carrier = f_lo * (f_hi / f_lo) ** (prog ** 1.35)
    modulator = carrier * 2.0
    phase_c = TWO_PI * np.cumsum(carrier) / sr
    phase_m = TWO_PI * np.cumsum(modulator) / sr
    index = 1.5 + 4.5 * np.sin(math.pi * np.clip(prog * 1.15, 0.0, 1.0))
    core = np.sin(phase_c + index * np.sin(phase_m))
    shimmer = np.sin(2.0 * phase_c + 0.8 * np.sin(1.5 * phase_m))
    tremolo = 1.0 + 0.18 * np.sin(TWO_PI * 16.0 * t)
    env = np.minimum(1.0, t / 0.03) * (1.0 - prog ** 4)
    mono = (core + 0.28 * shimmer) * env * tremolo

    wet = mono.copy()
    delay = int(0.085 * sr)
    for k in (1, 2, 3):
        d = delay * k
        if d < n:
            wet[d:] += mono[:n - d] * (0.38 ** k)

    haas = max(1, int(0.0006 * sr))
    right = np.concatenate([np.zeros(haas), wet[:-haas]])
    out = np.stack([wet, right], axis=1)
    out = _normalize(out, 0.85)
    return _fade_edges(out, sr, 0.002, 0.02)


def _synth_chain_clank(sr: int, rng):
    """Metal restraints: free-bar inharmonic partials struck several times plus link rattle."""
    dur = 1.1
    n = _num_samples(dur, sr)
    buf = np.zeros((n, 2))
    ratios = (1.0, 2.76, 5.40, 8.93, 13.34, 18.64)
    amps = (1.0, 0.75, 0.55, 0.40, 0.25, 0.15)
    decays = (0.30, 0.20, 0.13, 0.085, 0.05, 0.03)
    hits = (
        (0.000, 1.00, 540.0, -0.30),
        (0.090, 0.70, 655.0, 0.25),
        (0.175, 0.50, 490.0, -0.10),
        (0.310, 0.35, 720.0, 0.40),
    )
    for t_start, gain, f0, pan in hits:
        f0 = f0 * rng.uniform(0.97, 1.03)
        seg = _inharmonic(f0, dur - t_start, sr, ratios, amps, decays, rng)
        click_n = _num_samples(0.02, sr)
        click = _fft_filter(rng.uniform(-1.0, 1.0, click_n), sr, 2500.0, 9000.0)
        click = click * np.exp(-_time_axis(click_n, sr) / 0.004)
        seg[:click_n] += 1.4 * click
        _mix_into(buf, int(t_start * sr), seg, pan, gain)

    rattle_n = _num_samples(0.5, sr)
    bursts = np.zeros(rattle_n)
    for _ in range(14):
        onset = int(rng.uniform(0.0, 0.4) * sr)
        tau = rng.uniform(0.004, 0.012)
        length = min(rattle_n - onset, int(tau * 6.0 * sr))
        if length > 1:
            bursts[onset:onset + length] += rng.uniform(0.2, 1.0) * np.exp(-np.arange(length) / sr / tau)
    rattle = _fft_filter(rng.uniform(-1.0, 1.0, rattle_n), sr, 2800.0, 8500.0) * bursts
    _mix_into(buf, 0, rattle, 0.0, 0.45)

    buf = _normalize(buf, 0.9)
    return _fade_edges(buf, sr, 0.0005, 0.03)


def _synth_thorn_snap(sr: int, rng):
    """Thorn vines: scratchy friction rising into a sharp wooden crack with splinters."""
    dur = 0.6
    n = _num_samples(dur, sr)
    buf = np.zeros((n, 2))

    friction_dur = 0.17
    fn = _num_samples(friction_dur, sr)
    ft = _time_axis(fn, sr)
    scratch = _fft_filter(rng.uniform(-1.0, 1.0, fn), sr, 900.0, 4200.0)
    knots = rng.uniform(0.15, 1.0, int(friction_dur * 90) + 2)
    jitter = np.interp(np.linspace(0, len(knots) - 1, fn), np.arange(len(knots)), knots)
    friction = scratch * jitter * (ft / friction_dur) ** 1.6
    _mix_into(buf, 0, _normalize(friction, 1.0), -0.10, 0.55)

    snap_at = int(friction_dur * sr)
    crack_n = _num_samples(0.06, sr)
    crack = _fft_filter(rng.uniform(-1.0, 1.0, crack_n), sr, 1800.0, 9000.0)
    crack = _normalize(crack * np.exp(-_time_axis(crack_n, sr) / 0.010), 1.0)
    _mix_into(buf, snap_at, crack, 0.0, 1.2)

    wood = _inharmonic(rng.uniform(170.0, 210.0), 0.25, sr,
                       (1.0, 2.35, 4.10, 6.30), (1.0, 0.70, 0.45, 0.25),
                       (0.055, 0.040, 0.025, 0.015), rng)
    _mix_into(buf, snap_at, wood, 0.0, 0.7)

    for _ in range(4):
        onset = friction_dur + rng.uniform(0.03, 0.30)
        tick_n = _num_samples(0.012, sr)
        tick = _fft_filter(rng.uniform(-1.0, 1.0, tick_n), sr, 3000.0, None)
        tick = tick * np.exp(-_time_axis(tick_n, sr) / 0.003)
        _mix_into(buf, int(onset * sr), _normalize(tick, 1.0), rng.uniform(-0.7, 0.7), rng.uniform(0.15, 0.40))

    buf = _normalize(buf, 0.9)
    return _fade_edges(buf, sr, 0.001, 0.03)


def _synth_struggle_burst(sr: int, rng):
    """Breaking free: saturated sub-bass thump layered with a glass-shatter synth."""
    dur = 1.2
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    buf = np.zeros((n, 2))

    # --- bass thump: pitch-dropping sine, warmed up with saturation -------------
    pitch = 38.0 + 95.0 * np.exp(-t / 0.06)
    thump = np.sin(TWO_PI * np.cumsum(pitch) / sr) * np.exp(-t / 0.20)
    thump = np.tanh(2.4 * thump)
    knock_n = _num_samples(0.05, sr)
    knock = _fft_filter(rng.uniform(-1.0, 1.0, knock_n), sr, None, 450.0)
    knock = _normalize(knock * np.exp(-_time_axis(knock_n, sr) / 0.012), 1.0)
    _mix_into(buf, 0, thump, 0.0, 1.0)
    _mix_into(buf, 0, knock, 0.0, 0.9)

    # --- glass shatter: many short, bright, inharmonic shards -------------------
    for _ in range(90):
        f0 = rng.uniform(2200.0, 12500.0)
        onset = min(0.6, rng.exponential(0.08))
        tau = rng.uniform(0.025, 0.20) * (1.15 - min(1.0, f0 / 14000.0))
        start = int(onset * sr)
        length = min(n - start - 1, int(tau * 7.0 * sr))
        if length < 8:
            continue
        st = _time_axis(length, sr)
        shard = np.sin(TWO_PI * f0 * st + rng.uniform(0.0, TWO_PI))
        if f0 * 2.31 < sr * 0.45:
            shard += 0.45 * np.sin(TWO_PI * f0 * 2.31 * st + rng.uniform(0.0, TWO_PI))
        shard *= np.exp(-st / tau)
        _mix_into(buf, start, shard, rng.uniform(-0.9, 0.9), rng.uniform(0.08, 0.28))

    # --- the initial "crack" of the glass --------------------------------------
    crack_n = _num_samples(0.25, sr)
    crack = _fft_filter(rng.uniform(-1.0, 1.0, crack_n), sr, 4500.0, None)
    crack = _normalize(crack * np.exp(-_time_axis(crack_n, sr) / 0.05), 1.0)
    _mix_into(buf, int(0.01 * sr), crack, 0.0, 0.5)

    buf = _normalize(buf, 0.95)
    return _fade_edges(buf, sr, 0.0005, 0.05)


def _synth_impact(sr: int, rng):
    """Short, weighty impact for damage received (low thump + sharp contact noise)."""
    dur = 0.24
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    pitch = 132.0 * np.exp(-t / 0.045) + 42.0
    body = np.sin(TWO_PI * np.cumsum(pitch) / sr) * np.exp(-t / 0.125)
    noise = _fft_filter(rng.uniform(-1.0, 1.0, n), sr, 700.0, 8500.0)
    noise *= np.exp(-t / 0.026)
    mono = 0.85 * body + 0.62 * noise
    pan = rng.uniform(-0.25, 0.25)
    left, right = _pan_gains(pan)
    out = np.stack((mono * left, mono * right), axis=1)
    return _fade_edges(_normalize(out, 0.88), sr, 0.0005, 0.045)


def _synth_critical(sr: int, rng):
    """Impact accented by a bright, short metallic sting."""
    out = _synth_impact(sr, rng) * 0.70
    dur = 0.34
    n = min(out.shape[0], _num_samples(dur, sr))
    t = _time_axis(n, sr)
    tone = (np.sin(TWO_PI * rng.uniform(880.0, 1040.0) * t)
            + 0.48 * np.sin(TWO_PI * rng.uniform(1320.0, 1570.0) * t))
    tone *= np.exp(-t / 0.095)
    out[:n, 0] += tone * 0.22
    out[:n, 1] += tone * 0.28
    return _fade_edges(_normalize(out, 0.92), sr, 0.0005, 0.05)


def _synth_heal(sr: int, rng):
    """Soft ascending three-note glass bell for recovery and healing."""
    dur = 0.62
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    mono = np.zeros(n, dtype=np.float64)
    base = rng.uniform(500.0, 590.0)
    for i, semitones in enumerate((0, 4, 7)):
        onset = int((0.0 + i * 0.105) * sr)
        length = n - onset
        if length <= 0:
            continue
        tt = _time_axis(length, sr)
        freq = base * (2.0 ** (semitones / 12.0))
        tone = (np.sin(TWO_PI * freq * tt) + 0.28 * np.sin(TWO_PI * freq * 2.01 * tt))
        tone *= np.exp(-tt / (0.19 + i * 0.025))
        mono[onset:] += tone * (0.68 - i * 0.12)
    out = np.stack((mono * 0.70, mono * 0.78), axis=1)
    return _fade_edges(_normalize(out, 0.82), sr, 0.002, 0.08)


def _bell_chord(sr: int, freqs, dur: float, decay: float, gain: float = 0.8):
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    mono = sum(np.sin(TWO_PI * f * t) + 0.25 * np.sin(TWO_PI * 2.0 * f * t) for f in freqs) / max(1, len(freqs))
    mono = mono * np.exp(-t / decay) * gain
    return np.stack((mono, mono), axis=1)


def _synth_echo_add(sr: int, rng):
    """S4 Resonance: a soft, short ping when an Echo is left. GENERATED, never listened to."""
    out = _bell_chord(sr, (880.0 + rng.uniform(-6, 6), 1320.0), 0.16, 0.05, 0.6)
    return _fade_edges(_normalize(out, 0.5), sr, 0.001, 0.03)


def _synth_counterpoint(sr: int, rng):
    """S4 Resonance: a bright two-voice chord for a Counterpoint. GENERATED, never listened to."""
    out = _bell_chord(sr, (659.25, 783.99, 987.77), 0.42, 0.14, 0.7)
    return _fade_edges(_normalize(out, 0.68), sr, 0.001, 0.06)


def _synth_canticle(sr: int, rng):
    """S4 Resonance: a long rising choir-like swell for the Canticle. GENERATED, never listened to."""
    dur = 1.1
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    swell = np.minimum(1.0, t / 0.35) * np.exp(-np.maximum(0.0, t - 0.5) / 0.28)
    mono = sum(np.sin(TWO_PI * f * t * (1.0 + 0.05 * t)) for f in (220.0, 330.0, 440.0, 660.0)) / 4.0 * swell
    out = np.stack((mono, mono), axis=1)
    return _fade_edges(_normalize(out, 0.75), sr, 0.01, 0.12)


def _synth_ui_move(sr: int, rng):
    """Very short, quiet navigation tick."""
    dur = 0.075
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    f = rng.uniform(560.0, 680.0)
    mono = (np.sin(TWO_PI * f * t) + 0.18 * np.sin(TWO_PI * 2.0 * f * t)) * np.exp(-t / 0.022)
    out = np.stack((mono * 0.72, mono * 0.72), axis=1)
    return _fade_edges(_normalize(out, 0.62), sr, 0.001, 0.018)


def _synth_ui_confirm(sr: int, rng):
    """Warm two-note menu confirmation."""
    dur = 0.18
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    f = rng.uniform(690.0, 760.0)
    env = np.minimum(1.0, t / 0.004) * np.exp(-t / 0.075)
    mono = (np.sin(TWO_PI * f * t) + 0.35 * np.sin(TWO_PI * f * 1.5 * t)) * env
    onset = int(0.055 * sr)
    if onset < n:
        tt = _time_axis(n - onset, sr)
        mono[onset:] += 0.48 * np.sin(TWO_PI * f * 1.26 * tt) * np.exp(-tt / 0.06)
    out = np.stack((mono * 0.75, mono * 0.78), axis=1)
    return _fade_edges(_normalize(out, 0.72), sr, 0.001, 0.025)


def _synth_qte_start(sr: int, rng):
    """Focused rising warning pulse that announces a skill check."""
    dur = 0.26
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    prog = np.clip(t / dur, 0.0, 1.0)
    freq = 420.0 * (1.9 ** prog)
    phase = TWO_PI * np.cumsum(freq) / sr
    mono = np.sin(phase) * np.sin(np.pi * np.minimum(1.0, t / dur)) ** 0.65
    out = np.stack((mono * 0.78, mono * 0.88), axis=1)
    return _fade_edges(_normalize(out, 0.78), sr, 0.001, 0.035)


def _synth_qte_success(sr: int, rng):
    """Clear ascending success chime."""
    dur = 0.38
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    mono = np.zeros(n, dtype=np.float64)
    for onset_s, freq in ((0.0, 660.0), (0.085, 830.0), (0.17, 990.0)):
        onset = int(onset_s * sr)
        tt = _time_axis(n - onset, sr)
        tone = (np.sin(TWO_PI * freq * tt) + 0.25 * np.sin(TWO_PI * freq * 2.01 * tt)) * np.exp(-tt / 0.14)
        mono[onset:] += tone * 0.55
    out = np.stack((mono * 0.74, mono * 0.86), axis=1)
    return _fade_edges(_normalize(out, 0.84), sr, 0.001, 0.06)


def _synth_qte_fail(sr: int, rng):
    """Short falling dissonant cue; deliberately softer than combat impacts."""
    dur = 0.26
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    freq = 480.0 * (0.63 ** np.clip(t / dur, 0.0, 1.0))
    phase = TWO_PI * np.cumsum(freq) / sr
    mono = (np.sin(phase) + 0.25 * np.sin(phase * 1.48)) * np.exp(-t / 0.13)
    out = np.stack((mono * 0.66, mono * 0.72), axis=1)
    return _fade_edges(_normalize(out, 0.70), sr, 0.001, 0.04)


def _synth_enemy_telegraph(sr: int, rng):
    """Low ominous two-pulse signal for boss phase changes and incoming danger."""
    dur = 0.42
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    low = np.sin(TWO_PI * 92.0 * t) * np.exp(-t / 0.18)
    high = np.sin(TWO_PI * 330.0 * t) * np.exp(-t / 0.085)
    gate = (t < 0.14).astype(float) + ((t > 0.22) & (t < 0.36)).astype(float)
    mono = (low + 0.48 * high) * gate
    out = np.stack((mono * 0.76, mono * 0.82), axis=1)
    return _fade_edges(_normalize(out, 0.78), sr, 0.001, 0.05)


def _synth_shadow_step(sr: int, rng):
    """Airy, low-volume fade for stealth and evasive actions."""
    dur = 0.22
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    noise = _fft_filter(rng.uniform(-1.0, 1.0, n), sr, 300.0, 2600.0)
    mono = noise * np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) * np.exp(-t / 0.15)
    out = np.stack((mono * 0.72, mono * 0.72), axis=1)
    return _fade_edges(_normalize(out, 0.65), sr, 0.002, 0.045)


def _synth_enemy_swing(sr: int, rng):
    """Enemy attack wind-up: a dark, falling whoosh with a low thump (distinct from the player's bright slash)."""
    dur = 0.40
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    jitter = rng.uniform(0.92, 1.08)
    whoosh = _swept_noise(dur, sr, rng, 1500.0 * jitter, 170.0, width_oct=1.05)
    whoosh_env = (1.0 - np.exp(-t / 0.030)) * np.exp(-t / 0.115)
    pitch = 118.0 * np.exp(-t / 0.060) + 46.0
    thump = np.sin(TWO_PI * np.cumsum(pitch) / sr) * np.exp(-t / 0.095)
    thump *= np.clip((t - 0.045) / 0.01, 0.0, 1.0)  # lands just after the whoosh begins
    mono = 0.80 * whoosh * whoosh_env + 0.55 * thump
    theta = np.linspace(1.30, 0.25, n)  # right -> left: enemies stand on the right lane
    out = np.stack([mono * np.cos(theta), mono * np.sin(theta)], axis=1)
    return _fade_edges(_normalize(out, 0.86), sr, 0.001, 0.05)


def _synth_ward(sr: int, rng):
    """Barrier / guard: a swelling glassy shimmer that settles into a soft ring (protection, not damage)."""
    dur = 0.62
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    base = rng.uniform(392.0, 420.0)
    ring = _inharmonic(base, dur, sr, (1.0, 2.01, 2.76, 4.07, 5.4),
                       (1.0, 0.55, 0.38, 0.22, 0.12), (0.30, 0.22, 0.16, 0.10, 0.07), rng, attack=0.035)
    shimmer = _fft_filter(rng.uniform(-1.0, 1.0, n), sr, 3500.0, 9500.0)
    shimmer *= np.clip(t / 0.10, 0.0, 1.0) * np.exp(-t / 0.16) * 0.28
    sub = np.sin(TWO_PI * (base / 4.0) * t) * np.exp(-t / 0.20) * 0.30
    mono = ring + shimmer + sub
    out = np.stack((mono * 0.78, mono * 0.78), axis=1)
    return _fade_edges(_normalize(out, 0.80), sr, 0.004, 0.09)


def _synth_death(sr: int, rng):
    """Defeated unit: a heavy falling tone with a short dusty noise tail."""
    dur = 0.72
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    pitch = 150.0 * np.exp(-t / 0.22) + 38.0
    body = np.sin(TWO_PI * np.cumsum(pitch) / sr) * np.exp(-t / 0.26)
    dust = _fft_filter(rng.uniform(-1.0, 1.0, n), sr, 160.0, 2400.0)
    dust *= np.clip(t / 0.02, 0.0, 1.0) * np.exp(-t / 0.18)
    mono = 0.85 * body + 0.34 * dust
    pan = rng.uniform(-0.2, 0.2)
    left, right = _pan_gains(pan)
    out = np.stack((mono * left, mono * right), axis=1)
    return _fade_edges(_normalize(out, 0.84), sr, 0.001, 0.10)


def _synth_victory(sr: int, rng):
    """Short open-fifth bell fanfare climbing A3 -> E4 -> A4 -> E5; resolved and relieved, never loud."""
    dur = 1.55
    n = _num_samples(dur, sr)
    mono = np.zeros(n, dtype=np.float64)
    for onset_s, midi, gain in ((0.00, 57, 0.60), (0.15, 64, 0.62), (0.30, 69, 0.66), (0.48, 76, 0.80)):
        onset = int(onset_s * sr)
        freq = _midi_to_hz(midi)
        seg_n = n - onset
        tt = _time_axis(seg_n, sr)
        bell = _inharmonic(freq, seg_n / sr, sr, (1.0, 2.0, 3.01, 4.2), (1.0, 0.45, 0.22, 0.10),
                           (0.55, 0.38, 0.26, 0.16), rng, attack=0.004)
        warm = np.sin(TWO_PI * freq * tt) * np.exp(-tt / 0.45) * 0.35
        mono[onset:onset + bell.shape[0]] += (bell + warm[:bell.shape[0]]) * gain
    out = np.stack((mono * 0.74, mono * 0.86), axis=1)
    return _fade_edges(_normalize(out, 0.80), sr, 0.001, 0.25)


def _synth_defeat(sr: int, rng):
    """Slow descending minor sigh (A3 -> F3 -> E3 -> A2) on a soft organ-like tone; heavy but not harsh."""
    dur = 1.65
    n = _num_samples(dur, sr)
    mono = np.zeros(n, dtype=np.float64)
    for onset_s, midi, gain, tau in ((0.00, 57, 0.62, 0.30), (0.26, 53, 0.62, 0.32),
                                     (0.52, 52, 0.66, 0.36), (0.80, 45, 0.85, 0.55)):
        onset = int(onset_s * sr)
        freq = _midi_to_hz(midi)
        seg_n = n - onset
        tt = _time_axis(seg_n, sr)
        vib = 1.0 + 0.004 * np.sin(TWO_PI * 4.6 * tt)
        phase = TWO_PI * freq * tt * vib
        tone = np.sin(phase) + 0.42 * np.sin(2.0 * phase) + 0.18 * np.sin(3.0 * phase)
        env = np.clip(tt / 0.03, 0.0, 1.0) * np.exp(-tt / tau)
        mono[onset:] += tone * env * gain
    out = np.stack((mono * 0.80, mono * 0.80), axis=1)
    return _fade_edges(_normalize(out, 0.78), sr, 0.002, 0.30)


def _breath_noise(rng, n: int, sr: int, lo: float, hi: float):
    """Smooth bandpass noise texture using _fft_filter on uniform noise."""
    return _fft_filter(rng.uniform(-1.0, 1.0, n), sr, low=lo, high=hi)


def _angel_formant(sr: int, t, f0_arr, f1: float, f2: float):
    """Bandpass-shaped soprano vocal pulse with warm harmonic overtones & zero DC offset."""
    phase = TWO_PI * np.cumsum(f0_arr) / sr
    glottal = (
        np.sin(phase)
        + 0.58 * np.sin(2.0 * phase)
        + 0.34 * np.sin(3.0 * phase)
        + 0.16 * np.sin(4.0 * phase)
    )
    f_band1 = _fft_filter(glottal, sr, low=max(120.0, f1 * 0.72), high=min(sr * 0.44, f1 * 1.38))
    f_band2 = _fft_filter(glottal, sr, low=max(200.0, f2 * 0.78), high=min(sr * 0.44, f2 * 1.28))
    out = 0.25 * glottal + 0.85 * f_band1 + 0.45 * f_band2
    return out - float(np.mean(out))


def _synth_angel_hurt(sr: int, rng):
    """Fallen Angel soprano cry + subtle crystal armor chime when struck."""
    dur = 0.42
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    vib = 1.0 + 0.015 * np.sin(TWO_PI * 5.8 * t)
    f0 = rng.uniform(530.0, 590.0) * vib * (1.0 - 0.36 * np.clip(t / dur, 0.0, 1.0))
    voice = _angel_formant(sr, t, f0, 740.0, 1480.0)
    env = np.clip(t / 0.025, 0.0, 1.0) * np.exp(-t / 0.16)
    breath = _breath_noise(rng, n, sr, 800.0, 3400.0) * 0.16 * np.exp(-t / 0.09)
    chime = (0.14 * np.sin(TWO_PI * 1980.0 * t) + 0.08 * np.sin(TWO_PI * 2970.0 * t)) * np.exp(-t / 0.14)
    mono = voice * env + breath + chime
    out = np.stack((mono * 0.80, mono * 0.84), axis=1)
    return _fade_edges(_normalize(out, 0.78), sr, 0.008, 0.08)


def _synth_angel_bind(sr: int, rng):
    """Fallen Angel tense catch of breath + obsidian chain latch & rune chime."""
    dur = 0.46
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    f0 = rng.uniform(470.0, 520.0) * (1.0 + 0.09 * np.sin(TWO_PI * 5.2 * t) - 0.24 * np.clip(t / dur, 0.0, 1.0))
    voice = _angel_formant(sr, t, f0, 620.0, 1320.0)
    env = np.clip(t / 0.028, 0.0, 1.0) * np.exp(-t / 0.17)
    breath = _breath_noise(rng, n, sr, 900.0, 2800.0) * 0.20 * np.exp(-t / 0.11)
    latch = _inharmonic(1120.0, dur, sr, (1.0, 1.62, 2.38), (0.55, 0.35, 0.20), (0.04, 0.06, 0.03), rng)[:n]
    mono = voice * env * 0.85 + breath + 0.28 * latch
    out = np.stack((mono * 0.82, mono * 0.78), axis=1)
    return _fade_edges(_normalize(out, 0.78), sr, 0.008, 0.08)


def _synth_angel_shock(sr: int, rng):
    """Fallen Angel startled cry under Collar / Core arc punishment."""
    dur = 0.46
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    vib = 1.0 + 0.035 * np.sin(TWO_PI * 24.0 * t)
    f0 = rng.uniform(620.0, 690.0) * vib * (1.0 - 0.26 * np.clip(t / dur, 0.0, 1.0))
    voice = _angel_formant(sr, t, f0, 820.0, 1780.0)
    env = np.clip(t / 0.016, 0.0, 1.0) * np.exp(-t / 0.17)
    zap = _breath_noise(rng, n, sr, 2400.0, 5600.0) * 0.24 * np.exp(-t / 0.07)
    sub = np.sin(TWO_PI * 95.0 * t) * 0.22 * np.exp(-t / 0.08)
    mono = voice * env + zap + sub
    out = np.stack((mono * 0.84, mono * 0.80), axis=1)
    return _fade_edges(_normalize(out, 0.80), sr, 0.008, 0.07)


def _synth_angel_struggle(sr: int, rng):
    """Fallen Angel defiant effort cry + rising crystalline break resonance."""
    dur = 0.44
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    f0 = rng.uniform(440.0, 495.0) * (1.0 + 0.36 * np.clip(t / dur, 0.0, 1.0))
    voice = _angel_formant(sr, t, f0, 690.0, 1620.0)
    env = np.clip(t / 0.022, 0.0, 1.0) * np.exp(-t / 0.19)
    chime = (np.sin(TWO_PI * 1320.0 * t) + 0.6 * np.sin(TWO_PI * 1760.0 * t)) * 0.20 * np.exp(-t / 0.22)
    mono = voice * env + _breath_noise(rng, n, sr, 750.0, 3400.0) * 0.12 * np.exp(-t / 0.07) + chime
    out = np.stack((mono * 0.80, mono * 0.84), axis=1)
    return _fade_edges(_normalize(out, 0.80), sr, 0.008, 0.08)


def _synth_angel_halo(sr: int, rng):
    """Ethereal crystalline choir-bell chord for Angel Halo / Verdict / Hymn skills."""
    dur = 0.56
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    root = rng.uniform(520.0, 560.0)
    freqs = (root, root * 1.25, root * 1.5, root * 2.0, root * 3.0)
    amps = (0.34, 0.22, 0.26, 0.20, 0.10)
    chord = sum(a * np.sin(TWO_PI * f * t + 0.02 * np.sin(TWO_PI * 5.0 * t)) for f, a in zip(freqs, amps))
    shimmer = _breath_noise(rng, n, sr, 2600.0, 6200.0) * 0.10 * np.exp(-t / 0.18)
    env = _adsr(n, sr, 0.015, 0.16, 0.45, 0.22)
    mono = (chord * env + shimmer)
    mono -= float(np.mean(mono))
    left = mono * (0.95 + 0.05 * np.sin(TWO_PI * 3.2 * t))
    right = mono * (0.95 - 0.05 * np.sin(TWO_PI * 3.2 * t))
    return _fade_edges(_normalize(np.stack((left, right), axis=1), 0.78), sr, 0.012, 0.10)


def _synth_angel_crystal(sr: int, rng):
    """Shimmering multi-shard crystal glass shatter & resonance sparkle."""
    dur = 0.48
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    shards = np.zeros(n)
    for k, ratio in enumerate((1.0, 1.33, 1.58, 2.05, 2.67, 3.18)):
        delay = int((k * 0.022) * sr)
        if delay >= n:
            continue
        f = rng.uniform(1400.0, 1650.0) * ratio
        tt = np.maximum(0.0, t - delay / float(sr))
        seg = np.sin(TWO_PI * f * tt) * np.exp(-tt / (0.14 - k * 0.014))
        seg[:delay] = 0.0
        shards += seg * (0.28 / (1 + 0.25 * k))
    snap = _breath_noise(rng, n, sr, 3000.0, 7200.0) * 0.28 * np.exp(-t / 0.05)
    mono = shards + snap
    mono -= float(np.mean(mono))
    return _fade_edges(_normalize(np.stack((mono, mono * 0.94), axis=1), 0.80), sr, 0.008, 0.08)


def _synth_angel_disruptor(sr: int, rng):
    """Purifying crystalline chime + clean pressure vent for Command Disruptor / Core / Circlet."""
    dur = 0.52
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    vent = _breath_noise(rng, n, sr, 600.0, 2800.0) * 0.22 * np.exp(-t / 0.12)
    sweep = np.sin(TWO_PI * np.cumsum(380.0 + 520.0 * np.clip(t / dur, 0.0, 1.0)) / sr) * 0.28
    bell = (0.35 * np.sin(TWO_PI * 1046.5 * t) + 0.25 * np.sin(TWO_PI * 1568.0 * t)) * np.exp(-t / 0.24)
    mono = vent + sweep * np.exp(-t / 0.16) + bell * np.clip(t / 0.04, 0.0, 1.0)
    mono -= float(np.mean(mono))
    return _fade_edges(_normalize(np.stack((mono * 0.94, mono), axis=1), 0.78), sr, 0.010, 0.09)


def _synth_wing_shred(sr: int, rng):
    """Visceral feather tear & wind snap + low warning thud."""
    dur = 0.44
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    rip = _breath_noise(rng, n, sr, 1100.0, 5200.0) * np.exp(-t / 0.11)
    flutter = rip * (0.65 + 0.35 * np.sin(TWO_PI * 28.0 * t))
    thump = np.sin(TWO_PI * (145.0 * np.exp(-t / 0.07) + 52.0) * t) * 0.55 * np.exp(-t / 0.11)
    mono = flutter * 0.75 + thump
    mono -= float(np.mean(mono))
    return _fade_edges(_normalize(np.stack((mono, mono * 0.92), axis=1), 0.80), sr, 0.008, 0.08)


def _synth_restraint_surge(sr: int, rng):
    """Radiant Holy choir-bell detonation + crystalline burst when Shatter Surge fires."""
    dur = 0.56
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    base = rng.uniform(523.25, 587.33)
    chord = (
        0.36 * np.sin(TWO_PI * base * t)
        + 0.28 * np.sin(TWO_PI * base * 1.25 * t)
        + 0.26 * np.sin(TWO_PI * base * 1.5 * t)
        + 0.20 * np.sin(TWO_PI * base * 2.0 * t)
    ) * _adsr(n, sr, 0.008, 0.14, 0.45, 0.24)
    sparkle = _breath_noise(rng, n, sr, 2400.0, 6800.0) * 0.22 * np.exp(-t / 0.14)
    punch = np.sin(TWO_PI * (160.0 * np.exp(-t / 0.05) + 55.0) * t) * 0.42 * np.exp(-t / 0.10)
    mono = chord + sparkle + punch
    mono -= float(np.mean(mono))
    return _fade_edges(_normalize(np.stack((mono * 0.94, mono), axis=1), 0.84), sr, 0.006, 0.08)


def _synth_defiance_ready(sr: int, rng):
    """Rising twin-chime resonance pulse announcing Defiance 100 (Unbreakable Will)."""
    dur = 0.48
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    mono = np.zeros(n, dtype=np.float64)
    for idx, freq in enumerate((587.33, 880.0, 1174.66)):
        onset = int(idx * 0.07 * sr)
        if onset >= n:
            continue
        tt = _time_axis(n - onset, sr)
        mono[onset:] += (np.sin(TWO_PI * freq * tt) + 0.35 * np.sin(TWO_PI * freq * 1.5 * tt)) * np.exp(-tt / 0.18)
    mono -= float(np.mean(mono))
    return _fade_edges(_normalize(np.stack((mono * 0.92, mono), axis=1), 0.80), sr, 0.006, 0.08)


_SFX_SYNTHS: Dict[str, Callable] = {
    "slash": _synth_slash,
    "magic_bolt": _synth_magic_bolt,
    "chain_clank": _synth_chain_clank,
    "thorn_snap": _synth_thorn_snap,
    "struggle_burst": _synth_struggle_burst,
    "restraint_surge": _synth_restraint_surge,
    "defiance_ready": _synth_defiance_ready,
    "impact": _synth_impact,
    "critical": _synth_critical,
    "heal": _synth_heal,
    "ui_move": _synth_ui_move,
    "echo_add": _synth_echo_add,
    "counterpoint": _synth_counterpoint,
    "canticle": _synth_canticle,
    "ui_confirm": _synth_ui_confirm,
    "qte_start": _synth_qte_start,
    "qte_success": _synth_qte_success,
    "qte_fail": _synth_qte_fail,
    "enemy_telegraph": _synth_enemy_telegraph,
    "shadow_step": _synth_shadow_step,
    "enemy_swing": _synth_enemy_swing,
    "ward": _synth_ward,
    "death": _synth_death,
    "victory": _synth_victory,
    "angel_hurt": _synth_angel_hurt,
    "angel_bind": _synth_angel_bind,
    "angel_shock": _synth_angel_shock,
    "angel_struggle": _synth_angel_struggle,
    "angel_halo": _synth_angel_halo,
    "angel_crystal": _synth_angel_crystal,
    "angel_disruptor": _synth_angel_disruptor,
    "wing_shred": _synth_wing_shred,
    "defeat": _synth_defeat,
}


# ======================================================================
# Level 1 -- dark minor-scale ambient pad  (A natural minor)
# ======================================================================

_PAD_AMPS = (1.0, 0.52, 0.34, 0.20, 0.13, 0.08, 0.05)

# Am(add9) -> Fmaj7 -> Dm(add9) -> Em  (all diatonic to A natural minor)
_AMBIENT_CHORDS = (
    (45, 52, 57, 60, 64),
    (41, 48, 53, 57, 64),
    (38, 45, 50, 53, 64),
    (40, 47, 52, 55, 59),
)

_GLINTS = ((2.6, 76, -0.5), (9.4, 72, 0.4), (14.8, 79, -0.2), (20.3, 69, 0.6))


def _pad_voice(freq: float, dur: float, sr: int, rng, attack: float = 2.2, release: float = 3.0):
    """Two detuned, soft saw-like oscillators with a slow breathing LFO."""
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    out = np.zeros(n)
    for cents in (-8.0, 7.0):
        f = freq * (2.0 ** (cents / 1200.0))
        out += _stack(TWO_PI * f * t + rng.uniform(0.0, TWO_PI), _PAD_AMPS, f, sr)
    breath = 1.0 + 0.18 * np.sin(TWO_PI * rng.uniform(0.08, 0.20) * t + rng.uniform(0.0, TWO_PI))
    return out * breath * _adsr(n, sr, attack, 1.5, 0.85, release)


def _render_level1(sr: int):
    """Dark ambient pad: 24 s seamless loop."""
    rng = np.random.default_rng(101)
    chord_len = 6.0
    chord_n = _num_samples(chord_len, sr)
    n = chord_n * len(_AMBIENT_CHORDS)
    loop_s = n / float(sr)
    buf = np.zeros((n, 2))

    for ci, chord in enumerate(_AMBIENT_CHORDS):
        start = ci * chord_n
        count = len(chord)
        for ni, midi in enumerate(chord):
            seg = _pad_voice(_midi_to_hz(midi), chord_len + 3.0, sr, rng)
            pan = -0.6 + 1.2 * ni / float(count - 1)
            _mix_into(buf, start, seg, pan, 0.20, wrap=True)
        # sub drone on the chord root
        dn = _num_samples(chord_len + 3.0, sr)
        dt = _time_axis(dn, sr)
        root_f = _midi_to_hz(chord[0])
        drone = np.sin(TWO_PI * root_f * dt) + 0.35 * np.sin(TWO_PI * root_f * 2.0 * dt)
        drone *= _adsr(dn, sr, 2.0, 1.0, 0.9, 3.0)
        _mix_into(buf, start, drone, 0.0, 0.30, wrap=True)

    # sparse, cold glints (reverb will turn them into distant echoes)
    for when, midi, pan in _GLINTS:
        seg = _inharmonic(_midi_to_hz(midi), 6.0, sr, (1.0, 2.0, 3.01, 4.2),
                          (1.0, 0.4, 0.2, 0.1), (3.0, 2.0, 1.2, 0.6), rng, attack=0.01)
        _mix_into(buf, int(when * sr), seg, pan, 0.07, wrap=True)

    # cave wind: filtered noise whose LFOs are periodic over the loop length
    wind = _normalize(_fft_filter(rng.standard_normal(n), sr, 140.0, 700.0), 1.0)
    t = _time_axis(n, sr)
    lfo_a = 0.5 + 0.5 * np.sin(TWO_PI * (2.0 / loop_s) * t + 0.7)
    lfo_b = 0.6 + 0.4 * np.sin(TWO_PI * (5.0 / loop_s) * t)
    wind_env = (0.35 + 0.65 * lfo_a) * lfo_b
    buf[:, 0] += 0.07 * wind * wind_env
    buf[:, 1] += 0.07 * np.roll(wind, 1500) * wind_env

    buf = _circular_reverb(buf, sr, rng, decay_s=5.5, wet=0.5, lowpass_hz=4200.0, predelay_s=0.03)
    return _finalize_music(buf, 0.17)


# ======================================================================
# Level 2 -- gothic cathedral organ + formant choir  (D minor)
# ======================================================================

# (formant centre Hz, bandwidth Hz, gain)
_VOWELS = {
    "ah": ((750.0, 100.0, 1.00), (1150.0, 120.0, 0.55), (2600.0, 180.0, 0.25), (3300.0, 200.0, 0.10)),
    "oh": ((460.0, 80.0, 1.00), (850.0, 100.0, 0.45), (2600.0, 160.0, 0.12)),
    "oo": ((330.0, 60.0, 1.00), (800.0, 90.0, 0.18), (2500.0, 150.0, 0.05)),
}

# Dm - Bb - Gm - A  (smooth voice leading, major dominant for the gothic pull)
_CHOIR_PROGRESSION = (
    {"bass": 50, "tenor": 62, "alto": 65, "soprano": 69, "vowel": "oh"},
    {"bass": 46, "tenor": 62, "alto": 65, "soprano": 70, "vowel": "ah"},
    {"bass": 43, "tenor": 62, "alto": 67, "soprano": 70, "vowel": "oo"},
    {"bass": 45, "tenor": 61, "alto": 64, "soprano": 69, "vowel": "ah"},
)

# (part name, pan, gain)
_CHOIR_PARTS = (
    ("bass", -0.35, 0.95),
    ("tenor", -0.12, 0.85),
    ("alto", 0.15, 0.75),
    ("soprano", 0.38, 0.65),
)

_ORGAN_DRAWBARS = (1.0, 0.70, 0.42, 0.50, 0.0, 0.22, 0.0, 0.12)

_BELL_RATIOS = (0.5, 1.0, 1.183, 1.506, 2.0, 2.514, 2.662, 3.011, 4.166)
_BELL_AMPS = (0.65, 1.0, 0.70, 0.50, 0.60, 0.35, 0.30, 0.22, 0.14)
_BELL_DECAYS = (5.5, 4.5, 3.2, 2.8, 2.3, 1.8, 1.4, 1.0, 0.7)


def _formant_amps(f0: float, vowel: str, sr: int, max_hz: float = 4500.0):
    """Harmonic amplitudes shaped by vowel formants (source-filter in the additive domain)."""
    count = int(min(max_hz, sr * 0.45) // f0)
    count = max(1, count)
    harmonics = np.arange(1, count + 1, dtype=np.float64)
    freqs = harmonics * f0
    amps = np.zeros(count)
    for centre, bandwidth, gain in _VOWELS[vowel]:
        amps += gain * np.exp(-0.5 * ((freqs - centre) / bandwidth) ** 2)
    amps += 0.04 / harmonics
    amps = amps / np.sum(amps)
    significant = np.nonzero(amps > np.max(amps) * 0.01)[0]
    last = int(significant[-1]) if significant.size else 0
    return amps[:last + 1]


def _choir_voice(midi: float, vowel: str, dur: float, sr: int, rng, cents: float):
    """One sung voice: formant-filtered harmonics with delayed vibrato and a slow swell."""
    f0 = _midi_to_hz(midi) * (2.0 ** (cents / 1200.0))
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    vib_rate = rng.uniform(4.8, 5.9)
    vib_depth = 0.0042 * np.clip((t - 0.5) / 1.2, 0.0, 1.0)
    freq = f0 * (1.0 + vib_depth * np.sin(TWO_PI * vib_rate * t + rng.uniform(0.0, TWO_PI)))
    phase = TWO_PI * np.cumsum(freq) / sr + rng.uniform(0.0, TWO_PI)
    voice = _stack(phase, _formant_amps(f0, vowel, sr), f0 * 1.01, sr)
    swell = 1.0 + 0.08 * np.sin(TWO_PI * rng.uniform(0.15, 0.30) * t + rng.uniform(0.0, TWO_PI))
    return voice * swell * _adsr(n, sr, 0.9, 0.8, 0.85, 1.4)


def _organ_note(freq: float, dur: float, sr: int, rng, pedal: bool = False):
    """Pipe-organ voice: drawbar harmonics, a 16' sub rank and a gentle tremulant."""
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    phase = TWO_PI * freq * t
    out = _stack(phase, _ORGAN_DRAWBARS, freq, sr)
    if freq > 80.0:
        out += 0.55 * np.sin(0.5 * phase)
    if pedal:
        out += 0.6 * np.sin(phase)
    tremulant = 1.0 + 0.025 * np.sin(TWO_PI * 5.6 * t + rng.uniform(0.0, TWO_PI))
    return out * tremulant * _adsr(n, sr, 0.05, 0.15, 0.92, 0.7)


def _render_level2(sr: int):
    """Gothic organ + choir: 16 s seamless loop with cathedral reverb and bell tolls."""
    rng = np.random.default_rng(202)
    chord_len = 4.0
    chord_n = _num_samples(chord_len, sr)
    n = chord_n * len(_CHOIR_PROGRESSION)
    buf = np.zeros((n, 2))

    for ci, chord in enumerate(_CHOIR_PROGRESSION):
        start = ci * chord_n

        # organ manual + pedal
        manual = (chord["bass"], chord["tenor"], chord["alto"], chord["soprano"], chord["soprano"] + 12)
        for midi in manual:
            seg = _organ_note(_midi_to_hz(midi), chord_len + 0.8, sr, rng)
            _mix_into(buf, start, seg, rng.uniform(-0.4, 0.4), 0.16, wrap=True)
        pedal = _organ_note(_midi_to_hz(chord["bass"] - 12), chord_len + 0.8, sr, rng, pedal=True)
        _mix_into(buf, start, pedal, 0.0, 0.34, wrap=True)

        # pipe "chiff" at each chord change
        chiff_n = _num_samples(0.07, sr)
        chiff = _fft_filter(rng.uniform(-1.0, 1.0, chiff_n), sr, 800.0, 3500.0)
        chiff = _normalize(chiff * np.exp(-_time_axis(chiff_n, sr) / 0.02), 1.0)
        _mix_into(buf, start, chiff, 0.0, 0.05, wrap=True)

        # four-part choir, two detuned singers per part
        for part, pan, gain in _CHOIR_PARTS:
            for cents, pan_offset in ((-7.0, -0.12), (7.0, 0.12)):
                seg = _choir_voice(chord[part], chord["vowel"], chord_len + 1.6, sr, rng, cents)
                _mix_into(buf, start, seg, pan + pan_offset, gain * 0.5, wrap=True)

    # distant bell tolls
    for when, midi, gain, pan in ((0.0, 50, 0.20, -0.2), (8.0, 43, 0.17, 0.2)):
        seg = _inharmonic(_midi_to_hz(midi), 7.0, sr, _BELL_RATIOS, _BELL_AMPS, _BELL_DECAYS, rng)
        _mix_into(buf, int(when * sr), seg, pan, gain, wrap=True)

    buf = _circular_reverb(buf, sr, rng, decay_s=7.0, wet=0.55, lowpass_hz=4800.0, predelay_s=0.03)
    return _finalize_music(buf, 0.19)


# ======================================================================
# Level 3 -- high-tempo arpeggiator boss battle  (E minor, 160 BPM)
# ======================================================================

_BOSS_PROGRESSION = ((40, "min"), (36, "maj"), (45, "min"), (47, "maj")) * 2  # Em C Am B (x2)
_ARP_PATTERN_A = (0, 1, 2, 3, 4, 5, 4, 3, 2, 1, 2, 3, 4, 5, 4, 3)
_ARP_PATTERN_B = (0, 2, 4, 2, 1, 3, 5, 3, 0, 2, 4, 2, 1, 3, 5, 4)
_BASS_OFFSETS = (0, 0, 12, 0, 0, 0, 12, 7)
_HAT_ACCENTS = (1.0, 0.35, 0.60, 0.35)

# (midi, start beat, length in beats) for bars 5-8 of the loop
_LEAD_PHRASE = (
    ((76, 0.0, 1.5), (74, 1.5, 0.5), (71, 2.0, 1.0), (74, 3.0, 1.0)),
    ((72, 0.0, 1.5), (71, 1.5, 0.5), (67, 2.0, 1.0), (72, 3.0, 1.0)),
    ((76, 0.0, 1.0), (72, 1.0, 1.0), (69, 2.0, 1.0), (72, 3.0, 1.0)),
    ((78, 0.0, 1.0), (75, 1.0, 1.0), (71, 2.0, 1.0), (75, 3.0, 1.0)),
)


def _arp_note(freq: float, dur: float, sr: int):
    """Plucky detuned saw: a dull body plus a bright layer that decays quickly."""
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    bright_amps = tuple(1.0 / h for h in range(1, 15))
    out = np.zeros(n)
    for cents in (-6.0, 6.0):
        f = freq * (2.0 ** (cents / 1200.0))
        phase = TWO_PI * f * t
        dull = _stack(phase, (1.0, 0.45, 0.20), f, sr)
        bright = _stack(phase, bright_amps, f, sr)
        out += dull + 0.9 * bright * np.exp(-t / 0.05)
    env = np.minimum(1.0, t / 0.002) * np.exp(-t / 0.11) * np.clip((dur - t) / 0.01, 0.0, 1.0)
    return out * env * 0.5


def _bass_note(freq: float, dur: float, sr: int):
    """Driving bass: filtered saw plus a sine sub."""
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    phase = TWO_PI * freq * t
    saw = _stack(phase, tuple(1.0 / h for h in range(1, 9)), freq, sr)
    sub = np.sin(phase)
    env = np.minimum(1.0, t / 0.003) * (0.55 + 0.45 * np.exp(-t / 0.07)) * np.clip((dur - t) / 0.015, 0.0, 1.0)
    return (0.7 * saw + 0.9 * sub) * env


def _power_pad(freq: float, dur: float, sr: int, rng):
    """Held saw pad that thickens the boss track."""
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    out = np.zeros(n)
    amps = tuple(1.0 / h for h in range(1, 7))
    for cents in (-5.0, 5.0):
        f = freq * (2.0 ** (cents / 1200.0))
        out += _stack(TWO_PI * f * t + rng.uniform(0.0, TWO_PI), amps, f, sr)
    return out * _adsr(n, sr, 0.03, 0.10, 0.90, 0.10)


def _lead_note(freq: float, dur: float, sr: int):
    """Hard square/saw hybrid lead with delayed vibrato."""
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    vibrato = 1.0 + 0.007 * np.clip((t - 0.12) / 0.2, 0.0, 1.0) * np.sin(TWO_PI * 6.0 * t)
    phase = TWO_PI * np.cumsum(freq * vibrato) / sr
    odd = (1.0, 0.0, 1.0 / 3.0, 0.0, 1.0 / 5.0, 0.0, 1.0 / 7.0, 0.0, 1.0 / 9.0, 0.0, 1.0 / 11.0)
    sig = _stack(phase, odd, freq * 1.01, sr)
    sig += 0.5 * _stack(phase * 1.0035, (1.0, 0.5, 0.33, 0.25), freq * 1.01, sr)
    return sig * _adsr(n, sr, 0.008, 0.12, 0.75, 0.06)


def _drum_kick(sr: int, rng):
    dur = 0.32
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    pitch = 48.0 + 130.0 * np.exp(-t / 0.028)
    body = np.sin(TWO_PI * np.cumsum(pitch) / sr) * np.exp(-t / 0.10)
    out = np.tanh(1.8 * body)
    click_n = _num_samples(0.01, sr)
    click = _fft_filter(rng.uniform(-1.0, 1.0, click_n), sr, 1500.0, None)
    out[:click_n] += 0.5 * click * np.exp(-_time_axis(click_n, sr) / 0.002)
    return _normalize(out, 1.0)


def _drum_snare(sr: int, rng):
    dur = 0.26
    n = _num_samples(dur, sr)
    t = _time_axis(n, sr)
    noise = _fft_filter(rng.uniform(-1.0, 1.0, n), sr, 1400.0, 8500.0) * np.exp(-t / 0.065)
    tone = (np.sin(TWO_PI * 185.0 * t) + 0.5 * np.sin(TWO_PI * 330.0 * t)) * np.exp(-t / 0.035)
    return _normalize(0.9 * _normalize(noise, 1.0) + 0.55 * tone, 1.0)


def _drum_hat(sr: int, rng, decay: float):
    n = _num_samples(decay * 6.0, sr)
    t = _time_axis(n, sr)
    noise = _fft_filter(rng.uniform(-1.0, 1.0, n), sr, 7000.0, None) * np.exp(-t / decay)
    return _normalize(noise, 1.0)


def _drum_crash(sr: int, rng):
    n = _num_samples(1.6, sr)
    t = _time_axis(n, sr)
    noise = _fft_filter(rng.uniform(-1.0, 1.0, n), sr, 4500.0, None)
    noise = noise * np.exp(-t / 0.45) * (1.0 - np.exp(-t / 0.003))
    return _normalize(noise, 1.0)


def _render_level3(sr: int):
    """Boss battle: 8 bars at 160 BPM (12 s seamless loop)."""
    rng = np.random.default_rng(303)
    bpm = 160.0
    beat = 60.0 / bpm
    bars = 8
    steps_total = bars * 16
    n = _num_samples(bars * 4 * beat, sr)
    step_samples = n / float(steps_total)

    music = np.zeros((n, 2))
    drums = np.zeros((n, 2))

    kick = _drum_kick(sr, rng)
    snare = _drum_snare(sr, rng)
    hats = (_drum_hat(sr, rng, 0.018), _drum_hat(sr, rng, 0.024))
    open_hat = _drum_hat(sr, rng, 0.10)
    crash = _drum_crash(sr, rng)

    arp_cache: Dict[int, object] = {}
    bass_cache: Dict[int, object] = {}
    kick_starts: List[int] = []

    for bar in range(bars):
        root, quality = _BOSS_PROGRESSION[bar]
        second_half = bar >= 4
        third = 4 if quality == "maj" else 3
        base = root + 24
        arp_tones = (base, base + third, base + 7, base + 12, base + 12 + third, base + 19)
        pattern = _ARP_PATTERN_B if second_half else _ARP_PATTERN_A

        # --- arpeggiator with ping-pong pan and a dotted echo -------------------
        for s in range(16):
            gstep = bar * 16 + s
            start = int(round(gstep * step_samples))
            midi = arp_tones[pattern[s]]
            if midi not in arp_cache:
                arp_cache[midi] = _arp_note(_midi_to_hz(midi), beat / 4.0 * 1.8, sr)
            seg = arp_cache[midi]
            pan = -0.5 if s % 2 == 0 else 0.5
            _mix_into(music, start, seg, pan, 0.55, wrap=True)
            _mix_into(music, start + int(round(3.0 * step_samples)), seg, -pan, 0.20, wrap=True)

        # --- driving eighth-note bass -------------------------------------------
        for j in range(8):
            start = int(round((bar * 16 + j * 2) * step_samples))
            midi = root + _BASS_OFFSETS[j]
            if midi not in bass_cache:
                bass_cache[midi] = _bass_note(_midi_to_hz(midi), beat / 2.0 * 0.92, sr)
            _mix_into(music, start, bass_cache[midi], 0.0, 0.70, wrap=True)

        # --- held power-chord pad -----------------------------------------------
        bar_start = int(round(bar * 16 * step_samples))
        for offset, pan in ((12, -0.3), (19, 0.3), (24, 0.0)):
            seg = _power_pad(_midi_to_hz(root + offset), 4.0 * beat, sr, rng)
            _mix_into(music, bar_start, seg, pan, 0.10, wrap=True)

        # --- lead melody in the second half -------------------------------------
        if second_half:
            for midi, start_beat, length_beats in _LEAD_PHRASE[bar - 4]:
                start = int(round((bar * 16 + start_beat * 4.0) * step_samples))
                seg = _lead_note(_midi_to_hz(midi), length_beats * beat * 0.95, sr)
                _mix_into(music, start, seg, 0.0, 0.17, wrap=True)

        # --- drums ----------------------------------------------------------------
        kick_steps = [0, 4, 8, 12] + ([10] if second_half else [])
        for s in kick_steps:
            start = int(round((bar * 16 + s) * step_samples))
            kick_starts.append(start)
            _mix_into(drums, start, kick, 0.0, 1.0, wrap=True)

        snare_hits = [(4, 0.85), (12, 0.85)]
        if bar == bars - 1:
            snare_hits += [(13, 0.45), (14, 0.60), (15, 0.80)]
        for s, gain in snare_hits:
            start = int(round((bar * 16 + s) * step_samples))
            _mix_into(drums, start, snare, 0.05, gain * 0.8, wrap=True)

        for s in range(16):
            start = int(round((bar * 16 + s) * step_samples))
            if s == 14 and bar != bars - 1:
                _mix_into(drums, start, open_hat, 0.2, 0.26, wrap=True)
            else:
                hat = hats[(bar + s) % 2]
                _mix_into(drums, start, hat, -0.2 if s % 2 == 0 else 0.2, 0.28 * _HAT_ACCENTS[s % 4], wrap=True)

        if bar % 4 == 0:
            _mix_into(drums, bar_start, crash, 0.0, 0.35, wrap=True)

    # sidechain-style pumping of the music bed on every kick hit
    duck = np.ones(n)
    duck_len = int(0.15 * sr)
    curve = 1.0 - 0.40 * np.exp(-np.arange(duck_len) / sr / 0.06)
    for start in kick_starts:
        end = min(n, start + duck_len)
        duck[start:end] = np.minimum(duck[start:end], curve[:end - start])
    music *= duck[:, None]

    music = _circular_reverb(music, sr, rng, decay_s=1.2, wet=0.18, lowpass_hz=6500.0, predelay_s=0.01)
    return _finalize_music(music + drums, 0.22)


_BGM_RENDERERS: Dict[int, Callable] = {
    1: _render_level1,
    2: _render_level2,
    3: _render_level3,
}


# ======================================================================
# AudioSystem
# ======================================================================

# Optional authored WAV effects (Assets/Generated/R2/audio). Anything missing/unreadable is simply skipped and the
# procedural bank keeps working. Status: GENERATED (synthesised); numerically checked, NOT auditioned.
R2_AUDIO_DIR = Path(__file__).resolve().parents[1] / "Assets" / "Generated" / "R2" / "audio"
VOICE_AUDIO_DIR = Path(__file__).resolve().parents[1] / "Assets" / "audio" / "voices"
FILE_SFX: Dict[str, str] = {
    "chain_tighten": "chain_tighten.wav", "qte_failure": "qte_failure.wav",
    "resonance_pulse": "resonance_pulse.wav", "seal_success": "seal_success.wav",
}
VOICE_FILE_SFX: Dict[str, tuple[str, ...]] = {
    "angel_hurt": ("angel_hurt.wav", "angel_hurt_1.wav", "angel_hurt_2.wav"),
    "angel_bind": ("angel_bind.wav", "angel_bind_1.wav", "angel_bind_2.wav"),
    "angel_shock": ("angel_shock.wav", "angel_shock_1.wav", "angel_shock_2.wav"),
    "angel_struggle": ("angel_struggle.wav", "angel_struggle_1.wav", "angel_struggle_2.wav"),
}


def _pure_synth_pcm(sr: int, channels: int, dur: float, f0: float, f1: float,
                    *, amp: float = 0.48, noise: float = 0.0, decay: float = 0.16,
                    harm: float = 0.35, rng=None) -> bytes:
    """Fast pure-Python signed 16-bit PCM synthesizer (used in WASM/web builds without numpy)."""
    n = max(64, int(dur * sr))
    buf = array.array("h", [0] * (n * max(1, channels)))
    phase = 0.0
    r = rng if rng is not None else random.Random(int(f0 * 13 + dur * 1000))
    tau = max(0.015, decay)
    att_n = max(1, int(0.012 * sr))
    rel_n = max(1, int(0.03 * sr))
    norm = 1.0 / max(1.0, 1.0 + abs(harm))
    lp_noise = 0.0
    for i in range(n):
        t = i / sr
        prog = i / max(1, n - 1)
        freq = f0 + (f1 - f0) * prog
        phase += TWO_PI * freq / sr
        tone = (math.sin(phase) + harm * math.sin(2.0 * phase)) * norm
        if noise > 0.0:
            lp_noise = lp_noise * 0.68 + (r.random() * 2.0 - 1.0) * 0.32
            tone = tone * (1.0 - noise) + lp_noise * noise
        env = min(1.0, i / att_n) * math.exp(-t / tau)
        if i >= n - rel_n:
            env *= max(0.0, (n - 1 - i) / rel_n)
        s = max(-32767, min(32767, int(tone * env * amp * 28000)))
        if channels == 2:
            buf[i * 2] = s
            buf[i * 2 + 1] = s
        else:
            buf[i] = s
    return buf.tobytes()


def _pure_chord_pcm(sr: int, channels: int, dur: float, freqs: Sequence[float],
                    end_freqs: Optional[Sequence[float]] = None,
                    *, amp: float = 0.48, noise: float = 0.08, decay: float = 0.16,
                    vib_hz: float = 5.5, rng=None) -> bytes:
    """Rich multi-voice pure-Python synthesizer for Angel chords, crystal chimes & vocals in WASM."""
    n = max(64, int(dur * sr))
    buf = array.array("h", [0] * (n * max(1, channels)))
    phases = [0.0] * len(freqs)
    ef = end_freqs if end_freqs is not None else freqs
    r = rng if rng is not None else random.Random(int(sum(freqs) * 7))
    tau = max(0.02, decay)
    att_n = max(1, int(0.015 * sr))
    rel_n = max(1, int(0.04 * sr))
    norm = 1.0 / max(1.0, len(freqs) * 0.72)
    lp_n = 0.0
    for i in range(n):
        t = i / sr
        prog = i / max(1, n - 1)
        vib = 1.0 + (0.014 * math.sin(TWO_PI * vib_hz * t) if vib_hz > 0.0 else 0.0)
        val = 0.0
        for idx, (f0, f1) in enumerate(zip(freqs, ef)):
            f = (f0 + (f1 - f0) * prog) * vib
            phases[idx] += TWO_PI * f / sr
            val += math.sin(phases[idx]) / (1.0 + idx * 0.25)
        val *= norm
        if noise > 0.0:
            lp_n = lp_n * 0.70 + (r.random() * 2.0 - 1.0) * 0.30
            val = val * (1.0 - noise) + lp_n * noise
        env = min(1.0, i / att_n) * math.exp(-t / tau)
        if i >= n - rel_n:
            env *= max(0.0, (n - 1 - i) / rel_n)
        s = max(-32767, min(32767, int(val * env * amp * 29000)))
        if channels == 2:
            buf[i * 2] = s
            buf[i * 2 + 1] = s
        else:
            buf[i] = s
    return buf.tobytes()


def _pure_sfx_samples(name: str, sr: int, channels: int, seed: int) -> bytes:
    r = random.Random(seed)
    j = r.uniform(0.97, 1.03)
    if name == "angel_hurt":
        return _pure_chord_pcm(sr, channels, 0.36, (540 * j, 810 * j, 1980 * j), (350 * j, 520 * j, 1650 * j),
                               amp=0.50, noise=0.10, decay=0.14, vib_hz=5.8, rng=r)
    if name == "angel_bind":
        return _pure_chord_pcm(sr, channels, 0.40, (485 * j, 1120 * j, 1810 * j), (370 * j, 880 * j, 1420 * j),
                               amp=0.48, noise=0.14, decay=0.15, vib_hz=5.0, rng=r)
    if name == "angel_shock":
        return _pure_chord_pcm(sr, channels, 0.38, (640 * j, 1280 * j, 2560 * j), (440 * j, 880 * j, 1920 * j),
                               amp=0.54, noise=0.22, decay=0.13, vib_hz=22.0, rng=r)
    if name == "angel_struggle":
        return _pure_chord_pcm(sr, channels, 0.40, (450 * j, 675 * j, 1350 * j), (620 * j, 930 * j, 1860 * j),
                               amp=0.52, noise=0.08, decay=0.16, vib_hz=6.0, rng=r)
    if name == "angel_halo":
        return _pure_chord_pcm(sr, channels, 0.50, (528 * j, 660 * j, 792 * j, 1056 * j),
                               amp=0.52, noise=0.05, decay=0.22, vib_hz=4.5, rng=r)
    if name == "angel_crystal":
        return _pure_chord_pcm(sr, channels, 0.42, (1480 * j, 1975 * j, 2640 * j, 3320 * j),
                               amp=0.50, noise=0.18, decay=0.14, vib_hz=0.0, rng=r)
    if name == "angel_disruptor":
        return _pure_chord_pcm(sr, channels, 0.46, (392 * j, 784 * j, 1046.5 * j, 1568 * j),
                               (523.25 * j, 1046.5 * j, 1318.5 * j, 1975.5 * j),
                               amp=0.50, noise=0.12, decay=0.19, vib_hz=3.5, rng=r)
    if name == "wing_shred":
        return _pure_chord_pcm(sr, channels, 0.36, (180 * j, 620 * j, 1550 * j), (75 * j, 260 * j, 820 * j),
                               amp=0.56, noise=0.45, decay=0.11, vib_hz=26.0, rng=r)
    if name == "restraint_surge":
        return _pure_chord_pcm(sr, channels, 0.48, (523 * j, 659 * j, 784 * j, 1046 * j),
                               (659 * j, 830 * j, 988 * j, 1318 * j), amp=0.56, noise=0.14, decay=0.20, vib_hz=4.0, rng=r)
    if name == "defiance_ready":
        return _pure_chord_pcm(sr, channels, 0.42, (587 * j, 880 * j, 1175 * j),
                               (784 * j, 1175 * j, 1568 * j), amp=0.52, noise=0.06, decay=0.18, vib_hz=5.0, rng=r)
    if name == "chain_clank":
        return _pure_chord_pcm(sr, channels, 0.28, (920 * j, 1480 * j, 2340 * j), (740 * j, 1180 * j, 1890 * j),
                               amp=0.52, noise=0.24, decay=0.09, vib_hz=0.0, rng=r)
    if name == "chain_tighten":
        return _pure_chord_pcm(sr, channels, 0.30, (620 * j, 980 * j, 1640 * j), (860 * j, 1340 * j, 2120 * j),
                               amp=0.50, noise=0.22, decay=0.10, vib_hz=12.0, rng=r)
    if name == "struggle_burst":
        return _pure_chord_pcm(sr, channels, 0.46, (160 * j, 960 * j, 2180 * j, 3420 * j),
                               (70 * j, 1420 * j, 2860 * j, 4120 * j), amp=0.58, noise=0.26, decay=0.16, vib_hz=0.0, rng=r)
    specs = {
        "ui_move": (0.06, 620.0, 680.0, 0.32, 0.0, 0.025, 0.15),
        "ui_confirm": (0.14, 680.0, 920.0, 0.42, 0.0, 0.06, 0.35),
        "echo_add": (0.12, 880.0, 1280.0, 0.34, 0.0, 0.05, 0.25),
        "counterpoint": (0.28, 660.0, 990.0, 0.42, 0.0, 0.12, 0.45),
        "canticle": (0.55, 220.0, 440.0, 0.45, 0.05, 0.32, 0.55),
        "qte_start": (0.20, 420.0, 790.0, 0.45, 0.0, 0.10, 0.25),
        "qte_success": (0.28, 540.0, 1080.0, 0.48, 0.0, 0.14, 0.35),
        "seal_success": (0.30, 580.0, 1120.0, 0.48, 0.0, 0.15, 0.35),
        "qte_fail": (0.26, 300.0, 140.0, 0.46, 0.18, 0.12, 0.45),
        "qte_failure": (0.26, 300.0, 140.0, 0.46, 0.18, 0.12, 0.45),
        "slash": (0.18, 520.0, 180.0, 0.44, 0.65, 0.06, 0.20),
        "enemy_swing": (0.20, 420.0, 150.0, 0.44, 0.55, 0.07, 0.25),
        "magic_bolt": (0.24, 340.0, 860.0, 0.44, 0.12, 0.10, 0.40),
        "resonance_pulse": (0.26, 360.0, 720.0, 0.44, 0.05, 0.12, 0.40),
        "chain_clank": (0.22, 1180.0, 790.0, 0.46, 0.25, 0.08, 0.65),
        "chain_tighten": (0.24, 960.0, 620.0, 0.46, 0.22, 0.09, 0.60),
        "thorn_snap": (0.18, 840.0, 260.0, 0.45, 0.72, 0.05, 0.25),
        "struggle_burst": (0.26, 260.0, 920.0, 0.50, 0.35, 0.10, 0.45),
        "impact": (0.16, 190.0, 65.0, 0.55, 0.42, 0.06, 0.35),
        "critical": (0.26, 280.0, 90.0, 0.60, 0.38, 0.10, 0.50),
        "heal": (0.30, 520.0, 780.0, 0.42, 0.0, 0.15, 0.30),
        "ward": (0.22, 320.0, 480.0, 0.44, 0.0, 0.10, 0.35),
        "shadow_step": (0.16, 460.0, 220.0, 0.38, 0.60, 0.05, 0.15),
        "enemy_telegraph": (0.22, 480.0, 360.0, 0.40, 0.10, 0.10, 0.35),
        "death": (0.55, 240.0, 82.0, 0.50, 0.25, 0.26, 0.45),
        "victory": (0.55, 440.0, 880.0, 0.48, 0.0, 0.28, 0.40),
        "defeat": (0.65, 340.0, 150.0, 0.45, 0.05, 0.32, 0.35),
    }
    dur, f0, f1, amp, noise, decay, harm = specs.get(name, (0.18, 440.0, 330.0, 0.42, 0.1, 0.08, 0.3))
    return _pure_synth_pcm(sr, channels, dur, f0 * j, f1 * j, amp=amp, noise=noise, decay=decay, harm=harm, rng=r)


def _pure_bgm_pcm(level: int, sr: int, channels: int) -> bytes:
    """Seamless 4.0s looping pure-Python ambient chord pad for WASM builds without numpy."""
    dur = 4.0
    n = max(1024, int(dur * sr))
    buf = array.array("h", [0] * (n * max(1, channels)))
    chords = {
        1: (110.0, 165.0, 220.0, 261.6),   # A minor dark cavern drone
        2: (146.8, 220.0, 293.7, 349.2),   # D minor cathedral organ
        3: (164.8, 246.9, 329.6, 392.0),   # E minor intense combat pulse
    }
    freqs = chords.get(level, chords[1])
    k = [max(1, round(f * dur)) / dur for f in freqs]  # integer cycles in 4s => seamless loop
    pulse_hz = 2.0 if level >= 3 else 0.5
    for i in range(n):
        t = i / sr
        lfo = 0.72 + 0.28 * math.sin(TWO_PI * pulse_hz * t)
        val = (math.sin(TWO_PI * k[0] * t) * 0.40
               + math.sin(TWO_PI * k[1] * t) * 0.26
               + math.sin(TWO_PI * k[2] * t) * 0.20 * lfo
               + math.sin(TWO_PI * k[3] * t) * 0.14 * lfo)
        s = max(-32767, min(32767, int(val * 0.34 * 32767)))
        if channels == 2:
            buf[i * 2] = s
            buf[i * 2 + 1] = s
        else:
            buf[i] = s
    return buf.tobytes()


def load_wav_stereo(path, target_rate: int):
    """Read a 16-bit PCM WAV (mono or stereo). Returns float32 (n, 2) if numpy exists, else raw bytes."""
    buf = Path(path).read_bytes()
    if len(buf) < 44 or buf[:4] != b"RIFF" or buf[8:12] != b"WAVE":
        raise ValueError(f"unsupported WAV format: {path}")
    pos, fmt_ok, ch, rate, width, raw = 12, False, 0, 0, 0, b""
    while pos + 8 <= len(buf):
        cid = buf[pos:pos + 4]
        csz = int.from_bytes(buf[pos + 4:pos + 8], "little")
        cdata = buf[pos + 8:pos + 8 + csz]
        if cid == b"fmt " and len(cdata) >= 16:
            audio_fmt = int.from_bytes(cdata[0:2], "little")
            ch = int.from_bytes(cdata[2:4], "little")
            rate = int.from_bytes(cdata[4:8], "little")
            bits = int.from_bytes(cdata[14:16], "little")
            width = bits // 8
            fmt_ok = (audio_fmt == 1)
        elif cid == b"data":
            raw = cdata
            break
        pos += 8 + csz + (csz & 1)
    n = len(raw) // max(1, ch * width) if (ch and width) else 0
    if not fmt_ok or width != 2 or ch not in (1, 2) or n <= 0:
        raise ValueError(f"unsupported WAV format: {path}")
    if np is None:
        arr = array.array("h")
        arr.frombytes(raw[:n * ch * width])
        if ch == 1:
            st = array.array("h", [0] * (len(arr) * 2))
            for idx, v in enumerate(arr):
                st[idx * 2] = v
                st[idx * 2 + 1] = v
            arr = st
        return arr.tobytes()
    data = np.frombuffer(raw[:n * ch * width], dtype="<i2").astype(np.float32) / 32768.0
    data = data.reshape(-1, ch)
    if ch == 1:
        data = np.repeat(data, 2, axis=1)
    if rate != target_rate and len(data) > 1:
        m = max(1, int(round(len(data) * target_rate / rate)))
        x_old, x_new = np.linspace(0.0, 1.0, len(data)), np.linspace(0.0, 1.0, m)
        data = np.stack([np.interp(x_new, x_old, data[:, c]) for c in range(2)], axis=1).astype(np.float32)
    return data


class AudioSystem:
    """
    Procedural audio manager built on ``pygame.mixer``.

    Every public method is exception-safe: when audio is unavailable
    (no numpy, no pygame, no sound device) ``enabled`` is False and all calls
    become harmless no-ops that return False.
    """

    SFX_NAMES = tuple(_SFX_SYNTHS)
    SFX_ALIASES = {
        "magic": "magic_bolt",
        "spell": "magic_bolt",
        "chain": "chain_clank",
        "chains": "chain_clank",
        "restrain": "chain_clank",
        "restrained": "chain_clank",
        "thorn": "thorn_snap",
        "thorns": "thorn_snap",
        "struggle": "struggle_burst",
        "escape": "struggle_burst",
        "break_free": "struggle_burst",
        "damage": "impact",
        "hit": "impact",
        "crit": "critical",
        "menu_move": "ui_move",
        "confirm": "ui_confirm",
        "success": "qte_success",
        "failure": "qte_fail",
        "alert": "enemy_telegraph",
        "lucidity": "enemy_telegraph",
    }
    BGM_LEVELS = (1, 2, 3)
    SFX_VARIANTS = 1 if sys.platform == "emscripten" else 3
    MIN_SFX_INTERVAL = 0.035

    def __init__(self, sfx_volume: float = 0.85, bgm_volume: float = 0.5,
                 async_bgm: bool = True, auto_init: bool = True) -> None:
        self.enabled: bool = False
        self.sample_rate: int = 44100
        self.channels: int = 2
        self.mixer_format: int = -16
        self.sfx_volume: float = self._clamp01(sfx_volume)
        self.bgm_volume: float = self._clamp01(bgm_volume)
        self.async_bgm: bool = async_bgm

        self._muted: bool = False
        self._sfx_bank: Dict[str, list] = {}
        self._bgm_cache: Dict[int, object] = {}
        self._bgm_channels: list = []
        self._active_channel: int = 0
        self._current_level: Optional[int] = None
        self._requested_level: Optional[int] = None
        self._render_threads: Dict[int, threading.Thread] = {}
        self._last_sfx_time: Dict[str, float] = {}
        self._lock = threading.RLock()

        if auto_init:
            self.initialize()

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _clamp01(value: float) -> float:
        try:
            return max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return 1.0

    def initialize(self) -> bool:
        """Open the mixer and pre-render the sound effects (supports both numpy and pure-Python WASM)."""
        if self.enabled:
            return True
        if pygame is None:
            LOGGER.warning("Audio disabled: pygame is not available.")
            return False
        try:
            if not pygame.mixer.get_init():
                self._open_mixer()
            info = pygame.mixer.get_init()
            if not info:
                raise RuntimeError("pygame.mixer did not initialise")
            self.sample_rate = int(info[0])
            self.mixer_format = int(info[1])
            self.channels = int(info[2])
            pygame.mixer.set_num_channels(24)
            pygame.mixer.set_reserved(2)  # channels 0 and 1 are reserved for BGM crossfades
            self._bgm_channels = [pygame.mixer.Channel(0), pygame.mixer.Channel(1)]
            self.enabled = True
        except Exception as exc:
            LOGGER.warning("Audio disabled (no usable audio device): %s", exc)
            self.enabled = False
            return False

        self._build_sfx_bank()
        return True

    @staticmethod
    def _open_mixer() -> None:
        """Try a few mixer configurations before giving up."""
        attempts = (
            (22050, -16, 2, 1024),
            (44100, -16, 2, 1024),
            (22050, -16, 1, 2048),
        ) if sys.platform == "emscripten" else (
            (44100, -16, 2, 512),
            (44100, -16, 2, 1024),
            (22050, -16, 2, 1024),
            (22050, -16, 1, 2048),
        )
        last_error: Optional[Exception] = None
        for frequency, size, channels, buffer_size in attempts:
            try:
                pygame.mixer.quit()
                pygame.mixer.init(frequency=frequency, size=size, channels=channels, buffer=buffer_size)
                return
            except Exception as exc:
                last_error = exc
        raise RuntimeError(str(last_error) if last_error else "mixer initialisation failed")

    def _to_sound(self, stereo):
        """Convert a numpy float (n, 2) array OR raw PCM bytes into a pygame Sound."""
        if isinstance(stereo, (bytes, bytearray)):
            return pygame.mixer.Sound(buffer=bytes(stereo))
        packed = _pack_samples(stereo, self.channels, self.mixer_format)
        return pygame.mixer.Sound(buffer=packed.tobytes())

    def _build_sfx_bank(self) -> None:
        """Synthesise every sound effect (numpy full synthesis when available, pure-Python PCM otherwise)."""
        bank: Dict[str, list] = {}
        for name, synth in _SFX_SYNTHS.items():
            sounds = []
            for variant in range(self.SFX_VARIANTS):
                try:
                    seed = 7919 * (variant + 1) + sum(ord(c) for c in name)
                    if np is not None:
                        data = synth(self.sample_rate, np.random.default_rng(seed))
                    else:
                        data = _pure_sfx_samples(name, self.sample_rate, self.channels, seed)
                    sounds.append(self._to_sound(data))
                except Exception as exc:
                    LOGGER.warning("Could not synthesise sfx '%s' (variant %d): %s", name, variant, exc)
            if sounds:
                bank[name] = sounds
        for name, fname in FILE_SFX.items():
            try:
                if np is not None:
                    bank[name] = [self._to_sound(load_wav_stereo(R2_AUDIO_DIR / fname, self.sample_rate))]
                else:
                    bank.setdefault(name, [self._to_sound(_pure_sfx_samples(name, self.sample_rate, self.channels, 4242))])
            except Exception as exc:  # noqa: BLE001 - optional file audio must never break startup
                LOGGER.info("Optional sfx file %s unavailable: %s", fname, exc)
        for vname, candidates in VOICE_FILE_SFX.items():
            loaded_voices = []
            for fname in candidates:
                vp = VOICE_AUDIO_DIR / fname
                if vp.exists():
                    try:
                        loaded_voices.append(self._to_sound(load_wav_stereo(vp, self.sample_rate)))
                    except Exception as exc:  # noqa: BLE001
                        LOGGER.info("Optional custom voice file %s unavailable: %s", fname, exc)
            if loaded_voices:
                bank[vname] = loaded_voices
        with self._lock:
            self._sfx_bank = bank

    # -------------------------------------------------------------------- SFX
    def play_sfx(self, name: str, volume: float = 1.0) -> bool:
        """Play a synthesised sound effect.  Returns True if a sound was started."""
        if not self.enabled or self._muted:
            return False
        try:
            key = str(name).strip().lower()
            key = self.SFX_ALIASES.get(key, key)
            sounds = self._sfx_bank.get(key)
            if not sounds:
                LOGGER.debug("Unknown or unavailable sfx: %r", name)
                return False
            now = time.monotonic()
            if now - self._last_sfx_time.get(key, 0.0) < self.MIN_SFX_INTERVAL:
                return False
            self._last_sfx_time[key] = now
            channel = random.choice(sounds).play()
            if channel is None:
                return False
            channel.set_volume(self._clamp01(self.sfx_volume * float(volume)))
            return True
        except Exception as exc:
            LOGGER.debug("play_sfx failed: %s", exc)
            return False

    # -------------------------------------------------------------------- BGM
    def _normalise_level(self, level) -> int:
        try:
            value = int(level)
        except (TypeError, ValueError):
            value = 1
        return max(self.BGM_LEVELS[0], min(self.BGM_LEVELS[-1], value))

    def _effective_bgm_volume(self) -> float:
        return 0.0 if self._muted else self.bgm_volume

    def play_bgm(self, level: int, fade_ms: int = 1500) -> bool:
        """
        Start the background music for a level (1-3), crossfading from the
        current track.  If the loop has not been rendered yet it is rendered on a
        worker thread and starts automatically when ready.
        """
        if not self.enabled:
            return False
        try:
            level = self._normalise_level(level)
            with self._lock:
                self._requested_level = level
                if level == self._current_level and self._bgm_channels[self._active_channel].get_busy():
                    return True
                sound = self._bgm_cache.get(level)
            if sound is not None:
                self._start_bgm(level, sound, fade_ms)
                return True

            if self.async_bgm:
                self._spawn_render(level, autoplay=True, fade_ms=fade_ms)
            else:
                self._render_and_play(level, True, fade_ms)
            return True
        except Exception as exc:
            LOGGER.warning("play_bgm failed: %s", exc)
            return False

    def _spawn_render(self, level: int, autoplay: bool, fade_ms: int) -> None:
        with self._lock:
            existing = self._render_threads.get(level)
            if existing is not None and existing.is_alive():
                return
            worker = threading.Thread(
                target=self._render_and_play,
                args=(level, autoplay, fade_ms),
                name="abyssal-bgm-%d" % level,
                daemon=True,
            )
            self._render_threads[level] = worker
        worker.start()

    def _render_and_play(self, level: int, autoplay: bool, fade_ms: int) -> None:
        sound = None
        try:
            with self._lock:
                sound = self._bgm_cache.get(level)
            if sound is None:
                if np is not None:
                    data = _BGM_RENDERERS[level](self.sample_rate)
                else:
                    data = _pure_bgm_pcm(level, self.sample_rate, self.channels)
                sound = self._to_sound(data)
                with self._lock:
                    self._bgm_cache[level] = sound
        except Exception as exc:
            LOGGER.warning("Could not synthesise BGM for level %d: %s", level, exc)
            return
        finally:
            with self._lock:
                self._render_threads.pop(level, None)

        with self._lock:
            should_play = autoplay and self._requested_level == level and self.enabled
        if should_play and sound is not None:
            self._start_bgm(level, sound, fade_ms)

    def _start_bgm(self, level: int, sound, fade_ms: int) -> None:
        """Crossfade to a new BGM loop using the two reserved channels."""
        try:
            with self._lock:
                if not self.enabled:
                    return
                old = self._bgm_channels[self._active_channel]
                new_index = 1 - self._active_channel
                new = self._bgm_channels[new_index]
                sound.set_volume(self._effective_bgm_volume())
                if old.get_busy():
                    old.fadeout(int(fade_ms))
                new.set_volume(1.0)
                new.play(sound, loops=-1, fade_ms=int(fade_ms))
                self._active_channel = new_index
                self._current_level = level
        except Exception as exc:
            LOGGER.warning("Could not start BGM: %s", exc)

    def precache_bgm(self, levels: Sequence[int] = (1, 2, 3)) -> bool:
        """Render BGM loops in the background (or synchronously on single-threaded web) without playing them."""
        if not self.enabled:
            return False
        try:
            wanted = [self._normalise_level(lv) for lv in levels]
            if not self.async_bgm:
                for lv in wanted:
                    if lv not in self._bgm_cache:
                        self._render_and_play(lv, False, 0)
                return True

            def worker() -> None:
                for lv in wanted:
                    with self._lock:
                        if lv in self._bgm_cache:
                            continue
                    self._render_and_play(lv, False, 0)

            threading.Thread(target=worker, name="abyssal-bgm-precache", daemon=True).start()
            return True
        except Exception as exc:
            LOGGER.warning("precache_bgm failed: %s", exc)
            return False

    def stop_bgm(self, fade_ms: int = 800) -> None:
        """Fade out and stop the music."""
        if not self.enabled:
            return
        try:
            with self._lock:
                self._requested_level = None
                self._current_level = None
                for channel in self._bgm_channels:
                    if channel.get_busy():
                        channel.fadeout(int(fade_ms))
        except Exception as exc:
            LOGGER.debug("stop_bgm failed: %s", exc)

    def pause_bgm(self) -> None:
        if not self.enabled:
            return
        try:
            for channel in self._bgm_channels:
                channel.pause()
        except Exception as exc:
            LOGGER.debug("pause_bgm failed: %s", exc)

    def resume_bgm(self) -> None:
        if not self.enabled:
            return
        try:
            for channel in self._bgm_channels:
                channel.unpause()
        except Exception as exc:
            LOGGER.debug("resume_bgm failed: %s", exc)

    # ---------------------------------------------------------------- volume
    def _apply_bgm_volume(self) -> None:
        with self._lock:
            for sound in self._bgm_cache.values():
                sound.set_volume(self._effective_bgm_volume())

    def set_sfx_volume(self, volume: float) -> None:
        self.sfx_volume = self._clamp01(volume)

    def set_bgm_volume(self, volume: float) -> None:
        self.bgm_volume = self._clamp01(volume)
        if self.enabled:
            try:
                self._apply_bgm_volume()
            except Exception as exc:
                LOGGER.debug("set_bgm_volume failed: %s", exc)

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        if self.enabled:
            try:
                self._apply_bgm_volume()
            except Exception as exc:
                LOGGER.debug("set_muted failed: %s", exc)

    def toggle_mute(self) -> bool:
        """Toggle mute and return the new muted state."""
        self.set_muted(not self._muted)
        return self._muted

    @property
    def muted(self) -> bool:
        return self._muted

    # ----------------------------------------------------------------- state
    @property
    def current_bgm_level(self) -> Optional[int]:
        return self._current_level

    def is_bgm_playing(self) -> bool:
        if not self.enabled:
            return False
        try:
            return any(channel.get_busy() for channel in self._bgm_channels)
        except Exception:
            return False

    def shutdown(self, quit_mixer: bool = False) -> None:
        """Stop everything.  The mixer is only closed when ``quit_mixer`` is True."""
        if not self.enabled:
            return
        try:
            with self._lock:
                self._requested_level = None
                self._current_level = None
                for channel in self._bgm_channels:
                    channel.stop()
            pygame.mixer.stop()
            if quit_mixer:
                pygame.mixer.quit()
        except Exception as exc:
            LOGGER.debug("shutdown failed: %s", exc)
        finally:
            self.enabled = False


# Friendly alias used by some game code bases.
AudioManager = AudioSystem


# ======================================================================
# Module level convenience API (lazy singleton)
# ======================================================================

_audio_system: Optional[AudioSystem] = None
_singleton_lock = threading.Lock()


def get_audio_system() -> AudioSystem:
    """Return the shared AudioSystem, creating it on first use."""
    global _audio_system
    with _singleton_lock:
        if _audio_system is None:
            try:
                _audio_system = AudioSystem()
            except Exception as exc:
                LOGGER.warning("AudioSystem creation failed, audio disabled: %s", exc)
                _audio_system = AudioSystem(auto_init=False)
        return _audio_system


def init_audio(**kwargs) -> AudioSystem:
    """Create (or replace) the shared AudioSystem with custom settings."""
    global _audio_system
    with _singleton_lock:
        if _audio_system is not None:
            _audio_system.shutdown()
        try:
            _audio_system = AudioSystem(**kwargs)
        except Exception as exc:
            LOGGER.warning("AudioSystem creation failed, audio disabled: %s", exc)
            _audio_system = AudioSystem(auto_init=False)
        return _audio_system


def play_sfx(name: str, volume: float = 1.0) -> bool:
    return get_audio_system().play_sfx(name, volume)


def play_bgm(level: int, fade_ms: int = 1500) -> bool:
    return get_audio_system().play_bgm(level, fade_ms)


def stop_bgm(fade_ms: int = 800) -> None:
    get_audio_system().stop_bgm(fade_ms)


def set_sfx_volume(volume: float) -> None:
    get_audio_system().set_sfx_volume(volume)


def set_bgm_volume(volume: float) -> None:
    get_audio_system().set_bgm_volume(volume)


def toggle_mute() -> bool:
    return get_audio_system().toggle_mute()


def shutdown_audio(quit_mixer: bool = False) -> None:
    global _audio_system
    with _singleton_lock:
        if _audio_system is not None:
            _audio_system.shutdown(quit_mixer)
            _audio_system = None


# ======================================================================
# Manual audition:  python -m abyssal_choir.systems.audio_system
# ======================================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    demo = AudioSystem(async_bgm=False)
    if not demo.enabled:
        print("No audio device / pygame / numpy available - nothing to play.")
    else:
        for sfx_name in AudioSystem.SFX_NAMES:
            print("SFX:", sfx_name)
            demo.play_sfx(sfx_name)
            time.sleep(1.4)
        for bgm_level in AudioSystem.BGM_LEVELS:
            print("BGM level", bgm_level)
            demo.play_bgm(bgm_level, fade_ms=500)
            time.sleep(10.0)
        demo.stop_bgm(500)
        time.sleep(0.8)
        demo.shutdown(quit_mixer=True)
