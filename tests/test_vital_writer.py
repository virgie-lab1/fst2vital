"""Unit tests for Vital .vital JSON preset generation and wavetable encoding."""

import base64
import json
import struct
from pathlib import Path

from fst2vital.fst_parser import extract_serum_chunk
from fst2vital.serum_decoder import decode_serum_chunk
from fst2vital.vital_writer import (
    VITAL_WAVEFORM_SIZE,
    encode_wave_data,
    serum_to_vital_dict,
    write_vital_file,
)


def test_serum_to_vital_schema(synthetic_serum_fst_bytes: bytes) -> None:
    info = extract_serum_chunk(synthetic_serum_fst_bytes)
    patch = decode_serum_chunk(info.raw_chunk)
    vital_doc, report = serum_to_vital_dict(patch)

    for key in ("author", "comments", "macro1", "macro2", "macro3", "macro4", "preset_name", "preset_style", "settings"):
        assert key in vital_doc

    assert vital_doc["preset_name"] == "Test Lead"
    assert vital_doc["macro1"] == "CUTOFF"

    settings = vital_doc["settings"]
    assert settings["osc_1_on"] == 1.0
    assert settings["osc_2_transpose"] == -12.0
    assert settings["filter_1_on"] == 1.0
    assert settings["distortion_on"] == 1.0
    assert settings["reverb_on"] == 1.0
    assert len(settings["lfos"]) == 8
    assert len(settings["wavetables"]) == 3
    assert len(settings["modulations"]) == 1
    assert len(report.mapped_exact) > 0


def test_wavetable_base64_pcm_encoding() -> None:
    samples = [0.5 if i < 1024 else -0.5 for i in range(2048)]
    encoded = encode_wave_data(samples)
    raw = base64.b64decode(encoded)
    assert len(raw) == VITAL_WAVEFORM_SIZE * 4
    unpacked = struct.unpack(f"<{VITAL_WAVEFORM_SIZE}f", raw)
    assert abs(unpacked[0] - 0.5) < 1e-5
    assert abs(unpacked[1500] - (-0.5)) < 1e-5


def test_write_vital_file_roundtrip(tmp_path: Path, synthetic_serum_fst_bytes: bytes) -> None:
    info = extract_serum_chunk(synthetic_serum_fst_bytes)
    patch = decode_serum_chunk(info.raw_chunk)
    out_file = tmp_path / "test_out.vital"
    write_vital_file(patch, out_file)

    assert out_file.exists()
    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert loaded["preset_name"] == "Test Lead"
    assert "settings" in loaded
