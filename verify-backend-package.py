"""Extract the handover ZIP outside the project and run its portable tests."""

from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
from zipfile import ZipFile


root = Path(__file__).resolve().parent
archive_path = root / "Token-System-Backend-Handover.zip"
python = root / "backend" / ".venv" / "Scripts" / "python.exe"
if not python.is_file():
    python = Path(sys.executable)

with tempfile.TemporaryDirectory(prefix="token-backend-handover-") as temporary:
    extracted = Path(temporary).resolve()
    temp_root = Path(tempfile.gettempdir()).resolve()
    if not extracted.is_relative_to(temp_root):
        raise SystemExit("Refusing to extract outside the temporary directory")
    with ZipFile(archive_path) as archive:
        if any(PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts for name in archive.namelist()):
            raise SystemExit("Unsafe archive member")
        archive.extractall(extracted)
    print(f"Testing extracted package in {extracted}", flush=True)
    result = subprocess.run([str(python), "-m", "pytest", "-q"], cwd=extracted)
    raise SystemExit(result.returncode)

