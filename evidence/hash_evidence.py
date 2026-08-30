from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "kaleidoscope" / "evidence"
MANIFEST = Path(__file__).resolve().parent / "SHA256SUMS.txt"


def main() -> None:
    lines = []
    for path in sorted(SOURCE.rglob("*")):
        if not path.is_file() or any(part.endswith("_disk_raw") for part in path.parts):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.relative_to(ROOT).as_posix()}")
    MANIFEST.write_text("\n".join(lines) + "\n", encoding="ascii")
    print(f"hashed={len(lines)} manifest={MANIFEST.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
