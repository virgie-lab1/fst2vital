"""Unit tests for Serum 1 chunk decompression and IR decoding."""

import zlib

import pytest

from fst2vital.serum_decoder import (
    SerumDecodeError,
    decode_serum_chunk,
    diff_chunks,
    dump_chunk_report,
)
from tests.conftest import build_serum_decompressed_chunk


def test_decode_serum_chunk_parameters(synthetic_serum_chunk: bytes) -> None:
    patch = decode_serum_chunk(synthetic_serum_chunk)
    assert patch.preset_name == "Test Lead"
    assert patch.author == "Test Author"
    assert patch.comments == "Synthetic Serum 1 patch"
    assert patch.macro_names == ["CUTOFF", "RESO", "DRIVE", "WIDTH"]

    assert patch.master_vol == pytest.approx(0.8, abs=1e-4)
    assert patch.osc_a.enabled is True
    assert patch.osc_a.level == pytest.approx(0.75, abs=1e-4)
    assert patch.osc_a.unison_voices == 4
    assert patch.osc_a.wavetable_name == "Analog/Basic_Shapes.wav"

    assert patch.osc_b.enabled is True
    assert patch.osc_b.octave == -1
    assert patch.osc_b.pan == pytest.approx(0.25, abs=1e-4)

    assert patch.filter.enabled is True
    assert patch.filter.cutoff == pytest.approx(0.65, abs=1e-4)
    assert patch.fx.dist_enabled is True
    assert patch.fx.reverb_enabled is True

    assert len(patch.modulations) == 1
    assert patch.modulations[0].source == 4
    assert patch.modulations[0].amount == pytest.approx(0.45, abs=1e-4)
    assert patch.modulations[0].bipolar is True


def test_decode_embedded_custom_wavetable() -> None:
    decomp = build_serum_decompressed_chunk(include_custom_wavetable=True)
    patch = decode_serum_chunk(zlib.compress(decomp))
    assert len(patch.osc_a.custom_frames) == 2
    assert len(patch.osc_a.custom_frames[0]) == 2048


def test_decode_rejects_short_chunk() -> None:
    with pytest.raises(SerumDecodeError):
        decode_serum_chunk(zlib.compress(b"too short"))


def test_dump_chunk_and_diff_helpers() -> None:
    c1 = zlib.compress(build_serum_decompressed_chunk(param_overrides={44: 0.25}))
    c2 = zlib.compress(build_serum_decompressed_chunk(param_overrides={44: 0.75}))

    report = dump_chunk_report(c1, limit=50)
    assert "Fil Cutoff" in report
    assert "MasterVol" in report

    diffs = diff_chunks(c1, c2)
    labels = [label for _, label, _, _ in diffs]
    assert "Fil Cutoff" in labels
