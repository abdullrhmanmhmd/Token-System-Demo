"""Build the self-contained backend handover ZIP without demo frontend/runtime data."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


root = Path(__file__).resolve().parent
backend = root / "backend"
output = root / "Token-System-Backend-Handover.zip"
backend_files = [
    backend / ".env.example",
    backend / "Dockerfile",
    backend / "README.md",
    backend / "requirements.txt",
    backend / "requirements-dev.txt",
    backend / "requirements-live.txt",
    backend / "openapi.json",
    *sorted((backend / "app").glob("*.py")),
    *sorted((backend / "tests").glob("*.py")),
]
documentation = [
    root / "API_DOCUMENTATION.md",
    root / "INTEGRATION_GUIDE.md",
    root / "BUSINESS_MODEL.md",
    root / "SECURITY_TEST_REPORT.md",
    root / "Token-System-Demo.postman_collection.json",
]
missing = [str(path) for path in backend_files + documentation if not path.is_file()]
if missing:
    raise SystemExit("Missing handover file(s): " + ", ".join(missing))

with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
    for path in backend_files:
        archive.write(path, path.relative_to(backend).as_posix())
    for path in documentation:
        archive.write(path, path.name)

with ZipFile(output) as archive:
    names = archive.namelist()
    if any(name.startswith("frontend/") or ".venv" in name or "/data/" in name for name in names):
        raise SystemExit("Unexpected runtime or frontend file in handover ZIP")
    print(f"Created {output} ({output.stat().st_size:,} bytes, {len(names)} files)")

