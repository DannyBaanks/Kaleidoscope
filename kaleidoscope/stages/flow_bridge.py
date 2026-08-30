"""flow_bridge — puente entre FLOW (imagen vectorial) y BEAT (melodia).

El canal B de una imagen FLOW es el programa de la particula que fluye; esos
mismos bytes, leidos fila a fila, son el programa BEAT de la siguiente
iteracion del anillo. Curiosidad verificada en el diseño del ISA:
  - todos los opcodes BEAT (ASCII >= 0x2B) son NOP en FLOW (25..254),
  - todos los opcodes FLOW (1..24, control chars) son NOP en BEAT,

asi que los programas de un lado son legibles por el otro sin colisiones.
Las particulas FLOW solo se modifican el B con WRITE/COLOR (instr 5/23).

Este modulo:
  1. b_channel / program_from_image: B de un PNG -> programa BEAT (<=511+NUL).
  2. make_seed: compone la semilla del anillo (campo R/G + marcador 255 + B).
  3. run_flow: invoca flow.py como subproceso.
  4. apply_intention: gira los vectores R/G hacia la intencion oida.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image
import numpy as np

from intencion import intencion

PROG_MAX = 511  # byte 511 inclusive, el 512 (NUL) lo pone beat_build


def b_channel(png_path: str) -> np.ndarray:
    """Lee el canal B de un PNG FLOW como (H, W) uint8."""
    img = Image.open(png_path)
    if img.mode == "L":
        arr = np.array(img, dtype=np.uint8)
    elif img.mode in ("RGB", "RGBA"):
        arr = np.array(img.convert("RGB"))[:, :, 2]
    else:
        arr = np.array(img.convert("L"))
    return arr.astype(np.uint8)


def program_from_image(png_path: str) -> bytes:
    """B del PNG -> bytes del programa BEAT (fila-mayor, NUL-terminado)."""
    flat = b_channel(png_path).reshape(-1)
    prog = flat[:PROG_MAX]
    if 0 in prog:
        prog = prog[: int(np.argmax(prog == 0)) + 1]
    return bytes(prog)


def make_seed(rg_path: str, program: bytes, out_path: str,
              marker_xy: Tuple[int, int] = (0, 0)) -> str:
    """Compone la semilla: R/G del PNG original + B = [255] + programa.

    El marcador 255 spawnea las particulas en FLOW; el programa BEAT (NOP
    para FLOW) queda como camino de lectura; el NUL final las detiene.
    """
    img = Image.open(rg_path).convert("RGB")
    w, h = img.size
    px = img.load()
    pos, i = 0, 0
    for y in range(h):
        for x in range(w):
            if i >= PROG_MAX:
                break
            if y == marker_xy[1] and x >= marker_xy[0]:
                pass
            if pos == 0:
                b = 255
            else:
                b = program[pos - 1] if pos - 1 < len(program) else 0
            r, g, _ = px[x, y]
            px[x, y] = (r, g, b)
            pos += 1
            i += 1
        if i >= PROG_MAX:
            break
    img.save(out_path)
    return out_path


def run_flow(image: str, max_ticks: int, prefix: str, workdir: Path,
             flow_script: Optional[Path] = None) -> dict:
    """Invoca flow.py y devuelve las rutas de salida."""
    script = flow_script or Path(__file__).resolve().parents[2] / "flow" / "flow.py"
    r = subprocess.run(
        [sys.executable, str(script), image,
         "--max-ticks", str(max_ticks), "--output", prefix],
        capture_output=True, text=True, cwd=str(workdir),
    )
    if r.returncode != 0:
        raise RuntimeError(f"flow.py fallo:\n{r.stdout}\n{r.stderr}")
    pref = Path(workdir) / prefix
    return {
        "stdout": r.stdout.strip(),
        "out_b": str(pref) + "_b.png",
        "out_trace": str(pref) + "_trace.png",
        "out_csv": str(pref) + ".csv",
    }


def apply_intention(rg_path: str, direction: Tuple[float, float],
                    out_path: str, max_deg: float = 12.0) -> str:
    """Gira los vectores R/G hacia 'direction' (hasta max_deg por píxel)."""
    tx, ty = direction
    n = float(np.hypot(tx, ty))
    if n < 1e-9:
        shutil.copyfile(rg_path, out_path)  # reposo: campo sin cambios
        return out_path
    tx, ty = tx / n, ty / n
    img = Image.open(rg_path).convert("RGB")
    arr = np.array(img).astype(np.float32)
    r, g = arr[:, :, 0], arr[:, :, 1]
    vx = r / 127.5 - 1.0
    vy = g / 127.5 - 1.0
    mag = np.maximum(np.hypot(vx, vy), 0.05)
    nx, ny = vx / mag, vy / mag
    cross = nx * ty - ny * tx          # seno del angulo al objetivo
    dot = np.clip(nx * tx + ny * ty, -1.0, 1.0)
    ang = np.arccos(np.clip(dot, -1, 1)) * np.sign(cross)
    k = np.minimum(np.abs(ang), np.radians(max_deg)) * np.sign(ang)
    cos, sin = np.cos(k), np.sin(k)
    nx2 = nx * cos - ny * sin
    ny2 = nx * sin + ny * cos
    nr = np.clip((nx2 * mag + 1.0) * 127.5, 0, 255)
    ng = np.clip((ny2 * mag + 1.0) * 127.5, 0, 255)
    out = np.stack([nr, ng, arr[:, :, 2].copy()], axis=-1).astype(np.uint8)
    Image.fromarray(out, mode="RGB").save(out_path)
    return out_path


if __name__ == "__main__":
    import json

    if len(sys.argv) < 3:
        print("uso: flow_bridge.py <flow_out_b.png> <programa.txt|->")
        sys.exit(1)
    prog = program_from_image(sys.argv[1])
    print(json.dumps({"len": len(prog), "sample": prog[:64].decode("ascii", "replace")}))
    if len(sys.argv) > 2 and sys.argv[2] != "-":
        Path(sys.argv[2]).write_bytes(prog)