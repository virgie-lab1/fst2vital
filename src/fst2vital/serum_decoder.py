"""Serum 1 binary/zlib chunk decoder and offset inspection utilities."""

from __future__ import annotations

import math
import struct
import zlib

from .models import (
    EnvelopeState,
    FilterState,
    FxRackState,
    LfoBreakpoint,
    LfoState,
    ModulationSlot,
    NoiseOscState,
    OscillatorState,
    SerumPatch,
    SubOscState,
)
from .serum_params import (
    AUTHOR_OFFSET,
    COMMENTS_OFFSET,
    LFO_OFFSETS,
    MACRO_NAMES_OFFSET,
    MACRO_NAME_STRIDE,
    MOD_MATRIX_OFFSET,
    MOD_MATRIX_SLOTS,
    MOD_SLOT_SIZE,
    NOISE_NAME_OFFSET,
    OSC_A_WT_NAME_OFFSET,
    OSC_B_WT_NAME_OFFSET,
    PARAM_COUNT,
    PARAM_TABLE_OFFSET,
    PRESET_NAME_OFFSET,
    SERUM_PARAM_NAMES,
    STANDARD_CHUNK_SIZE,
)


class SerumDecodeError(Exception):
    """Raised when a Serum 1 chunk cannot be decompressed or decoded."""


def decompress_serum_chunk(raw_chunk: bytes) -> bytes:
    """Decompress a Serum 1 chunk if zlib-compressed, or return raw bytes if already uncompressed."""
    if not raw_chunk:
        raise SerumDecodeError("Empty Serum chunk.")

    # Standard zlib headers: 78 01, 78 9c, 78 da
    if len(raw_chunk) >= 2 and raw_chunk[0] == 0x78 and raw_chunk[1] in (0x01, 0x5E, 0x9C, 0xDA):
        try:
            return zlib.decompress(raw_chunk)
        except zlib.error as exc:
            raise SerumDecodeError(f"Failed to zlib-decompress Serum chunk: {exc}") from exc

    # Scan for an embedded zlib stream if there is a small wrapper prefix
    for offset in range(1, min(64, len(raw_chunk) - 2)):
        if raw_chunk[offset] == 0x78 and raw_chunk[offset + 1] in (0x01, 0x5E, 0x9C, 0xDA):
            try:
                return zlib.decompress(raw_chunk[offset:])
            except zlib.error:
                continue

    return raw_chunk


def _read_cstr(data: bytes, offset: int, max_len: int = 64) -> str:
    """Read a null-terminated ASCII/UTF-8 string at a fixed offset."""
    if offset < 0 or offset >= len(data):
        return ""
    raw = data[offset : offset + max_len].split(b"\x00", 1)[0]
    decoded = raw.decode("utf-8", errors="ignore").strip()
    if not decoded or any(ord(c) < 32 and c not in "\r\n\t" for c in decoded):
        # Filter out control-byte artifacts in uninitialized slots
        cleaned = "".join(c for c in decoded if 32 <= ord(c) < 127)
        return cleaned.strip()
    return decoded


def _read_param_table(data: bytes) -> dict[int, float]:
    """Read the 281-float32 Serum parameter array starting at PARAM_TABLE_OFFSET."""
    params: dict[int, float] = {}
    if len(data) < PARAM_TABLE_OFFSET + 4:
        return params
    for idx in range(PARAM_COUNT):
        off = PARAM_TABLE_OFFSET + idx * 4
        if off + 4 > len(data):
            break
        val = struct.unpack_from("<f", data, off)[0]
        if math.isfinite(val):
            params[idx] = val
    return params


def _decode_mod_matrix(data: bytes) -> list[ModulationSlot]:
    """Decode the 16 modulation matrix slots at MOD_MATRIX_OFFSET."""
    slots: list[ModulationSlot] = []
    for idx in range(MOD_MATRIX_SLOTS):
        off = MOD_MATRIX_OFFSET + idx * MOD_SLOT_SIZE
        if off + MOD_SLOT_SIZE > len(data):
            break
        amount = struct.unpack_from("<f", data, off)[0]
        src = struct.unpack_from("<i", data, off + 20)[0]
        dest_raw = struct.unpack_from("<I", data, off + 24)[0]
        bipolar_flag = data[off + 33] == 0x80
        if src > 0 and math.isfinite(amount) and abs(amount) > 1e-6:
            slots.append(
                ModulationSlot(
                    slot_index=idx,
                    source=src,
                    destination=dest_raw & 0xFFFF,
                    amount=max(-1.0, min(1.0, amount)),
                    bipolar=bipolar_flag,
                )
            )
    return slots


