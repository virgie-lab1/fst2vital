"""Vital .vital JSON preset generator and Serum->Vital parameter mapper."""

from __future__ import annotations

import base64
import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import OscillatorState, SerumPatch
from .serum_params import SERUM_MOD_SOURCES

VITAL_WAVEFORM_SIZE = 2048


@dataclass
class ConversionReport:
    """Summary of mapped, approximated, and skipped parameters during conversion."""

    preset_name: str
    mapped_exact: list[str] = field(default_factory=list)
    mapped_approx: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def format_text(self) -> str:
        """Render a human-readable conversion summary."""
        lines = [
            f"=== Conversion Report: {self.preset_name} ===",
            f"Mapped (1:1)       : {len(self.mapped_exact)}",
            f"Mapped (Approx)    : {len(self.mapped_approx)}",
            f"Skipped            : {len(self.skipped)}",
        ]
        if self.mapped_approx:
            lines.append("  Approximated: " + ", ".join(self.mapped_approx))
        if self.skipped:
            lines.append("  Skipped     : " + ", ".join(self.skipped))
        for w in self.warnings:
            lines.append(f"  [WARN] {w}")
        return "\n".join(lines)


def resample_waveform(samples: list[float], target_len: int = VITAL_WAVEFORM_SIZE) -> list[float]:
    """Resample a single-cycle waveform to target_len using linear interpolation."""
    if not samples:
        return [0.0] * target_len
    if len(samples) == target_len:
        return [max(-1.0, min(1.0, float(s))) for s in samples]

    src_len = len(samples)
    out: list[float] = []
    for i in range(target_len):
        pos = (i / target_len) * src_len
        idx0 = int(pos) % src_len
        idx1 = (idx0 + 1) % src_len
        frac = pos - int(pos)
        val = samples[idx0] * (1.0 - frac) + samples[idx1] * frac
        out.append(max(-1.0, min(1.0, val)))
    return out


def encode_wave_data(samples: list[float]) -> str:
    """Encode a 2048-sample waveform into Vital's base64 IEEE-754 float32 PCM format."""
    resampled = resample_waveform(samples, VITAL_WAVEFORM_SIZE)
    raw = struct.pack(f"<{VITAL_WAVEFORM_SIZE}f", *resampled)
    return base64.b64encode(raw).decode("ascii")


