"""Synthetic binary .fst and Serum 1 chunk fixtures for pytest."""

from __future__ import annotations

import math
import struct
import zlib

import pytest

from fst2vital.serum_params import (
    AUTHOR_OFFSET,
    COMMENTS_OFFSET,
    MACRO_NAMES_OFFSET,
    MACRO_NAME_STRIDE,
    MOD_MATRIX_OFFSET,
    NOISE_NAME_OFFSET,
    OSC_A_WT_NAME_OFFSET,
    OSC_B_WT_NAME_OFFSET,
    PARAM_COUNT,
    PARAM_TABLE_OFFSET,
    PRESET_NAME_OFFSET,
    STANDARD_CHUNK_SIZE,
)


def _encode_varint(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


def build_serum_decompressed_chunk(
    *,
    preset_name: str = "Test Lead",
    author: str = "Test Author",
    comments: str = "Synthetic Serum 1 patch",
    macros: tuple[str, str, str, str] = ("CUTOFF", "RESO", "DRIVE", "WIDTH"),
    osc_a_wt: str = "Analog/Basic_Shapes.wav",
    osc_b_wt: str = "Digital/Saw_Sync.wav",
    noise_sample: str = "Organics/AC hum1.wav",
    param_overrides: dict[int, float] | None = None,
    include_custom_wavetable: bool = False,
) -> bytes:
    """Construct a synthetic decompressed Serum 1 binary chunk."""
    buf = bytearray(STANDARD_CHUNK_SIZE)

    # Default parameter values
    params = [0.0] * PARAM_COUNT
    params[0] = 0.8   # MasterVol
    params[1] = 0.75  # A Vol
    params[2] = 0.5   # A Pan
    params[3] = 0.5   # A Octave (0)
    params[4] = 0.5   # A Semi (0)
    params[5] = 0.5   # A Fine (0)
    params[6] = 0.2   # A Unison (~4 voices)
    params[7] = 0.4   # A UniDet
    params[8] = 0.8   # A UniBlend
    params[11] = 0.5  # A WTPos
    params[14] = 0.6  # B Vol
    params[15] = 0.25 # B Pan (-0.5)
    params[16] = 0.375  # B Octave (-1)
    params[17] = 0.5  # B Semi (0)
    params[18] = 0.5  # B Fine (0)
    params[27] = 0.2  # Noise Level
    params[32] = 0.5  # Sub Osc Level
    params[34] = 0.1  # Env1 Atk
    params[36] = 0.4  # Env1 Dec
    params[37] = 0.8  # Env1 Sus
    params[38] = 0.3  # Env1 Rel
    params[44] = 0.65 # Fil Cutoff
    params[45] = 0.35 # Fil Reso
    params[46] = 0.25 # Fil Driv
    params[48] = 1.0  # Fil Mix
    params[60] = 0.3  # LFO1 Rate
    params[95] = 0.5  # Dist_Wet
    params[96] = 0.6  # Dist_Drv
    params[153] = 1.0 # Dist Enable
    params[159] = 1.0 # Rev Enable
    params[211] = 1.0 # Osc A On
    params[212] = 1.0 # Osc B On
    params[214] = 1.0 # Osc S On
    params[215] = 1.0 # Filter On

    if param_overrides:
        for idx, val in param_overrides.items():
            params[idx] = val

    for idx, val in enumerate(params):
        struct.pack_into("<f", buf, PARAM_TABLE_OFFSET + idx * 4, val)

    # Modulation slot 0: LFO 1 (src=4) -> dest=10, amount=+0.45, bipolar=True
    struct.pack_into("<f", buf, MOD_MATRIX_OFFSET, 0.45)
    struct.pack_into("<i", buf, MOD_MATRIX_OFFSET + 20, 4)
    struct.pack_into("<I", buf, MOD_MATRIX_OFFSET + 24, 10)
    buf[MOD_MATRIX_OFFSET + 33] = 0x80

    def write_str(offset: int, text: str) -> None:
        encoded = text.encode("utf-8") + b"\x00"
        buf[offset : offset + len(encoded)] = encoded

    write_str(OSC_A_WT_NAME_OFFSET, osc_a_wt)
    write_str(OSC_B_WT_NAME_OFFSET, osc_b_wt)
    write_str(NOISE_NAME_OFFSET, noise_sample)
    write_str(PRESET_NAME_OFFSET, preset_name)
    write_str(AUTHOR_OFFSET, author)
    write_str(COMMENTS_OFFSET, comments)
    for i, m in enumerate(macros):
        write_str(MACRO_NAMES_OFFSET + i * MACRO_NAME_STRIDE, m)

    if include_custom_wavetable:
        # Append 2 custom 2048-sample sine/triangle frames
        frame1 = [math.sin(2.0 * math.pi * i / 2048) for i in range(2048)]
        frame2 = [1.0 - 2.0 * (i / 2048) for i in range(2048)]
        buf.extend(struct.pack("<2048f", *frame1))
        buf.extend(struct.pack("<2048f", *frame2))

    return bytes(buf)


def wrap_fxp(payload: bytes, program_name: str = "Test Lead", fx_id: bytes = b"XfsX") -> bytes:
    """Wrap a payload in a Steinberg VST2 FXP (CcnK/FPCh) header."""
    compressed = zlib.compress(payload)
    prg_bytes = program_name.encode("latin1")[:28].ljust(28, b"\x00")
    total_size = 52 + len(compressed)
    header = struct.pack(">4sI4sI4sII", b"CcnK", total_size, b"FPCh", 1, fx_id, 1, 1)
    return header + prg_bytes + struct.pack(">I", len(compressed)) + compressed


def build_fruity_wrapper_chunk(
    plugin_name: str = "Serum",
    vendor: str = "Xfer Records",
    fourcc: bytes = b"XfsX",
    vst_chunk: bytes = b"",
) -> bytes:
    """Build an FL Studio EVENT_PLUGIN_DATA (0xd5) Fruity Wrapper TLV blob."""
    out = bytearray(struct.pack("<I", 8))  # wrapper version header
    for tag, val in (
        (51, fourcc),
        (54, plugin_name.encode("utf-8")),
        (56, vendor.encode("utf-8")),
        (53, vst_chunk),
    ):
        out.extend(struct.pack("<III", tag, len(val), 0))
        out.extend(val)
    return bytes(out)


def build_fst_bytes(
    *,
    wrapper_name: str = "Fruity Wrapper",
    plugin_name: str = "Serum",
    plugin_data: bytes | None = None,
) -> bytes:
    """Build a complete synthetic FL Studio .fst binary file."""
    events = bytearray()

    def add_text_event(eid: int, text: str) -> None:
        raw = (text + "\x00").encode("utf-16-le")
        events.append(eid)
        events.extend(_encode_varint(len(raw)))
        events.extend(raw)

    add_text_event(199, "21.2.3.4004")
    add_text_event(201, wrapper_name)
    add_text_event(203, plugin_name)

    if plugin_data is not None:
        events.append(213)
        events.extend(_encode_varint(len(plugin_data)))
        events.extend(plugin_data)

    flhd = struct.pack("<4sIHHH", b"FLhd", 6, 48, 2, 96)
    fldt = struct.pack("<4sI", b"FLdt", len(events)) + bytes(events)
    return flhd + fldt


@pytest.fixture
def synthetic_serum_chunk() -> bytes:
    """Compressed FXP payload for a synthetic Serum 1 patch."""
    raw = build_serum_decompressed_chunk()
    return zlib.compress(raw)


@pytest.fixture
def synthetic_serum_fst_bytes() -> bytes:
    """Complete .fst file bytes wrapping a synthetic Serum 1 preset."""
    decomp = build_serum_decompressed_chunk(include_custom_wavetable=True)
    fxp = wrap_fxp(decomp, program_name="Test Lead")
    wrapper = build_fruity_wrapper_chunk(plugin_name="Serum", vst_chunk=fxp)
    return build_fst_bytes(plugin_name="Serum", plugin_data=wrapper)
