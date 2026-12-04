"""Unit tests for FL Studio .fst container parsing."""

import pytest

from fst2vital.fst_parser import (
    FstParseError,
    NotSerumPresetError,
    extract_serum_chunk,
    parse_fst_events,
)
from tests.conftest import build_fruity_wrapper_chunk, build_fst_bytes


def test_parse_fst_events_valid(synthetic_serum_fst_bytes: bytes) -> None:
    events = parse_fst_events(synthetic_serum_fst_bytes)
    eids = [ev.event_id for ev in events]
    assert 199 in eids
    assert 201 in eids
    assert 203 in eids
    assert 213 in eids


def test_extract_serum_chunk_success(synthetic_serum_fst_bytes: bytes) -> None:
    info = extract_serum_chunk(synthetic_serum_fst_bytes)
    assert info.plugin_name == "Serum"
    assert info.vendor == "Xfer Records"
    assert info.fxp_program_name == "Test Lead"
    assert len(info.raw_chunk) > 0


def test_rejects_invalid_header() -> None:
    with pytest.raises(FstParseError, match="FLhd"):
        parse_fst_events(b"NOT_AN_FST_FILE_1234567890")


def test_rejects_non_serum_plugin() -> None:
    wrapper = build_fruity_wrapper_chunk(
        plugin_name="OTT",
        vendor="Xfer Records",
        fourcc=b"TTfX",
        vst_chunk=b"1234",
    )
    fst_bytes = build_fst_bytes(plugin_name="OTT_x64", plugin_data=wrapper)
    with pytest.raises(NotSerumPresetError, match="does not belong to Xfer Serum 1"):
        extract_serum_chunk(fst_bytes)


def test_rejects_serum2_preset() -> None:
    wrapper = build_fruity_wrapper_chunk(
        plugin_name="Serum 2",
        vendor="Xfer Records",
        fourcc=b"Xsr2",
        vst_chunk=b"XferJson\x00",
    )
    fst_bytes = build_fst_bytes(plugin_name="Serum 2", plugin_data=wrapper)
    with pytest.raises(NotSerumPresetError, match="Serum 2"):
        extract_serum_chunk(fst_bytes)
