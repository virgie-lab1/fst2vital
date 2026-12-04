"""Intermediate representation (IR) dataclasses for decoded Serum 1 patches."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class OscillatorState:
    """State for Serum Oscillator A or B."""

    enabled: bool = True
    level: float = 0.75
    pan: float = 0.5  # 0.0 (L) .. 0.5 (C) .. 1.0 (R)
    octave: int = 0  # -4 .. +4
    semitone: int = 0  # -12 .. +12
    fine_tune: float = 0.0  # -100 .. +100 cents
    coarse_pitch: float = 0.5
    unison_voices: int = 1  # 1 .. 16
    unison_detune: float = 0.5  # 0.0 .. 1.0
    unison_blend: float = 0.75  # 0.0 .. 1.0
    wt_pos: float = 0.0  # 0.0 .. 1.0
    warp_mode: int = 0
    warp_amount: float = 0.0
    phase: float = 0.0  # 0.0 .. 1.0
    rand_phase: float = 1.0  # 0.0 .. 1.0
    pitch_track: bool = True
    wavetable_name: str = ""
    custom_frames: list[list[float]] = field(default_factory=list)


@dataclass
class SubOscState:
    """State for Serum Sub Oscillator."""

    enabled: bool = False
    level: float = 0.0
    pan: float = 0.5
    octave: int = 0  # -2 .. +2
    shape: int = 0  # 0=Sine, 1=Triangle, 2=Saw, 3=Square, 4=Pulse1, 5=Pulse2


@dataclass
class NoiseOscState:
    """State for Serum Noise Oscillator."""

    enabled: bool = False
    level: float = 0.25
    pitch: float = 0.5
    fine_tune: float = 0.5
    phase: float = 0.0
    rand_phase: float = 1.0
    sample_name: str = ""


@dataclass
class EnvelopeState:
    """State for Serum Envelopes 1-3 (values normalized 0.0..1.0 unless noted)."""

    attack: float = 0.0
    hold: float = 0.0
    decay: float = 0.5
    sustain: float = 1.0
    release: float = 0.2
    attack_curve: float = 0.5
    decay_curve: float = 0.5
    release_curve: float = 0.5


@dataclass
class LfoBreakpoint:
    """Single breakpoint in a Serum LFO shape."""

    x: float  # 0.0 .. 1.0
    y: float  # 0.0 .. 1.0
    curve: float = 0.5  # 0.0 .. 1.0 (0.5 = linear)


@dataclass
class LfoState:
    """State for Serum LFOs 1-4."""

    rate: float = 0.215  # Normalized 0.0 .. 1.0
    bpm_sync: bool = True
    mode: str = "trigger"  # "trigger", "env", "off"
    smooth: float = 0.0
    rise: float = 0.0
    delay: float = 0.0
    points: list[LfoBreakpoint] = field(default_factory=list)


@dataclass
class FilterState:
    """State for Serum main Filter."""

    enabled: bool = False
    route_a: bool = True
    route_b: bool = False
    route_n: bool = False
    route_s: bool = False
    filter_type: int = 0
    cutoff: float = 0.5  # Normalized 0.0 .. 1.0
    resonance: float = 0.0  # Normalized 0.0 .. 1.0
    drive: float = 0.0  # Normalized 0.0 .. 1.0
    var: float = 0.0
    mix: float = 1.0
    stereo: float = 0.5


@dataclass
class ModulationSlot:
    """Single Serum modulation matrix routing."""

    slot_index: int
    source: int
    destination: int
    amount: float  # -1.0 .. +1.0
    bipolar: bool = False


@dataclass
class FxRackState:
    """State for Serum FX rack modules."""

    # Distortion
    dist_enabled: bool = False
    dist_mode: int = 0
    dist_drive: float = 0.5
    dist_wet: float = 0.0

    # Compressor
    comp_enabled: bool = False
    comp_threshold: float = 0.5
    comp_ratio: float = 0.5
    comp_attack: float = 0.5
    comp_release: float = 0.5
    comp_gain: float = 0.5
    comp_multiband: bool = False
    comp_wet: float = 1.0

    # EQ
    eq_enabled: bool = False
    eq_freq_low: float = 0.3
    eq_freq_high: float = 0.7
    eq_q_low: float = 0.5
    eq_q_high: float = 0.5
    eq_gain_low: float = 0.5
    eq_gain_high: float = 0.5
    eq_type_low: float = 0.0
    eq_type_high: float = 0.0

    # Chorus
    chorus_enabled: bool = False
    chorus_wet: float = 0.5
    chorus_rate: float = 0.5
    chorus_delay1: float = 0.5
    chorus_delay2: float = 0.5
    chorus_depth: float = 0.5
    chorus_feedback: float = 0.5
    chorus_filter: float = 0.5

    # Flanger
    flanger_enabled: bool = False
    flanger_wet: float = 0.5
    flanger_rate: float = 0.5
    flanger_depth: float = 0.5
    flanger_feedback: float = 0.5
    flanger_stereo: float = 0.5

    # Phaser
    phaser_enabled: bool = False
    phaser_wet: float = 0.5
    phaser_rate: float = 0.5
    phaser_depth: float = 0.5
    phaser_freq: float = 0.5
    phaser_feedback: float = 0.5
    phaser_stereo: float = 0.5

    # Delay
    delay_enabled: bool = False
    delay_wet: float = 0.5
    delay_freq: float = 0.5
    delay_bw: float = 0.5
    delay_bpm_sync: bool = True
    delay_link: bool = True
    delay_time_l: float = 0.5
    delay_time_r: float = 0.5
    delay_mode: float = 0.0
    delay_feedback: float = 0.5

    # Reverb
    reverb_enabled: bool = False
    reverb_wet: float = 0.3
    reverb_size: float = 0.5
    reverb_predelay: float = 0.0
    reverb_low_cut: float = 0.0
    reverb_damp: float = 0.5
    reverb_high_cut: float = 1.0
    reverb_width: float = 0.5

    # Hyper/Dimension (mapped as extra chorus/widening notes)
    hyper_enabled: bool = False
    hyper_wet: float = 0.0

    # FX Filter
    fx_filter_enabled: bool = False
    fx_filter_wet: float = 1.0
    fx_filter_type: int = 0
    fx_filter_freq: float = 0.5
    fx_filter_reso: float = 0.0


@dataclass
class SerumPatch:
    """Normalized intermediate representation of a Serum 1 preset."""

    preset_name: str = "Untitled"
    author: str = ""
    comments: str = ""
    preset_style: str = ""
    macro_names: list[str] = field(
        default_factory=lambda: ["MACRO 1", "MACRO 2", "MACRO 3", "MACRO 4"]
    )
    macro_values: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0, 0.0])

    # Global / Voicing
    master_vol: float = 0.7
    master_tune: float = 0.5
    mono: bool = False
    legato: bool = False
    portamento_time: float = 0.0
    portamento_curve: float = 0.5
    bend_up: int = 2
    bend_down: int = -2

    # Sound generators
    osc_a: OscillatorState = field(default_factory=OscillatorState)
    osc_b: OscillatorState = field(default_factory=lambda: OscillatorState(enabled=False))
    sub: SubOscState = field(default_factory=SubOscState)
    noise: NoiseOscState = field(default_factory=NoiseOscState)

    # Modulators
    env_1: EnvelopeState = field(default_factory=EnvelopeState)
    env_2: EnvelopeState = field(default_factory=EnvelopeState)
    env_3: EnvelopeState = field(default_factory=EnvelopeState)
    lfos: list[LfoState] = field(default_factory=lambda: [LfoState() for _ in range(4)])

    # Filter & Matrix & FX
    filter: FilterState = field(default_factory=FilterState)
    modulations: list[ModulationSlot] = field(default_factory=list)
    fx: FxRackState = field(default_factory=FxRackState)

    # Raw diagnostics
    raw_params: dict[int, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
