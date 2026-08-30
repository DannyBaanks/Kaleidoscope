"""intencion — convierte la melodia oida en una intencion (direccion sobre el campo).

El anillo cierra cuando la musica que el campo produce alimenta de vuelta el
campo. La melodia oida (frecuencias BEAT recuperadas por detector) se mapea a
una direccion (dx, dy) en el plano R/G del campo FLOW:

  - cada frecuencia BEAT es un punto cardinal: f[i] -> angulo 2*pi*i/12
  - la intencion = promedio de los vectores unitarios ponderado por duracion
  - la frase = lectura humana de la direccion (rosa de 8 vientos)

La direccion se aplica al campo como un giro suave de los vectores R/G hacia
ella (flow_bridge.apply_intention).
"""

from __future__ import annotations

import math
from typing import List, Tuple

BEAT_NOTES = [262, 277, 294, 311, 330, 349, 370, 392, 415, 440, 466, 494]

ROSA = [
    (0.0, "este"),
    (math.pi / 4, "noreste"),
    (math.pi / 2, "norte"),
    (3 * math.pi / 4, "noroeste"),
    (math.pi, "oeste"),
    (5 * math.pi / 4, "suroeste"),
    (3 * math.pi / 2, "sur"),
    (7 * math.pi / 4, "sureste"),
]


def note_index(hz: float) -> int:
    """Indice 0..11 de la nota BEAT mas cercana."""
    best, bd = 0, 1e9
    for i, f in enumerate(BEAT_NOTES):
        d = abs(f - hz)
        if d < bd:
            best, bd = i, d
    return best


def intencion(notes: List[Tuple[float, float]]) -> dict:
    """notes: [(hz, dur_s)] -> {'direction': (dx, dy), 'angle': rad, 'phrase': str}."""
    vx = vy = 0.0
    for hz, dur in notes:
        if hz <= 0:
            continue
        a = 2 * math.pi * note_index(hz) / 12
        vx += math.cos(a) * dur
        vy += math.sin(a) * dur
    n = math.hypot(vx, vy)
    if n < 1e-9:
        return {"direction": (0.0, 0.0), "angle": None, "phrase": "reposo"}
    vx, vy = vx / n, vy / n
    ang = math.atan2(vy, vx)
    if ang < 0:
        ang += 2 * math.pi
    frase = min(ROSA, key=lambda r: abs(r[0] - ang))[1]
    return {"direction": (round(vx, 4), round(vy, 4)),
            "angle": round(ang, 4),
            "phrase": f"avanza hacia el {frase}"}


if __name__ == "__main__":
    import sys

    import json

    notes = [tuple(x) for x in json.load(open(sys.argv[1]))]
    print(intencion(notes))