"""beat_build — arma la imagen de disco BEAT (NASM) e inyecta el programa.

El bootsector BEAT.asm (fijo) carga el motor (sectores 2-3 a 0x0100) y este
ejecuta el programa que vive en el sector 4 (offset 0x400) de la imagen de
1.44MB. Este modulo:
  1. Ensambla BEAT.asm con NASM (binario 16-bit, sig 0xAA55).
  2. Sobrescribe el sector 4 con los bytes del programa (hasta 512, NUL-pad).
  3. Devuelve la imagen lista para el emulador o QEMU (-fda).
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

SECTOR = 512
IMAGE_SIZE = 1474560
BOOT_ASM = Path(__file__).resolve().parents[2] / "beat" / "BEAT.asm"
PROG_OFFSET = 3 * SECTOR


def find_nasm() -> str:
    n = shutil.which("nasm")
    if n:
        return n
    raise RuntimeError("NASM no encontrado: instala NASM (https://nasm.us) "
                       "o ponlo en PATH")


def assemble_bootsector(tmp: Path) -> bytes:
    nasm = find_nasm()
    out = tmp / "BEAT_raw.img"
    r = subprocess.run(
        [nasm, "-f", "bin", str(BOOT_ASM), "-o", str(out)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"NASM fallo:\n{r.stderr}")
    img = out.read_bytes()
    if len(img) != IMAGE_SIZE:
        raise RuntimeError(f"Tamano inesperado: {len(img)} (esperado {IMAGE_SIZE})")
    if img[510] != 0x55 or img[511] != 0xAA:
        raise RuntimeError("Firma de bootsector 0xAA55 ausente")
    return img


def build_image(program: bytes, out_path: Path, keep_raw: bool = False) -> dict:
    """program: bytes del programa BEAT (hasta 511 bytes + NUL de fin)."""
    tmp = out_path.parent / (out_path.stem + "_raw")
    tmp.mkdir(parents=True, exist_ok=True)
    img = bytearray(assemble_bootsector(tmp))
    prog = bytearray(program[:SECTOR - 1])
    img[PROG_OFFSET:PROG_OFFSET + SECTOR] = bytes(prog).ljust(SECTOR, b"\0")
    out_path.write_bytes(bytes(img))
    sha = hashlib.sha256(bytes(img)).hexdigest()
    prog_sha = hashlib.sha256(bytes(prog)).hexdigest()
    if not keep_raw:
        for f in tmp.iterdir():
            f.unlink()
        tmp.rmdir()
    return {
        "image": str(out_path),
        "image_bytes": len(img),
        "image_sha256": sha,
        "program": bytes(prog).decode("ascii", errors="replace"),
        "program_len": len(prog),
        "program_sha256": prog_sha,
        "boot_sha256": hashlib.sha256(img[:SECTOR]).hexdigest(),
    }