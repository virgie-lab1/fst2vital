"""FL Studio .fst preset container parser and Serum plugin state extractor."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path


class FstParseError(Exception):
    """Raised when an .fst file is malformed or cannot be parsed."""


class NotSerumPresetError(FstParseError):
    """Raised when an .fst file does not wrap an Xfer Serum 1 plugin state."""


# Standard FL Studio FLP / FST event IDs
EVENT_WRAPPER_NAME = 201  # 0xC9 - e.g. "Fruity Wrapper" or native plugin name
EVENT_PLUGIN_NAME = 203   # 0xCB - e.g. "Serum", "Serum_x64"
EVENT_PLUGIN_DATA = 213   # 0xD5 - Plugin state / Fruity Wrapper container

# Fruity Wrapper TLV tags inside EVENT_PLUGIN_DATA
TAG_VST_FOURCC = 51       # 0x33
TAG_VST3_CLASS_ID = 52    # 0x34
TAG_VST_CHUNK = 53        # 0x35 - Raw VST2 FXP/FXB or VST3 state chunk
TAG_PLUGIN_NAME = 54      # 0x36
TAG_PLUGIN_PATH = 55      # 0x37
TAG_PLUGIN_VENDOR = 56    # 0x38

SERUM_PLUGIN_NAMES = {"serum", "serum_x64", "serum_x86", "xfer serum"}
SERUM_FOURCCS = {b"XfsX", b"Xser", b"XstX", b"sfsX"}


@dataclass
class FstEvent:
    """A single decoded FL Studio FLdt event."""

    event_id: int
    kind: str  # "byte", "word", "dword", "data"
    value: int | bytes


@dataclass
class FstPluginInfo:
    """Extracted plugin metadata and raw VST/VST3 state chunk from an .fst file."""

    fl_version: str = ""
    wrapper_name: str = ""
    plugin_name: str = ""
    vendor: str = ""
    fourcc: bytes = b""
    raw_chunk: bytes = b""
    fxp_program_name: str = ""
    events: list[FstEvent] = field(default_factory=list)


def _read_varint(data: bytes, pos: int) -> tuple[int, int]:
    """Decode an FLP variable-length integer (7 bits per byte, MSB=1 continues)."""
    length = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise FstParseError("Unexpected EOF while reading variable-length event size.")
        byte = data[pos]
        pos += 1
        length |= (byte & 0x7F) << shift
        if (byte & 0x80) == 0:
            return length, pos
        shift += 7
        if shift > 35:
            raise FstParseError("Malformed variable-length integer in FLdt stream.")


def _decode_fl_string(raw: bytes) -> str:
    """Decode an FL Studio UTF-16-LE or UTF-8/ASCII null-terminated string."""
    if not raw:
        return ""
    if len(raw) >= 2 and len(raw) % 2 == 0 and raw[1:2] == b"\x00":
        return raw.decode("utf-16-le", errors="ignore").rstrip("\x00")
    return raw.decode("utf-8", errors="ignore").rstrip("\x00")


def parse_fst_events(data: bytes) -> list[FstEvent]:
    """Parse FLhd header and FLdt event stream from raw .fst bytes."""
    if len(data) < 22:
        raise FstParseError(f"File too short ({len(data)} bytes) to be a valid .fst preset.")

    magic = data[:4]
    if magic != b"FLhd":
        raise FstParseError(f"Invalid .fst header magic: {magic!r} (expected b'FLhd').")

    header_len = struct.unpack_from("<I", data, 4)[0]
    pos = 8 + header_len
    if pos + 8 > len(data):
        raise FstParseError("Invalid FLhd header length; FLdt chunk missing.")

    dt_magic, data_len = struct.unpack_from("<4sI", data, pos)
    if dt_magic != b"FLdt":
        raise FstParseError(f"Expected b'FLdt' chunk at offset {pos}, got {dt_magic!r}.")

    pos += 8
    end = min(pos + data_len, len(data))
    events: list[FstEvent] = []

    while pos < end:
        eid = data[pos]
        pos += 1
        if eid < 64:
            if pos + 1 > end:
                raise FstParseError(f"Truncated byte event {eid} at offset {pos}.")
            events.append(FstEvent(eid, "byte", data[pos]))
            pos += 1
        elif eid < 128:
            if pos + 2 > end:
                raise FstParseError(f"Truncated word event {eid} at offset {pos}.")
            val = struct.unpack_from("<H", data, pos)[0]
            events.append(FstEvent(eid, "word", val))
            pos += 2
        elif eid < 192:
            if pos + 4 > end:
                raise FstParseError(f"Truncated dword event {eid} at offset {pos}.")
            val = struct.unpack_from("<I", data, pos)[0]
            events.append(FstEvent(eid, "dword", val))
            pos += 4
        else:
            length, pos = _read_varint(data, pos)
            if pos + length > end:
                raise FstParseError(
                    f"Truncated data event {eid} (expected {length} bytes at {pos}, remaining {end - pos})."
                )
            events.append(FstEvent(eid, "data", data[pos : pos + length]))
            pos += length

    return events


def parse_fruity_wrapper_tags(chunk: bytes) -> dict[int, bytes]:
    """Parse Fruity Wrapper's 12-byte TLV records (tag, length, flags) from EVENT_PLUGIN_DATA."""
    if len(chunk) < 4:
        return {}
    pos = 4  # Skip 4-byte wrapper version/header
    tags: dict[int, bytes] = {}
    while pos + 12 <= len(chunk):
        tag, length, _flags = struct.unpack_from("<III", chunk, pos)
        pos += 12
        if length > len(chunk) - pos:
            break
        tags[tag] = chunk[pos : pos + length]
        pos += length
    return tags


