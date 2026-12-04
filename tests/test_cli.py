"""CLI integration tests for fst2vital (single file, batch mode, --dump-chunk, --report)."""

import json
from pathlib import Path

from fst2vital.cli import main


def test_cli_single_file(tmp_path: Path, synthetic_serum_fst_bytes: bytes, capsys) -> None:
    fst_path = tmp_path / "lead.fst"
    out_path = tmp_path / "lead.vital"
    fst_path.write_bytes(synthetic_serum_fst_bytes)

    rc = main([str(fst_path), "-o", str(out_path), "--report", "--dump-chunk"])
    assert rc == 0
    assert out_path.exists()

    captured = capsys.readouterr()
    assert "Conversion Report" in captured.out
    assert "Decompressed Serum Chunk" in captured.out

    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["preset_name"] == "Test Lead"


def test_cli_batch_mode(tmp_path: Path, synthetic_serum_fst_bytes: bytes) -> None:
    in_dir = tmp_path / "in_fsts"
    out_dir = tmp_path / "out_vitals"
    in_dir.mkdir()
    (in_dir / "a.fst").write_bytes(synthetic_serum_fst_bytes)
    (in_dir / "b.fst").write_bytes(synthetic_serum_fst_bytes)

    rc = main([str(in_dir), "--out-dir", str(out_dir)])
    assert rc == 0
    assert (out_dir / "a.vital").exists()
    assert (out_dir / "b.vital").exists()


def test_cli_missing_input(tmp_path: Path) -> None:
    rc = main([str(tmp_path / "missing.fst")])
    assert rc == 1