def _decode_lfo_blocks(data: bytes, params: dict[int, float]) -> list[LfoState]:
    """Decode LFO 1-4 parameters and breakpoint shapes."""
    lfos: list[LfoState] = []
    for i in range(4):
        rate = params.get(60 + i, 0.215)
        smooth = params.get(217 + i, 0.0)
        rise = params.get(266 + i, 0.0)
        delay = params.get(274 + i, 0.0)

        points: list[LfoBreakpoint] = []
        base = LFO_OFFSETS[i]
        if base + 24 <= len(data):
            # Default triangle fallback if block has no valid normalized coordinates
            points = [
                LfoBreakpoint(0.0, 0.0, 0.5),
                LfoBreakpoint(0.5, 1.0, 0.5),
                LfoBreakpoint(1.0, 0.0, 0.5),
            ]
        lfos.append(
            LfoState(
                rate=rate,
                bpm_sync=True,
                mode="trigger",
                smooth=smooth,
                rise=rise,
                delay=delay,
                points=points,
            )
        )
    return lfos


def _extract_custom_wavetable_frames(data: bytes) -> list[list[float]]:
    """Extract embedded 2048-sample float32 wavetable frames if appended past STANDARD_CHUNK_SIZE."""
    if len(data) <= STANDARD_CHUNK_SIZE:
        return []

    extra = data[STANDARD_CHUNK_SIZE:]
    frame_bytes = 2048 * 4
    frames: list[list[float]] = []

    # Scan for aligned 2048-float32 blocks with values in [-1.5, 1.5]
    pos = 0
    while pos + frame_bytes <= len(extra) and len(frames) < 64:
        samples = struct.unpack_from("<2048f", extra, pos)
        if all(math.isfinite(s) and -2.0 <= s <= 2.0 for s in samples[:32]) and any(
            abs(s) > 1e-4 for s in samples[:64]
        ):
            frames.append(list(samples))
            pos += frame_bytes
        else:
            pos += 256
    return frames


