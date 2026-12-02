import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


before = json.loads((ROOT / "PROTECTED_BEFORE.json").read_text(encoding="utf-8"))
changed = []
missing = []
for path_text, expected in before.items():
    path = Path(path_text)
    if not path.exists():
        missing.append(path_text)
    elif sha256(path) != expected:
        changed.append(path_text)

json.loads((ROOT / "benchmark_v2" / "freeze_manifest.json").read_text(encoding="utf-8"))
pdf_bad = []

desktop = Path(r"<desktop>")
pdfs = {
    "Land Cruiser Manual.pdf": "91f703426883e5ee913add8fbfbd94e3899ceaa79e58181a24277a5425f04f7d",
    "BMW Manual.pdf": "09c4409a5c34df67b84534ca4a86e14e366d86f0e6356212653cf3cfa900066a",
    "Ford Bronco Manual.pdf": "cfc12308dad8451a4c7c240cd778b9e3bf872cf3e1c63e6297ebe7db50ec9b47",
    "Mustang Manual.pdf": "75466d0054e0385f907082c2099ad9ae54bea578c91e3e98a40e5adc5915dbcd",
    "Porshe Manual.pdf": "17eede25b9d0e5a3ca739a374d950da0a677db14d1eb493a2a3e193516967076",
}
for name, expected in pdfs.items():
    if sha256(desktop / name) != expected:
        pdf_bad.append(name)

result = {
    "protected_files": len(before),
    "changed": changed,
    "missing": missing,
    "pdf_bad": pdf_bad,
}
(ROOT / "INTEGRITY_AFTER.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(result)
if changed or missing or pdf_bad:
    raise SystemExit(1)
