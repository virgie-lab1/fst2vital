"""Command-line interface for fst2vital."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .fst_parser import FstParseError, extract_serum_chunk
from .serum_decoder import SerumDecodeError, decode_serum_chunk, dump_chunk_report
from .vital_writer import write_vital_file


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="fst2vital",
        description="Convert FL Studio .fst Xfer Serum 1 presets into Vital .vital JSON presets.",
    )
    parser.add_argument(
        "input",
        type=Path,
        help="Path to an .fst preset file or a directory of .fst files (batch mode).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output .vital file path (single-file mode).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory for batch conversion mode.",
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="Print a detailed parameter mapping & warning report.",
    )
    parser.add_argument(
        "--dump-chunk",
        action="store_true",
        help="Dump raw decompressed Serum chunk offsets and float32/int32 candidates.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def convert_single_file(
    fst_path: Path,
    out_path: Path,
    *,
    show_report: bool = False,
    dump_chunk: bool = False,
) -> bool:
    """Convert a single .fst file to .vital. Returns True on success."""
    try:
        info = extract_serum_chunk(fst_path)
        if dump_chunk:
            print(dump_chunk_report(info.raw_chunk))
        patch = decode_serum_chunk(
            info.raw_chunk,
            fallback_name=info.fxp_program_name or fst_path.stem,
        )
        report = write_vital_file(patch, out_path)
        print(f"Converted: {fst_path} -> {out_path}")
        if show_report:
            print(report.format_text())
        return True
    except (FstParseError, SerumDecodeError, OSError) as exc:
        print(f"Error converting {fst_path}: {exc}", file=sys.stderr)
        return False


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path: Path = args.input
    if not input_path.exists():
        print(f"Error: Input path does not exist: {input_path}", file=sys.stderr)
        return 1

    if input_path.is_dir():
        out_dir = args.out_dir or (input_path / "vital_presets")
        fst_files = sorted(input_path.rglob("*.fst"))
        if not fst_files:
            print(f"No .fst files found in {input_path}", file=sys.stderr)
            return 1

        success_count = 0
        for fst_file in fst_files:
            rel = fst_file.relative_to(input_path)
            target = (out_dir / rel).with_suffix(".vital")
            if convert_single_file(
                fst_file,
                target,
                show_report=args.report,
                dump_chunk=args.dump_chunk,
            ):
                success_count += 1

        print(f"Batch complete: {success_count}/{len(fst_files)} presets converted.")
        return 0 if success_count > 0 else 1

    out_path = args.output or input_path.with_suffix(".vital")
    ok = convert_single_file(
        input_path,
        out_path,
        show_report=args.report,
        dump_chunk=args.dump_chunk,
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