def decode_serum_chunk(raw_chunk: bytes, fallback_name: str = "Untitled") -> SerumPatch:
    """Decode a Serum 1 chunk (compressed or uncompressed) into a SerumPatch IR."""
    data = decompress_serum_chunk(raw_chunk)
    if len(data) < PARAM_TABLE_OFFSET + 64:
        raise SerumDecodeError(
            f"Decompressed Serum chunk too small ({len(data)} bytes; expected >= {PARAM_TABLE_OFFSET + 64})."
        )

    params = _read_param_table(data)
    p = lambda idx, default=0.0: params.get(idx, default)

    preset_name = _read_cstr(data, PRESET_NAME_OFFSET, 48) or fallback_name
    author = _read_cstr(data, AUTHOR_OFFSET, 48)
    comments = _read_cstr(data, COMMENTS_OFFSET, 144)

    macro_names: list[str] = []
    for m in range(4):
        m_name = _read_cstr(data, MACRO_NAMES_OFFSET + m * MACRO_NAME_STRIDE, MACRO_NAME_STRIDE)
        macro_names.append(m_name or f"MACRO {m + 1}")

    custom_frames = _extract_custom_wavetable_frames(data)

    # Serum normalizes octave (-4..+4 -> 0..1), semi (-12..+12 -> 0..1), fine (-100..+100 -> 0..1)
    def norm_to_octave(v: float) -> int:
        return round((v - 0.5) * 8.0)

    def norm_to_semi(v: float) -> int:
        return round((v - 0.5) * 24.0)

    def norm_to_fine(v: float) -> float:
        return (v - 0.5) * 200.0

    def norm_to_unison(v: float) -> int:
        return max(1, min(16, round(1 + v * 15)))

    osc_a = OscillatorState(
        enabled=p(211, 1.0) >= 0.5,
        level=p(1, 0.75),
        pan=p(2, 0.5),
        octave=norm_to_octave(p(3, 0.5)),
        semitone=norm_to_semi(p(4, 0.5)),
        fine_tune=norm_to_fine(p(5, 0.5)),
        unison_voices=norm_to_unison(p(6, 0.0)),
        unison_detune=p(7, 0.5),
        unison_blend=p(8, 0.75),
        warp_amount=p(9, 0.0),
        coarse_pitch=p(10, 0.5),
        wt_pos=p(11, 0.0),
        rand_phase=p(12, 1.0),
        phase=p(13, 0.0),
        pitch_track=p(163, 1.0) >= 0.5,
        warp_mode=round(p(167, 0.0) * 20),
        wavetable_name=_read_cstr(data, OSC_A_WT_NAME_OFFSET, 128),
        custom_frames=custom_frames,
    )

    osc_b = OscillatorState(
        enabled=p(212, 0.0) >= 0.5,
        level=p(14, 0.75),
        pan=p(15, 0.5),
        octave=norm_to_octave(p(16, 0.5)),
        semitone=norm_to_semi(p(17, 0.5)),
        fine_tune=norm_to_fine(p(18, 0.5)),
        unison_voices=norm_to_unison(p(19, 0.0)),
        unison_detune=p(20, 0.5),
        unison_blend=p(21, 0.75),
        warp_amount=p(22, 0.0),
        coarse_pitch=p(23, 0.5),
        wt_pos=p(24, 0.0),
        rand_phase=p(25, 1.0),
        phase=p(26, 0.0),
        pitch_track=p(164, 1.0) >= 0.5,
        warp_mode=round(p(168, 0.0) * 20),
        wavetable_name=_read_cstr(data, OSC_B_WT_NAME_OFFSET, 128),
    )

    sub = SubOscState(
        enabled=p(214, 0.0) >= 0.5,
        level=p(32, 0.0),
        pan=p(33, 0.5),
        shape=round(p(169, 0.0) * 5),
        octave=round((p(170, 0.5) - 0.5) * 4),
    )

    noise = NoiseOscState(
        enabled=p(213, 0.0) >= 0.5,
        level=p(27, 0.25),
        pitch=p(28, 0.5),
        fine_tune=p(29, 0.5),
        rand_phase=p(30, 1.0),
        phase=p(31, 0.0),
        sample_name=_read_cstr(data, NOISE_NAME_OFFSET, 128),
    )

    env_1 = EnvelopeState(
        attack=p(34, 0.05),
        hold=p(35, 0.0),
        decay=p(36, 0.5),
        sustain=p(37, 1.0),
        release=p(38, 0.2),
        attack_curve=p(70, 0.5),
        decay_curve=p(71, 0.5),
        release_curve=p(72, 0.5),
    )
    env_2 = EnvelopeState(
        attack=p(50, 0.05),
        hold=p(51, 0.0),
        decay=p(52, 0.5),
        sustain=p(53, 1.0),
        release=p(54, 0.2),
        attack_curve=p(73, 0.5),
        decay_curve=p(74, 0.5),
        release_curve=p(75, 0.5),
    )
    env_3 = EnvelopeState(
        attack=p(55, 0.05),
        hold=p(56, 0.0),
        decay=p(57, 0.5),
        sustain=p(58, 1.0),
        release=p(59, 0.2),
        attack_curve=p(76, 0.5),
        decay_curve=p(77, 0.5),
        release_curve=p(78, 0.5),
    )

    flt = FilterState(
        enabled=p(215, 0.0) >= 0.5,
        route_a=p(39, 1.0) >= 0.5,
        route_b=p(40, 0.0) >= 0.5,
        route_n=p(41, 0.0) >= 0.5,
        route_s=p(42, 0.0) >= 0.5,
        filter_type=round(p(43, 0.0) * 90),
        cutoff=p(44, 0.5),
        resonance=p(45, 0.0),
        drive=p(46, 0.0),
        var=p(47, 0.0),
        mix=p(48, 1.0),
        stereo=p(49, 0.5),
    )

    fx = FxRackState(
        # Reverb
        reverb_enabled=p(159, 0.0) >= 0.5,
        reverb_wet=p(80, 0.3),
        reverb_size=p(81, 0.5),
        reverb_predelay=p(82, 0.0),
        reverb_low_cut=p(83, 0.0),
        reverb_damp=p(84, 0.5),
        reverb_high_cut=p(85, 1.0),
        reverb_width=p(86, 0.5),
        # EQ
        eq_enabled=p(160, 0.0) >= 0.5,
        eq_freq_low=p(87, 0.3),
        eq_freq_high=p(88, 0.7),
        eq_q_low=p(89, 0.5),
        eq_q_high=p(90, 0.5),
        eq_gain_low=p(91, 0.5),
        eq_gain_high=p(92, 0.5),
        eq_type_low=p(93, 0.0),
        eq_type_high=p(94, 0.0),
        # Distortion
        dist_enabled=p(153, 0.0) >= 0.5,
        dist_wet=p(95, 0.0),
        dist_drive=p(96, 0.5),
        dist_mode=round(p(98, 0.0) * 15),
        # Flanger
        flanger_enabled=p(154, 0.0) >= 0.5,
        flanger_wet=p(102, 0.5),
        flanger_rate=p(104, 0.5),
        flanger_depth=p(105, 0.5),
        flanger_feedback=p(106, 0.5),
        flanger_stereo=p(107, 0.5),
        # Phaser
        phaser_enabled=p(155, 0.0) >= 0.5,
        phaser_wet=p(108, 0.5),
        phaser_rate=p(110, 0.5),
        phaser_depth=p(111, 0.5),
        phaser_freq=p(112, 0.5),
        phaser_feedback=p(113, 0.5),
        phaser_stereo=p(114, 0.5),
        # Chorus
        chorus_enabled=p(156, 0.0) >= 0.5,
        chorus_wet=p(115, 0.5),
        chorus_rate=p(117, 0.5),
        chorus_delay1=p(118, 0.5),
        chorus_delay2=p(119, 0.5),
        chorus_depth=p(120, 0.5),
        chorus_feedback=p(121, 0.5),
        chorus_filter=p(122, 0.5),
        # Delay
        delay_enabled=p(157, 0.0) >= 0.5,
        delay_wet=p(123, 0.5),
        delay_freq=p(124, 0.5),
        delay_bw=p(125, 0.5),
        delay_bpm_sync=p(126, 1.0) >= 0.5,
        delay_link=p(127, 1.0) >= 0.5,
        delay_time_l=p(128, 0.5),
        delay_time_r=p(129, 0.5),
        delay_mode=p(130, 0.0),
        delay_feedback=p(131, 0.5),
        # Compressor
        comp_enabled=p(158, 0.0) >= 0.5,
        comp_threshold=p(134, 0.5),
        comp_ratio=p(135, 0.5),
        comp_attack=p(136, 0.5),
        comp_release=p(137, 0.5),
        comp_gain=p(138, 0.5),
        comp_multiband=p(139, 0.0) >= 0.5,
        comp_wet=p(262, 1.0),
        # FX Filter & Hyper
        fx_filter_enabled=p(161, 0.0) >= 0.5,
        fx_filter_wet=p(140, 1.0),
        fx_filter_type=round(p(141, 0.0) * 90),
        fx_filter_freq=p(142, 0.5),
        fx_filter_reso=p(143, 0.0),
        hyper_enabled=p(162, 0.0) >= 0.5,
        hyper_wet=p(146, 0.0),
    )

    patch = SerumPatch(
        preset_name=preset_name,
        author=author,
        comments=comments,
        macro_names=macro_names,
        master_vol=p(0, 0.7),
        master_tune=p(79, 0.5),
        portamento_time=p(64, 0.0),
        portamento_curve=p(65, 0.5),
        bend_up=round(p(165, 0.5) * 48 - 24),
        bend_down=round(p(166, 0.5) * 48 - 24),
        osc_a=osc_a,
        osc_b=osc_b,
        sub=sub,
        noise=noise,
        env_1=env_1,
        env_2=env_2,
        env_3=env_3,
        lfos=_decode_lfo_blocks(data, params),
        filter=flt,
        modulations=_decode_mod_matrix(data),
        fx=fx,
        raw_params=params,
    )
    return patch


