"""detector — recupera las notas BEAT desde el audio sintetizado (WAV).

El anillo KALEIDOSCOPE cierra solo si la escucha devuelve las mismas 12
frecuencias que el emisor toco. Este modulo:
  1. Lee el WAV (16-bit mono PCM, 44100 Hz).
  2. Segmenta en "notas" por envolvente RMS (los silencios son los restos 'P').
  3. Para cada segmento sonoro aplica Goertzel a las 12 frecuencias BEAT
     y elige la de mayor magnitud.
  4. Devuelve la secuencia [(hz, dur_s)] recuperada y la reconciliacion
     contra la secuencia realmente tocada (evidencia H4 del anillo).
"""

from __future__ import annotations

import math
import wave
from typing import List, Optional, Tuple

BEAT_NOTES = [262, 277, 294, 311, 330, 349, 370, 392, 415, 440, 466, 494]
RATE = 44100
FRAME = 1024


def read_wav(path: str) -> List[float]:
    with wave.open(path, "rb") as w:
        assert w.getframerate() == RATE, f"rate {w.getframerate()}, esperado {RATE}"
        n = w.getnframes()
        raw = w.readframes(n)
        chan = w.getnchannels()
        width = w.getsampwidth()
    if width == 2:
        samples = [int.from_bytes(raw[i:i + 2], "little", signed=True)
                   for i in range(0, len(raw), 2)]
    else:
        samples = [raw[i] for i in range(0, len(raw))]  # 8-bit unsigned
    if chan == 2:
        samples = samples[::2]
    mx = max((abs(s) for s in samples), default=0) or 1
    return [s / mx for s in samples]


def goertzel(x: List[float], f: float, rate: int = RATE) -> float:
    w = 2.0 * math.pi * f / rate
    c, s = math.cos(w), math.sin(w)
    cw, sw = 2.0 * c, 2.0 * s
    q0 = q1 = q2 = 0.0
    for v in x:
        q0 = cw * q1 - q2 + v
        q2 = q1
        q1 = q0
    return math.hypot(q1 - q2 * c, q2 * sw)


def segment_notes(samples: List[float],
                  thr: float = 0.02,
                  min_gap: int = 800,
                  min_len: int = 200) -> List[Tuple[int, int]]:
    """Devuelve [inicio, fin) de los segmentos sonoros (índice de sample)."""
    segs: List[Tuple[int, int]] = []
    start = None
    for i in range(0, len(samples), 32):
        block = samples[i:i + 32]
        rms = math.sqrt(sum(v * v for v in block) / len(block)) if block else 0.0
        loud = rms > thr
        if loud and start is None:
            start = i
        elif not loud and start is not None:
            if i - start >= min_len:
                segs.append((start, i))
            start = None
    if start is not None and len(samples) - start >= min_len:
        segs.append((start, len(samples)))
    if len(segs) > 1:
        merged = [segs[0]]
        for a, b in segs[1:]:
            if a - merged[-1][1] < min_gap:
                merged[-1] = (merged[-1][0], b)
            else:
                merged.append((a, b))
        segs = merged
    return segs


def detect(path: str) -> List[Tuple[float, float]]:
    samples = read_wav(path)
    segs = segment_notes(samples)
    notes: List[Tuple[float, float]] = []
    for a, b in segs:
        x = samples[a:b]
        best_f, best_m = 0.0, 0.0
        for f in BEAT_NOTES:
            m = goertzel(x, f)
            if m > best_m:
                best_f, best_m = f, m
        if best_f and best_m > 0.05:
            notes.append((round(best_f, 1), (b - a) / RATE))
    return notes


def reconcile(played: List[Tuple[float, float]],
              heard: List[Tuple[float, float]],
              tol_hz: float = 2.0) -> dict:
    n = min(len(played), len(heard))
    exact = sum(1 for i in range(n)
                if abs(played[i][0] - heard[i][0]) <= tol_hz)
    return {
        "played": len(played),
        "heard": len(heard),
        "matched": exact,
        "ratio": exact / len(played) if played else 0.0,
        "ok": exact == len(played) == len(heard),
    }


def main() -> None:
    import sys

    if len(sys.argv) < 3:
        print("uso: detector.py played.json wav")
        sys.exit(1)
    played = [tuple(x) for x in __import__("json").load(open(sys.argv[1]))]
    heard = detect(sys.argv[2])
    r = reconcile(played, heard)
    print(f"tocadas: {len(played)}  oidas: {len(heard)}  coinciden: {r['matched']}")
    for f, d in heard:
        print(f"  {f:.1f} Hz x {d:.3f} s")
    print("RECONCILE:", "OK" if r["ok"] else "FAIL")


if __name__ == "__main__":
    main()