# fst2vital

Convert FL Studio `.fst` preset files containing **Xfer Serum 1** plugin states into loadable **Vital** `.vital` JSON presets.

- Zero third-party runtime dependencies (uses only Python 3.11+ standard library: `struct`, `zlib`, `json`, `base64`, `argparse`, `pathlib`).
- Supports both single-file conversion and batch directory conversion.
- Includes `--dump-chunk` and chunk diffing helpers to inspect and calibrate Serum 1 binary offsets.

---

## Installation

```bash
git clone https://github.com/virgie-lab1/fst2vital.git
cd fst2vital
pip install -e .
```

For development and running tests:

```bash
pip install -e ".[dev]"
pytest
```

---

## Usage

### Single-file conversion

```bash
fst2vital path/to/preset.fst -o path/to/output.vital --report
```

### Batch directory conversion

```bash
fst2vital ./serum_fsts/ --out-dir ./vital_presets/
```

### Inspecting / calibrating raw Serum chunks

Use `--dump-chunk` to inspect decompressed Serum 1 parameter offsets, `float32` values, and `int32` candidates:

```bash
fst2vital path/to/preset.fst --dump-chunk
```

You can also use `fst2vital.serum_decoder.diff_chunks(chunk_a, chunk_b)` in Python to compare an Init `.fst` against a modified `.fst` and pinpoint exact byte offsets for additional parameters.

---

## Parameter Mapping Coverage

| Serum 1 Section | Vital Target | Status | Notes |
| --- | --- | --- | --- |
| Master Vol, Bend, Portamento | `volume`, `pitch_bend_range`, `portamento_time` | 1:1 | Normalized to Vital units |
| Osc A & B (On, Level, Pan, Oct/Semi/Fine, Unison, Detune, Blend, WT Pos, Phase) | `osc_1_*`, `osc_2_*` | 1:1 | Custom embedded frames resampled to 2048-sample base64 PCM; factory tables fall back to Sine/Tri/Saw/Square |
| Sub Osc | `osc_3_*` | 1:1 | Maps shape, octave, level, pan |
| Noise Osc | `sample_*` | Approx | Maps on/off, level, pitch; external noise `.wav` samples fall back to Vital noise |
| Envelopes 1–3 | `env_1_*` – `env_3_*` | 1:1 | Attack, Hold, Decay, Sustain, Release + curve slopes |
| LFOs 1–4 | `lfo_1_*` – `lfo_4_*` + `lfos` | Approx | Rate, sync, smooth, rise, delay, breakpoint shapes |
| Main Filter | `filter_1_*` | Approx | Cutoff mapped to MIDI note scale (8–136), Reso, Drive, Mix, routing |
| Mod Matrix (16 slots) | `modulations` + `modulation_1..64_*` | Approx | Maps source, amount, bipolar flag |
| FX Rack (Distortion, Comp, EQ, Chorus, Flanger, Phaser, Delay, Reverb, FX Filter) | Vital FX modules | 1:1 / Approx | Hyper/Dimension skipped (no direct 1:1 Vital module) |

---

## License

MIT License — see [LICENSE](LICENSE).