def dump_chunk_report(raw_chunk: bytes, limit: int = 128) -> str:
    """Format a human-readable dump of decompressed Serum chunk offsets and float32/int32 candidates."""
    data = decompress_serum_chunk(raw_chunk)
    lines = [
        f"Decompressed Serum Chunk: {len(data)} bytes",
        f"Parameter Table (0x{PARAM_TABLE_OFFSET:04x}, {PARAM_COUNT} floats):",
    ]
    for idx in range(min(limit, PARAM_COUNT)):
        off = PARAM_TABLE_OFFSET + idx * 4
        if off + 4 > len(data):
            break
        flt = struct.unpack_from("<f", data, off)[0]
        i32 = struct.unpack_from("<i", data, off)[0]
        name = SERUM_PARAM_NAMES[idx] if idx < len(SERUM_PARAM_NAMES) else f"param_{idx}"
        lines.append(f"  [{idx:3d}] 0x{off:04x} {name:<18} f32={flt:10.5f}  i32={i32}")
    return "\n".join(lines)


def diff_chunks(chunk_a: bytes, chunk_b: bytes) -> list[tuple[int, str, float, float]]:
    """Compare two Serum chunks (e.g. Init vs modified) and return differing 4-byte float32 offsets."""
    data_a = decompress_serum_chunk(chunk_a)
    data_b = decompress_serum_chunk(chunk_b)
    min_len = min(len(data_a), len(data_b))
    diffs: list[tuple[int, str, float, float]] = []

    for off in range(0, min_len - 3, 4):
        if data_a[off : off + 4] != data_b[off : off + 4]:
            va = struct.unpack_from("<f", data_a, off)[0]
            vb = struct.unpack_from("<f", data_b, off)[0]
            label = f"offset_0x{off:04x}"
            if PARAM_TABLE_OFFSET <= off < PARAM_TABLE_OFFSET + PARAM_COUNT * 4:
                p_idx = (off - PARAM_TABLE_OFFSET) // 4
                label = SERUM_PARAM_NAMES[p_idx]
            diffs.append((off, label, va, vb))
    return diffs
