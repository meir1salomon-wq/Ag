"""Make the Windows bootstrap ZIP from tracked files at HEAD, excluding local data."""

from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ["HP-START.bat", "README-HP.txt", "hp", "sochen", "businesses/studio-liba/business.yaml",
           "examples/headphones/business.yaml", "examples/voice-demo/business.yaml"]


def build(output: Path):
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "archive", "--format=zip", "-9", "--prefix=Sochen-HP/", "-o", str(output.resolve()),
                    "HEAD", "--", *INCLUDE], cwd=ROOT, check=True)
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
        batch = z.read("Sochen-HP/HP-START.bat")
        assert b"\r\n" in batch and batch.isascii()
        assert all(not name.endswith((".pyc", ".onnx", ".bin", ".sqlite", ".wav")) for name in z.namelist())
        print(f"{output} ({output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist/Sochen-HP-Lite.zip")
