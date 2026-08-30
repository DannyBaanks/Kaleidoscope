"""stress_flips — test de estrés del canal: bit-flips aleatorios en sector 4.

El canal real del anillo es la imagen de disquete: el programa viaja en el
sector 4. Este test corrompe el canal a proposito (k bits aleatorios por
ronda) y mide lo que el anillo realmente garantiza:

  - reconcile(played, heard) == 1.0 SIEMPRE: el detector recupera EXACTAMENTE
    lo que el motor toco, sin notas fantasma, sin perdidas — incluso con el
    canal corrupto.
  - la degradacion aparece en el PROGRAMA (sector corrupto -> silencios,
    melodias vaciadas o cambiadas), nunca en la fidelidad de escucha.
  - metrica de deriva: distancia de Hamming entre el programa intacto y el
    sector real.

Salida: evidence/stress_flips.json
"""

from __future__ import annotations

import json
import random
import sys
import tempfile
from pathlib import Path

import numpy as np

STAGES = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGES))

from beat_build import assemble_bootsector      # noqa: E402
from kaleidoscope import MELODIES               # noqa: E402
from mini8086 import Cpu8086, synth_wav         # noqa: E402
from detector import detect, reconcile          # noqa: E402

RND = random.Random(20260814)


def flip_bits(sector: bytearray, k: int) -> int:
    """Invierte k bits aleatorios dentro de los 512 bytes del sector 4."""
    n = 0
    while n < k:
        off = RND.randrange(0, 512)
        bit = 1 << RND.randrange(0, 8)
        before = sector[off]
        after = before ^ bit
        if after == before:
            continue
        sector[off] = after
        n += 1
    return n


def hamming(a: bytes, b: bytes) -> int:
    return sum(bin(x ^ y).count("1") for x, y in zip(a, b))


def one_round(base: bytearray, prog: bytes, k: int, max_ticks: int,
              tmp: Path) -> dict:
    img = bytearray(base)
    sector = bytearray(prog[:511]).ljust(512, b"\0")
    flipped = flip_bits(sector, k)
    img[0x600:0x600 + 512] = bytes(sector)
    disk = tmp / f"stress_k{k}.img"
    disk.write_bytes(bytes(img))

    emu = Cpu8086(img, speed=300)
    emu.run()

    wav = tmp / f"stress_k{k}.wav"
    synth_wav(emu.notes, str(wav))
    played = [(f, d) for f, d in emu.notes if f > 0]
    heard = detect(str(wav))
    rec = reconcile(played, heard)

    return {
        "flips": k,
        "bits_flipados": flipped,
        "drift_ham": hamming(prog[:511], bytes(sector[:len(prog)])),
        "prog_len": len(prog),
        "played": len(played),
        "heard": len(heard),
        "matched": rec["matched"],
        "ratio": rec["ratio"],
        "ok": rec["ok"],
        "steps": emu.steps,
        "max_addr": emu.max_addr,
        "max_addr_ok": emu.max_addr < 1 << 20,
    }


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--melodies", default="chroma,pentas,octava")
    ap.add_argument("--flips", default="0,1,2,4,8,16,32")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--max-ticks", type=int, default=200000)
    args = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="stress_flips_"))
    base = bytearray(assemble_bootsector(tmp))

    ks = [int(x) for x in args.flips.split(",")]
    results = {}
    totals = {"rondas": 0, "ok": 0, "vaciadas": 0}
    for name in args.melodies.split(","):
        prog = MELODIES[name]
        rounds = []
        for r in range(args.rounds):
            for k in ks:
                ev = one_round(base, prog, k, args.max_ticks, tmp)
                rounds.append(ev)
                totals["rondas"] += 1
                totals["ok"] += 1 if ev["ok"] else 0
                totals["vaciadas"] += 1 if ev["played"] == 0 else 0
        results[name] = rounds

    ev = STAGES.parent / "evidence" / "stress_flips.json"
    ev.write_text(json.dumps({
        "nota": ("reconcile es SIEMPRE sobre lo que el motor toco con el "
                 "sector ya corrupto: mide fidelidad de escucha, no "
                 "integridad del canal. La degradacion del canal aparece "
                 "como melodias cambiadas o vacias."),
        "totals": totals,
        "rounds": results,
    }, indent=1), encoding="utf-8")

    print(f"rondas: {totals['rondas']}  reconcile OK: {totals['ok']}  "
          f"melodias vaciadas por corrupcion: {totals['vaciadas']}")
    ok_rate = totals["ok"] / max(totals["rondas"], 1)
    print(f"fidelidad de escucha (ratio): {ok_rate:.3f}")
    print("evidencia:", ev.relative_to(STAGES.parents[1]).as_posix())


if __name__ == "__main__":
    main()