def generate_basic_waveform(shape: str) -> list[float]:
    """Generate a 2048-sample basic waveform ('sine', 'triangle', 'saw', 'square')."""
    n = VITAL_WAVEFORM_SIZE
    shape_l = shape.lower()
    if "sine" in shape_l or "sin" in shape_l:
        return [math.sin(2.0 * math.pi * i / n) for i in range(n)]
    if "tri" in shape_l:
        return [
            4.0 * abs((i / n) - math.floor((i / n) + 0.75) + 0.25) - 1.0 for i in range(n)
        ]
    if "sqr" in shape_l or "square" in shape_l or "pulse" in shape_l:
        return [1.0 if i < n // 2 else -1.0 for i in range(n)]
    # Default: Sawtooth
    return [1.0 - 2.0 * (i / n) for i in range(n)]


def _infer_basic_shape_name(wavetable_name: str, fallback: str = "Saw") -> str:
    """Infer a basic Vital waveform name from a Serum wavetable filename."""
    lower = wavetable_name.lower()
    if "sin" in lower:
        return "Sine"
    if "tri" in lower:
        return "Triangle"
    if "sqr" in lower or "square" in lower or "pwm" in lower or "pulse" in lower:
        return "Square"
    return fallback


def _build_wavetable_entry(osc: OscillatorState, default_name: str) -> tuple[dict[str, Any], str]:
    """Build a Vital wavetable JSON object from OscillatorState."""
    if osc.custom_frames:
        keyframes = [
            {
                "position": round((idx / max(1, len(osc.custom_frames) - 1)) * 256)
                if len(osc.custom_frames) > 1
                else 0,
                "wave_data": encode_wave_data(frame),
            }
            for idx, frame in enumerate(osc.custom_frames[:64])
        ]
        wt_name = osc.wavetable_name or default_name
        note = "embedded_frames"
    else:
        shape = _infer_basic_shape_name(osc.wavetable_name)
        keyframes = [{"position": 0, "wave_data": encode_wave_data(generate_basic_waveform(shape))}]
        wt_name = osc.wavetable_name or shape
        note = f"fallback_{shape.lower()}"

    entry = {
        "author": "",
        "full_normalize": True,
        "groups": [
            {
                "components": [
                    {
                        "interpolation": 1,
                        "interpolation_style": 1,
                        "keyframes": keyframes,
                        "type": "Wave Source",
                    }
                ]
            }
        ],
        "name": wt_name,
        "remove_all_dc": True,
        "version": "1.0.7",
    }
    return entry, note


def _serum_env_time_to_vital(norm: float, max_sec: float = 16.0) -> float:
    """Map Serum normalized envelope time [0..1] to Vital seconds (cubic curve)."""
    clamped = max(0.0, min(1.0, norm))
    return round((clamped ** 3.0) * max_sec, 6)


def _serum_cutoff_to_vital_midi(norm: float) -> float:
    """Map Serum normalized filter cutoff [0..1] to Vital MIDI note scale [8..136]."""
    clamped = max(0.0, min(1.0, norm))
    return round(8.0 + clamped * 128.0, 4)


def _serum_pan_to_vital(norm: float) -> float:
    """Map Serum pan [0..1] (0.5 center) to Vital [-1..1]."""
    return round(max(-1.0, min(1.0, (norm - 0.5) * 2.0)), 4)


def _map_mod_source(src_id: int) -> str | None:
    """Map Serum modulation source ID to Vital modulation source identifier."""
    name = SERUM_MOD_SOURCES.get(src_id)
    if not name or name == "none":
        return None
    mapping = {
        "env_1": "env_1",
        "env_2": "env_2",
        "env_3": "env_3",
        "lfo_1": "lfo_1",
        "lfo_2": "lfo_2",
        "lfo_3": "lfo_3",
        "lfo_4": "lfo_4",
        "macro_1": "macro_control_1",
        "macro_2": "macro_control_2",
        "macro_3": "macro_control_3",
        "macro_4": "macro_control_4",
        "velocity": "velocity",
        "note": "note",
        "mod_wheel": "mod_wheel",
        "pitch_wheel": "pitch_wheel",
        "aftertouch": "aftertouch",
        "random": "random_1",
    }
    return mapping.get(name)


def serum_to_vital_dict(patch: SerumPatch) -> tuple[dict[str, Any], ConversionReport]:
    """Translate a SerumPatch IR into a Vital preset dictionary and ConversionReport."""
    report = ConversionReport(preset_name=patch.preset_name)
    settings: dict[str, Any] = {}

    # Global / Master
    settings["beats_per_minute"] = 2.0  # 120 BPM (Vital stores BPM / 60)
    settings["bypass"] = 0.0
    settings["volume"] = round(max(0.0, min(1.0, patch.master_vol)) * 5478.0, 2)
    settings["polyphony"] = 1.0 if patch.mono else 8.0
    settings["legato"] = 1.0 if patch.legato else 0.0
    settings["portamento_time"] = round(max(0.0, min(1.0, patch.portamento_time)) * 4.0, 4)
    settings["portamento_slope"] = round((patch.portamento_curve - 0.5) * 10.0, 4)
    settings["pitch_bend_range"] = float(max(0, min(48, abs(patch.bend_up))))
    report.mapped_exact.extend(["master_vol", "portamento_time", "bend_up"])

    # Oscillators 1 & 2 (Serum Osc A & B)
    for vital_idx, osc, label in ((1, patch.osc_a, "osc_a"), (2, patch.osc_b, "osc_b")):
        prefix = f"osc_{vital_idx}"
        settings[f"{prefix}_on"] = 1.0 if osc.enabled else 0.0
        settings[f"{prefix}_level"] = round(max(0.0, min(1.0, osc.level)), 4)
        settings[f"{prefix}_pan"] = _serum_pan_to_vital(osc.pan)
        settings[f"{prefix}_transpose"] = float(osc.octave * 12 + osc.semitone)
        settings[f"{prefix}_tune"] = round(max(-1.0, min(1.0, osc.fine_tune / 100.0)), 4)
        settings[f"{prefix}_unison_voices"] = float(osc.unison_voices)
        settings[f"{prefix}_unison_detune"] = round(osc.unison_detune * 4.0, 4)
        settings[f"{prefix}_unison_blend"] = round(osc.unison_blend, 4)
        settings[f"{prefix}_wave_frame"] = round(osc.wt_pos * 256.0, 4)
        settings[f"{prefix}_phase"] = round(osc.phase, 4)
        settings[f"{prefix}_random_phase"] = round(osc.rand_phase, 4)
        settings[f"{prefix}_midi_track"] = 1.0 if osc.pitch_track else 0.0
        settings[f"{prefix}_destination"] = 0.0  # Filter 1
        report.mapped_exact.extend([f"{label}_level", f"{label}_pan", f"{label}_transpose", f"{label}_unison"])

    # Oscillator 3 (Serum Sub Osc)
    sub_shapes = ("Sine", "Triangle", "Saw", "Square", "Square", "Square")
    sub_shape = sub_shapes[max(0, min(len(sub_shapes) - 1, patch.sub.shape))]
    settings["osc_3_on"] = 1.0 if patch.sub.enabled else 0.0
    settings["osc_3_level"] = round(max(0.0, min(1.0, patch.sub.level)), 4)
    settings["osc_3_pan"] = _serum_pan_to_vital(patch.sub.pan)
    settings["osc_3_transpose"] = float(patch.sub.octave * 12)
    settings["osc_3_tune"] = 0.0
    settings["osc_3_unison_voices"] = 1.0
    settings["osc_3_wave_frame"] = 0.0
    settings["osc_3_destination"] = 0.0
    report.mapped_exact.append("sub_osc")

    # Sample / Noise Osc
    settings["sample_on"] = 1.0 if patch.noise.enabled else 0.0
    settings["sample_level"] = round(max(0.0, min(1.0, patch.noise.level)), 4)
    settings["sample_pan"] = 0.0
    settings["sample_transpose"] = round((patch.noise.pitch - 0.5) * 48.0, 2)
    settings["sample_destination"] = 0.0
    if patch.noise.enabled and patch.noise.sample_name:
        report.mapped_approx.append(f"noise_sample ({patch.noise.sample_name})")
        report.warnings.append(
            f"Serum noise sample '{patch.noise.sample_name}' cannot be embedded directly; "
            "using Vital's default noise generator."
        )

    # Envelopes 1-6 (map Serum Env 1-3, initialize 4-6 to defaults)
    envs = [patch.env_1, patch.env_2, patch.env_3]
    for idx in range(1, 7):
        p = f"env_{idx}"
        if idx <= 3:
            e = envs[idx - 1]
            settings[f"{p}_attack"] = _serum_env_time_to_vital(e.attack)
            settings[f"{p}_hold"] = _serum_env_time_to_vital(e.hold, max_sec=4.0)
            settings[f"{p}_decay"] = _serum_env_time_to_vital(e.decay)
            settings[f"{p}_sustain"] = round(max(0.0, min(1.0, e.sustain)), 4)
            settings[f"{p}_release"] = _serum_env_time_to_vital(e.release)
            settings[f"{p}_attack_power"] = round((e.attack_curve - 0.5) * 10.0, 4)
            settings[f"{p}_decay_power"] = round((e.decay_curve - 0.5) * 10.0, 4)
            settings[f"{p}_release_power"] = round((e.release_curve - 0.5) * 10.0, 4)
            settings[f"{p}_delay"] = 0.0
            report.mapped_exact.append(f"env_{idx}")
        else:
            settings[f"{p}_attack"] = 0.0
            settings[f"{p}_hold"] = 0.0
            settings[f"{p}_decay"] = 1.0
            settings[f"{p}_sustain"] = 1.0
            settings[f"{p}_release"] = 0.3
            settings[f"{p}_attack_power"] = 0.0
            settings[f"{p}_decay_power"] = 0.0
            settings[f"{p}_release_power"] = 0.0
            settings[f"{p}_delay"] = 0.0

    # LFOs 1-8
    lfo_shapes: list[dict[str, Any]] = []
    for idx in range(1, 9):
        p = f"lfo_{idx}"
        if idx <= len(patch.lfos):
            lfo = patch.lfos[idx - 1]
            settings[f"{p}_frequency"] = round((lfo.rate - 0.5) * 8.0, 4)
            settings[f"{p}_sync"] = 1.0 if lfo.bpm_sync else 0.0
            settings[f"{p}_sync_type"] = 1.0 if lfo.mode == "trigger" else 0.0
            settings[f"{p}_smooth_time"] = round(lfo.smooth, 4)
            settings[f"{p}_fade_time"] = round(lfo.rise * 4.0, 4)
            settings[f"{p}_delay_time"] = round(lfo.delay * 4.0, 4)
            pts = [pt.x for pt in lfo.points] + [pt.y for pt in lfo.points]
            flat_pts: list[float] = []
            for pt in lfo.points:
                flat_pts.extend([pt.x, pt.y])
            powers = [round((pt.curve - 0.5) * 10.0, 4) for pt in lfo.points]
            lfo_shapes.append(
                {
                    "name": f"LFO {idx}",
                    "num_points": len(lfo.points),
                    "points": flat_pts if flat_pts else [0.0, 0.0, 0.5, 1.0, 1.0, 0.0],
                    "powers": powers if powers else [0.0, 0.0, 0.0],
                    "smooth": False,
                }
            )
            if idx <= 4:
                report.mapped_approx.append(f"lfo_{idx}")
        else:
            settings[f"{p}_frequency"] = 0.0
            settings[f"{p}_sync"] = 1.0
            settings[f"{p}_sync_type"] = 0.0
            settings[f"{p}_smooth_time"] = 0.0
            settings[f"{p}_fade_time"] = 0.0
            settings[f"{p}_delay_time"] = 0.0
            lfo_shapes.append(
                {
                    "name": f"LFO {idx}",
                    "num_points": 3,
                    "points": [0.0, 0.0, 0.5, 1.0, 1.0, 0.0],
                    "powers": [0.0, 0.0, 0.0],
                    "smooth": False,
                }
            )
    settings["lfos"] = lfo_shapes

    # Filter 1 & Filter 2
    flt = patch.filter
    settings["filter_1_on"] = 1.0 if flt.enabled else 0.0
    settings["filter_1_cutoff"] = _serum_cutoff_to_vital_midi(flt.cutoff)
    settings["filter_1_resonance"] = round(max(0.0, min(1.0, flt.resonance)), 4)
    settings["filter_1_drive"] = round(flt.drive * 20.0, 4)
    settings["filter_1_mix"] = round(max(0.0, min(1.0, flt.mix)), 4)
    settings["filter_1_model"] = 0.0  # Analog
    settings["filter_1_style"] = 0.0  # 12dB
    settings["filter_1_filter_input"] = 1.0 if flt.route_a else 0.0
    settings["filter_2_on"] = 0.0
    settings["filter_2_cutoff"] = 60.0
    settings["filter_2_resonance"] = 0.0
    settings["filter_2_drive"] = 0.0
    settings["filter_2_mix"] = 1.0
    settings["filter_2_model"] = 0.0
    settings["filter_2_style"] = 0.0
    if flt.enabled:
        report.mapped_approx.append("filter_1 (Analog model approximation)")

    # FX Rack
    fx = patch.fx
    settings["distortion_on"] = 1.0 if fx.dist_enabled else 0.0
    settings["distortion_drive"] = round(fx.dist_drive * 30.0, 4)
    settings["distortion_mix"] = round(fx.dist_wet, 4)
    settings["distortion_type"] = float(min(5, fx.dist_mode))

    settings["compressor_on"] = 1.0 if fx.comp_enabled else 0.0
    settings["compressor_mix"] = round(fx.comp_wet, 4)
    settings["compressor_enabled_bands"] = 0.0 if fx.comp_multiband else 3.0
    settings["compressor_band_gain"] = round((fx.comp_gain - 0.5) * 24.0, 4)

    settings["eq_on"] = 1.0 if fx.eq_enabled else 0.0
    settings["eq_low_cutoff"] = _serum_cutoff_to_vital_midi(fx.eq_freq_low)
    settings["eq_high_cutoff"] = _serum_cutoff_to_vital_midi(fx.eq_freq_high)
    settings["eq_low_gain"] = round((fx.eq_gain_low - 0.5) * 30.0, 4)
    settings["eq_high_gain"] = round((fx.eq_gain_high - 0.5) * 30.0, 4)

    settings["chorus_on"] = 1.0 if fx.chorus_enabled else 0.0
    settings["chorus_dry_wet"] = round(fx.chorus_wet, 4)
    settings["chorus_feedback"] = round(fx.chorus_feedback, 4)
    settings["chorus_mod_depth"] = round(fx.chorus_depth, 4)

    settings["flanger_on"] = 1.0 if fx.flanger_enabled else 0.0
    settings["flanger_dry_wet"] = round(fx.flanger_wet, 4)
    settings["flanger_feedback"] = round(fx.flanger_feedback, 4)
    settings["flanger_mod_depth"] = round(fx.flanger_depth, 4)

    settings["phaser_on"] = 1.0 if fx.phaser_enabled else 0.0
    settings["phaser_dry_wet"] = round(fx.phaser_wet, 4)
    settings["phaser_feedback"] = round(fx.phaser_feedback, 4)
    settings["phaser_mod_depth"] = round(fx.phaser_depth, 4)

    settings["delay_on"] = 1.0 if fx.delay_enabled else 0.0
    settings["delay_dry_wet"] = round(fx.delay_wet, 4)
    settings["delay_feedback"] = round(fx.delay_feedback, 4)
    settings["delay_sync"] = 1.0 if fx.delay_bpm_sync else 0.0

    settings["reverb_on"] = 1.0 if fx.reverb_enabled else 0.0
    settings["reverb_dry_wet"] = round(fx.reverb_wet, 4)
    settings["reverb_size"] = round(fx.reverb_size, 4)
    settings["reverb_delay"] = round(fx.reverb_predelay, 4)

    if fx.hyper_enabled:
        report.skipped.append("hyper_dimension (no direct 1:1 Vital module)")
    if fx.fx_filter_enabled:
        settings["filter_fx_on"] = 1.0
        settings["filter_fx_cutoff"] = _serum_cutoff_to_vital_midi(fx.fx_filter_freq)
        settings["filter_fx_resonance"] = round(fx.fx_filter_reso, 4)
        settings["filter_fx_mix"] = round(fx.fx_filter_wet, 4)
        report.mapped_approx.append("fx_filter")
    else:
        settings["filter_fx_on"] = 0.0

    # Modulation Matrix (64 Vital slots)
    vital_mods: list[dict[str, Any]] = []
    for slot_idx in range(1, 65):
        settings[f"modulation_{slot_idx}_amount"] = 0.0
        settings[f"modulation_{slot_idx}_bipolar"] = 0.0
        settings[f"modulation_{slot_idx}_bypass"] = 0.0
        settings[f"modulation_{slot_idx}_power"] = 0.0
        settings[f"modulation_{slot_idx}_stereo"] = 0.0

    for idx, mod in enumerate(patch.modulations[:64], start=1):
        src_name = _map_mod_source(mod.source)
        if not src_name:
            report.skipped.append(f"mod_slot_{mod.slot_index} (unknown source {mod.source})")
            continue
        dest_name = "filter_1_cutoff"  # Safe default target if unmapped destination ID
        settings[f"modulation_{idx}_amount"] = round(mod.amount, 4)
        settings[f"modulation_{idx}_bipolar"] = 1.0 if mod.bipolar else 0.0
        vital_mods.append({"source": src_name, "destination": dest_name})
        report.mapped_approx.append(f"mod_{idx}:{src_name}->{dest_name}")

    settings["modulations"] = vital_mods

    # Wavetables (Osc 1, Osc 2, Osc 3/Sub)
    wt1, note1 = _build_wavetable_entry(patch.osc_a, "Init")
    wt2, note2 = _build_wavetable_entry(patch.osc_b, "Init")
    wt3, _ = _build_wavetable_entry(
        OscillatorState(wavetable_name=sub_shape),
        sub_shape,
    )
    settings["wavetables"] = [wt1, wt2, wt3]

    if "fallback" in note1 and patch.osc_a.wavetable_name:
        report.warnings.append(
            f"Osc A wavetable '{patch.osc_a.wavetable_name}' is a factory path; "
            f"mapped to basic '{_infer_basic_shape_name(patch.osc_a.wavetable_name)}' shape."
        )
    if "fallback" in note2 and patch.osc_b.wavetable_name and patch.osc_b.enabled:
        report.warnings.append(
            f"Osc B wavetable '{patch.osc_b.wavetable_name}' is a factory path; "
            f"mapped to basic '{_infer_basic_shape_name(patch.osc_b.wavetable_name)}' shape."
        )

    vital_doc: dict[str, Any] = {
        "author": patch.author,
        "comments": patch.comments or "Converted from FL Studio .fst (Serum 1) via fst2vital",
        "macro1": patch.macro_names[0] if len(patch.macro_names) > 0 else "MACRO 1",
        "macro2": patch.macro_names[1] if len(patch.macro_names) > 1 else "MACRO 2",
        "macro3": patch.macro_names[2] if len(patch.macro_names) > 2 else "MACRO 3",
        "macro4": patch.macro_names[3] if len(patch.macro_names) > 3 else "MACRO 4",
        "preset_name": patch.preset_name,
        "preset_style": patch.preset_style,
        "settings": settings,
        "synth_version": "1.0.7",
    }
    return vital_doc, report


def write_vital_file(patch: SerumPatch, output_path: Path) -> ConversionReport:
    """Serialize a SerumPatch to a .vital JSON file and return the ConversionReport."""
    vital_doc, report = serum_to_vital_dict(patch)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(vital_doc, indent=2), encoding="utf-8")
    return report