def unwrap_vst_fxp(chunk: bytes) -> tuple[bytes, str, bytes]:
    """Unwrap a Steinberg VST2 FXP (`CcnK` / `FPCh`) container if present.

    Returns (payload_bytes, program_name, fx_id).
    """
    if len(chunk) >= 60 and chunk[:4] == b"CcnK":
        _magic, _byte_size, fx_magic, _version, fx_id, _fx_ver, _num_prog = struct.unpack_from(
            ">4sI4sI4sII", chunk, 0
        )
        prg_name = chunk[28:56].split(b"\x00", 1)[0].decode("latin1", errors="ignore")
        if fx_magic == b"FPCh":
            chunk_size = struct.unpack_from(">I", chunk, 56)[0]
            end = min(60 + chunk_size, len(chunk))
            return chunk[60:end], prg_name, fx_id
        return chunk[56:], prg_name, fx_id
    return chunk, "", b""


def extract_serum_chunk(source: Path | bytes) -> FstPluginInfo:
    """Parse an FL Studio .fst file (or raw bytes) and extract the Serum 1 state chunk.

    Raises:
        FstParseError: If the .fst container is invalid.
        NotSerumPresetError: If the preset is not a Serum 1 preset or lacks plugin state data.
    """
    data = Path(source).read_bytes() if isinstance(source, (str, Path)) else source
    events = parse_fst_events(data)

    info = FstPluginInfo(events=events)
    plugin_data_chunks: list[bytes] = []

    for ev in events:
        if ev.event_id == 199 and isinstance(ev.value, bytes):
            info.fl_version = _decode_fl_string(ev.value)
        elif ev.event_id == EVENT_WRAPPER_NAME and isinstance(ev.value, bytes):
            info.wrapper_name = _decode_fl_string(ev.value)
        elif ev.event_id == EVENT_PLUGIN_NAME and isinstance(ev.value, bytes):
            info.plugin_name = _decode_fl_string(ev.value)
        elif ev.event_id == EVENT_PLUGIN_DATA and isinstance(ev.value, bytes):
            plugin_data_chunks.append(ev.value)

    if not plugin_data_chunks:
        raise NotSerumPresetError(
            f"No plugin state chunk (event 213) found in .fst (wrapper={info.wrapper_name!r})."
        )

    # Inspect plugin data chunks (a preset may contain a mixer chain or single generator)
    for raw_data in plugin_data_chunks:
        tags = parse_fruity_wrapper_tags(raw_data)
        if not tags:
            continue

        tag_name = tags.get(TAG_PLUGIN_NAME, b"").decode("utf-8", errors="ignore").rstrip("\x00")
        tag_vendor = tags.get(TAG_PLUGIN_VENDOR, b"").decode("utf-8", errors="ignore").rstrip("\x00")
        tag_fourcc = tags.get(TAG_VST_FOURCC, b"")
        vst_chunk = tags.get(TAG_VST_CHUNK, b"")

        candidate_name = (tag_name or info.plugin_name).strip()
        is_serum_2 = "serum 2" in candidate_name.lower() or "serum2" in candidate_name.lower()
        if is_serum_2:
            raise NotSerumPresetError(
                f"Detected Serum 2 preset ({candidate_name!r}); fst2vital only supports Serum 1."
            )

        name_matches = candidate_name.lower() in SERUM_PLUGIN_NAMES or candidate_name.lower().startswith("serum")
        fourcc_matches = tag_fourcc in SERUM_FOURCCS

        if name_matches or fourcc_matches:
            payload, prg_name, fxp_id = unwrap_vst_fxp(vst_chunk)
            if not payload:
                raise NotSerumPresetError(
                    f"Found Serum wrapper ({candidate_name!r}), but no VST state chunk (tag 0x35) was saved."
                )
            info.plugin_name = candidate_name or "Serum"
            info.vendor = tag_vendor or "Xfer Records"
            info.fourcc = tag_fourcc or fxp_id
            info.fxp_program_name = prg_name
            info.raw_chunk = payload
            return info

    found_desc = info.plugin_name or info.wrapper_name or "Unknown"
    raise NotSerumPresetError(
        f"Preset does not belong to Xfer Serum 1 (detected plugin/wrapper: {found_desc!r})."
    )
